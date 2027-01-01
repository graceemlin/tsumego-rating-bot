"""Discord bot for TrueSkill tsumego ratings."""

from __future__ import annotations

import math
import os
import re
import sys
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlparse

import discord
from discord.ext import commands
from dotenv import load_dotenv

from loader101 import Loader101
from trueskill_system import System

DATA_DIR = "ts"
_MAX_MESSAGE_LEN = 2000
_ROOM_PATH_RE = re.compile(r"/pk/door/room/\d+/?", re.ASCII)

_ADD_USAGE = "Command failed; try ;add username rating"
_RATE_USAGE = "Command failed; try ;rate name1 name2 etc."
_RATING_USAGE = "Command failed; try ;rating name1 name2 etc."
_ADDNICK_USAGE = "Command failed; try ;addnick nickname username"
_UNDO_ERROR = "Failed to undo; pass a positive count within saved history."


def _added_message(name: str, rating: int) -> str:
    """Formats the confirmation reply for a newly added player."""
    return f"New user {name} added successfully with rating {rating}"


def _rating_sort_key(item: tuple[str, Any]) -> float:
    """Returns the descending sort key for a player rating entry."""
    return -float(item[1].mu)


def _is_room_url(value: str) -> bool:
    """Returns True when value is a valid 101weiqi room URL."""
    if any(ch in "?#;" or ch.isspace() for ch in value):
        return False
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.netloc != "pk.101weiqi.com":
        return False
    if parsed.params or parsed.query or parsed.fragment:
        return False
    return _ROOM_PATH_RE.fullmatch(parsed.path) is not None


def _chunk_lines(
    lines: Sequence[str],
    limit: int = _MAX_MESSAGE_LEN,
    sep: str = "\n",
) -> list[str]:
    """Splits items into sep-joined chunks within limit characters."""
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in lines:
        remaining = line
        while len(remaining) > limit:
            if current:
                chunks.append(sep.join(current))
                current = []
                current_len = 0
            chunks.append(remaining[:limit])
            remaining = remaining[limit:]
        added = len(remaining) + (len(sep) if current else 0)
        if current and current_len + added > limit:
            chunks.append(sep.join(current))
            current = [remaining]
            current_len = len(remaining)
        else:
            current.append(remaining)
            current_len += added
    if current:
        chunks.append(sep.join(current))
    return chunks


