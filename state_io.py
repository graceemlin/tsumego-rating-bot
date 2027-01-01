"""Shared constants and atomic JSON writes for rating state."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path

STATE_FILENAME = "state.json"
PLAYERS_FILENAME = "players.pkl"
HISTORY_FILENAME = "history.pkl"
NICKNAME_FILENAME = "nickname_map.pkl"
LEGACY_FILENAMES = (PLAYERS_FILENAME, HISTORY_FILENAME, NICKNAME_FILENAME)
STATE_VERSION = 1


def write_json_atomic(target: Path, payload: Mapping[str, object]) -> None:
    """Writes payload as JSON and replaces target atomically."""
    os.makedirs(target.parent, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(
                payload,
                handle,
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                tmp_path.unlink()
        raise
