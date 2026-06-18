"""Ads collector — ad-creative tracking.

Meta Ad Library: implemented via the Graph API `ads_archive` endpoint
(requires META_AD_LIBRARY_ACCESS_TOKEN).

Google Ads Transparency Center: NO public programmatic API exists; the
transparency center is a web UI only. This collector raises a clear, actionable
warning if you target provider="google" rather than silently doing nothing.
"""

from __future__ import annotations

import hashlib
import json

import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from ..models import AdsTarget, Competitor, CollectedSnapshot
from .base import BaseCollector

log = structlog.get_logger()

META_GRAPH = "https://graph.facebook.com/v18.0"


class AdsCollector(BaseCollector):
    source = "ads"

    def __init__(self, client, request_delay: float = 1.0, meta_token: str | None = None) -> None:
        super().__init__(client, request_delay)
        self.meta_token = meta_token

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _meta_ads(self, target: AdsTarget) -> list[dict]:
        if not self.meta_token:
            log.warning(
                "ads.meta_no_token",
                hint="Set META_AD_LIBRARY_ACCESS_TOKEN in .env to enable the Meta Ad Library collector.",
            )
            return []
        params = {
            "access_token": self.meta_token,
            "search_type": "KEYWORD_UNORDERED",
            "ad_reached_countries": '["US"]',
            "fields": "id,page_name,ad_creative_bodies,ad_creation_time,start_date",
        }
        if target.search_terms:
            params["q"] = " ".join(target.search_terms)
        elif target.page_id:
            params["search_type"] = "page_unordered"
            params["page_ids"] = target.page_id

        resp = await self.client.get(f"{META_GRAPH}/ads_archive", params=params)
        resp.raise_for_status()
        data = resp.json()
        ads = data.get("data", [])
        creatives = []
        for a in ads[:50]:
            bodies = a.get("ad_creative_bodies") or []
            creatives.append(
                {
                    "id": a.get("id"),
                    "page": a.get("page_name"),
                    "snippet": (bodies[0][:200] if bodies else ""),
                    "created": a.get("ad_creation_time") or a.get("start_date"),
                }
            )
        return creatives

    async def collect(self, competitor: Competitor) -> list[CollectedSnapshot]:
        out: list[CollectedSnapshot] = []
        for target in competitor.ads_targets:
            key = f"{target.provider}:{target.page_id or ','.join(target.search_terms)}"
            try:
                if target.provider == "google":
                    log.warning(
                        "ads.google_unsupported",
                        competitor=competitor.name,
                        hint=(
                            "Google Ads Transparency Center has no public API. Track Google "
                            "creatives manually, or use a licensed ad-intel vendor."
                        ),
                    )
                    continue
                if target.provider != "meta":
                    log.warning("ads.unknown_provider", provider=target.provider)
                    continue

                creatives = await self._meta_ads(target)
                payload = {"provider": "meta", "creatives": creatives}
                content = json.dumps(payload, sort_keys=True, ensure_ascii=False)
                out.append(
                    CollectedSnapshot(
                        competitor=competitor.name,
                        source=self.source,
                        key=key,
                        content=content,
                        content_hash=hashlib.sha256(content.encode()).hexdigest(),
                        meta={"creative_count": len(creatives)},
                    )
                )
                log.info(
                    "ads.snapshot",
                    competitor=competitor.name,
                    provider="meta",
                    creatives=len(creatives),
                )
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "ads.fetch_failed",
                    competitor=competitor.name,
                    provider=target.provider,
                    error=str(exc),
                )
        return out
