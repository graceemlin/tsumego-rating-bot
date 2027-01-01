"""Unit tests for Discord bot commands, intents, and startup."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from discord.ext import commands

import bot as bot_module
from trueskill_system import System


class FakeContext:
    """Minimal command context recording sent messages."""

    def __init__(self, events: list[str] | None = None) -> None:
        self.sent: list[str] = []
        self.events = events

    async def send(self, message: str) -> None:
        """Records an outgoing message."""
        if self.events is not None:
            self.events.append("send")
        self.sent.append(message)


class FakeLoader:
    """Minimal async room loader double."""

    def __init__(self, result: tuple[list[str], list[int]]) -> None:
        self.result = result
        self.urls: list[str] = []
        self.closed = 0
        self.aclosed = 0

    async def fetch_list(self, url: str) -> tuple[list[str], list[int]]:
        """Records the requested URL and returns canned results."""
        self.urls.append(url)
        return self.result

    def close(self) -> None:
        """Records a synchronous close."""
        self.closed += 1

    async def aclose(self) -> None:
        """Records an asynchronous close."""
        self.aclosed += 1


class RecordingSystem(System):
    """System subclass recording save calls against an event list."""

    def __init__(self, events: list[str]) -> None:
        super().__init__()
        self.events = events
        self.save_count = 0

    def save(self) -> None:
        """Records a save call without writing to disk."""
        self.save_count += 1
        self.events.append("save")


def _get_callback(bot: commands.Bot, name: str) -> Any:
    command = bot.get_command(name)
    assert command is not None
    return command.callback


def test_intents_and_close(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        loader = FakeLoader(([], []))
        bot = bot_module.create_bot(System(), loader)
        assert bot.intents.message_content is True
        assert bot.intents.members is False
        assert bot.intents.presences is False
        assert bot.allowed_mentions is not None
        assert bot.allowed_mentions.everyone is False
        assert bot.allowed_mentions.users is False
        assert bot.allowed_mentions.roles is False
        assert bot.allowed_mentions.replied_user is False

        async def noop_close(self: commands.Bot) -> None:
            pass

        monkeypatch.setattr(commands.Bot, "close", noop_close)
        await bot.close()
        assert loader.aclosed == 1

    asyncio.run(run())


@pytest.mark.parametrize("raw_token", [None, "", "   \t\n"])
def test_main_rejects_missing_or_blank_token(
    raw_token: str | None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(bot_module, "load_dotenv", lambda: False)
    if raw_token is None:
        monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    else:
        monkeypatch.setenv("DISCORD_TOKEN", raw_token)

    def forbid(*args: object, **kwargs: object) -> object:
        raise AssertionError("Must not construct services without token")

    monkeypatch.setattr(bot_module, "System", forbid)
    monkeypatch.setattr(bot_module, "Loader101", forbid)

    with pytest.raises(SystemExit) as exc_info:
        bot_module.main()
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "DISCORD_TOKEN" in captured.err


def test_main_strips_token_and_closes_loader_on_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(bot_module, "load_dotenv", lambda: False)
    monkeypatch.setenv("DISCORD_TOKEN", "  secret-tok  ")
    loader = FakeLoader(([], []))
    seen_tokens: list[str] = []

    class DummyBot:
        """Bot double recording the token passed to run."""

        def run(self, token: str) -> None:
            """Records token and raises to trigger finally cleanup."""
            seen_tokens.append(token)
            raise RuntimeError("stop")

    monkeypatch.setattr(bot_module, "System", lambda _dir: System())
    monkeypatch.setattr(bot_module, "Loader101", lambda _dir: loader)
    monkeypatch.setattr(bot_module, "create_bot", lambda _rs, _ld: DummyBot())

    with pytest.raises(RuntimeError, match="stop"):
        bot_module.main()
    captured = capsys.readouterr()
    assert seen_tokens == ["secret-tok"]
    assert "secret-tok" not in captured.out
    assert "secret-tok" not in captured.err
    assert loader.closed == 1


def test_add_addnick_rating_and_undo_commands() -> None:
    async def run() -> None:
        events: list[str] = []
        system = RecordingSystem(events)
        loader = FakeLoader(([], []))
        bot = bot_module.create_bot(system, loader)
        ctx = FakeContext(events)

        add = _get_callback(bot, "add")
        addnick = _get_callback(bot, "addnick")
        rating = _get_callback(bot, "rating")
        undo = _get_callback(bot, "undo")

        await add(ctx)
        await add(ctx, "a", "1500", "extra")
        await add(ctx, "a", "nan")
        await add(ctx, "a", "inf")
        await add(ctx, "a", "notanumber")
        assert system.save_count == 0

        events.clear()
        await add(ctx, "alice", "1600")
        assert events == ["save", "send"]
        assert system.get_rating("alice") == 1600

        await add(ctx, "alice")
        assert "already exists" in ctx.sent[-1]

        await addnick(ctx, "only_one")
        await addnick(ctx, "a", "b", "c")
        assert system.save_count == 1

        events.clear()
        await addnick(ctx, "ali", "alice")
        assert events == ["save", "send"]

        ctx.sent.clear()
        await rating(ctx)
        assert "try ;rating" in ctx.sent[-1]
        await rating(ctx, "ali")
        assert ctx.sent[-1] == "ali: 1600"

        saves_before = system.save_count
        for bad_args in [("0",), ("-1",), ("abc",), ("1", "2")]:
            await undo(ctx, *bad_args)
        assert system.save_count == saves_before

        await undo(ctx)
        assert ctx.sent[-1] == "Undid 1 command."
        assert "ali" not in system.nickname_map

        await add(ctx, "bob")
        await undo(ctx, "2")
        assert ctx.sent[-1] == "Undid 2 commands."
        assert system.players == {}

    asyncio.run(run())


def test_rate_url_validation_and_all_chunking() -> None:
    async def run() -> None:
        events: list[str] = []
        system = RecordingSystem(events)
        system.add_player("alice", 1500)
        system.add_player("bob", 1500)
        loader = FakeLoader((["alice", "bob"], [1, 2]))
        bot = bot_module.create_bot(system, loader)
        ctx = FakeContext(events)

        rate = _get_callback(bot, "rate")
        all_cmd = _get_callback(bot, "all")
        assert all_cmd.__name__ == "all_ratings"

        await rate(ctx)
        bad_urls = [
            "http://pk.101weiqi.com/pk/door/room/123",
            "https://evil.example/pk/door/room/123",
            "https://pk.101weiqi.com/pk/door/room/abc",
            "https://pk.101weiqi.com/pk/door/room/123?x=1",
            "https://pk.101weiqi.com/pk/door/room/123?",
            "https://pk.101weiqi.com/pk/door/room/123#",
            "https://pk.101weiqi.com/pk/door/room/123;",
            "https://pk.101weiqi.com/pk/door/room/123\t",
            "https://pk.101weiqi.com/pk/door/room/123\n",
            "https://pk.101weiqi.com/pk/door/room/123/extra",
        ]
        for bad in bad_urls:
            await rate(ctx, bad)
        await rate(ctx, "https://pk.101weiqi.com/pk/door/room/123", "extra")
        assert loader.urls == []

        events.clear()
        url_no_slash = "https://pk.101weiqi.com/pk/door/room/123456"
        url_slash = "https://pk.101weiqi.com/pk/door/room/123456/"
        await rate(ctx, url_no_slash)
        assert events == ["save", "send"]
        await rate(ctx, url_slash)
        assert loader.urls == [url_no_slash, url_slash]

        await rate(ctx, "alice,bob")
        assert "New ratings:" in ctx.sent[-1]

        wide_names = [f"p_{idx:02d}_" + "a" * 100 for idx in range(25)]
        wide_system = System()
        for name in wide_names:
            wide_system.add_player(name, 1500)
        wide_bot = bot_module.create_bot(wide_system, loader)
        wide_ctx = FakeContext()
        await _get_callback(wide_bot, "rate")(wide_ctx, *wide_names)
        assert len(wide_ctx.sent) > 1
        assert all(len(chunk) <= 2000 for chunk in wide_ctx.sent)
        joined_rate = " ".join(wide_ctx.sent)
        assert joined_rate.startswith("New ratings: ")
        assert wide_names[-1] in joined_rate

        empty_bot = bot_module.create_bot(System(), loader)
        empty_ctx = FakeContext()
        await _get_callback(empty_bot, "all")(empty_ctx)
        assert empty_ctx.sent == ["No players recorded."]

        big_names = [f"player_{idx:02d}_" + "x" * 90 for idx in range(25)]
        big_system = System()
        for idx, name in enumerate(big_names):
            big_system.add_player(name, 1000 + idx)
        big_bot = bot_module.create_bot(big_system, loader)
        big_ctx = FakeContext()
        await _get_callback(big_bot, "all")(big_ctx)
        assert len(big_ctx.sent) > 1
        assert all(len(chunk) <= 2000 for chunk in big_ctx.sent)
        joined = "\n".join(big_ctx.sent)
        assert f"{big_names[-1]}: 1024" in joined
        assert f"{big_names[0]}: 1000" in joined

        long_name_system = System()
        long_name_system.add_player("x" * 2050, 1500)
        long_bot = bot_module.create_bot(long_name_system, loader)
        long_ctx = FakeContext()
        await _get_callback(long_bot, "all")(long_ctx)
        assert len(long_ctx.sent) == 2
        assert all(len(chunk) <= 2000 for chunk in long_ctx.sent)

    asyncio.run(run())


def test_rating_undo_and_addnick_error_replies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        system = System()
        system.add_player("alice", 1600)
        system.add_player("bob", 1500)
        system.add_nickname("ali", "alice")
        loader = FakeLoader(([], []))
        bot = bot_module.create_bot(system, loader)
        rating = _get_callback(bot, "rating")
        undo = _get_callback(bot, "undo")
        addnick = _get_callback(bot, "addnick")

        ctx = FakeContext()
        await rating(ctx, "ali", "ghost")
        assert ctx.sent == ["Command failed; try ;rating name1 name2 etc."]

        ctx.sent.clear()
        await rating(ctx, "ali", "bob")
        assert ctx.sent == ["ali: 1600\nbob: 1500"]

        long_names = [f"r_{idx}_" + "x" * 700 for idx in range(3)]
        for name in long_names:
            system.add_player(name, 1500)
        ctx.sent.clear()
        await rating(ctx, *long_names)
        assert len(ctx.sent) == 2
        assert all(len(chunk) <= 2000 for chunk in ctx.sent)
        joined = "\n".join(ctx.sent)
        assert f"{long_names[0]}: 1500" in joined
        assert f"{long_names[-1]}: 1500" in joined

        def fail_save() -> None:
            raise OSError("disk full")

        monkeypatch.setattr(system, "save", fail_save)

        ctx.sent.clear()
        await undo(ctx)
        assert ctx.sent == ["Command failed -- bot internal error"]

        ctx.sent.clear()
        await addnick(ctx, "bobby", "bob")
        assert ctx.sent == ["Command failed -- bot internal error"]

    asyncio.run(run())
