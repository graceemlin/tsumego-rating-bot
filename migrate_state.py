"""Convert trusted legacy pickle state files to atomic state.json."""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import pickle
import sys
import tempfile
from collections.abc import Mapping
from collections.abc import Sequence
from pathlib import Path

STATE_VERSION = 1
STATE_FILENAME = "state.json"
PLAYERS_FILENAME = "players.pkl"
HISTORY_FILENAME = "history.pkl"
NICKNAME_FILENAME = "nickname_map.pkl"
_ALLOWED_GLOBAL = ("trueskill", "Rating")


def _as_finite_float(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise pickle.UnpicklingError(f"Rating {field} must be a number.")
    parsed = float(value)
    if not math.isfinite(parsed):
        raise pickle.UnpicklingError(f"Rating {field} must be finite.")
    return parsed


class _LegacyRating:
    """Minimal holder for a pickled trueskill.Rating object."""

    mu: float | None
    sigma: float | None

    def __new__(cls, *args: object) -> _LegacyRating:
        instance = super().__new__(cls)
        instance.mu = None
        instance.sigma = None
        if not args:
            return instance
        values: tuple[object, ...] = args
        if len(args) == 1 and isinstance(args[0], tuple):
            values = args[0]
        if len(values) != 2:
            raise pickle.UnpicklingError("Invalid Rating constructor args.")
        instance._set_mu_sigma(values[0], values[1])
        return instance

    def __init__(self, *args: object) -> None:
        pass

    def _set_mu_sigma(self, raw_mu: object, raw_sigma: object) -> None:
        mu = _as_finite_float(raw_mu, "mu")
        sigma = _as_finite_float(raw_sigma, "sigma")
        if sigma <= 0:
            raise pickle.UnpicklingError("Rating sigma must be positive.")
        self.mu = mu
        self.sigma = sigma

    def __setstate__(self, state: object) -> None:
        if not isinstance(state, dict):
            raise pickle.UnpicklingError("Rating state must be a dict.")
        if not state and self.mu is not None and self.sigma is not None:
            return
        if "mu" in state and "sigma" in state:
            self._set_mu_sigma(state["mu"], state["sigma"])
            return
        if "pi" in state and "tau" in state:
            pi = _as_finite_float(state["pi"], "pi")
            tau = _as_finite_float(state["tau"], "tau")
            if pi <= 0:
                raise pickle.UnpicklingError("Rating pi must be positive.")
            self._set_mu_sigma(tau / pi, math.sqrt(1.0 / pi))
            return
        raise pickle.UnpicklingError("Unsupported Rating state.")


class _RestrictedUnpickler(pickle.Unpickler):
    """Unpickler that allows only trueskill.Rating globals."""

    def find_class(self, module: str, name: str) -> type[_LegacyRating]:
        """Returns _LegacyRating for trueskill.Rating and rejects all else."""
        if (module, name) == _ALLOWED_GLOBAL:
            return _LegacyRating
        raise pickle.UnpicklingError(f"Disallowed global: {module}.{name}")


def _load_restricted(path: Path) -> object:
    with path.open("rb") as handle:
        return _RestrictedUnpickler(handle).load()


def _convert_players(raw: object) -> dict[str, dict[str, float]]:
    if not isinstance(raw, dict):
        raise ValueError("Legacy players data must be a dict.")
    result: dict[str, dict[str, float]] = {}
    for name, rating in raw.items():
        if not isinstance(name, str) or not isinstance(rating, _LegacyRating):
            raise ValueError("Each player entry must map str to Rating.")
        if rating.mu is None or rating.sigma is None:
            raise ValueError(f"Incomplete Rating for player {name!r}.")
        result[name] = {"mu": rating.mu, "sigma": rating.sigma}
    return result


def _convert_nickname_map(raw: object) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("Legacy nickname_map data must be a dict.")
    result: dict[str, str] = {}
    for nick, target in raw.items():
        if not isinstance(nick, str) or not isinstance(target, str):
            raise ValueError("Each nickname entry must map str to str.")
        result[nick] = target
    return result


def _convert_history(
    raw: object,
    nickname_map: Mapping[str, str],
) -> list[dict[str, object]]:
    if not isinstance(raw, list):
        raise ValueError("Legacy history data must be a list.")
    snapshots: list[dict[str, object]] = []
    for entry in raw:
        snapshots.append(
            {
                "players": _convert_players(entry),
                "nickname_map": dict(nickname_map),
            }
        )
    return snapshots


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


def migrate_directory(data_dir: Path, *, force: bool = False) -> Path:
    """Converts trusted legacy pickle files in data_dir into state.json."""
    state_path = data_dir / STATE_FILENAME
    if state_path.exists() and not force:
        raise FileExistsError(
            f"{state_path} already exists; pass --force to overwrite."
        )
    players_path = data_dir / PLAYERS_FILENAME
    if not players_path.exists():
        raise FileNotFoundError(f"Missing legacy file: {players_path}")

    players = _convert_players(_load_restricted(players_path))
    nickname_map: dict[str, str] = {}
    nick_path = data_dir / NICKNAME_FILENAME
    if nick_path.exists():
        nickname_map = _convert_nickname_map(_load_restricted(nick_path))

    history: list[dict[str, object]] = []
    history_path = data_dir / HISTORY_FILENAME
    if history_path.exists():
        raw_history = _load_restricted(history_path)
        history = _convert_history(raw_history, nickname_map)
    if not history:
        history = [{"players": players, "nickname_map": nickname_map}]

    payload: dict[str, object] = {
        "version": STATE_VERSION,
        "players": players,
        "nickname_map": nickname_map,
        "history": history,
    }
    _write_json_atomic(state_path, payload)
    return state_path


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the CLI migration tool on a trusted state directory."""
    parser = argparse.ArgumentParser(
        description="Convert trusted legacy pickle files into state.json."
    )
    parser.add_argument(
        "data_dir",
        type=Path,
        help="Directory with legacy players.pkl state.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing state.json file.",
    )
    args = parser.parse_args(argv)
    try:
        output = migrate_directory(args.data_dir, force=args.force)
    except (
        AttributeError,
        EOFError,
        OSError,
        pickle.UnpicklingError,
        TypeError,
        ValueError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
