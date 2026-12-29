"""
Slang detection + penalty system cog.

Ported from slang_sys.py. Provides:
  - Pattern-based slang/profanity detection on every message
  - Rule-based context classification (self / attacking / hypothetical)
  - Automatic penalty notifications + cumulative penalty totals
  - /setpenaltychannel, /unsetpenaltychannel          (admin)
  - /grantpenaltyperm, /revokepenaltyperm              (admin)
  - /penalize, /penaltyshow, /clearpenalty

Data is stored in data/pixelbones.db.

NOTE ON INTERACTION WITH cogs/chat.py:
Only this cog listens to on_message in servers now (ChatCog handles DMs
and the /about slash command). This cog runs its slang scan and, when a
message is flagged, replies with a hardcoded encouragement/roast/nudge.
No AI is used anywhere in this file — detection is purely pattern-based.
"""

import logging
import os
import random
import re
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Optional

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands

from .bot_access import has_bot_access

DB_FILE = os.path.join(os.path.dirname(
    os.path.dirname(__file__)), "data", "pixelbones.db")
PENALTY_AMOUNT = 20
USER_COOLDOWN = 2.0
MAX_MESSAGE_LENGTH = 500
MIN_MESSAGE_LENGTH = 3
PENALTY_PAGE_SIZE = 10
# how often hardcoded Bangla comebacks are used vs English roasts
BANGLA_COMEBACK_CHANCE = 0.7

EMBED_COLOR = discord.Color.from_rgb(240, 78, 35)

logger = logging.getLogger("pixelbones.slang")
logger.setLevel(logging.INFO)


@dataclass
class ContextResult:
    has_slang: bool
    context: str
    detected_word: str
    reason: str
    method: str


# --- Storage Manager (SQLite) ---

