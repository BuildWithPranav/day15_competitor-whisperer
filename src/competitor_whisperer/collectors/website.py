"""Website collector — the Digital Dragnet.

Fetches a page, extracts named CSS-selector sections + <meta> tags, and returns
a JSON-structured snapshot. The analyzer diffs sections to flag pricing/copy
shifts.
"""

from __future__ import annotations

import hashlib
import json

import structlog
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from ..models import Competitor, CollectedSnapshot
from .base import BaseCollector

log = structlog.get_logger()


class WebsiteCollector(BaseCollector):
    source = "website"

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _fetch(self, url: str) -> str:
        resp = await self.client.get(url, follow_redirects=True)
        resp.raise_for_status()
        return resp.text

    async def collect(self, competitor: Competitor) -> list[CollectedSnapshot]:
        out: list[CollectedSnapshot] = []
        for target in competitor.website_targets:
            key = target.url
            try:
                html = await self._fetch(target.url)
                soup = BeautifulSoup(html, "lxml")

                sections: dict[str, str] = {}
                for name, selector in target.selectors.items():
                    el = soup.select_one(selector)
                    sections[name] = el.get_text(" ", strip=True) if el else ""

                meta_tags: dict[str, str] = {}
                if target.track_meta:
                    for m in soup.find_all("meta"):
                        name = m.get("name") or m.get("property") or m.get("itemprop")
                        content = m.get("content", "")
                        if name and content:
                            meta_tags[name] = content

                full_text = ""
                if target.track_full_text:
                    body = soup.body or soup
                    full_text = " ".join(body.get_text(" ", strip=True).split())

                payload = {
                    "label": target.label,
                    "sections": sections,
                    "meta": meta_tags,
                    "full_text_hash": hashlib.sha256(full_text.encode()).hexdigest(),
                    "title": (soup.title.get_text(strip=True) if soup.title else ""),
                }
                content = json.dumps(payload, sort_keys=True, ensure_ascii=False)

                out.append(
                    CollectedSnapshot(
                        competitor=competitor.name,
                        source=self.source,
                        key=key,
                        content=content,
                        content_hash=hashlib.sha256(content.encode()).hexdigest(),
                        meta={"label": target.label, "url": target.url},
                    )
                )
                log.info(
                    "website.snapshot",
                    competitor=competitor.name,
                    url=target.url,
                    sections=list(sections.keys()),
                )
            except Exception as exc:  # noqa: BLE001 — keep pipeline alive
                log.warning(
                    "website.fetch_failed",
                    competitor=competitor.name,
                    url=target.url,
                    error=str(exc),
                )
        return out
