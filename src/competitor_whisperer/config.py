"""Configuration loading — YAML targets + env-var secrets."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .models import Competitor


@dataclass
class Settings:
    competitors: list[Competitor]
    db_path: str = "data/whisperer.db"
    github_token: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"
    slack_webhook_url: str | None = None
    slack_token: str | None = None
    slack_channel: str | None = None
    meta_ads_token: str | None = None
    enabled_sources: list[str] = field(
        default_factory=lambda: ["website", "github", "jobs", "ads"]
    )
    request_delay: float = 1.0
    user_agent: str = "CompetitorWhisperer/1.0"

    def has_llm(self) -> bool:
        return bool(self.openai_api_key)

    def has_slack(self) -> bool:
        return bool(self.slack_webhook_url or (self.slack_token and self.slack_channel))


def _first(*vals: str | None) -> str | None:
    for v in vals:
        if v:
            return v
    return None


def load_settings(config_path: str | Path, env: dict[str, str] | None = None) -> Settings:
    """Load targets from YAML and secrets from env. Env wins over YAML."""
    env = env or os.environ
    config_path = Path(config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    competitors = [Competitor(**c) for c in raw.get("competitors", [])]

    return Settings(
        competitors=competitors,
        db_path=env.get("CW_DB_PATH") or raw.get("db_path", "data/whisperer.db"),
        github_token=_first(env.get("GITHUB_TOKEN"), raw.get("github_token")),
        openai_api_key=_first(env.get("OPENAI_API_KEY"), raw.get("openai_api_key")),
        openai_base_url=_first(env.get("OPENAI_BASE_URL"), raw.get("openai_base_url")),
        openai_model=_first(env.get("OPENAI_MODEL"), raw.get("openai_model", "gpt-4o-mini")),
        slack_webhook_url=_first(env.get("SLACK_WEBHOOK_URL"), raw.get("slack_webhook_url")),
        slack_token=_first(env.get("SLACK_BOT_TOKEN"), raw.get("slack_token")),
        slack_channel=_first(env.get("SLACK_CHANNEL"), raw.get("slack_channel")),
        meta_ads_token=_first(
            env.get("META_AD_LIBRARY_ACCESS_TOKEN"), raw.get("meta_ads_token")
        ),
        enabled_sources=raw.get(
            "enabled_sources", ["website", "github", "jobs", "ads"]
        ),
        request_delay=float(raw.get("request_delay", 1.0)),
        user_agent=raw.get("user_agent", "CompetitorWhisperer/1.0"),
    )
