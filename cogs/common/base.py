# cogs/common/base.py
"""Base class for all Pixelbones cogs.

Provides:
  - Unified logger (`self.log`) scoped to `pixelbones.<CogName>`.
  - Automatic invocation of async `_init_db()` in `cog_load()` when the cog
    is loaded into the running event loop.
"""

import logging
import discord
from discord.ext import commands


class PixelCog(commands.Cog):
    """All cogs inherit from this to get unified logging and automatic async DB init."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.log = logging.getLogger(f"pixelbones.{self.__class__.__name__}")

    async def cog_load(self):
        """Called automatically by discord.py in an async context when the cog is loaded."""
        init_coro = getattr(self, "_init_db", None)
        if init_coro and callable(init_coro):
            try:
                await init_coro()
                self.log.info("Database initialized successfully.")
            except Exception as e:
                self.log.exception("Failed to initialize database: %s", e)
