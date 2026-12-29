"""
Pixelbones Bot — single entry point.

This file starts ONE Discord bot process that loads every feature
(greetings, artist dashboard, asset links, call/notice system, slang &
penalty system) as cogs. Run this file and everything comes up together.

    python main.py
"""

import asyncio
import logging
import os
import sys

import discord
from discord.ext import commands
from dotenv import find_dotenv, load_dotenv

# --- Load environment variables from .env ---
# Explicitly locate the .env file next to THIS file, rather than relying on
# load_dotenv()'s default search (which walks upward from the current
# working directory and can silently pick up the wrong .env, or none at
# all, if the terminal's cwd isn't the project folder).
_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
_dotenv_found = find_dotenv(_ENV_PATH, usecwd=True)

# override=True: if DISCORD_TOKEN is already set in the shell/terminal
# session from an earlier run, .env still wins. Without this, editing .env
# and restarting from the SAME terminal tab can silently keep using a
# stale/missing value, since python-dotenv normally leaves pre-existing
# environment variables alone.
load_dotenv(_ENV_PATH, override=True)


def _mask(value: str | None) -> str:
    if not value:
        return "(NOT SET)"
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


print("=" * 60)
print(f"  Looking for .env at: {_ENV_PATH}")
print(f"  .env file found on disk: {os.path.isfile(_ENV_PATH)}")
print(f"  DISCORD_TOKEN:      {_mask(os.getenv('DISCORD_TOKEN'))}")
print("=" * 60)

TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    print(
        "\n[FATAL] DISCORD_TOKEN not found.\n"
        "Create a file named '.env' in this same folder (next to main.py)\n"
        "with a line like:\n\n"
        "    DISCORD_TOKEN=your-bot-token-here\n"
    )
    sys.exit(1)

# --- Logging ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)
logger = logging.getLogger("pixelbones")

# --- Intents ---
# Combined from every feature: message content (chat/slang detection),
# members (welcome messages, role lookups), guilds.
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

INITIAL_COGS = [
    "cogs.bot_access",
    "cogs.chat",
    "cogs.artist",
    "cogs.assets",
    "cogs.call_system",
    "cogs.slang",
    "cogs.web_dashboard",
    "cogs.ai_chat",
]


class PixelbonesBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        """Asynchronous initialization before login: loads cogs and syncs command tree."""
        for cog in INITIAL_COGS:
            try:
                await self.load_extension(cog)
                logger.info(f"Loaded cog: {cog}")
            except Exception as e:
                logger.exception(f"Failed to load cog {cog}: {e}")

        try:
            synced = await self.tree.sync()
            logger.info(f"Synced {len(synced)} slash command(s)")
        except Exception as e:
            logger.error(f"Failed to sync commands: {e}")


bot = PixelbonesBot()


@bot.event
async def on_ready():
    logger.info(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print("=" * 60)
    print(f"  Pixelbones Bot is online as {bot.user}")
    print("=" * 60)


@bot.event
async def on_message(message):
    await bot.process_commands(message)


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    logger.error(f"Command error: {error}")


async def main():
    async with bot:
        await bot.start(TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nShutting down...")
