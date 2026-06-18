"""Pydantic models — the contract for the whole pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# --------------------------------------------------------------------------- #
# Config models (loaded from config.yaml)
# --------------------------------------------------------------------------- #


class WebsiteTarget(BaseModel):
    url: str
    label: str = ""
    # name -> CSS selector; selected text is tracked for changes
    selectors: dict[str, str] = Field(default_factory=dict)
    track_meta: bool = True
    track_full_text: bool = True


class GithubTarget(BaseModel):
    repo: str  # "owner/name"


class JobsTarget(BaseModel):
    kind: str  # "lever" | "greenhouse" | "html"
    url: str   # board/company name (lever/greenhouse) or full URL (html)


class AdsTarget(BaseModel):
    provider: str  # "meta"
    page_id: str | None = None
    search_terms: list[str] = Field(default_factory=list)


class Competitor(BaseModel):
    name: str
    website_targets: list[WebsiteTarget] = Field(default_factory=list)
    github_targets: list[GithubTarget] = Field(default_factory=list)
    jobs_targets: list[JobsTarget] = Field(default_factory=list)
    ads_targets: list[AdsTarget] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Runtime models
# --------------------------------------------------------------------------- #


class CollectedSnapshot(BaseModel):
    """A normalized snapshot of one tracked item at one point in time."""

    competitor: str
    source: str  # "website" | "github" | "jobs" | "ads"
    key: str  # identifier within source (url, repo, board, page_id...)
    content: str  # JSON string of structured content (see collectors)
    content_hash: str
    meta: dict = Field(default_factory=dict)
    fetched_at: datetime = Field(default_factory=utcnow)


class ChangeSignal(BaseModel):
    """A detected, severity-ranked change between two snapshots."""

    competitor: str
    source: str
    kind: str  # "pricing_change", "section_changed", "new_commit", "new_release", "new_role", "new_ad"...
    title: str
    summary: str
    severity: Severity = Severity.LOW
    evidence: dict = Field(default_factory=dict)
    detected_at: datetime = Field(default_factory=utcnow)


class Prediction(BaseModel):
    prediction: str
    confidence: Severity = Severity.MEDIUM
    basis: str  # which signals this rests on


class IntelligenceReport(BaseModel):
    """The final War-Room Briefing."""

    reporting_period: str
    competitors_covered: list[str]
    key_findings: list[ChangeSignal]
    predictions: list[Prediction]
    recommended_actions: list[str]
    executive_summary: str
    generated_at: datetime = Field(default_factory=utcnow)
