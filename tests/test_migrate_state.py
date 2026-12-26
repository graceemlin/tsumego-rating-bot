"""Unit tests for restricted legacy pickle-to-JSON migration."""

from __future__ import annotations

import json
import os
import pickle
from pathlib import Path

import pytest
import trueskill

import migrate_state
from trueskill_system import System


def _dump(path: Path, value: object) -> None:
    with path.open("wb") as handle:
        pickle.dump(value, handle, protocol=4)


def test_migrate_real_rating_and_reload(tmp_path: Path) -> None:
    env = trueskill.TrueSkill(mu=1500, sigma=300)
    alice = env.Rating(mu=1625.0, sigma=240.0)
    bob = env.Rating(mu=1375.0, sigma=260.0)
    _dump(tmp_path / "players.pkl", {"alice": alice, "bob": bob})
    _dump(tmp_path / "history.pkl", [{}, {"alice": alice}])
    _dump(tmp_path / "nickname_map.pkl", {"ali": "alice", "alice": "alice"})

    assert migrate_state.main([str(tmp_path)]) == 0
    state_path = tmp_path / "state.json"
    assert state_path.exists()

    raw = json.loads(state_path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert raw["players"]["alice"]["mu"] == pytest.approx(1625.0)
    assert raw["players"]["alice"]["sigma"] == pytest.approx(240.0)
    assert raw["nickname_map"] == {"ali": "alice", "alice": "alice"}
    assert len(raw["history"]) == 2
    assert raw["history"][0]["nickname_map"] == raw["nickname_map"]

    reloaded = System(tmp_path)
    assert reloaded.get_rating("ali") == 1625
    assert reloaded.get_rating("bob") == 1375


def test_migrate_mu_sigma_and_tuple_args(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MuSigmaRating:
        """Synthetic rating pickled with mu and sigma dict state."""

        def __init__(self, mu: float, sigma: float) -> None:
            self.mu = mu
            self.sigma = sigma

    MuSigmaRating.__module__ = "trueskill"
    MuSigmaRating.__name__ = "Rating"
    MuSigmaRating.__qualname__ = "Rating"

    dir_dict = tmp_path / "dict_state"
    dir_dict.mkdir()
    monkeypatch.setattr(trueskill, "Rating", MuSigmaRating)
    _dump(dir_dict / "players.pkl", {"a": MuSigmaRating(1700.0, 200.0)})
    migrate_state.migrate_directory(dir_dict)
    raw = json.loads((dir_dict / "state.json").read_text(encoding="utf-8"))
    assert raw["players"]["a"] == {"mu": 1700.0, "sigma": 200.0}
    assert len(raw["history"]) == 1

    class TupleSubRating(tuple[float, float]):
        """Synthetic tuple-subclass rating pickled with NEWOBJ."""

    TupleSubRating.__module__ = "trueskill"
    TupleSubRating.__name__ = "Rating"
    TupleSubRating.__qualname__ = "Rating"

    dir_tuple = tmp_path / "tuple_state"
    dir_tuple.mkdir()
    monkeypatch.setattr(trueskill, "Rating", TupleSubRating)
    _dump(dir_tuple / "players.pkl", {"b": TupleSubRating((1550.0, 210.0))})
    migrate_state.migrate_directory(dir_tuple)
    raw_t = json.loads((dir_tuple / "state.json").read_text(encoding="utf-8"))
    assert raw_t["players"]["b"] == {"mu": 1550.0, "sigma": 210.0}

    class DirectRating:
        """Synthetic rating reconstructed from two positional args."""

        def __reduce__(self) -> tuple[object, ...]:
            return DirectRating, (1520.0, 220.0)

    DirectRating.__module__ = "trueskill"
    DirectRating.__name__ = "Rating"
    DirectRating.__qualname__ = "Rating"

    dir_direct = tmp_path / "direct_state"
    dir_direct.mkdir()
    monkeypatch.setattr(trueskill, "Rating", DirectRating)
    _dump(dir_direct / "players.pkl", {"c": DirectRating()})
    migrate_state.migrate_directory(dir_direct)
    raw_d = json.loads((dir_direct / "state.json").read_text(encoding="utf-8"))
    assert raw_d["players"]["c"] == {"mu": 1520.0, "sigma": 220.0}


def test_migrate_rejects_unexpected_global(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class Exploit:
        """Synthetic payload referencing os.system."""

        def __reduce__(self) -> tuple[object, ...]:
            return os.system, ("echo should-not-run",)

    _dump(tmp_path / "players.pkl", {"bad": Exploit()})
    with pytest.raises(pickle.UnpicklingError, match="Disallowed global"):
        migrate_state.migrate_directory(tmp_path)

    assert migrate_state.main([str(tmp_path)]) == 1
    assert "Disallowed global" in capsys.readouterr().err
    assert not (tmp_path / "state.json").exists()


def test_migrate_force_and_missing_players(tmp_path: Path) -> None:
    assert migrate_state.main([str(tmp_path)]) == 1

    env = trueskill.TrueSkill(mu=1500, sigma=300)
    _dump(tmp_path / "players.pkl", {"alice": env.Rating(mu=1500.0)})
    state_path = tmp_path / "state.json"
    state_path.write_text('{"keep": true}\n', encoding="utf-8")

    with pytest.raises(FileExistsError):
        migrate_state.migrate_directory(tmp_path)
    assert migrate_state.main([str(tmp_path)]) == 1
    assert state_path.read_text(encoding="utf-8") == '{"keep": true}\n'

    assert migrate_state.main([str(tmp_path), "--force"]) == 0
    raw = json.loads(state_path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert raw["players"]["alice"]["mu"] == pytest.approx(1500.0)


@pytest.mark.parametrize(
    "bad_state",
    [
        {"mu": float("nan"), "sigma": 200.0},
        {"mu": 1500.0, "sigma": 0.0},
        {"pi": 0.0, "tau": 0.0},
        {"pi": -1.0, "tau": 1.0},
        {"unknown": 1},
    ],
)
def test_migrate_rejects_bad_rating_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bad_state: dict[str, float],
) -> None:
    class BadRating:
        """Synthetic rating carrying invalid state."""

        def __getstate__(self) -> dict[str, float]:
            """Returns the test state dict."""
            return bad_state

    BadRating.__module__ = "trueskill"
    BadRating.__name__ = "Rating"
    BadRating.__qualname__ = "Rating"
    monkeypatch.setattr(trueskill, "Rating", BadRating)
    _dump(tmp_path / "players.pkl", {"a": BadRating()})

    with pytest.raises(pickle.UnpicklingError):
        migrate_state.migrate_directory(tmp_path)


@pytest.mark.parametrize("exc_type", [AttributeError, TypeError])
def test_migrate_main_catches_malformed_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exc_type: type[Exception],
) -> None:
    (tmp_path / "players.pkl").write_bytes(b"placeholder")

    def fail_load(_path: Path) -> object:
        raise exc_type("bad stream")

    monkeypatch.setattr(migrate_state, "_load_restricted", fail_load)
    assert migrate_state.main([str(tmp_path)]) == 1
    assert "bad stream" in capsys.readouterr().err
