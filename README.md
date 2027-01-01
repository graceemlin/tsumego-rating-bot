# tsumego-rating-bot

Discord bot that records TrueSkill ratings for 101weiqi tsumego battles.
The bot writes ratings, nicknames, and undo history to `ts/state.json`
and replaces the file atomically.

## Requirements

- Python 3.10 or later.
- Firefox and `geckodriver` on `PATH` to fetch 101weiqi room pages.
- A Discord bot token with **Message Content Intent** enabled in the
  Discord developer portal.

## Setup

Install the bot dependencies:

```bash
pip install .
```

Install optional `tqdm` support for `scrape.py` with `pip install ".[scripts]"`.
Set `DISCORD_TOKEN` in your environment or in a local `.env` file, then start
the bot:

```bash
export DISCORD_TOKEN="your-bot-token"
python3 bot.py
```

If `DISCORD_TOKEN` is absent or empty, `bot.py` writes an error to `stderr`
and exits with code 1 before it opens rating state or Firefox. The bot
requests `discord.Intents.default()` with `message_content = True` and sets
`discord.AllowedMentions.none()` so echoed names cannot ping users or roles.

## Commands

| Command | Action |
| --- | --- |
| `;add <name> [rating]` | Adds a player with default rating `1500` or a finite custom rating. |
| `;rate <room_url>` | Loads a `https://pk.101weiqi.com/pk/door/room/<id>` scoreboard and updates ratings. |
| `;rate <p1> <p2> ...` | Updates ratings from ordered names. Separate tied players with commas. |
| `;rating <name> ...` | Replies with the rounded rating for each listed player or nickname. |
| `;undo [count]` | Reverts 1 to 9 commands (default `1`; keeps 10 snapshots) across ratings and nicknames. |
| `;addnick <nick> <name>` | Links a nickname to a 101weiqi username and saves state. |
| `;all` | Lists all players from highest to lowest rating in chunks of at most 2000 characters. |

## Migrate legacy pickle state

The bot refuses to start when `ts/players.pkl`, `ts/history.pkl`, or
`ts/nickname_map.pkl` is present without `ts/state.json`. Only migrate
legacy `.pkl` files that you trust. Run:

```bash
python3 migrate_state.py ts
```

`migrate_state.py` uses a restricted `pickle.Unpickler` that allows only
`trueskill.Rating` and rejects all other globals. Pass `--force` to overwrite
`state.json` if it is already present.

## Known limits

- The CSS class selectors in `loader101.py` (`sc-brCFrO.llgNfC` and
  `sc-fIavCj.hgGkLI`) date from 2023. Check them against a live
  `pk.101weiqi.com` room page before live use.
- `prerate.py` opens `System("history")` and `trueskill_prerate.py` opens
  `System("ts")`. Because `System` reads only `state.json`, run
  `python3 migrate_state.py history` or `python3 migrate_state.py ts` on
  trusted files before you run those scripts. Their other cache files
  (`history/historical.pkl`, `history/lasturl.pkl`, `scrape/lists.pkl`),
  `scrape.py`, and `whr_prerate.py` still read legacy `.pkl` files.
- `whr_prerate.py` requires the separate `whr` package, which is not in the
  `scripts` extra.

## Development

```bash
pip install ".[dev]"
ruff check .
ruff format --check --diff .
mypy bot.py loader101.py trueskill_system.py migrate_state.py state_io.py
pytest
```
