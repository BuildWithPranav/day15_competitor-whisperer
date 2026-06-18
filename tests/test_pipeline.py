"""Unit tests for the analyzer + briefing fallback (no network, no LLM)."""

from __future__ import annotations

import hashlib
import json

from competitor_whisperer.analysis import analyze
from competitor_whisperer.briefing import BriefingSynthesizer
from competitor_whisperer.models import (
    ChangeSignal,
    CollectedSnapshot,
    Competitor,
    Severity,
)


def _snap(competitor: str, source: str, key: str, content: dict) -> CollectedSnapshot:
    body = json.dumps(content, sort_keys=True)
    return CollectedSnapshot(
        competitor=competitor,
        source=source,
        key=key,
        content=body,
        content_hash=hashlib.sha256(body.encode()).hexdigest(),
    )


def test_website_pricing_change_is_high_severity():
    prev = _snap(
        "Acme", "website", "https://acme.com/pricing",
        {"sections": {"plans": "Starter $19"}, "meta": {}, "full_text_hash": "x", "title": ""},
    )
    curr = _snap(
        "Acme", "website", "https://acme.com/pricing",
        {"sections": {"plans": "Starter $16"}, "meta": {}, "full_text_hash": "y", "title": ""},
    )
    signals = analyze(prev, curr)
    assert len(signals) == 1
    assert signals[0].kind == "pricing_change"
    assert signals[0].severity == Severity.HIGH
    assert "$19" in signals[0].summary and "$16" in signals[0].summary


def test_no_change_yields_no_signals():
    snap = _snap(
        "Acme", "website", "u",
        {"sections": {"a": "hi"}, "meta": {}, "full_text_hash": "h", "title": ""},
    )
    assert analyze(snap, snap) == []


def test_github_new_release_detected():
    prev = _snap("Acme", "github", "acme/platform",
                 {"repo": "acme/platform", "commits": [], "releases": [{"tag": "v1.0", "name": "v1.0"}], "languages": {"python": 100}})
    curr = _snap("Acme", "github", "acme/platform",
                 {"repo": "acme/platform", "commits": [{"sha": "abc", "message": "ship"}],
                  "releases": [{"tag": "v1.0", "name": "v1.0"}, {"tag": "v2.0", "name": "v2.0"}], "languages": {"python": 100}})
    signals = analyze(prev, curr)
    kinds = {s.kind for s in signals}
    assert "new_release" in kinds and "new_activity" in kinds
    rel = next(s for s in signals if s.kind == "new_release")
    assert rel.severity == Severity.HIGH and "v2.0" in rel.title


def test_jobs_new_roles_aggregate_and_severity():
    prev = _snap("Acme", "jobs", "lever:acme", {"kind": "lever", "board": "acme", "postings": []})
    roles = [
        {"id": "1", "title": "Senior AI Engineer", "location": "SF", "departments": ["Eng"]},
        {"id": "2", "title": "Senior AI Engineer", "location": "SF", "departments": ["Eng"]},
        {"id": "3", "title": "Senior AI Engineer", "location": "SF", "departments": ["Eng"]},
        {"id": "4", "title": "Enterprise Account Executive", "location": "NYC", "departments": ["Sales"]},
    ]
    curr = _snap("Acme", "jobs", "lever:acme", {"kind": "lever", "board": "acme", "postings": roles})
    signals = analyze(prev, curr)
    assert len(signals) == 1
    s = signals[0]
    assert s.kind == "new_roles"
    assert s.severity == Severity.HIGH  # 3 AI engineers => high
    assert s.evidence["buckets"]["AI/ML Engineering"] == 3


def test_briefing_template_fallback_without_key():
    synth = BriefingSynthesizer(api_key=None)
    signals = [
        ChangeSignal(competitor="Acme", source="website", kind="pricing_change",
                     title="Acme changed 'plans'", summary="Was $19 -> $16",
                     severity=Severity.HIGH),
    ]
    import asyncio
    rep = asyncio.run(synth.synthesize(["Acme"], signals, "past 7 days"))
    assert rep.competitors_covered == ["Acme"]
    assert rep.key_findings[0].severity == Severity.HIGH
    assert rep.predictions  # template still emits predictions
    assert isinstance(rep.executive_summary, str) and rep.executive_summary


def test_briefing_no_changes():
    synth = BriefingSynthesizer(api_key=None)
    import asyncio
    rep = asyncio.run(synth.synthesize(["Acme"], [], "past 7 days"))
    assert rep.key_findings == []
    assert "No material changes" in rep.executive_summary


def test_competitor_model_defaults():
    c = Competitor(name="X")
    assert c.website_targets == [] and c.github_targets == []