class RatingBot(commands.Bot):
    """Discord bot that closes its room loader on shutdown."""

    def __init__(self, loader: Loader101, intents: discord.Intents) -> None:
        super().__init__(
            command_prefix=";",
            intents=intents,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.loader = loader

    async def close(self) -> None:
        """Closes the Discord client and the room loader."""
        try:
            await super().close()
        finally:
            await self.loader.aclose()


def create_bot(rs: System, loader: Loader101) -> RatingBot:
    """Creates and configures the Discord bot without starting it."""
    intents = discord.Intents.default()
    intents.message_content = True
    bot = RatingBot(loader=loader, intents=intents)

    @bot.command(name="add")
    async def add(ctx: commands.Context[Any], *args: str) -> None:
        """Adds a player with an optional initial rating."""
        if len(args) not in (1, 2):
            await ctx.send(_ADD_USAGE)
            return
        try:
            if len(args) == 1:
                rs.add_player(args[0])
            else:
                try:
                    start_rating = float(args[1])
                except ValueError:
                    await ctx.send(_ADD_USAGE)
                    return
                if not math.isfinite(start_rating):
                    await ctx.send(_ADD_USAGE)
                    return
                rs.add_player(args[0], start_rating)
            rs.save()
            await ctx.send(_added_message(args[0], rs.get_rating(args[0])))
        except KeyError:
            await ctx.send("Command failed; user already exists")
        except Exception as exc:
            print(f"add failure with args {args}")
            print(exc)
            await ctx.send("Command failed -- bot internal error")

    @bot.command(name="rate")
    async def rate(ctx: commands.Context[Any], *args: str) -> None:
        """Rates a 101weiqi room URL or ordered player names."""
        if not args:
            await ctx.send(_RATE_USAGE)
            return
        try:
            if _is_room_url(args[0]):
                if len(args) != 1:
                    await ctx.send(_RATE_USAGE)
                    return
                names, ranks = await loader.fetch_list(args[0])
            else:
                names = []
                ranks = []
                for rank_idx, group in enumerate(args):
                    members = group.split(",")
                    names.extend(members)
                    ranks.extend([rank_idx] * len(members))
            rs.rate(names, ranks)
            rs.save()
            parts = [f"{name} {rs.get_rating(name)}" for name in names]
            for chunk in _chunk_lines(["New ratings:", *parts], sep=" "):
                await ctx.send(chunk)
        except (KeyError, ValueError) as exc:
            print(exc)
            await ctx.send(_RATE_USAGE)
        except Exception as exc:
            print(f"rate failure with args {args}")
            print(exc)
            await ctx.send("Command failed -- bot internal error")

    @bot.command(name="rating")
    async def rating(ctx: commands.Context[Any], *args: str) -> None:
        """Sends the rounded rating for each named player."""
        if not args:
            await ctx.send(_RATING_USAGE)
            return
        try:
            lines = [f"{arg}: {rs.get_rating(arg)}" for arg in args]
            for chunk in _chunk_lines(lines):
                await ctx.send(chunk)
        except KeyError:
            await ctx.send(_RATING_USAGE)
        except Exception as exc:
            print(f"rating failure with args {args}")
            print(exc)
            await ctx.send("Command failed -- bot internal error")

    @bot.command(name="undo")
    async def undo(ctx: commands.Context[Any], *args: str) -> None:
        """Reverts one or more recorded rating commands."""
        try:
            if len(args) > 1:
                raise ValueError("Too many arguments.")
            count = 1 if not args else int(args[0])
            if count < 1:
                raise ValueError("Count must be positive.")
            rs.undo(count)
            rs.save()
            word = "command" if count == 1 else "commands"
            await ctx.send(f"Undid {count} {word}.")
        except ValueError:
            await ctx.send(_UNDO_ERROR)
        except Exception as exc:
            print(f"undo failure with args {args}")
            print(exc)
            await ctx.send("Command failed -- bot internal error")

    @bot.command(name="addnick")
    async def addnick(ctx: commands.Context[Any], *args: str) -> None:
        """Links a nickname to a 101weiqi username."""
        if len(args) != 2:
            await ctx.send(_ADDNICK_USAGE)
            return
        try:
            rs.add_nickname(args[0], args[1])
            rs.save()
            await ctx.send(f"Linked {args[0]} to 101weiqi username {args[1]}")
        except Exception as exc:
            print(exc)
            await ctx.send("Command failed -- bot internal error")

    @bot.command(name="all")
    async def all_ratings(ctx: commands.Context[Any]) -> None:
        """Lists all players sorted from highest to lowest rating."""
        if not rs.players:
            await ctx.send("No players recorded.")
            return
        ranked = sorted(rs.players.items(), key=_rating_sort_key)
        lines = [f"{name}: {round(float(pl.mu))}" for name, pl in ranked]
        for chunk in _chunk_lines(lines):
            await ctx.send(chunk)

    @bot.event
    async def on_ready() -> None:
        """Logs when the bot connects to Discord."""
        print(f"{bot.user} has connected to Discord!")

    return bot


def main() -> None:
    """Checks `DISCORD_TOKEN` and runs the Discord bot."""
    load_dotenv()
    token = (os.getenv("DISCORD_TOKEN") or "").strip()
    if not token:
        print("Error: DISCORD_TOKEN is missing or empty.", file=sys.stderr)
        raise SystemExit(1)

    rs = System(DATA_DIR)
    loader = Loader101(DATA_DIR)
    bot = create_bot(rs, loader)
    try:
        bot.run(token)
    finally:
        loader.close()


if __name__ == "__main__":
    main()
