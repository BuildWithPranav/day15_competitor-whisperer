"""Pipeline orchestration: gather -> store -> analyze -> synthesize -> notify."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import structlog

from .analysis import analyze
from .briefing import BriefingSynthesizer
from .collectors import AdsCollector, GithubCollector, JobsCollector, WebsiteCollector
from .config import Settings
from .models import ChangeSignal, Competitor, IntelligenceReport
from .notify.slack import SlackNotifier
from .store import SnapshotStore

log = structlog.get_logger()


def _build_collectors(settings: Settings, client: httpx.AsyncClient) -> list:
    enabled = set(settings.enabled_sources)
    collectors = []
    if "website" in enabled:
        collectors.append(WebsiteCollector(client, settings.request_delay))
    if "github" in enabled:
        collectors.append(GithubCollector(client, settings.request_delay, settings.github_token))
    if "jobs" in enabled:
        collectors.append(JobsCollector(client, settings.request_delay))
    if "ads" in enabled:
        collectors.append(AdsCollector(client, settings.request_delay, settings.meta_ads_token))
    return collectors


def _has_targets(competitor: Competitor, source: str) -> bool:
    return {
        "website": competitor.website_targets,
        "github": competitor.github_targets,
        "jobs": competitor.jobs_targets,
        "ads": competitor.ads_targets,
    }.get(source)


async def _gather(
    settings: Settings, collectors: list, client: httpx.AsyncClient
) -> list:
    """Run all collectors across all competitors concurrently."""
    tasks = []
    for competitor in settings.competitors:
        for collector in collectors:
            if _has_targets(competitor, collector.source):
                tasks.append(collector.collect(competitor))
    results = await asyncio.gather(*tasks, return_exceptions=True)

    snapshots = []
    for r in results:
        if isinstance(r, Exception):
            log.warning("gather.collector_error", error=str(r))
            continue
        snapshots.extend(r)
    return snapshots


async def run_pipeline(
    settings: Settings,
    *,
    period_days: int = 7,
    notify: bool = True,
    dry_run: bool = False,
) -> IntelligenceReport:
    """Full run: collect fresh snapshots, diff vs stored, synthesize, deliver."""
    period = f"past {period_days} days"
    headers = {"User-Agent": settings.user_agent}

    async with httpx.AsyncClient(
        headers=headers, timeout=httpx.Timeout(30.0)
    ) as client, SnapshotStore(settings.db_path) as store:
        collectors = _build_collectors(settings, client)
        log.info(
            "pipeline.start",
            competitors=[c.name for c in settings.competitors],
            sources=[c.source for c in collectors],
            dry_run=dry_run,
        )

        snapshots = await _gather(settings, collectors, client)
        log.info("pipeline.collected", snapshots=len(snapshots))

        signals: list[ChangeSignal] = []
        for snap in snapshots:
            prev = await store.get_last_snapshot(snap.competitor, snap.source, snap.key)
            if prev is not None:
                signals.extend(analyze(prev, snap))
            await store.save_snapshot(snap)
        await store.save_signals(signals)
        log.info(
            "pipeline.analyzed",
            signals=len(signals),
            high=sum(1 for s in signals if s.severity.value == "high"),
        )

        competitors_covered = [c.name for c in settings.competitors]
        synth = BriefingSynthesizer(
            api_key=None if dry_run else settings.openai_api_key,
            model=settings.openai_model,
            base_url=settings.openai_base_url,
        )
        report = await synth.synthesize(competitors_covered, signals, period)

        if notify and not dry_run:
            notifier = SlackNotifier(
                client,
                webhook_url=settings.slack_webhook_url,
                bot_token=settings.slack_token,
                channel=settings.slack_channel,
            )
            await notifier.post_report(report)

        return report


async def build_report(
    settings: Settings, *, period_days: int = 7
) -> IntelligenceReport:
    """Rebuild a briefing from already-stored signals (no new collection)."""
    period = f"past {period_days} days"
    since = datetime.now(timezone.utc) - timedelta(days=period_days)
    async with SnapshotStore(settings.db_path) as store:
        signals = await store.get_signals_since(since)
        synth = BriefingSynthesizer(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            base_url=settings.openai_base_url,
        )
        return await synth.synthesize(
            [c.name for c in settings.competitors], signals, period
        )
