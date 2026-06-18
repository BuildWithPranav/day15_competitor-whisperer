"""War-Room Briefing synthesis.

Feeds detected signals to an LLM (OpenAI-compatible) and returns a validated
IntelligenceReport. Falls back to a deterministic template if no API key is set
so the pipeline is always runnable.
"""

from __future__ import annotations

import json

import structlog
from openai import AsyncOpenAI
from pydantic import ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential

from .models import ChangeSignal, IntelligenceReport, Prediction, Severity, utcnow

log = structlog.get_logger()


class BriefingSynthesizer:
    def __init__(
        self,
        api_key: str | None,
        model: str = "gpt-4o-mini",
        base_url: str | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.client = (
            AsyncOpenAI(api_key=api_key, base_url=base_url) if api_key else None
        )

    async def synthesize(
        self,
        competitors: list[str],
        signals: list[ChangeSignal],
        period: str = "past 7 days",
    ) -> IntelligenceReport:
        if not signals:
            return self._no_change_report(competitors, period)

        if self.client is None:
            log.info("briefing.template_fallback", reason="no OPENAI_API_KEY")
            return self._template_report(competitors, signals, period)

        try:
            return await self._llm_report(competitors, signals, period)
        except Exception as exc:  # noqa: BLE001 — never break delivery on LLM failure
            log.warning("briefing.llm_failed", error=str(exc))
            return self._template_report(competitors, signals, period)

    # ------------------------------------------------------------------ #

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=6))
    async def _llm_report(
        self, competitors: list[str], signals: list[ChangeSignal], period: str
    ) -> IntelligenceReport:
        digest = _format_signals(signals)
        system = (
            "You are a senior competitive-intelligence analyst. Given a feed of "
            "detected competitor changes, infer their likely NEXT strategic moves, "
            "be specific and concrete, and recommend actions for our team. "
            "Respond ONLY with JSON matching this schema:\n"
            '{"executive_summary": str, "predictions": [{"prediction": str, '
            '"confidence": "low"|"medium"|"high", "basis": str}], '
            '"recommended_actions": [str]}'
        )
        user = (
            f"Competitors tracked: {', '.join(competitors)}.\n"
            f"Reporting period: {period}.\n\nDetected signals:\n{digest}\n\n"
            "Produce the JSON briefing. Ground every prediction in specific signals."
        )

        resp = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            temperature=0.4,
        )
        raw = resp.choices[0].message.content or "{}"
        parsed = _parse_llm_json(raw)

        # keep key_findings grounded in REAL signals (LLM only writes narrative)
        return IntelligenceReport(
            reporting_period=period,
            competitors_covered=competitors,
            key_findings=_ranked(signals),
            predictions=[Prediction(**p) for p in parsed.get("predictions", [])],
            recommended_actions=[str(a) for a in parsed.get("recommended_actions", [])],
            executive_summary=str(parsed.get("executive_summary", "")).strip(),
            generated_at=utcnow(),
        )

    def _template_report(
        self, competitors: list[str], signals: list[ChangeSignal], period: str
    ) -> IntelligenceReport:
        ranked = _ranked(signals)
        high = [s for s in ranked if s.severity == Severity.HIGH]
        summary = (
            f"{len(signals)} change(s) detected across {len(competitors)} "
            f"competitor(s) in {period}. "
            f"{len(high)} high-severity. Top movers: "
            + ", ".join(f"{s.competitor} ({s.kind})" for s in ranked[:5])
            + "."
        )
        predictions = [
            Prediction(
                prediction=(
                    f"{s.competitor} appears to be doubling down on "
                    f"{_guess_theme(s)} based on: {s.title}."
                ),
                confidence=s.severity,
                basis=s.title,
            )
            for s in high[:3]
        ]
        actions = [
            f"Review and respond to: {s.title}" for s in ranked[:5]
        ]
        return IntelligenceReport(
            reporting_period=period,
            competitors_covered=competitors,
            key_findings=ranked,
            predictions=predictions,
            recommended_actions=actions,
            executive_summary=summary,
            generated_at=utcnow(),
        )

    def _no_change_report(self, competitors: list[str], period: str) -> IntelligenceReport:
        return IntelligenceReport(
            reporting_period=period,
            competitors_covered=competitors,
            key_findings=[],
            predictions=[],
            recommended_actions=["Nothing actionable this period — maintain monitoring cadence."],
            executive_summary=f"No material changes detected across {len(competitors)} "
            f"competitor(s) in {period}.",
            generated_at=utcnow(),
        )


# --------------------------------------------------------------------------- #


def _ranked(signals: list[ChangeSignal]) -> list[ChangeSignal]:
    order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
    return sorted(signals, key=lambda s: (order[s.severity], s.competitor))


def _format_signals(signals: list[ChangeSignal]) -> str:
    lines = []
    for s in _ranked(signals)[:40]:
        lines.append(
            f"- [{s.severity.value.upper()}] {s.competitor} ({s.source}/{s.kind}): {s.title} — {s.summary}"
        )
    return "\n".join(lines)


def _guess_theme(signal: ChangeSignal) -> str:
    k = signal.kind
    if k == "pricing_change":
        return "a pricing/repositioning move"
    if k == "new_release":
        return "a product release"
    if k == "new_roles":
        return signal.evidence.get("buckets", {}) and next(iter(signal.evidence["buckets"]))
    if k == "new_ad":
        return "a go-to-market / advertising push"
    if k == "language_shift":
        return "a technology/platform shift"
    return "this area"


def _parse_llm_json(raw: str) -> dict:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end != -1:
            try:
                return json.loads(raw[start : end + 1])
            except json.JSONDecodeError:
                pass
    log.warning("briefing.unparseable_json", raw=raw[:200])
    return {}
