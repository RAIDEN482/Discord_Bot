"""
Bot access management cog.

Lets server admins grant or revoke bot-admin access to any member,
so they can use restricted bot commands without needing Discord
Administrator permission.

Commands:
  /grantadmin    - grant a user bot-admin access  (admin only)
  /revokeadmin   - revoke a user's bot-admin access (admin only)
  /listadmins    - show who currently has bot-admin access (admin only)

Other cogs should import and use `has_bot_access(interaction)` instead of
checking `guild_permissions.administrator` directly.

Data is stored in data/pixelbones.db (shared with the slang/penalty system).
"""

import logging
import os

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands

logger = logging.getLogger("pixelbones.bot_access")

DB_FILE = os.path.join(os.path.dirname(
    os.path.dirname(__file__)), "data", "pixelbones.db")


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

async def _init_table():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    async with aiosqlite.connect(DB_FILE) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bot_admins (
                guild_id TEXT NOT NULL,
                user_id  TEXT NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            )
        """)
        await db.commit()


async def _add(guild_id: str, user_id: str) -> bool:
    async with aiosqlite.connect(DB_FILE) as db:
        try:
            await db.execute(
                "INSERT INTO bot_admins (guild_id, user_id) VALUES (?, ?)",
                (guild_id, user_id),
            )
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False  # already exists


async def _remove(guild_id: str, user_id: str) -> bool:
    async with aiosqlite.connect(DB_FILE) as db:
        cursor = await db.execute(
            "DELETE FROM bot_admins WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        await db.commit()
        return cursor.rowcount > 0


async def _list(guild_id: str) -> list[str]:
    async with aiosqlite.connect(DB_FILE) as db:
        async with db.execute(
            "SELECT user_id FROM bot_admins WHERE guild_id = ?", (guild_id,)
        ) as cursor:
            rows = await cursor.fetchall()
    return [row[0] for row in rows]


async def _has(guild_id: str, user_id: str) -> bool:
    async with aiosqlite.connect(DB_FILE) as db:
        async with db.execute(
            "SELECT 1 FROM bot_admins WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ) as cursor:
            return await cursor.fetchone() is not None


# ---------------------------------------------------------------------------
# Public helper — import this in other cogs
# ---------------------------------------------------------------------------

async def has_bot_access(interaction: discord.Interaction) -> bool:
    """
    Returns True if the user is a Discord admin OR has been granted
    bot-admin access via /grantadmin.
    """
    if interaction.guild is None or not hasattr(interaction.user, "guild_permissions"):
        return False
    if interaction.user.guild_permissions.administrator:
        return True
    return await _has(str(interaction.guild_id), str(interaction.user.id))


# ---------------------------------------------------------------------------
# Cog
# ---------------------------------------------------------------------------

class BotAccessCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        await _init_table()
        logger.info("bot_access database ready")

    # --- /grantadmin ---

    @app_commands.command(
        name="grantadmin",
        description="[Admin] Grant a member bot-admin access to restricted commands",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="The member to grant access to")
    async def grantadmin(
        self, interaction: discord.Interaction, user: discord.Member
    ):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ Only server administrators can grant bot access.", ephemeral=True
            )
            return

        if user.bot:
            await interaction.response.send_message(
                "❌ Can't grant bot access to another bot.", ephemeral=True
            )
            return

        if user.guild_permissions.administrator:
            await interaction.response.send_message(
                f"ℹ️ {user.mention} is already a server admin — they have full access.",
                ephemeral=True,
            )
            return

        added = await _add(str(interaction.guild_id), str(user.id))
        if added:
            logger.info(
                f"[{interaction.guild.name}] {interaction.user} granted bot access to {user}")
            await interaction.response.send_message(
                f"✅ {user.mention} now has bot-admin access."
            )
        else:
            await interaction.response.send_message(
                f"ℹ️ {user.mention} already has bot-admin access.", ephemeral=True
            )

    # --- /revokeadmin ---

    @app_commands.command(
        name="revokeadmin",
        description="[Admin] Revoke a member's bot-admin access",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="The member to revoke access from")
    async def revokeadmin(
        self, interaction: discord.Interaction, user: discord.Member
    ):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ Only server administrators can revoke bot access.", ephemeral=True
            )
            return

        removed = await _remove(str(interaction.guild_id), str(user.id))
        if removed:
            logger.info(
                f"[{interaction.guild.name}] {interaction.user} revoked bot access from {user}")
            await interaction.response.send_message(
                f"✅ Removed bot-admin access from {user.mention}."
            )
        else:
            await interaction.response.send_message(
                f"ℹ️ {user.mention} didn't have bot-admin access.", ephemeral=True
            )

    # --- /listadmins ---

    @app_commands.command(
        name="listadmins",
        description="[Admin] Show all members with bot-admin access",
    )
    @app_commands.default_permissions(administrator=True)
    async def listadmins(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ Only server administrators can view bot access.", ephemeral=True
            )
            return

        user_ids = await _list(str(interaction.guild_id))
        if not user_ids:
            await interaction.response.send_message(
                "📋 No members have been granted bot-admin access yet.\n"
                "*Server admins always have access by default.*",
                ephemeral=True,
            )
            return

        lines = []
        for uid in user_ids:
            member = interaction.guild.get_member(int(uid))
            lines.append(
                f"• {member.mention if member else f'Unknown user ({uid})'}")

        embed = discord.Embed(
            title="Members with Bot-Admin Access",
            description="\n".join(lines),
            color=discord.Color.from_rgb(240, 78, 35),
        )
        embed.set_footer(text="Server admins always have access by default.")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(BotAccessCog(bot))
