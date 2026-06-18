"""Async SQLite snapshot + signal store.

Kept deliberately tiny so it can be swapped for Postgres later — the public
surface is get_last_snapshot / save_snapshot / save_signals / get_signals_since.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import aiosqlite

from .models import ChangeSignal, CollectedSnapshot


_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor    TEXT NOT NULL,
    source        TEXT NOT NULL,
    key           TEXT NOT NULL,
    content_hash  TEXT NOT NULL,
    content       TEXT NOT NULL,
    meta          TEXT NOT NULL,
    fetched_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snap_lookup ON snapshots(competitor, source, key, fetched_at);

CREATE TABLE IF NOT EXISTS signals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor    TEXT NOT NULL,
    source        TEXT NOT NULL,
    kind          TEXT NOT NULL,
    title         TEXT NOT NULL,
    summary       TEXT NOT NULL,
    severity      TEXT NOT NULL,
    evidence      TEXT NOT NULL,
    detected_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_signals_time ON signals(detected_at);
"""


class SnapshotStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._db: aiosqlite.Connection | None = None

    async def init(self) -> "SnapshotStore":
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.db_path)
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.executescript(_SCHEMA)
        await self._db.commit()
        return self

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Store not initialized — call init() first")
        return self._db

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None

    async def __aenter__(self) -> "SnapshotStore":
        return await self.init()

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    # -- snapshots -------------------------------------------------------- #

    async def get_last_snapshot(
        self, competitor: str, source: str, key: str
    ) -> CollectedSnapshot | None:
        cur = await self.db.execute(
            "SELECT competitor, source, key, content, content_hash, meta, fetched_at "
            "FROM snapshots WHERE competitor=? AND source=? AND key=? "
            "ORDER BY fetched_at DESC LIMIT 1",
            (competitor, source, key),
        )
        row = await cur.fetchone()
        await cur.close()
        if not row:
            return None
        competitor_, source_, key_, content, content_hash, meta, fetched_at = row
        return CollectedSnapshot(
            competitor=competitor_,
            source=source_,
            key=key_,
            content=content,
            content_hash=content_hash,
            meta=json.loads(meta) if meta else {},
            fetched_at=datetime.fromisoformat(fetched_at),
        )

    async def save_snapshot(self, snap: CollectedSnapshot) -> None:
        await self.db.execute(
            "INSERT INTO snapshots "
            "(competitor, source, key, content_hash, content, meta, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                snap.competitor,
                snap.source,
                snap.key,
                snap.content_hash,
                snap.content,
                json.dumps(snap.meta),
                snap.fetched_at.isoformat(),
            ),
        )
        await self.db.commit()

    # -- signals ---------------------------------------------------------- #

    async def save_signals(self, signals: list[ChangeSignal]) -> None:
        if not signals:
            return
        await self.db.executemany(
            "INSERT INTO signals "
            "(competitor, source, kind, title, summary, severity, evidence, detected_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    s.competitor,
                    s.source,
                    s.kind,
                    s.title,
                    s.summary,
                    s.severity.value,
                    json.dumps(s.evidence),
                    s.detected_at.isoformat(),
                )
                for s in signals
            ],
        )
        await self.db.commit()

    async def get_signals_since(self, since: datetime) -> list[ChangeSignal]:
        cur = await self.db.execute(
            "SELECT competitor, source, kind, title, summary, severity, evidence, detected_at "
            "FROM signals WHERE detected_at >= ? ORDER BY detected_at DESC",
            (since.isoformat(),),
        )
        rows = await cur.fetchall()
        await cur.close()
        return [
            ChangeSignal(
                competitor=r[0],
                source=r[1],
                kind=r[2],
                title=r[3],
                summary=r[4],
                severity=r[5],
                evidence=json.loads(r[6]) if r[6] else {},
                detected_at=datetime.fromisoformat(r[7]),
            )
            for r in rows
        ]

    async def count_snapshots(self) -> int:
        cur = await self.db.execute("SELECT COUNT(*) FROM snapshots")
        row = await cur.fetchone()
        await cur.close()
        return int(row[0]) if row else 0
