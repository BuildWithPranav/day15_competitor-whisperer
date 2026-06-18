"""GitHub collector — code & release tracking via the official REST API."""

from __future__ import annotations

import hashlib
import json

import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from ..models import Competitor, CollectedSnapshot
from .base import BaseCollector

log = structlog.get_logger()

GITHUB_API = "https://api.github.com"


class GithubCollector(BaseCollector):
    source = "github"

    def __init__(self, client, request_delay: float = 1.0, token: str | None = None) -> None:
        super().__init__(client, request_delay)
        self.headers = {"Accept": "application/vnd.github+json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _get(self, path: str, params: dict | None = None) -> dict | list:
        resp = await self.client.get(
            f"{GITHUB_API}{path}", headers=self.headers, params=params or {}
        )
        resp.raise_for_status()
        return resp.json()

    async def collect(self, competitor: Competitor) -> list[CollectedSnapshot]:
        out: list[CollectedSnapshot] = []
        for target in competitor.github_targets:
            repo = target.repo.strip("/")
            try:
                commits, releases, languages = await self._fetch_repo(repo)
                payload = {
                    "repo": repo,
                    "commits": [
                        {"sha": c["sha"], "message": c["commit"]["message"].splitlines()[0][:160]}
                        for c in commits[:15]
                    ],
                    "releases": [
                        {"tag": r.get("tag_name"), "name": r.get("name") or r.get("tag_name")}
                        for r in releases[:10]
                    ],
                    "languages": languages,
                }
                content = json.dumps(payload, sort_keys=True, ensure_ascii=False)
                out.append(
                    CollectedSnapshot(
                        competitor=competitor.name,
                        source=self.source,
                        key=repo,
                        content=content,
                        content_hash=hashlib.sha256(content.encode()).hexdigest(),
                        meta={
                            "stars": None,
                            "repo": repo,
                            "commit_count": len(payload["commits"]),
                            "release_count": len(payload["releases"]),
                        },
                    )
                )
                log.info(
                    "github.snapshot",
                    competitor=competitor.name,
                    repo=repo,
                    commits=len(payload["commits"]),
                    releases=len(payload["releases"]),
                )
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "github.fetch_failed",
                    competitor=competitor.name,
                    repo=repo,
                    error=str(exc),
                )
        return out

    async def _fetch_repo(self, repo: str) -> tuple[list, list, dict]:
        commits = await self._get(f"/repos/{repo}/commits", {"per_page": 15})
        releases_resp = await self._get(f"/repos/{repo}/releases", {"per_page": 10})
        releases = releases_resp if isinstance(releases_resp, list) else []
        languages = await self._get(f"/repos/{repo}/languages")
        languages = languages if isinstance(languages, dict) else {}
        return commits, releases, languages
