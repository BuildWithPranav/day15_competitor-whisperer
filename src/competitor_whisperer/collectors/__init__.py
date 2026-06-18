"""Source collectors. Each returns a list of CollectedSnapshot for a competitor."""

from .base import BaseCollector
from .website import WebsiteCollector
from .github import GithubCollector
from .jobs import JobsCollector
from .ads import AdsCollector

__all__ = [
    "BaseCollector",
    "WebsiteCollector",
    "GithubCollector",
    "JobsCollector",
    "AdsCollector",
]
