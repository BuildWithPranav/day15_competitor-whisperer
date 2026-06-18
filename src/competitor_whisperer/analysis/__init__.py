"""Change analysis — diffs snapshots into severity-ranked signals."""

from .analyzer import analyze
from .roles import classify_role

__all__ = ["analyze", "classify_role"]
