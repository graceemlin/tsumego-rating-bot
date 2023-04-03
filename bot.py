import os

import discord
from discord.ext.commands import Bot
from dotenv import load_dotenv

from trueskill_system import System
from loader101 import Loader101

DATA_DIR = "ts"
rs = System(DATA_DIR)
loader = Loader101(DATA_DIR)

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
print(TOKEN)

bot = Bot(";", intents=discord.Intents.all())


@bot.command()
async def add(ctx, *args):
    try:
        if len(args) > 3:
            await ctx.send("Command failed; try ;add username rating")
        try:
            if len(args) == 1:
                rs.add_player(args[0])
                rs.save()
                await ctx.send(
                    f"New user {args[0]} added successfully with rating {rs.get_rating(args[0])}"
                )
            if len(args) == 2:
                try:
                    rs.add_player(args[0], float(args[1]))
                    await ctx.send(
                        f"New user {args[0]} added successfully with rating {rs.get_rating(args[0])}"
                    )
                except ValueError:
                    await ctx.send("Command failed; try ;add username rating")
        except KeyError:
            await ctx.send("Command failed; user already exists")
    except Exception as e:
        print(f"add failure with args {args}")
        print(e)
        await ctx.send("Command failed -- bot internal error")


@bot.command()
async def rate(ctx, *args):
    try:
        try:
            if args[0][:-11] == "https://pk.101weiqi.com/pk/door/": 
                names, ranks = loader.get_list(args[0])
            else:
                names = []
                ranks = []
                for i in range(len(args)):
                    z = args[i].split(',')
                    names += z
                    ranks += [i for _ in range(len(z))]
            rs.rate(names, ranks)
            rs.save()
            await ctx.send(
                "New ratings: " + " ".join(
                    [(name + " " + str(rs.get_rating(name))) for name in names]
                )
            )
        except (KeyError, ValueError) as e:
            print(e)
            await ctx.send("Command failed; try ;rate name1 name2 etc.")
    except Exception as e:
        print(f"rate failure with args {args}")
        print(e)
        await ctx.send("Command failed -- bot internal error")

@bot.command()
async def rating(ctx, *args):
    try:
        try:
            for arg in args:
                await ctx.send(f"{arg}: {rs.get_rating(arg)}")
        except KeyError:
            await ctx.send("Command failed; try ;rating name1 name2 etc.")
    except Exception as e:
        print(f"rating failure with args {args}")
        print(e)
        await ctx.send("Command failed -- bot internal error")

@bot.command()
async def undo(ctx, *args):
    try:
        if len(args) == 0:
            rs.undo()
        else:
            rs.undo(int(args[0]))
        rs.save()
        await ctx.send("Last command undoed")
    except ValueError:
        await ctx.send("Failed to undo last command; not enough history saved")

@bot.command()
async def addnick(ctx, *args):
    try:
        rs.add_nickname(args[0], args[1])
        await ctx.send(f"Linked {args[0]} to 101weiqi username {args[1]}")
    except Exception as e:
        print(e)
        await ctx.send("Command failed -- bot error")


@bot.command()
async def all(ctx):
    d = sorted(list(rs.players.items()), key=lambda x: -(x[1].mu))
    msg = ""
    for (name, pl) in d:
        msg += f"{name}: {round(pl.mu)}\n"
    await ctx.send(msg)


@bot.event
async def on_ready():
    print(f"{bot.user} has connected to Discord!")


bot.run(TOKEN)
