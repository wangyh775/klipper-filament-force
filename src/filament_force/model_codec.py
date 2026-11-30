"""Schema-1 model snapshot validation independent of runtime detector objects."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping

SCHEMA_VERSION = 1
MAX_TOOLS = 32
MAX_FORCE_G = 100000.0


@dataclass(frozen=True)
class ToolSnapshot:
    bins: tuple[tuple[float, ...], ...]
    runout: tuple[float, ...]


@dataclass
class SnapshotLoadResult:
    state: str
    tools: dict[int, ToolSnapshot]
    reason: str = ""
    saved_at: str | None = None


def _samples(value: object, limit: int) -> list[float]:
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError("invalid sample list or history length")
    out: list[float] = []
    for number in value:
        if type(number) not in (float, int):
            raise ValueError("model sample must be numeric")
        sample = float(number)
        if not math.isfinite(sample) or not 0 <= sample <= MAX_FORCE_G:
            raise ValueError("nonfinite or out-of-range model sample")
        out.append(sample)
    return out


def encode_snapshot(
    books: Mapping[int, ToolSnapshot], fingerprint: Mapping[str, object]
) -> dict[str, object]:
    tools: dict[str, object] = {}
    for key, book in sorted(books.items()):
        # Save only the healthy model samples, never transient trip state.
        tools[str(key)] = {
            "bins": [list(samples) for samples in book.bins],
            "runout": list(book.runout),
        }
    return {
        "version": SCHEMA_VERSION,
        "fingerprint": fingerprint,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "tools": tools,
    }


def decode_snapshot(
    data: object,
    fingerprint: dict[str, object],
    *,
    n_bins: int,
    history_n: int,
) -> SnapshotLoadResult:
    if not isinstance(data, dict) or type(data.get("version")) is not int:
        return SnapshotLoadResult("invalid", {}, "missing schema version")
    if data["version"] != SCHEMA_VERSION:
        return SnapshotLoadResult("incompatible", {}, "schema version changed")
    load_state = "loaded"
    if data.get("fingerprint") != fingerprint:
        legacy = {key: value for key, value in fingerprint.items() if key != "tare_strategy"}
        if "tare_strategy" not in fingerprint or data.get("fingerprint") != legacy:
            return SnapshotLoadResult("incompatible", {}, "model profile or configuration changed")
        # The host quarantines every restored bin until live printing validates it.
        load_state = "legacy_tare"
    tools = data.get("tools")
    if not isinstance(tools, dict) or len(tools) > MAX_TOOLS:
        return SnapshotLoadResult("invalid", {}, "invalid tool model collection")
    # A changed number of speed bins is a profile incompatibility, not a
    # malformed/corrupt file. Reject the complete snapshot without partial use.
    for payload in tools.values():
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("bins"), list)
            or len(payload["bins"]) != n_bins
        ):
            return SnapshotLoadResult("incompatible", {}, "speed-bin count changed")
    result: dict[int, ToolSnapshot] = {}
    try:
        for name, payload in tools.items():
            if not isinstance(name, str) or not isinstance(payload, dict):
                raise ValueError("invalid tool entry")
            if name.startswith("+") or str(int(name)) != name:
                raise ValueError("invalid tool identifier")
            tool = int(name)
            if tool < -1 or tool > 1024:
                raise ValueError("tool out of range")
            entries = payload.get("bins")
            if not isinstance(entries, list) or len(entries) != n_bins:
                raise ValueError("wrong number of speed bins")
            result[tool] = ToolSnapshot(
                tuple(tuple(_samples(samples, history_n)) for samples in entries),
                tuple(_samples(payload.get("runout"), history_n)),
            )
    except (ValueError, TypeError, OverflowError) as exc:
        return SnapshotLoadResult("invalid", {}, str(exc))
    saved_at = data.get("saved_at")
    if isinstance(saved_at, str):
        try:
            saved_at = datetime.fromisoformat(saved_at).isoformat()
        except ValueError:
            saved_at = None
    else:
        saved_at = None
    return SnapshotLoadResult(load_state, result, saved_at=saved_at)

