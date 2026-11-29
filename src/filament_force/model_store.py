"""Versioned, atomic persistence of healthy filament-force windows.

Never persist a tare, live force, fault streak, or pending pause. Files are
untrusted: reject incompatible parameters and malformed data before restoring.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Mapping

from .detection_pipeline import ToolForceBook
from .json_store import JsonStore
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


class ModelStore(JsonStore):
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
