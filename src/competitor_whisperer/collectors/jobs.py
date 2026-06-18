"""Jobs collector — talent & tech audit via public job-board APIs.

Supports:
  - Greenhouse: boards-api.greenhouse.io/v1/boards/<name>/jobs?content=true
  - Lever:      api.lever.co/v0/postings/<name>?mode=json
  - html:       generic fallback (whole-page hash; changes flagged, no structure)

Both Greenhouse and Lever expose PUBLIC posting data without auth — this is the
legitimate, ToS-friendly way to track who a company is hiring.
"""

from __future__ import annotations

import hashlib
import json
import re

import structlog
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from ..models import Competitor, CollectedSnapshot
from .base import BaseCollector

log = structlog.get_logger()

# Keyword -> functional bucket. Order matters (first match wins).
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


class JobsCollector(BaseCollector):
    source = "jobs"

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _get_json(self, url: str) -> dict | list:
        resp = await self.client.get(url, follow_redirects=True)
        resp.raise_for_status()
        return resp.json()

    async def _get_text(self, url: str) -> str:
        resp = await self.client.get(url, follow_redirects=True)
        resp.raise_for_status()
        return resp.text

    async def collect(self, competitor: Competitor) -> list[CollectedSnapshot]:
        out: list[CollectedSnapshot] = []
        for target in competitor.jobs_targets:
            key = f"{target.kind}:{target.url}"
            try:
                postings = await self._fetch(target.kind, target.url)
                payload = {
                    "kind": target.kind,
                    "board": target.url,
                    "postings": postings,
                }
                content = json.dumps(payload, sort_keys=True, ensure_ascii=False)
                # quick signal for logging
                buckets: dict[str, int] = {}
                for p in postings:
                    buckets[classify_role(p.get("title", ""))] = buckets.get(
                        classify_role(p.get("title", "")), 0
                    ) + 1
                out.append(
                    CollectedSnapshot(
                        competitor=competitor.name,
                        source=self.source,
                        key=key,
                        content=content,
                        content_hash=hashlib.sha256(content.encode()).hexdigest(),
                        meta={
                            "posting_count": len(postings),
                            "role_buckets": buckets,
                        },
                    )
                )
                log.info(
                    "jobs.snapshot",
                    competitor=competitor.name,
                    board=target.url,
                    kind=target.kind,
                    postings=len(postings),
                )
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "jobs.fetch_failed",
                    competitor=competitor.name,
                    board=target.url,
                    kind=target.kind,
                    error=str(exc),
                )
        return out

    async def _fetch(self, kind: str, url: str) -> list[dict]:
        if kind == "greenhouse":
            data = await self._get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{url}/jobs?content=true"
            )
            jobs = data.get("jobs", []) if isinstance(data, dict) else []
            return [
                {
                    "id": str(j.get("id")),
                    "title": j.get("title", "").strip(),
                    "location": (j.get("location") or {}).get("name", ""),
                    "departments": [d.get("name") for d in j.get("departments", [])],
                }
                for j in jobs
            ]
        if kind == "lever":
            data = await self._get_json(f"https://api.lever.co/v0/postings/{url}?mode=json")
            postings = data if isinstance(data, list) else data.get("data", [])
            return [
                {
                    "id": p.get("id"),
                    "title": p.get("text", "").strip(),
                    "location": (p.get("categories") or {}).get("location", ""),
                    "departments": [(p.get("categories") or {}).get("team", "")],
                }
                for p in postings
            ]
        # html fallback — unstructured
        html = await self._get_text(url)
        soup = BeautifulSoup(html, "lxml")
        text = " ".join((soup.body or soup).get_text(" ", strip=True).split())
        return [{"id": "page", "title": re.sub(r"\s+", " ", text[:500]), "location": ""}]