class StorageManager:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def init_db(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS penalty_channels (
                    guild_id TEXT PRIMARY KEY,
                    channel_id INTEGER NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS penalizer_users (
                    guild_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS penalty_totals (
                    guild_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    total INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            await db.commit()
        logger.info("Database initialized successfully")

    async def get_penalty_channel(self, guild_id: str) -> Optional[int]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT channel_id FROM penalty_channels WHERE guild_id = ?",
                (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None

    async def set_penalty_channel(self, guild_id: str, channel_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO penalty_channels (guild_id, channel_id) VALUES (?, ?)",
                (guild_id, channel_id)
            )
            await db.commit()

    async def delete_penalty_channel(self, guild_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM penalty_channels WHERE guild_id = ?",
                (guild_id,)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_penalizers(self, guild_id: str) -> list:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT user_id FROM penalizer_users WHERE guild_id = ?",
                (guild_id,)
            ) as cursor:
                rows = await cursor.fetchall()
                return [row[0] for row in rows]

    async def add_penalizer(self, guild_id: str, user_id: int) -> bool:
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "INSERT INTO penalizer_users (guild_id, user_id) VALUES (?, ?)",
                    (guild_id, user_id)
                )
                await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def remove_penalizer(self, guild_id: str, user_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM penalizer_users WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def is_penalizer(self, guild_id: str, user_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM penalizer_users WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            ) as cursor:
                return await cursor.fetchone() is not None

    async def add_penalty(self, guild_id: str, user_id: int, amount: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO penalty_totals (guild_id, user_id, total)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET total = total + excluded.total
            """, (guild_id, user_id, amount))
            await db.commit()

    async def get_penalty(self, guild_id: str, user_id: int) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT total FROM penalty_totals WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else 0

    async def get_all_penalties(self, guild_id: str) -> list:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("""
                SELECT user_id, total FROM penalty_totals
                WHERE guild_id = ? AND total > 0
                ORDER BY total DESC
            """, (guild_id,)) as cursor:
                return await cursor.fetchall()

    async def clear_penalty(self, guild_id: str, user_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM penalty_totals WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def clear_all_penalties(self, guild_id: str) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM penalty_totals WHERE guild_id = ?",
                (guild_id,)
            )
            await db.commit()
            return cursor.rowcount


# --- Slang Detection System ---

class SlangDetector:
    ENGLISH_SLANG = frozenset([
        'fuck', 'shit', 'damn', 'ass', 'bitch', 'bastard', 'crap', 'piss',
        'stupid', 'dumb', 'idiot', 'useless', 'trash', 'garbage', 'suck', 'sucks',
        'stfu', 'shutup', 'dumbass', 'moron', 'loser', 'pathetic', 'worthless',
        'wtf', 'fml', 'ffs', 'asshole', 'dickhead', 'retard', 'cunt', 'lame',
        'awful', 'terrible', 'horrible', 'worst', 'hate', 'kill', 'fucky', 'sucky'
    ])

    BANGLA_HINDI_SLANG = frozenset([
        'chutiya', 'chutia', 'chotiya', 'chutiyaa', 'bokachoda',
        'boka choda', 'gadha', 'gadda', 'gaddha',
        'harami', 'haramkhor', 'haraamkhor', 'kutta', 'kutte', 'kuttey',
        'saala', 'sala', 'saalaa', 'bhenchod', 'behenchod', 'behen chod',
        'madarchod', 'maderchod', 'madar chod', 'chod', 'choda', 'chodu',
        'gandu', 'gando', 'bal', 'baal', 'lodu', 'loda', 'lauda', 'lewra',
        'randi', 'khankir', 'khanki', 'magir', 'magi'
    ])

    SLANG_PATTERN = re.compile(
        r'\b(' + '|'.join(
            re.escape(w) for w in sorted(
                ENGLISH_SLANG | BANGLA_HINDI_SLANG,
                key=len, reverse=True
            )
        ) + r')\b',
        re.IGNORECASE
    )

    # Severe subset: real profanity/slurs. Mild filler like "wtf"/"damn"/"lame"
    # is deliberately excluded so casual messages aren't treated as hard hits.
    SEVERE_ENGLISH_SLANG = frozenset([
        'fuck', 'shit', 'bitch', 'bastard', 'asshole',
        'dickhead', 'retard', 'cunt'
    ])

    HARD_SLANG_PATTERN = re.compile(
        r'\b(' + '|'.join(
            re.escape(w) for w in sorted(
                SEVERE_ENGLISH_SLANG | BANGLA_HINDI_SLANG,
                key=len, reverse=True
            )
        ) + r')\b',
        re.IGNORECASE
    )

    HYPOTHETICAL_PATTERN = re.compile(
        r'\b(what if|how to|can i|should i|is it okay to|what does.*mean|'
        r'define|what is|tell me about)\b',
        re.IGNORECASE
    )

    SELF_REFERENCE_PATTERN = re.compile(
        r"\b(i'?m|i am|im|i feel like (a|i'?m))\b",
        re.IGNORECASE
    )

    # Second-person language — used to tell an attack on someone apart from a
    # generic curse or a self-directed one.
    ATTACK_PATTERN = re.compile(
        r"\b(you|you'?re|youre|ur|u|your|yours|yall|ya|yous)\b",
        re.IGNORECASE
    )

    # Bot-directed words — an attack containing one of these targets the bot.
    BOT_TARGET_PATTERN = re.compile(
        r"\b(bot|pixelbones|pixelbonesbot|fox)\b",
        re.IGNORECASE
    )

    BANGLA_COMEBACKS = [
        "Ch0p", "Je bole she-e hoy", "Areh na",
        "Eshob bolte hoy na vro", "Sybau"
    ]

    def __init__(self):
        self._user_cooldowns: Dict[int, float] = defaultdict(float)

    def is_on_cooldown(self, user_id: int) -> bool:
        now = time.monotonic()
        if now - self._user_cooldowns[user_id] < USER_COOLDOWN:
            return True
        self._user_cooldowns[user_id] = now
        return False

    def _quick_pattern_check(self, message_lower: str) -> Optional[str]:
        match = self.SLANG_PATTERN.search(message_lower)
        return match.group(0).lower() if match else None

    def _is_hypothetical(self, message: str) -> bool:
        return bool(self.HYPOTHETICAL_PATTERN.search(message))

    def _is_self_reference(self, message_lower: str) -> bool:
        return bool(self.SELF_REFERENCE_PATTERN.search(message_lower))

    def _is_attacking(self, message_lower: str) -> bool:
        return bool(self.ATTACK_PATTERN.search(message_lower))

    def _is_attacking_bot(self, message_lower: str) -> bool:
        return bool(self.BOT_TARGET_PATTERN.search(message_lower))

    def detect(self, message: str) -> ContextResult:
        msg_len = len(message.strip())
        message_lower = message.lower()

        if msg_len < MIN_MESSAGE_LENGTH or msg_len > MAX_MESSAGE_LENGTH:
            detected = self._quick_pattern_check(message_lower)
            return ContextResult(
                has_slang=bool(detected),
                context="NEUTRAL",
                detected_word=detected or "",
                reason="Skipped classification due to message length",
                method="Pattern Only"
            )

        if self._is_hypothetical(message):
            detected = self._quick_pattern_check(message_lower)
            if detected:
                return ContextResult(
                    has_slang=True,
                    context="HYPOTHETICAL",
                    detected_word=detected,
                    reason="Hypothetical question with slang",
                    method="Pattern"
                )

        detected = self._quick_pattern_check(message_lower)

        if detected:
            # Rule-based context classification (no AI):
            #   attack on the bot  -> ATTACKING_BOT
            #   attack on people   -> ATTACKING_OTHER
            #   "I'm ..." self-talk -> SELF_NEGATIVE
            #   plain cursing      -> NEUTRAL
            if self._is_attacking(message_lower):
                if self._is_attacking_bot(message_lower):
                    context = "ATTACKING_BOT"
                    reason = "Slang directed at the bot"
                else:
                    context = "ATTACKING_OTHER"
                    reason = "Slang directed at someone else"
            elif self._is_self_reference(message_lower):
                context = "SELF_NEGATIVE"
                reason = "Self-referencing language used with a flagged word"
            else:
                context = "NEUTRAL"
                reason = "Profanity without a clear target"

            return ContextResult(
                has_slang=True,
                context=context,
                detected_word=detected,
                reason=reason,
                method="Pattern + Rules"
            )

        return ContextResult(
            has_slang=False,
            context="NEUTRAL",
            detected_word="",
            reason="No slang pattern matched",
            method="Pattern Only"
        )

    @staticmethod
    def count_slang(message: str) -> int:
        matches = SlangDetector.SLANG_PATTERN.findall(message.lower())
        return max(len(matches), 1)


# --- Response Generator (hardcoded, no AI) ---

class ResponseGenerator:
    ENCOURAGEMENT_REPLIES = [
        "hey {name}, don't be so hard on yourself 🦊 you're doing better than you think.",
        "everyone has off days — you're still showing up, and that counts 💙",
        "nah, you're not that. give yourself a little credit ✨",
        "rough thoughts pass, {name}. you've got more going for you than you're giving yourself credit for 🦊",
        "talk to yourself like you'd talk to a friend — you deserve that much 💙",
    ]

    ROAST_REPLIES = [
        "🦊 that insult had all the impact of a wet napkin 💀",
        "🦊 you came at me with that? bold for someone with nothing behind it 💀",
        "🦊 swings and misses — go back to the drawing board 💀",
        "🦊 all that mouth and not one good line 💀",
        "🦊 you're bringing toothpicks to a forest, little buddy 💀",
    ]

    DEFLECT_REPLIES = [
        "not gonna define that one, but nice try 🦊",
        "you know what it means — I'm not your dictionary 🦊",
        "look it up, but I respect the attempt 🦊",
    ]

    NEUTRAL_REPLIES = [
        "keep it clean in here, yeah? 🦊",
        "mind the language, {name} 🦊",
        "words have power — mind how you use 'em 🦊",
    ]

    def generate(self, message: str, username: str, context_result: ContextResult) -> str:
        context = context_result.context

        if context == "HYPOTHETICAL":
            return random.choice(self.DEFLECT_REPLIES)

        if context in ("ATTACKING_OTHER", "ATTACKING_BOT"):
            if random.random() < BANGLA_COMEBACK_CHANCE:
                return random.choice(SlangDetector.BANGLA_COMEBACKS)
            return random.choice(self.ROAST_REPLIES)

        if context == "SELF_NEGATIVE":
            return random.choice(self.ENCOURAGEMENT_REPLIES).format(name=username)

        return random.choice(self.NEUTRAL_REPLIES).format(name=username)


# --- Penalty System ---

class PenaltySystem:
    def __init__(self, storage: StorageManager):
        self.storage = storage

    async def send_notification(
        self,
        bot: commands.Bot,
        guild_id: int,
        user: discord.Member,
        slang_count: int,
        total_penalty: int,
        reason: str = "",
        fallback_channel: discord.TextChannel = None
    ):
        channel_id = await self.storage.get_penalty_channel(str(guild_id))
        if channel_id:
            channel = bot.get_channel(channel_id)
            if not channel:
                logger.warning(
                    f"Penalty channel {channel_id} not found in cache")
                channel = fallback_channel
        else:
            channel = fallback_channel

        if not channel:
            return

        try:
            msg = f"⚠️ {user.mention} penalized for **৳{total_penalty}**"
            if slang_count > 1:
                msg += f" ({slang_count} incidents × ৳{PENALTY_AMOUNT})"
            if reason:
                msg += f": {reason}"

            await channel.send(msg)
            await self.storage.add_penalty(str(guild_id), user.id, total_penalty)
            logger.info(f"Penalty sent: {user.name} ৳{total_penalty}")

        except Exception as e:
            logger.error(f"Error sending penalty notification: {e}")


# --- Pagination View for /penaltyshow @everyone ---

class PenaltyPaginationView(discord.ui.View):
    def __init__(self, pages: list[discord.Embed]):
        super().__init__(timeout=120)
        self.pages = pages
        self.current = 0
        self._update_buttons()

    def _update_buttons(self):
        self.prev_button.disabled = self.current == 0
        self.next_button.disabled = self.current >= len(self.pages) - 1

    @discord.ui.button(label="◀ Prev", style=discord.ButtonStyle.secondary)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current -= 1
        self._update_buttons()
        await interaction.response.edit_message(embed=self.pages[self.current], view=self)

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.secondary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current += 1
        self._update_buttons()
        await interaction.response.edit_message(embed=self.pages[self.current], view=self)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


class SlangCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.storage = StorageManager(DB_FILE)
        self.penalty_system = PenaltySystem(self.storage)
        self.slang_detector = SlangDetector()
        self.response_generator = ResponseGenerator()

    async def cog_load(self):
        await self.storage.init_db()
        logger.info("Slang cog ready")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author == self.bot.user or message.author.bot:
            return

        scan_content = message.content.strip()

        if not scan_content:
            return

        if self.slang_detector.is_on_cooldown(message.author.id):
            logger.debug(
                f"Cooldown active for {message.author.name}, skipping scan")
            return

        logger.info(
            f"Scanning message from {message.author.name}: {scan_content[:50]!r}")
        context_result = self.slang_detector.detect(scan_content)
        logger.info(
            f"Detection result: has_slang={context_result.has_slang}, word={context_result.detected_word!r}, context={context_result.context}, method={context_result.method}")

        is_dm = isinstance(message.channel, discord.DMChannel)
        is_self_negative = context_result.context == "SELF_NEGATIVE"

        pattern_confirmed = context_result.has_slang and context_result.detected_word != "contextual"

        if pattern_confirmed and not is_dm:
            slang_count = SlangDetector.count_slang(scan_content)
            total_penalty = slang_count * PENALTY_AMOUNT
            await self.penalty_system.send_notification(
                self.bot, message.guild.id, message.author,
                slang_count, total_penalty,
                reason="self-directed language" if is_self_negative else "",
                fallback_channel=message.channel
            )

        # Reply with a hardcoded encouragement/roast/nudge when we classified
        # a real (non-mild) hit. NEUTRAL mild words still get penalized but
        # don't trigger a reply, so casual chat isn't constantly interrupted.
        is_severe_match = bool(
            SlangDetector.HARD_SLANG_PATTERN.search(scan_content.lower()))
        REPLYABLE_CONTEXTS = {"SELF_NEGATIVE",
                              "ATTACKING_OTHER", "ATTACKING_BOT", "HYPOTHETICAL"}
        should_respond = (
            pattern_confirmed
            and not is_dm
            and (is_severe_match or context_result.context in REPLYABLE_CONTEXTS)
        )

        if should_respond:
            response = self.response_generator.generate(
                scan_content, message.author.name, context_result
            )
            if is_self_negative:
                response += "\n\n> also, keep it clean in the server yeah?"

            await message.reply(response, mention_author=False)

    # --- Slash Commands ---

    @app_commands.command(name="setpenaltychannel", description="Register a channel for penalty notifications")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(channel="Channel for penalty notifications")
    async def setpenaltychannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ Only administrators can register penalty channels.", ephemeral=True
            )
            return

        await self.storage.set_penalty_channel(str(interaction.guild.id), channel.id)

        await interaction.response.send_message(
            f"✅ Penalty channel registered: {channel.mention}\n"
            f"Fine: **৳{PENALTY_AMOUNT}** per incident.",
            ephemeral=True
        )
        await channel.send(
            f"💰 **Penalty System Activated**\n"
            f"Fine: **৳{PENALTY_AMOUNT}** per bad word."
        )

    @app_commands.command(name="unsetpenaltychannel", description="Unregister the penalty channel")
    @app_commands.default_permissions(administrator=True)
    async def unsetpenaltychannel(self, interaction: discord.Interaction):
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ Only administrators can unregister penalty channels.", ephemeral=True
            )
            return

        removed = await self.storage.delete_penalty_channel(str(interaction.guild.id))
        if not removed:
            await interaction.response.send_message(
                "❌ No penalty channel was registered.", ephemeral=True
            )
            return

        await interaction.response.send_message("✅ Penalty channel unregistered.", ephemeral=True)

    @app_commands.command(name="grantpenaltyperm", description="Allow a user to give penalties")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="User to grant penalty permission to")
    async def grantpenaltyperm(self, interaction: discord.Interaction, user: discord.Member):
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ Only administrators can assign penalty permissions.", ephemeral=True
            )
            return

        added = await self.storage.add_penalizer(str(interaction.guild.id), user.id)
        if not added:
            await interaction.response.send_message(
                f"⚠️ {user.mention} already has penalty permission.", ephemeral=True
            )
            return

        await interaction.response.send_message(
            f"✅ {user.mention} can now give penalties.", ephemeral=True
        )

    @app_commands.command(name="revokepenaltyperm", description="Revoke a user's penalty permission")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="User to revoke penalty permission from")
    async def revokepenaltyperm(self, interaction: discord.Interaction, user: discord.Member):
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ Only administrators can revoke penalty permissions.", ephemeral=True
            )
            return

        removed = await self.storage.remove_penalizer(str(interaction.guild.id), user.id)
        if not removed:
            await interaction.response.send_message(
                f"⚠️ {user.mention} does not have penalty permission.", ephemeral=True
            )
            return

        await interaction.response.send_message(
            f"✅ {user.mention} can no longer give penalties.", ephemeral=True
        )

    @app_commands.command(name="penalize", description="Give a manual penalty to a user")
    @app_commands.describe(
        user="User to penalize",
        reason="Reason for penalty",
        amount="Penalty amount in Taka (default: 20)"
    )
    async def penalize(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        reason: str,
        amount: int = PENALTY_AMOUNT
    ):
        guild_id = str(interaction.guild.id)

        is_owner = interaction.user.id == interaction.guild.owner_id
        is_admin = await has_bot_access(interaction) or is_owner

        if user.guild_permissions.administrator or user.id == interaction.guild.owner_id:
            await interaction.response.send_message(
                "❌ Administrators and the server owner cannot be penalized.", ephemeral=True
            )
            return

        if user.id == interaction.user.id:
            await interaction.response.send_message(
                "❌ You cannot penalize yourself.", ephemeral=True
            )
            return

        if amount <= 0:
            await interaction.response.send_message(
                "❌ Penalty amount must be greater than 0.", ephemeral=True
            )
            return

        if amount > 10000:
            await interaction.response.send_message(
                "❌ Penalty amount cannot exceed ৳10,000.", ephemeral=True
            )
            return

        if not is_admin:
            has_permission = await self.storage.is_penalizer(guild_id, interaction.user.id)
            if not has_permission:
                await interaction.response.send_message(
                    "❌ You do not have permission to give penalties.", ephemeral=True
                )
                return

        channel_id = await self.storage.get_penalty_channel(guild_id)
        if not channel_id:
            await interaction.response.send_message(
                "❌ No penalty channel registered. Use /setpenaltychannel first.",
                ephemeral=True
            )
            return

        await self.penalty_system.send_notification(
            self.bot, interaction.guild.id, user, 1, amount, reason,
            fallback_channel=interaction.channel
        )

        await interaction.response.send_message(
            f"✅ Penalty applied to {user.mention}.\n"
            f"💰 Amount: ৳{amount}\n"
            f"📝 Reason: {reason}",
            ephemeral=True
        )

    @app_commands.command(name="penaltyshow", description="Show penalty totals — yours, a specific user's, or everyone's")
    @app_commands.describe(user="Leave empty to see your own penalty, or mention a user / @everyone")
    async def penaltyshow(self, interaction: discord.Interaction, user: Optional[discord.Member] = None):
        guild_id = str(interaction.guild.id)

        if user is None:
            total = await self.storage.get_penalty(guild_id, interaction.user.id)
            embed = discord.Embed(color=EMBED_COLOR)
            embed.description = f"{interaction.user.mention} — ৳{total}"
            await interaction.response.send_message(embed=embed)
            return

        if user.id == self.bot.user.id:
            rows = await self.storage.get_all_penalties(guild_id)

            if not rows:
                embed = discord.Embed(
                    description="No penalties recorded yet.",
                    color=EMBED_COLOR
                )
                await interaction.response.send_message(embed=embed)
                return

            chunks = [rows[i:i + PENALTY_PAGE_SIZE]
                      for i in range(0, len(rows), PENALTY_PAGE_SIZE)]
            total_pages = len(chunks)
            pages = []

            for idx, chunk in enumerate(chunks):
                lines = []
                for uid, total in chunk:
                    member = interaction.guild.get_member(uid)
                    mention = member.mention if member else f"<@{uid}>"
                    lines.append(f"{mention} — ৳{total}")

                embed = discord.Embed(
                    color=EMBED_COLOR,
                    description="\n".join(lines)
                )
                embed.set_footer(text=f"Page {idx + 1} of {total_pages}")
                pages.append(embed)

            view = PenaltyPaginationView(pages)
            await interaction.response.send_message(embed=pages[0], view=view)
            return

        total = await self.storage.get_penalty(guild_id, user.id)
        embed = discord.Embed(color=EMBED_COLOR)
        embed.description = f"{user.mention} — ৳{total}"
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="clearpenalty", description="Clear a user's penalty total (admin only)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="User to clear penalty for, or mention the bot to clear everyone")
    async def clearpenalty(self, interaction: discord.Interaction, user: discord.Member):
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ Only administrators can clear penalties.", ephemeral=True
            )
            return

        guild_id = str(interaction.guild.id)

        if user.id == self.bot.user.id:
            count = await self.storage.clear_all_penalties(guild_id)
            if count == 0:
                await interaction.response.send_message(
                    "ℹ️ No penalties to clear.", ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    f"✅ Cleared penalties for **{count}** user(s).", ephemeral=True
                )
            return

        cleared = await self.storage.clear_penalty(guild_id, user.id)
        if not cleared:
            await interaction.response.send_message(
                f"ℹ️ {user.mention} has no recorded penalties.", ephemeral=True
            )
        else:
            await interaction.response.send_message(
                f"✅ Cleared all penalties for {user.mention}.", ephemeral=True
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(SlangCog(bot))
