# cogs/notice_commands.py
"""Cog providing automated daily leaderboard broadcasting and /postleaderboard.

The leaderboard data is sourced from `artist_db`, which stores each artist's
project count. This cog handles automated scheduled daily broadcasts to
the general channel of every guild.

Features:
- Automated daily scheduled broadcast to the best channel (e.g. #general).
- `/postleaderboard` admin command to manually trigger an immediate broadcast.
- Detailed logging via the unified `PixelCog` logger.
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .common.base import PixelCog
from .artist_helpers import build_leaderboard_embed
from .artist_db import fetch_leaderboard


class LeaderboardCommands(PixelCog):
    """Cog for automated daily leaderboard posting and manual trigger."""

    def __init__(self, bot: commands.Bot):
        super().__init__(bot)

    async def cog_load(self):
        await super().cog_load()
        if not self._daily_leaderboard.is_running():
            self._daily_leaderboard.start()

    # -----------------------------------------------------------------
    # Helper to resolve a channel for posting
    # -----------------------------------------------------------------
    def _resolve_leaderboard_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        """Find a channel to post the leaderboard.

        Preference order:
        1. Text channel named "general" (case‑insensitive).
        2. First text channel the bot can send messages in.
        Returns None if no suitable channel exists.
        """
        for ch in guild.text_channels:
            if ch.name.lower() == "general":
                return ch
        for ch in guild.text_channels:
            if ch.permissions_for(guild.me).send_messages:
                return ch
        return None

    # -----------------------------------------------------------------
    # Slash command - Admin broadcast trigger
    # -----------------------------------------------------------------
    @app_commands.command(name="postleaderboard", description="[Admin] Manually post the leaderboard to this channel")
    @app_commands.default_permissions(administrator=True)
    async def postleaderboard(self, interaction: discord.Interaction):
        """Manually broadcast the current leaderboard to the current channel."""
        try:
            rows = await asyncio.to_thread(fetch_leaderboard, 10)
            embed = build_leaderboard_embed(rows, interaction.guild)
            await interaction.response.send_message(embed=embed)
        except Exception:
            self.log.exception("Error generating leaderboard")
            await interaction.response.send_message(
                "❌ Unable to generate leaderboard.",
                ephemeral=True,
            )

    # -----------------------------------------------------------------
    # Daily posting task
    # -----------------------------------------------------------------
    @tasks.loop(hours=24)
    async def _daily_leaderboard(self):
        """Post the leaderboard each day to a suitable channel."""
        for guild in self.bot.guilds:
            channel = self._resolve_leaderboard_channel(guild)
            if not channel:
                self.log.warning("No suitable channel for guild %s; skipping", guild.id)
                continue
            try:
                rows = await asyncio.to_thread(fetch_leaderboard, 10)
                embed = build_leaderboard_embed(rows, guild)
                await channel.send(embed=embed)
                self.log.info("Daily leaderboard posted for guild %s in #%s", guild.id, channel.name)
            except Exception:
                self.log.exception("Failed daily leaderboard for guild %s", guild.id)

    @_daily_leaderboard.before_loop
    async def _before_daily(self):
        try:
            await self.bot.wait_until_ready()
        except Exception:
            pass

    # -----------------------------------------------------------------
    # Cog teardown
    # -----------------------------------------------------------------
    def cog_unload(self):
        if self._daily_leaderboard.is_running():
            self._daily_leaderboard.cancel()


async def setup(bot: commands.Bot):
    await bot.add_cog(LeaderboardCommands(bot))
