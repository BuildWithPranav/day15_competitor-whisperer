"""Slack delivery — War-Room Briefing as rich blocks.

Supports either an Incoming Webhook (SLACK_WEBHOOK_URL) or chat.postMessage
with a bot token (SLACK_BOT_TOKEN + SLACK_CHANNEL).
"""

from __future__ import annotations

import httpx
import structlog

from ..models import IntelligenceReport, Severity

log = structlog.get_logger()

_SEVERITY_EMOJI = {
    Severity.HIGH: "🔴",
    Severity.MEDIUM: "🟡",
    Severity.LOW: "⚪",
}
_CONF_EMOJI = {
    Severity.HIGH: "🔥",
    Severity.MEDIUM: "⚡",
    Severity.LOW: "·",
}


class SlackNotifier:
    def __init__(
        self,
        client: httpx.AsyncClient,
        webhook_url: str | None = None,
        bot_token: str | None = None,
        channel: str | None = None,
    ) -> None:
        self.client = client
        self.webhook_url = webhook_url
        self.bot_token = bot_token
        self.channel = channel

    @property
    def configured(self) -> bool:
        return bool(self.webhook_url or (self.bot_token and self.channel))

    async def post_report(self, report: IntelligenceReport) -> bool:
        if not self.configured:
            log.info("slack.skipped", reason="not configured")
            return False

        blocks = self._build_blocks(report)

        if self.webhook_url:
            return await self._post_webhook(self.webhook_url, blocks)
        return await self._post_token(self.bot_token, self.channel, blocks)  # type: ignore[arg-type]

    # ------------------------------------------------------------------ #

    async def _post_webhook(self, url: str, blocks: list[dict]) -> bool:
        resp = await self.client.post(url, json={"blocks": blocks})
        if resp.status_code != 200 or resp.text.strip().lower() != "ok":
            log.error("slack.webhook_failed", status=resp.status_code, body=resp.text[:200])
            return False
        log.info("slack.delivered", via="webhook")
        return True

    async def _post_token(self, token: str, channel: str, blocks: list[dict]) -> bool:
        resp = await self.client.post(
            "https://slack.com/api/chat.postMessage",
            headers={"Authorization": f"Bearer {token}"},
            data={"channel": channel, "blocks": __import__("json").dumps(blocks)},
        )
        data = resp.json()
        if not data.get("ok"):
            log.error("slack.token_failed", error=data.get("error"))
            return False
        log.info("slack.delivered", via="token", channel=channel)
        return True

    # ------------------------------------------------------------------ #

    def _build_blocks(self, report: IntelligenceReport) -> list[dict]:
        blocks: list[dict] = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "🕵️ Competitive Intelligence Briefing"},
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"Period: *{report.reporting_period}* · "
                        f"Competitors: {', '.join(report.competitors_covered)} · "
                        f"{len(report.key_findings)} signal(s)",
                    }
                ],
            },
            {"type": "section", "text": {"type": "mrkdwn", "text": report.executive_summary}},
            {"type": "divider"},
        ]

        top = report.key_findings[:8]
        if top:
            lines = [
                f"{_SEVERITY_EMOJI.get(s.severity, '•')} *{s.competitor}* — {s.title}\n   {s.summary}"
                for s in top
            ]
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": "*🔍 Key findings*\n" + "\n".join(lines)},
                }
            )

        if report.predictions:
            preds = [
                f"{_CONF_EMOJI.get(p.confidence, '·')} {p.prediction} _(confidence: {p.confidence.value})_"
                for p in report.predictions
            ]
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": "*🔮 Predicted next moves*\n" + "\n".join(preds)},
                }
            )

        if report.recommended_actions:
            acts = [f"• {a}" for a in report.recommended_actions]
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": "*✅ Recommended actions*\n" + "\n".join(acts)},
                }
            )

        return blocks
