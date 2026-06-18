"""CLI entry point: `whisperer`."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import click
import structlog

from .config import load_settings

log = structlog.get_logger()

DEFAULT_CONFIG = "config.yaml"


def _load_env_if_present() -> None:
    """Load .env if python-dotenv is available (optional convenience)."""
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except Exception:  # noqa: BLE001
        pass


@click.group()
@click.option("--config", "-c", default=DEFAULT_CONFIG, help="Path to config.yaml")
@click.option("--verbose", "-v", is_flag=True, help="Debug logging")
@click.pass_context
def cli(ctx: click.Context, config: str, verbose: bool) -> None:
    """Competitor Whisperer — autonomous competitive intelligence."""
    structlog.configure(
        wrapper_class=structlog.make_filtering_bound_logger(
            10 if verbose else 20  # DEBUG if verbose else INFO
        )
    )
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config


@cli.command()
@click.option("--dry-run", is_flag=True, help="No API keys, no Slack; template briefing")
@click.option("--no-notify", is_flag=True, help="Collect + analyze + report, skip Slack")
@click.option("--days", default=7, show_default=True, help="Reporting period (days)")
@click.pass_context
def run(ctx: click.Context, dry_run: bool, no_notify: bool, days: int) -> None:
    """Collect → analyze → synthesize briefing → notify Slack."""
    _load_env_if_present()
    settings = load_settings(ctx.obj["config_path"])
    from .pipeline import run_pipeline

    report = asyncio.run(
        run_pipeline(settings, period_days=days, notify=not no_notify, dry_run=dry_run)
    )
    click.echo(_format_report(report))


@cli.command()
@click.pass_context
def collect(ctx: click.Context):
    """Collect + store snapshots only (no briefing)."""
    _load_env_if_present()
    # Reuse run_pipeline but we just want collection; cheapest path: run with no notify/dry.
    from .pipeline import run_pipeline

    settings = load_settings(ctx.obj["config_path"])
    asyncio.run(run_pipeline(settings, period_days=1, notify=False, dry_run=True))
    click.echo("Collection complete.")


@cli.command()
@click.option("--days", default=7, show_default=True)
@click.pass_context
def report(ctx: click.Context, days: int):
    """Rebuild a briefing from stored signals (no new collection)."""
    _load_env_if_present()
    from .pipeline import build_report

    settings = load_settings(ctx.obj["config_path"])
    rep = asyncio.run(build_report(settings, period_days=days))
    click.echo(_format_report(rep))


@cli.command()
@click.option("--days", default=7, show_default=True)
@click.pass_context
def show(ctx: click.Context, days: int):
    """Print recent stored signals as JSON."""
    _load_env_if_present()
    from .store import SnapshotStore

    settings = load_settings(ctx.obj["config_path"])
    since = datetime.now(timezone.utc) - timedelta(days=days)

    async def _go():
        async with SnapshotStore(settings.db_path) as store:
            signals = await store.get_signals_since(since)
            click.echo(
                json.dumps(
                    [s.model_dump(mode="json") for s in signals], indent=2, default=str
                )
            )

    asyncio.run(_go())


@cli.command()
@click.pass_context
def doctor(ctx: click.Context):
    """Print config + which collectors are armed with keys."""
    _load_env_if_present()
    settings = load_settings(ctx.obj["config_path"])
    click.echo(f"Config:        {ctx.obj['config_path']}")
    click.echo(f"DB path:       {settings.db_path}")
    click.echo(f"Competitors:   {len(settings.competitors)}")
    for c in settings.competitors:
        click.echo(
            f"  - {c.name}: "
            f"web={len(c.website_targets)} gh={len(c.github_targets)} "
            f"jobs={len(c.jobs_targets)} ads={len(c.ads_targets)}"
        )
    click.echo(f"Sources:       {', '.join(settings.enabled_sources)}")
    click.echo(f"GitHub token:  {'✅' if settings.github_token else '❌ (60 req/hr limit)'}")
    click.echo(f"LLM (OpenAI):  {'✅ ' + settings.openai_model if settings.has_llm() else '❌ (template fallback)'}")
    click.echo(f"Slack:         {'✅' if settings.has_slack() else '❌'}")
    click.echo(f"Meta Ads API:  {'✅' if settings.meta_ads_token else '❌'}")


@cli.command()
@click.option("--cron", default="0 9 * * 1", show_default=True, help="min hour dom mon dow")
@click.pass_context
def watch(ctx: click.Context, cron: str):
    """In-process scheduler loop (min hour dom month dow)."""
    _load_env_if_present()
    from .pipeline import run_pipeline

    settings = load_settings(ctx.obj["config_path"])
    parts = cron.split()
    if len(parts) != 5:
        raise click.BadParameter("cron must be 5 fields: min hour dom month dow")

    def _next_delay() -> float:
        return _seconds_until(parts)

    async def _loop():
        while True:
            delay = _next_delay()
            log.info("watch.sleep", next_run_in=f"{delay/3600:.1f}h", cron=cron)
            await asyncio.sleep(delay)
            await run_pipeline(settings, notify=True, dry_run=False)

    click.echo(f"Watching. Next run via cron '{cron}'. Ctrl+C to stop.")
    asyncio.run(_loop())


def _seconds_until(cron_parts: list[str]) -> float:
    now = datetime.now(timezone.utc)
    # Crude but adequate: scan minute-by-minute up to 8 days for the next match.
    field = [lambda d, v: _match(d.minute, v[0]),
             lambda d, v: _match(d.hour, v[1]),
             lambda d, v: _match(d.day, v[2]),
             lambda d, v: _match(d.month, v[3]),
             lambda d, v: _match(_dow(d), v[4])]
    cand = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(60 * 24 * 8):
        if all(f(cand, cron_parts) for f in field):
            return (cand - now).total_seconds()
        cand += timedelta(minutes=1)
    return 3600.0


def _match(value: int, spec: str) -> bool:
    if spec == "*":
        return True
    for piece in spec.split(","):
        if "/" in piece:
            base, step = piece.split("/")
            if (base == "*" or value == int(base)) and value % int(step) == 0:
                return True
        elif value == int(piece):
            return True
    return False


def _dow(d: datetime) -> int:
    # cron: 0=Sunday, 1=Monday ... python: Monday=0
    return (d.weekday() + 1) % 7


def _format_report(rep) -> str:
    lines = [
        f"=== Competitive Intelligence Briefing ({rep.reporting_period}) ===",
        "",
        rep.executive_summary,
        "",
        "Key findings:",
    ]
    for s in rep.key_findings[:10]:
        lines.append(f"  [{s.severity.value.upper():6}] {s.competitor} — {s.title}")
        lines.append(f"           {s.summary}")
    if rep.predictions:
        lines.append("\nPredicted next moves:")
        for p in rep.predictions:
            lines.append(f"  ({p.confidence.value}) {p.prediction}")
    if rep.recommended_actions:
        lines.append("\nRecommended actions:")
        for a in rep.recommended_actions:
            lines.append(f"  - {a}")
    return "\n".join(lines)


def main() -> None:
    cli(obj={})


if __name__ == "__main__":
    main()
