"""Atomic JSON storage, independent of model and Z ledger schemas."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path


class JsonStore:
    def __init__(self, filename: str, *, profile: str = "default") -> None:
        path = Path(os.path.expanduser(filename))
        if profile != "default":
            key = hashlib.sha256(profile.encode("utf-8")).hexdigest()[:24]
            path = path.with_name(f"{path.stem}.{key}{path.suffix}")
        self.path = path.absolute()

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
