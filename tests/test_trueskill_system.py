"""Unit tests for TrueSkill state persistence and history."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from trueskill_system import LEGACY_FILENAMES
from trueskill_system import MAX_HISTORY
from trueskill_system import STATE_FILENAME
from trueskill_system import STATE_VERSION
from trueskill_system import System


def test_add_player_defaults_duplicate_and_non_finite() -> None:
    system = System()
    system.add_player("alice")
    system.add_player("bob", 1700.4)
    assert system.get_rating("alice") == 1500
    assert system.get_rating("bob") == 1700

    with pytest.raises(KeyError) as exc_info:
        system.add_player("alice")
    assert "alice already exists" in str(exc_info.value)

    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="finite"):
            system.add_player("carol", bad)


def test_rate_and_nickname_resolution() -> None:
    system = System()
    system.add_player("alice", 1500)
    system.add_player("bob", 1500)
    system.add_nickname("ali", "alice")

    system.rate(["ali", "bob"], [1, 2])
    assert system.get_rating("ali") > 1500
    assert system.get_rating("bob") < 1500

    del system.nickname_map["bob"]
    assert system.get_rating("bob") < 1500

    with pytest.raises(KeyError) as exc_info:
        system.get_rating("ghost")
    assert str(exc_info.value)[1:-1] == "ghost"

    system.add_nickname("dangling", "missing_target")
    with pytest.raises(KeyError) as exc_info:
        system.get_rating("dangling")
    assert str(exc_info.value)[1:-1] == "dangling"


def test_rate_rejects_duplicate_resolved_players() -> None:
    system = System()
    system.add_player("alice", 1500)
    system.add_player("bob", 1500)
    system.add_nickname("ali", "alice")
    history_before = len(system.history)
    alice_before = system.players["alice"]
    bob_before = system.players["bob"]

    cases = (
        (["alice", "alice"], [1, 2]),
        (["alice", "ali"], [1, 2]),
        (["ali", "bob", "alice"], [1, 2, 3]),
    )
    for names, ranks in cases:
        with pytest.raises(ValueError, match=r"Duplicate.*alice"):
            system.rate(names, ranks)
        assert system.players["alice"] is alice_before
        assert system.players["bob"] is bob_before
        assert len(system.history) == history_before


def test_undo_validation_nickname_restore_and_cap() -> None:
    system = System()
    system.add_player("alice")
    system.add_nickname("ali", "alice")
    history_before = len(system.history)

    for bad_count in (0, -1, -5):
        with pytest.raises(ValueError):
            system.undo(bad_count)
    assert len(system.history) == history_before
    assert system.nickname_map["ali"] == "alice"

    system.undo(1)
    assert "ali" not in system.nickname_map
    assert "alice" in system.players

    system.undo(1)
    assert system.players == {}
    assert system.nickname_map == {}

    with pytest.raises(ValueError, match="No history"):
        system.undo(1)

    for idx in range(MAX_HISTORY + 5):
        system.add_player(f"p{idx}")
    assert len(system.history) == MAX_HISTORY


def test_save_and_reload_round_trip(tmp_path: Path) -> None:
    data_dir = tmp_path / "nested" / "state"
    system = System(data_dir)
    assert not data_dir.exists()

    system.add_player("alice", 1600)
    system.add_player("bob", 1400)
    system.add_nickname("ali", "alice")
    system.rate(["ali", "bob"], [1, 1])
    system.save()

    state_path = data_dir / STATE_FILENAME
    assert state_path.exists()
    assert list(data_dir.iterdir()) == [state_path]
    raw = json.loads(state_path.read_text(encoding="utf-8"))
    assert raw["version"] == STATE_VERSION
    assert set(raw) == {"version", "players", "nickname_map", "history"}

    reloaded = System(data_dir)
    assert reloaded.get_rating("alice") == system.get_rating("alice")
    assert reloaded.players["alice"].sigma == pytest.approx(
        system.players["alice"].sigma
    )
    assert reloaded.nickname_map == system.nickname_map
    assert len(reloaded.history) == len(system.history)

    reloaded.undo(2)
    assert "ali" not in reloaded.nickname_map


def test_atomic_save_cleans_temp_file_on_replace_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    system = System(tmp_path)
    system.add_player("alice", 1500)
    system.save()
    state_path = tmp_path / STATE_FILENAME
    original = state_path.read_text(encoding="utf-8")

    def fail_replace(src: object, dst: object) -> None:
        raise RuntimeError(f"boom: {src} -> {dst}")

    monkeypatch.setattr(os, "replace", fail_replace)
    system.add_player("bob", 1600)
    with pytest.raises(RuntimeError, match="boom"):
        system.save()

    assert state_path.read_text(encoding="utf-8") == original
    assert list(tmp_path.iterdir()) == [state_path]


@pytest.mark.parametrize("filename", LEGACY_FILENAMES)
def test_legacy_pickle_raises_without_loading(
    tmp_path: Path,
    filename: str,
) -> None:
    legacy = tmp_path / filename
    legacy.write_bytes(b"not a valid pickle stream")
    with pytest.raises(RuntimeError, match=r"migrate_state\.py"):
        System(tmp_path)


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"version": 2, "players": {}, "nickname_map": {}, "history": [{}]},
        {"version": True, "players": {}, "nickname_map": {}, "history": [{}]},
        {
            "version": 1,
            "players": {"a": {"mu": 1500, "sigma": 0}},
            "nickname_map": {},
            "history": [{"players": {}, "nickname_map": {}}],
        },
        {"version": 1, "players": {}, "nickname_map": {}, "history": []},
    ],
)
def test_invalid_state_json_rejected(tmp_path: Path, payload: object) -> None:
    state_path = tmp_path / STATE_FILENAME
    state_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        System(tmp_path)
