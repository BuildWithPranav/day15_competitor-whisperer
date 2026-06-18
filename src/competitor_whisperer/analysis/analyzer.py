"""Per-source snapshot diffing.

`analyze(prev, curr)` dispatches on `curr.source` and returns ChangeSignal[].
Website analyzers diff named sections; structured sources set-diff by id.
"""

from __future__ import annotations

import json
from typing import Callable

from ..models import ChangeSignal, CollectedSnapshot, Severity


def _short(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _severity_for_section(name: str) -> Severity:
    n = name.lower()
    if "pric" in n or "plan" in n or "tier" in n:
        return Severity.HIGH
    if any(k in n for k in ("hero", "headline", "value", "headline", "cta")):
        return Severity.MEDIUM
    return Severity.LOW


def _website_signals(prev: CollectedSnapshot, curr: CollectedSnapshot) -> list[ChangeSignal]:
    try:
        a = json.loads(prev.content)
        b = json.loads(curr.content)
    except json.JSONDecodeError:
        return [
            ChangeSignal(
                competitor=curr.competitor,
                source="website",
                kind="content_changed",
                title=f"{curr.competitor} website changed ({curr.meta.get('label', curr.key)})",
                summary=_short(f"Page content changed at {curr.key}"),
                severity=Severity.MEDIUM,
                evidence={"url": curr.key},
            )
        ]

    signals: list[ChangeSignal] = []
    prev_sections = a.get("sections", {})
    curr_sections = b.get("sections", {})
    label = curr.meta.get("label") or a.get("label") or curr.key

    for name, new_text in curr_sections.items():
        old_text = prev_sections.get(name, "")
        if new_text != old_text:
            sev = _severity_for_section(name)
            kind = "pricing_change" if sev == Severity.HIGH else "section_changed"
            signals.append(
                ChangeSignal(
                    competitor=curr.competitor,
                    source="website",
                    kind=kind,
                    title=f"{curr.competitor} changed '{name}' on {label}",
                    summary=(
                        f"'{name}' section on {label} changed. "
                        f"Was: {_short(old_text) or '(empty)'} → Now: {_short(new_text) or '(empty)'}"
                    ),
                    severity=sev,
                    evidence={"section": name, "url": curr.key, "before": old_text, "after": new_text},
                )
            )

    # meta tag shifts (positioning / SEO)
    prev_meta, curr_meta = a.get("meta", {}), b.get("meta", {})
    changed_meta = {k: (prev_meta.get(k), curr_meta.get(k)) for k in curr_meta if prev_meta.get(k) != curr_meta.get(k)}
    if changed_meta:
        signals.append(
            ChangeSignal(
                competitor=curr.competitor,
                source="website",
                kind="meta_changed",
                title=f"{curr.competitor} updated meta/positioning on {label}",
                summary=f"{len(changed_meta)} meta tag(s) changed on {label}: "
                + ", ".join(list(changed_meta)[:5]),
                severity=Severity.LOW,
                evidence={"changed_meta": changed_meta, "url": curr.key},
            )
        )

    if a.get("full_text_hash") != b.get("full_text_hash") and not signals:
        signals.append(
            ChangeSignal(
                competitor=curr.competitor,
                source="website",
                kind="content_changed",
                title=f"{curr.competitor} website text changed ({label})",
                summary=f"Overall page text changed on {label} but no tracked section caught it.",
                severity=Severity.LOW,
                evidence={"url": curr.key},
            )
        )
    return signals


def _github_signals(prev: CollectedSnapshot, curr: CollectedSnapshot) -> list[ChangeSignal]:
    a, b = json.loads(prev.content), json.loads(curr.content)
    repo = b.get("repo", curr.key)
    signals: list[ChangeSignal] = []

    prev_shas = {c["sha"] for c in a.get("commits", [])}
    new_commits = [c for c in b.get("commits", []) if c["sha"] not in prev_shas]
    if new_commits:
        signals.append(
            ChangeSignal(
                competitor=curr.competitor,
                source="github",
                kind="new_activity",
                title=f"{curr.competitor} pushed {len(new_commits)} new commit(s) to {repo}",
                summary="New commits: " + " | ".join(c["message"] for c in new_commits[:5]),
                severity=Severity.LOW,
                evidence={"repo": repo, "new_commits": new_commits[:10]},
            )
        )

    prev_tags = {r["tag"] for r in a.get("releases", [])}
    new_releases = [r for r in b.get("releases", []) if r["tag"] not in prev_tags]
    for r in new_releases:
        signals.append(
            ChangeSignal(
                competitor=curr.competitor,
                source="github",
                kind="new_release",
                title=f"{curr.competitor} shipped release {r['tag']} on {repo}",
                summary=f"New release '{r.get('name')}' ({r['tag']}) on {repo} — likely a product/feature update.",
                severity=Severity.HIGH,
                evidence={"repo": repo, "tag": r["tag"], "name": r.get("name")},
            )
        )

    # language composition shift (tech strategy signal)
    prev_langs, curr_langs = a.get("languages", {}), b.get("languages", {})
    prev_total = sum(prev_langs.values()) or 1
    curr_total = sum(curr_langs.values()) or 1
    shifts = []
    for lang, bytes_ in curr_langs.items():
        delta = (bytes_ / curr_total) - (prev_langs.get(lang, 0) / prev_total)
        if abs(delta) > 0.08:  # >8pp share shift
            shifts.append((lang, round(delta * 100, 1)))
    if shifts:
        signals.append(
            ChangeSignal(
                competitor=curr.competitor,
                source="github",
                kind="language_shift",
                title=f"{curr.competitor} tech mix shifted on {repo}",
                summary="Language share changed: " + ", ".join(f"{l} {d:+.1f}pp" for l, d in shifts),
                severity=Severity.MEDIUM,
                evidence={"repo": repo, "shifts_pct": shifts},
            )
        )
    return signals


def _jobs_signals(prev: CollectedSnapshot, curr: CollectedSnapshot) -> list[ChangeSignal]:
    from .roles import classify_role

    a, b = json.loads(prev.content), json.loads(curr.content)
    prev_ids = {p["id"] for p in a.get("postings", [])}
    curr_postings = b.get("postings", [])
    new_roles = [p for p in curr_postings if p["id"] not in prev_ids]
    removed_ids = [pid for pid in prev_ids if pid not in {p["id"] for p in curr_postings}]

    signals: list[ChangeSignal] = []
    if new_roles:
        buckets: dict[str, list[str]] = {}
        for p in new_roles:
            buckets.setdefault(classify_role(p.get("title", "")), []).append(p["title"])
        headline_buckets = sorted(buckets, key=lambda k: -len(buckets[k]))[:3]
        # hiring concentration = strategic signal
        biggest = max(buckets.values(), key=len) if buckets else []
        sev = Severity.HIGH if len(biggest) >= 3 else Severity.MEDIUM
        signals.append(
            ChangeSignal(
                competitor=curr.competitor,
                source="jobs",
                kind="new_roles",
                title=f"{curr.competitor} opened {len(new_roles)} new role(s)",
                summary=(
                    f"New openings: {', '.join(p['title'] for p in new_roles[:8])}. "
                    f"Concentration: {', '.join(f'{k} ({len(buckets[k])})' for k in headline_buckets)}."
                ),
                severity=sev,
                evidence={
                    "board": b.get("board"),
                    "new_count": len(new_roles),
                    "buckets": {k: len(v) for k, v in buckets.items()},
                },
            )
        )
    if removed_ids and not new_roles:
        signals.append(
            ChangeSignal(
                competitor=curr.competitor,
                source="jobs",
                kind="roles_closed",
                title=f"{curr.competitor} closed {len(removed_ids)} role(s)",
                summary=f"{len(removed_ids)} posting(s) disappeared from {b.get('board')}.",
                severity=Severity.LOW,
                evidence={"board": b.get("board"), "closed_count": len(removed_ids)},
            )
        )
    return signals


def _ads_signals(prev: CollectedSnapshot, curr: CollectedSnapshot) -> list[ChangeSignal]:
    a, b = json.loads(prev.content), json.loads(curr.content)
    prev_ids = {c["id"] for c in a.get("creatives", [])}
    new_creatives = [c for c in b.get("creatives", []) if c["id"] not in prev_ids]
    if not new_creatives:
        return []
    snippets = [c["snippet"] for c in new_creatives if c.get("snippet")][:4]
    return [
        ChangeSignal(
            competitor=curr.competitor,
            source="ads",
            kind="new_ad",
            title=f"{curr.competitor} launched {len(new_creatives)} new ad creative(s)",
            summary="New creatives: " + " | ".join(snippets),
            severity=Severity.MEDIUM,
            evidence={"provider": "meta", "new_count": len(new_creatives)},
        )
    ]


_ANALYZERS: dict[str, Callable[[CollectedSnapshot, CollectedSnapshot], list[ChangeSignal]]] = {
    "website": _website_signals,
    "github": _github_signals,
    "jobs": _jobs_signals,
    "ads": _ads_signals,
}


def analyze(prev: CollectedSnapshot, curr: CollectedSnapshot) -> list[ChangeSignal]:
    """Diff two snapshots of the same (competitor, source, key)."""
    if prev.content_hash == curr.content_hash:
        return []
    analyzer = _ANALYZERS.get(curr.source)
    if analyzer is None:
        return [
            ChangeSignal(
                competitor=curr.competitor,
                source=curr.source,
                kind="content_changed",
                title=f"{curr.competitor} {curr.source} snapshot changed ({curr.key})",
                summary=f"Content changed at {curr.key}.",
                severity=Severity.LOW,
                evidence={"key": curr.key},
            )
        ]
    return analyzer(prev, curr)
