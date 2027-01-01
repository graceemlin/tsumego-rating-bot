"""TrueSkill rating state with atomic JSON persistence."""

from __future__ import annotations

import contextlib
import copy
import json
import math
import os
import tempfile
from collections.abc import Mapping
from collections.abc import Sequence
from pathlib import Path
from typing import TypedDict

from trueskill import Rating
from trueskill import TrueSkill

STATE_FILENAME = "state.json"
LEGACY_FILENAMES = ("players.pkl", "history.pkl", "nickname_map.pkl")
STATE_VERSION = 1
MAX_HISTORY = 10


class _Snapshot(TypedDict):
    players: dict[str, Rating]
    nickname_map: dict[str, str]


def _parse_float(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Field {field!r} must be a number.")
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"Field {field!r} must be finite.")
    return parsed


def _parse_nickname_map(raw: object) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("nickname_map must be an object.")
    result: dict[str, str] = {}
    for nick, target in raw.items():
        if not isinstance(nick, str) or not isinstance(target, str):
            raise ValueError("nickname_map entries must map strings.")
        result[nick] = target
    return result


def _serialize_players(
    players: Mapping[str, Rating],
) -> dict[str, dict[str, float]]:
    return {
        name: {"mu": float(rating.mu), "sigma": float(rating.sigma)}
        for name, rating in players.items()
    }


def _write_json_atomic(target: Path, payload: Mapping[str, object]) -> None:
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


class System:
    """Manages player TrueSkill ratings, nicknames, and undo history."""

    def __init__(self, data_dir: str | os.PathLike[str] | None = None) -> None:
        self.env = TrueSkill(
            mu=1500,
            sigma=300,
            beta=200,
            tau=7,
            draw_probability=0.1,
        )
        self.data_dir = None if data_dir is None else Path(data_dir)
        self.players: dict[str, Rating] = {}
        self.nickname_map: dict[str, str] = {}
        self.history: list[_Snapshot] = [{"players": {}, "nickname_map": {}}]
        if self.data_dir is not None:
            self._load_from_dir(self.data_dir)

    def _deserialize_players(self, raw: object) -> dict[str, Rating]:
        if not isinstance(raw, dict):
            raise ValueError("players must be an object.")
        result: dict[str, Rating] = {}
        for name, entry in raw.items():
            if not isinstance(name, str) or not isinstance(entry, dict):
                raise ValueError("Each player entry must map name to object.")
            mu = _parse_float(entry.get("mu"), "mu")
            sigma = _parse_float(entry.get("sigma"), "sigma")
            if sigma <= 0:
                raise ValueError("Field 'sigma' must be positive.")
            result[name] = self.env.Rating(mu=mu, sigma=sigma)
        return result

    def _load_from_dir(self, data_dir: Path) -> None:
        state_path = data_dir / STATE_FILENAME
        if not state_path.exists():
            for filename in LEGACY_FILENAMES:
                legacy_path = data_dir / filename
                if legacy_path.exists():
                    cmd = f"python3 migrate_state.py {data_dir}"
                    raise RuntimeError(
                        f"Legacy pickle found at {legacy_path}. "
                        f"Run `{cmd}` on trusted files."
                    )
            return

        with state_path.open(encoding="utf-8") as handle:
            raw: object = json.load(handle)
        if not isinstance(raw, dict):
            raise ValueError("State file must contain a JSON object.")
        version = raw.get("version")
        if isinstance(version, bool) or version != STATE_VERSION:
            raise ValueError(f"Unsupported state version: {version!r}")

        players = self._deserialize_players(raw.get("players"))
        nickname_map = _parse_nickname_map(raw.get("nickname_map"))
        raw_history = raw.get("history")
        if not isinstance(raw_history, list) or not raw_history:
            raise ValueError("history must be a non-empty list.")
        history: list[_Snapshot] = []
        for item in raw_history:
            if not isinstance(item, dict):
                raise ValueError("Each history entry must be an object.")
            snap_players = self._deserialize_players(item.get("players"))
            snap_nicks = _parse_nickname_map(item.get("nickname_map"))
            snap: _Snapshot = {
                "players": snap_players,
                "nickname_map": snap_nicks,
            }
            history.append(snap)
        self.players = players
        self.nickname_map = nickname_map
        self.history = history

    def _save_history(self) -> None:
        snapshot: _Snapshot = {
            "players": copy.deepcopy(self.players),
            "nickname_map": dict(self.nickname_map),
        }
        self.history.append(snapshot)
        if len(self.history) > MAX_HISTORY:
            self.history = self.history[-MAX_HISTORY:]

    def save(self) -> None:
        """Writes players, nicknames, and history atomically to state.json."""
        if self.data_dir is None:
            return
        history_payload = [
            {
                "players": _serialize_players(entry["players"]),
                "nickname_map": dict(entry["nickname_map"]),
            }
            for entry in self.history
        ]
        payload: dict[str, object] = {
            "version": STATE_VERSION,
            "players": _serialize_players(self.players),
            "nickname_map": dict(self.nickname_map),
            "history": history_payload,
        }
        _write_json_atomic(self.data_dir / STATE_FILENAME, payload)

    def _resolve_name(self, name: str) -> str:
        mapped = self.nickname_map.get(name, name)
        return mapped if mapped in self.players else name

    def add_player(self, name: str, r0: float = 1500) -> None:
        """Adds a new player with a finite initial rating."""
        if not math.isfinite(r0):
            raise ValueError("Initial rating must be finite.")
        if name in self.players:
            raise KeyError(f"{name} already exists")
        self.players[name] = self.env.Rating(mu=r0)
        self.nickname_map[name] = name
        self._save_history()

    def rate(
        self,
        names: Sequence[str],
        ranks: Sequence[int] | None = None,
    ) -> None:
        """Updates ratings for players using optional tie-aware ranks."""
        resolved = [self._resolve_name(name) for name in names]
        seen: set[str] = set()
        for name in resolved:
            if name in seen:
                raise ValueError(f"Duplicate player: {name!r}")
            seen.add(name)
        rank_list = list(range(len(resolved))) if ranks is None else list(ranks)
        groups = [(self.players[name],) for name in resolved]
        new_ratings = self.env.rate(groups, ranks=rank_list)
        for name, group in zip(resolved, new_ratings, strict=True):
            self.players[name] = group[0]
        self._save_history()

    def get_rating(self, name: str) -> int:
        """Returns the rounded TrueSkill mean for a player or nickname."""
        resolved = self._resolve_name(name)
        return round(float(self.players[resolved].mu))

    def undo(self, num_commands: int = 1) -> None:
        """Restores players and nicknames from num_commands steps back."""
        if num_commands < 1:
            raise ValueError("num_commands must be at least 1.")
        if len(self.history) < num_commands + 1:
            raise ValueError("No history")
        keep = len(self.history) - num_commands
        snapshot = self.history[keep - 1]
        self.players = copy.deepcopy(snapshot["players"])
        self.nickname_map = dict(snapshot["nickname_map"])
        self.history = self.history[:keep]

    def add_nickname(self, nick: str, name: str) -> None:
        """Maps a nickname to a target player name and records history."""
        self.nickname_map[nick] = name
        self._save_history()
