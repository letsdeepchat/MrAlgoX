"""Append-only, hash-chained event log. It is both the audit log and the only stored state."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Any

GENESIS = "0" * 64


class JournalCorrupt(RuntimeError):
    """The log was edited, cut or reordered."""


@dataclass(frozen=True, slots=True)
class Entry:
    seq: int
    at: datetime
    kind: str
    data: dict[str, Any]


def _lock(file: IO[str]) -> None:
    """Take an exclusive lock that the system drops when the process ends, however it ends."""
    if sys.platform == "win32":
        import msvcrt

        file.seek(0x7FFF0000)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _digest(body: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read(path: Path) -> Iterator[Entry]:
    """Yield every entry, checking the chain. An unfinished last line means a crash mid-write."""
    if not path.exists():
        return
    previous, expected = GENESIS, 0
    for line in path.read_text("utf-8").splitlines(keepends=True):
        if not line.endswith("\n"):
            raise JournalCorrupt(f"{path}: entry {expected} is incomplete")
        try:
            row = json.loads(line)
            digest = row.pop("hash")
        except (ValueError, KeyError) as error:
            raise JournalCorrupt(f"{path}: entry {expected} is unreadable") from error
        if row["prev"] != previous or row["seq"] != expected or _digest(row) != digest:
            raise JournalCorrupt(f"{path}: entry {expected} does not match the chain")
        yield Entry(row["seq"], datetime.fromisoformat(row["at"]), row["kind"], row["data"])
        previous, expected = digest, expected + 1


class Journal:
    """Single writer. A second process that opens the same file is refused."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._file = path.open("a", encoding="utf-8", newline="\n")
        try:
            _lock(self._file)
        except OSError as error:
            self._file.close()
            raise RuntimeError(f"{path} is in use by another run") from error
        self.entries = list(read(path))
        self._previous = GENESIS
        if self.entries:
            self._previous = json.loads(path.read_text("utf-8").splitlines()[-1])["hash"]

    def append(self, at: datetime, kind: str, data: dict[str, Any]) -> Entry:
        # Round-trip through JSON first, so live state and replayed state are built from the same values.
        data = json.loads(json.dumps(data))
        entry = Entry(len(self.entries), at, kind, data)
        body = {"seq": entry.seq, "at": at.isoformat(), "kind": kind, "data": data, "prev": self._previous}
        digest = _digest(body)
        self._file.write(json.dumps({**body, "hash": digest}, sort_keys=True, ensure_ascii=False) + "\n")
        self._file.flush()
        os.fsync(self._file.fileno())
        self._previous = digest
        self.entries.append(entry)
        return entry

    def close(self) -> None:
        self._file.close()
