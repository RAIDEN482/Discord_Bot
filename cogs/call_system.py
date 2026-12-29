# cogs/call_system.py
"""Async notice system with shared AsyncDB helper.

The SQLite file follows the naming convention `pixelbones_<name>.db`
(e.g., `pixelbones_notice_bot.db`). All DB operations are fully async to
prevent blocking the Discord event loop.
"""

import asyncio
import logging
import os
from typing import Union, List

import discord
from discord import app_commands
from discord.ext import commands

from .bot_access import has_bot_access
from .common.db import AsyncDB

logger = logging.getLogger("pixelbones.call_system")

# Database file name with project prefix
DB_NAME = "notice_bot"
_db = AsyncDB(DB_NAME)

# SQL schema for the allowed_roles table
_SCHEMA = """
CREATE TABLE IF NOT EXISTS allowed_roles (
    guild_id TEXT NOT NULL,
    role_id  TEXT NOT NULL,
    PRIMARY KEY (guild_id, role_id)
);
"""

async def init() -> None:
    """Create the table if it does not exist."""
    await _db.init(_SCHEMA)
    logger.info("call_system database ready")

# ---------- Role whitelist helpers (async) ----------
async def add_allowed_role(guild_id: str, role_id: str) -> None:
    await _db.execute(
        "INSERT OR IGNORE INTO allowed_roles (guild_id, role_id) VALUES (?, ?)",
        guild_id,
        role_id,
    )

async def remove_allowed_role(guild_id: str, role_id: str) -> None:
    await _db.execute(
        "DELETE FROM allowed_roles WHERE guild_id = ? AND role_id = ?",
        guild_id,
        role_id,
    )

async def get_allowed_roles(guild_id: str) -> List[str]:
    rows = await _db.fetch_all(
        "SELECT role_id FROM allowed_roles WHERE guild_id = ?",
        guild_id,
    )
    return [row[0] for row in rows]

async def has_call_access(member: discord.Member, interaction: discord.Interaction) -> bool:
    if await has_bot_access(interaction):
        return True
    allowed = await get_allowed_roles(str(member.guild.id))
    return any(str(role.id) in allowed for role in member.roles)

def sanitize(text: str) -> str:
    return text.strip().replace("@everyone", "").replace("@here", "")[:2000]

# ---------- Bulk DM with rate‑limit protection ----------
async def bulk_dm(members: List[discord.Member], embed: discord.Embed) -> tuple[int, List[str]]:
    seen = set()
    targets = [m for m in members if not m.bot and m.id not in seen and not seen.add(m.id)]
    success, failed = 0, []
    sem = asyncio.Semaphore(2)  # conservative rate limit

    async def send(member: discord.Member) -> None:
        nonlocal success
        async with sem:
            try:
                await member.send(embed=embed)
                success += 1
                await asyncio.sleep(1.2)  # spacing between DMs
            except discord.Forbidden:
                failed.append(f"{member.display_name} (DMs off)")
            except discord.HTTPException:
                failed.append(f"{member.display_name} (rate limited)")
                await asyncio.sleep(2)
            except Exception as e:
                failed.append(f"{member.display_name} (error)")
                logger.error(f"DM to {member.display_name} failed: {e}")

    await asyncio.gather(*[send(m) for m in targets])
    return success, failed

# ---------- UI components remain unchanged (they call the async helpers) ----------
class RoleSelectView(discord.ui.View):
    def __init__(self, action: str):
        super().__init__(timeout=60)
        self.action = action
        self.add_item(RoleDropdown(action))

class RoleDropdown(discord.ui.RoleSelect):
    def __init__(self, action: str):
        placeholder = "Select a role to grant access..." if action == "give" else "Select a role to revoke access..."
        super().__init__(placeholder=placeholder, min_values=1, max_values=1)
        self.action = action

    async def callback(self, interaction: discord.Interaction):
        role = self.values[0]
        guild_id = str(interaction.guild.id)
        if role.id == interaction.guild.default_role.id:
            return await interaction.response.send_message(
                "❌ Cannot modify access for `@everyone`.",
                ephemeral=True,
            )
        if self.action == "give":
            await add_allowed_role(guild_id, str(role.id))
            logger.info(f"[{interaction.guild.name}] {interaction.user} granted /notify to @{role.name}")
            await interaction.response.send_message(
                f"✅ **{role.name}** can now use `/notify`.",
                ephemeral=True,
            )
        else:
            allowed = await get_allowed_roles(guild_id)
            if str(role.id) not in allowed:
                return await interaction.response.send_message(
                    f"❌ **{role.name}** doesn't have `/notify` access.",
                    ephemeral=True,
                )
            await remove_allowed_role(guild_id, str(role.id))
            logger.info(f"[{interaction.guild.name}] {interaction.user} revoked /notify from @{role.name}")
            await interaction.response.send_message(
                f"✅ **{role.name}**'s `/notify` access has been removed.",
                ephemeral=True,
            )

