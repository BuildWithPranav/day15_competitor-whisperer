"""Shared role classification (kept here so analyzers + collectors agree)."""

from __future__ import annotations

ROLE_BUCKETS: list[tuple[str, list[str]]] = [
    ("AI/ML Engineering", ["ml", "machine learning", "ai ", "ai-", "deep learning", "llm"]),
    ("Software Engineering", ["engineer", "developer", "software", "backend", "frontend", "infra"]),
    ("Data", ["data ", "analytics", "scientist"]),
    ("Enterprise/Sales", ["enterprise", "account executive", "ae ", "sales", "sdr", "bdr"]),
    ("Marketing/Growth", ["marketing", "growth", "content", "seo", "brand"]),
    ("Product", ["product manager", "product design", "pm "]),
    ("Security", ["security", "appsec", "trust"]),
    ("Leadership", ["head of", "vp ", "director", "chief", "cto", "cfo", "coo"]),
]


def classify_role(title: str) -> str:
    t = title.lower()
    for bucket, kws in ROLE_BUCKETS:
        if any(kw in t for kw in kws):
            return bucket
    return "Other"
