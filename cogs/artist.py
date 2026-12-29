"""
Artist dashboard cog.

Ported from artist_bot/cogs/admin.py + artist_bot/cogs/artist.py, merged
into one cog. Provides:
  /artistregister, /cancelregister, /artistreset    (admin)
  /addproject, /removeproject                        (admin)
  /dashboard, /leaderboard                            (everyone)
"""

import discord
from discord import app_commands
from discord.ext import commands

from . import artist_db as db
from .bot_access import has_bot_access
from .artist_helpers import (
    ALL_ROLES,
    build_dashboard_embed,
    build_leaderboard_embed,
    has_role,
)


class ArtistCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        db.init_db()

    # --- Guards ---

    async def _check_admin(self, interaction: discord.Interaction) -> bool:
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ You don't have permission to use this command.", ephemeral=True
            )
            return False
        return True

    async def _resolve_member(
        self,
        interaction: discord.Interaction,
        user: discord.User,
        allowed_roles: set = None,
    ) -> discord.Member | None:
        member = interaction.guild.get_member(user.id)
        if not member:
            await interaction.response.send_message("❌ User not found in this server.", ephemeral=True)
            return None
        if not db.fetch(user.id):
            await interaction.response.send_message(
                f"❌ {user.mention} is not registered in the dashboard.", ephemeral=True
            )
            return None
        return member

    # --- Registration (admin) ---

    @app_commands.command(name="artistregister", description="Register a member in the dashboard")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="Member to register")
    @app_commands.choices(role=[
        app_commands.Choice(name="2D Artist 🎨",      value="2D Artist"),
        app_commands.Choice(name="3D Artist 🧱",      value="3D Artist"),
        app_commands.Choice(name="Video Editor 🎬",   value="Video Editor"),
        app_commands.Choice(name="UI/UX Designer 🖥️", value="UI/UX Designer"),
        app_commands.Choice(name="Web Dev 🌐",         value="Web Dev"),
        app_commands.Choice(name="Game Dev 🎮",        value="Game Dev"),
    ])
    async def artistregister(
        self,
        interaction: discord.Interaction,
        user: discord.User,
        role: app_commands.Choice[str],
    ):
        if not await self._check_admin(interaction):
            return
        member = interaction.guild.get_member(user.id)
        if not member:
            await interaction.response.send_message("❌ User not found in this server.", ephemeral=True)
            return

        await interaction.response.defer()

        # Find the existing role
        discord_role = discord.utils.get(
            interaction.guild.roles, name=role.value)
        if not discord_role:
            await interaction.followup.send(
                f"❌ No role named `{role.value}` found in this server. Please create it first.",
                ephemeral=True
            )
            return

        # Assign role if member doesn't already have it
        if discord_role not in member.roles:
            try:
                await member.add_roles(discord_role)
            except discord.Forbidden:
                await interaction.followup.send(
                    "❌ I don't have permission to assign roles. Make sure my role is above the target role in the server settings.",
                    ephemeral=True
                )
                return

        db.register(user.id, role.value)
        await interaction.followup.send(f"✅ Registered {user.mention} as `{role.value}`.")

    @app_commands.command(name="cancelregister", description="Remove a member from the dashboard")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="Member to unregister")
    async def cancelregister(self, interaction: discord.Interaction, user: discord.User):
        if not await self._check_admin(interaction):
            return
        db.unregister(user.id)
        await interaction.response.send_message(f"❌ {user.mention} removed from the dashboard.")

    @app_commands.command(name="artistreset", description="Reset a member's projects to zero")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="Member to reset")
    async def artistreset(self, interaction: discord.Interaction, user: discord.User):
        if not await self._check_admin(interaction):
            return
        db.reset(user.id)
        await interaction.response.send_message(f"♻️ Reset all stats for {user.mention}.")

    # --- Projects (admin) ---

    @app_commands.command(name="addproject", description="Add completed projects to a member")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="Member", count="Number of projects completed")
    async def addproject(self, interaction: discord.Interaction, user: discord.User, count: int):
        if not await self._check_admin(interaction):
            return
        if count <= 0:
            await interaction.response.send_message("❌ Count must be greater than zero.", ephemeral=True)
            return
        if not await self._resolve_member(interaction, user):
            return
        db.adjust_projects(user.id, count)
        await interaction.response.send_message(f"📁 Added `{count}` project(s) to {user.mention}.")

    @app_commands.command(name="removeproject", description="Remove projects from a member")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="Member", count="Number of projects to remove")
    async def removeproject(self, interaction: discord.Interaction, user: discord.User, count: int):
        if not await self._check_admin(interaction):
            return
        if count <= 0:
            await interaction.response.send_message("❌ Count must be greater than zero.", ephemeral=True)
            return
        if not await self._resolve_member(interaction, user):
            return
        db.adjust_projects(user.id, -count)
        await interaction.response.send_message(f"🗑️ Removed `{count}` project(s) from {user.mention}.")

    # --- Dashboard / Leaderboard (everyone) ---

    @app_commands.command(name="dashboard", description="View your or another artist's dashboard")
    @app_commands.describe(user="Optional: view another artist's dashboard")
    async def dashboard(self, interaction: discord.Interaction, user: discord.User = None):
        target = user or interaction.user
        row = db.fetch(target.id)
        if not row:
            await interaction.response.send_message("❌ Artist not registered in the dashboard.", ephemeral=True)
            return
        member = interaction.guild.get_member(target.id)
        embed = build_dashboard_embed(row, member)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="leaderboard", description="Show top artists by projects completed")
    async def leaderboard(self, interaction: discord.Interaction):
        rows = db.fetch_leaderboard()
        if not rows:
            await interaction.response.send_message("No artists registered yet.", ephemeral=True)
            return
        embed = build_leaderboard_embed(rows, interaction.guild)
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(ArtistCog(bot))