class NoticeModal(discord.ui.Modal, title="Send Notice"):
    message = discord.ui.TextInput(
        label="Message (leave blank for default)",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=2000,
    )

    def __init__(self, target: Union[discord.Member, discord.Role], sender: discord.Member):
        super().__init__()
        self.target = target
        self.sender = sender

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        default = f"📢 Your teacher is calling {self.target.mention} to class. Join now!"
        text = sanitize(self.message.value or default)
        dm_embed = discord.Embed(description=text, color=discord.Color.from_rgb(240, 78, 35))
        dm_embed.set_footer(text=f"- @{self.sender.display_name}")
        members = self.target.members if isinstance(self.target, discord.Role) else [self.target]
        if not members:
            return await interaction.followup.send("❌ No valid members found.", ephemeral=True)
        success, failed = await bulk_dm(members, dm_embed)
        color = discord.Color.green() if not failed else discord.Color.orange()
        embed = discord.Embed(title="Notice Sent", color=color)
        embed.add_field(name="✅ Sent", value=str(success), inline=True)
        if failed:
            embed.add_field(name="❌ Failed", value=str(len(failed)), inline=True)
            preview = "\n".join(f"• {n}" for n in failed[:10])
            if len(failed) > 10:
                preview += f"\n… and {len(failed) - 10} more"
            embed.add_field(name="Failed", value=preview, inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)

from .common.base import PixelCog

class CallSystemCog(PixelCog):
    def __init__(self, bot: commands.Bot):
        super().__init__(bot)

    async def _init_db(self):
        await init()

    @app_commands.command(name="notify", description="Send a notice to a user or role")
    async def notify(self, interaction: discord.Interaction, target: Union[discord.Member, discord.Role]):
        if not await has_call_access(interaction.user, interaction):
            return await interaction.response.send_message(
                "❌ You don't have permission to use `/notify`.",
                ephemeral=True,
            )
        if isinstance(target, discord.Member) and target.bot:
            return await interaction.response.send_message(
                "❌ Can't send notices to bots.",
                ephemeral=True,
            )
        await interaction.response.send_modal(NoticeModal(target, sender=interaction.user))

    @app_commands.command(name="grantnotify", description="Grant a role permission to use /notify [Admin only]")
    @app_commands.default_permissions(administrator=True)
    async def grantnotify(self, interaction: discord.Interaction):
        if not await has_bot_access(interaction):
            await interaction.response.send_message("❌ You don't have permission to use this command.", ephemeral=True)
            return
        await interaction.response.send_message(
            "👇 Select a role to grant `/notify` access:",
            view=RoleSelectView("give"),
            ephemeral=True,
        )

    @app_commands.command(name="revokenotify", description="Remove a role's permission to use /notify [Admin only]")
    @app_commands.default_permissions(administrator=True)
    async def revokenotify(self, interaction: discord.Interaction):
        if not await has_bot_access(interaction):
            await interaction.response.send_message("❌ You don't have permission to use this command.", ephemeral=True)
            return
        await interaction.response.send_message(
            "👇 Select a role to revoke `/notify` access:",
            view=RoleSelectView("revoke"),
            ephemeral=True,
        )

    @app_commands.command(name="listnotifyaccess", description="Show all roles that can use /notify [Admin only]")
    @app_commands.default_permissions(administrator=True)
    async def listnotifyaccess(self, interaction: discord.Interaction):
        if not await has_bot_access(interaction):
            await interaction.response.send_message("❌ You don't have permission to use this command.", ephemeral=True)
            return
        allowed = await get_allowed_roles(str(interaction.guild.id))
        if not allowed:
            return await interaction.response.send_message(
                "📋 No roles have been granted `/notify` access yet.\n*Admins always have access by default.*",
                ephemeral=True,
            )
        lines = []
        for role_id in allowed:
            role = interaction.guild.get_role(int(role_id))
            lines.append(f"• {role.mention if role else f'Unknown role ({role_id})'}")
        embed = discord.Embed(title="Roles with /notify Access", color=discord.Color.blurple())
        embed.description = "\n".join(lines)
        embed.set_footer(text="Admins always have access by default.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(CallSystemCog(bot))
