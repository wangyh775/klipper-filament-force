"""Versioned, atomic persistence of healthy filament-force windows.

Never persist a tare, live force, fault streak, or pending pause. Files are
untrusted: reject incompatible parameters and malformed data before restoring.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .detection_policy import ToolForceBook
from .model_codec import (
    ToolSnapshot, encode_snapshot, decode_snapshot,
    SCHEMA_VERSION as SCHEMA_VERSION, MAX_TOOLS as MAX_TOOLS,
    MAX_FORCE_G as MAX_FORCE_G,
)


@dataclass
class ModelLoadResult:
    state: str
    books: dict[int, ToolForceBook]
    reason: str = ""
    saved_at: str | None = None


def snapshot(
    books: Mapping[int, ToolForceBook], fingerprint: Mapping[str, object]
) -> dict[str, object]:
    detached = {key: ToolSnapshot(tuple(tuple(hist.windows) for hist in book.bins),
                                  tuple(book.runout.windows))
                for key, book in books.items()}
    return encode_snapshot(detached, fingerprint)


def decode(
    data: object, fingerprint: dict[str, object], *, n_bins: int,
    history_n: int, min_learn_windows: int,
) -> ModelLoadResult:
    decoded = decode_snapshot(data, fingerprint, n_bins=n_bins, history_n=history_n)
    books: dict[int, ToolForceBook] = {}
    for tool, entry in decoded.tools.items():
        book = ToolForceBook(n_bins, history_n, min_learn_windows)
        for history, samples in zip(book.bins, entry.bins):
            history.windows.extend(samples)
        book.runout.windows.extend(entry.runout)
        books[tool] = book
    return ModelLoadResult(decoded.state, books, decoded.reason, decoded.saved_at)


class ModelStore:
    def __init__(self, filename: str, *, profile: str = "default") -> None:
        path = Path(os.path.expanduser(filename))
        if profile != "default":
            key = hashlib.sha256(profile.encode("utf-8")).hexdigest()[:24]
            path = path.with_name(f"{path.stem}.{key}{path.suffix}")
        self.path = path.absolute()

    def load(
        self,
        fingerprint: dict[str, object],
        *,
        n_bins: int,
        history_n: int,
        min_learn_windows: int,
    ) -> ModelLoadResult:
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return ModelLoadResult("missing", {})
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            return ModelLoadResult("invalid", {}, str(exc))
        return decode(
            data, fingerprint, n_bins=n_bins, history_n=history_n,
            min_learn_windows=min_learn_windows,
        )

    def save(
        self, books: Mapping[int, ToolForceBook], fingerprint: dict[str, object]
    ) -> None:
        self.save_payload(snapshot(books, fingerprint))

    def save_payload(self, payload: dict[str, object]) -> None:
        parent = self.path.parent
        parent.mkdir(parents=True, exist_ok=True)
        fd, tempname = tempfile.mkstemp(prefix=".filament_force_", suffix=".tmp", dir=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, allow_nan=False, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tempname, self.path)
            # Persist the directory entry as well as the file contents on Linux.
            if os.name != "nt":
                dir_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
        finally:
            if os.path.exists(tempname):
                os.unlink(tempname)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
