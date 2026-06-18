"""Base collector interface."""

from __future__ import annotations

import abc

import httpx
import structlog

from ..models import Competitor, CollectedSnapshot

log = structlog.get_logger()


class BaseCollector(abc.ABC):
    """Collectors fetch current state and return normalized snapshots.

    Change *detection* (diffing against the previous snapshot) is the job of the
    analysis layer — collectors stay dumb and just snapshot the world as it is.
    """

    source: str = "base"

    def __init__(self, client: httpx.AsyncClient, request_delay: float = 1.0) -> None:
        self.client = client
        self.request_delay = request_delay

    @abc.abstractmethod
    async def collect(self, competitor: Competitor) -> list[CollectedSnapshot]:
        """Return current snapshots for this competitor's targets."""
        raise NotImplementedError
