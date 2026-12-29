# cogs/ai_chat.py
"""AI chat cog – integrates Groq (LLaMA) and OpenAI (GPT) conversational models.

Features
--------
* `/chat <prompt>` command for use in any guild channel (bot only replies when
  the command is invoked).
* Automatic DM handling – replies to any direct message without a command.
* Per‑user memory: stores up to 50 recent messages (role + content) and
  automatically expires entries after 24 h.
* Uses the async DB helper (`AsyncDB`) with the project‑prefixed DB name
  `notice_bot` (shared with other cogs). A dedicated `ai_memory` table is
  created.
* Dynamic runtime provider & model selection (Groq LLaMA, OpenAI GPT) and memory limit adjustment
  via administrator slash commands.
* Rate limit for DMs to avoid spam.
"""

import logging
import os
from datetime import datetime, timezone, timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

try:
    import openai
    from openai import AsyncOpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    openai = None
    AsyncOpenAI = None
    OPENAI_AVAILABLE = False

from .common.base import PixelCog
from .common.db import AsyncDB

logger = logging.getLogger("pixelbones.ai_chat")

# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o").strip()

AI_PROVIDER = os.getenv("AI_PROVIDER", "").strip().lower()

# Memory limits
MEMORY_LIMIT = 50                     # max messages per user
MEMORY_TTL = timedelta(hours=24)      # life‑time of each stored message

# ----------------------------------------------------------------------
# DB helper for AI memory
# ----------------------------------------------------------------------
_AI_DB = AsyncDB("notice_bot")


class AIChat(PixelCog):
    """Cog that handles AI‑driven conversations."""

    def __init__(self, bot: commands.Bot):
        super().__init__(bot)
        # In‑memory rate‑limit map for DM replies (user_id -> last_timestamp)
        self._dm_rate_limit: dict[str, float] = {}
        groq_k = os.getenv("GROQ_API_KEY", GROQ_API_KEY)
        openai_k = os.getenv("OPENAI_API_KEY", OPENAI_API_KEY)
        if not groq_k and not openai_k:
            self.log.warning(
                "Neither GROQ_API_KEY nor OPENAI_API_KEY is configured in .env. "
                "AI chat will notify users when called."
            )

    async def cog_load(self):
        await super().cog_load()
        if not self._prune_task.is_running():
            self._prune_task.start()

    # ------------------------------------------------------------------
    # DB schema
    # ------------------------------------------------------------------
    async def _init_db(self):
        """Create tables if they do not exist and ensure indexes."""
        schema = """
        CREATE TABLE IF NOT EXISTS ai_memory (
            user_id   TEXT NOT NULL,
            role      TEXT NOT NULL,   -- 'user' or 'assistant'
            content   TEXT NOT NULL,
            ts_iso    TEXT NOT NULL    -- UTC timestamp ISO‑8601
        );
        CREATE INDEX IF NOT EXISTS idx_ai_user_ts ON ai_memory(user_id, ts_iso);

        CREATE TABLE IF NOT EXISTS ai_config (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
        await _AI_DB.init(schema)
        self.log.info("AIChat DB tables ensured (memory + config)")

    # ------------------------------------------------------------------
    # Config helpers
    # ------------------------------------------------------------------
    async def _set_config(self, key: str, value: str):
        """Insert or replace a config key/value pair."""
        await _AI_DB.execute(
            "INSERT OR REPLACE INTO ai_config (key, value) VALUES (?, ?)",
            key,
            value,
        )

    async def _get_config(self, key: str, default: str | None = None) -> str | None:
        row = await _AI_DB.fetch_one(
            "SELECT value FROM ai_config WHERE key = ?", key
        )
        return row[0] if row else default

    async def _get_config_int(self, key: str, default: int) -> int:
        val = await self._get_config(key)
        try:
            return int(val) if val is not None else default
        except ValueError:
            return default

    async def _get_active_provider(self) -> str:
        """Return the active AI provider ('groq' or 'openai')."""
        saved = await self._get_config("provider")
        if saved:
            return saved.lower().strip()
        if AI_PROVIDER in ("groq", "openai"):
            return AI_PROVIDER

        # Auto-detect based on valid environment keys:
        groq_key = os.getenv("GROQ_API_KEY", GROQ_API_KEY).strip()
        if groq_key and not groq_key.startswith("your_") and not groq_key.endswith("...") and "<PASTE" not in groq_key:
            return "groq"

        openai_key = os.getenv("OPENAI_API_KEY", OPENAI_API_KEY).strip()
        if openai_key and not openai_key.startswith("your_") and not openai_key.endswith("..."):
            return "openai"

        return "groq" if groq_key else "openai"

    # ------------------------------------------------------------------
    # Helpers – memory handling
    # ------------------------------------------------------------------
    async def _add_message(self, user_id: str, role: str, content: str):
        """Insert a new message and enforce the per‑user limit."""
        ts = datetime.now(timezone.utc).isoformat()
        await _AI_DB.execute(
            "INSERT INTO ai_memory (user_id, role, content, ts_iso) VALUES (?, ?, ?, ?)",
            user_id,
            role,
            content,
            ts,
        )
        # Retrieve current limit from config (fallback to constant)
        limit_val = await self._get_config_int("memory_limit", default=MEMORY_LIMIT)
        await _AI_DB.execute(
            """
            DELETE FROM ai_memory
            WHERE user_id = ?
              AND ts_iso NOT IN (
                  SELECT ts_iso FROM ai_memory
                  WHERE user_id = ?
                  ORDER BY ts_iso DESC
                  LIMIT ?
              );
            """,
            user_id,
            user_id,
            limit_val,
        )

    async def _get_history(self, user_id: str) -> list[dict]:
        """Return the stored conversation history for `user_id` ordered chronologically."""
        limit_val = await self._get_config_int("memory_limit", default=MEMORY_LIMIT)
        rows = await _AI_DB.fetch_all(
            """
            SELECT role, content FROM ai_memory
            WHERE user_id = ?
            ORDER BY ts_iso ASC
            LIMIT ?;
            """,
            user_id,
            limit_val,
        )
        return [{"role": r[0], "content": r[1]} for r in rows]

    # ------------------------------------------------------------------
    # Background pruning – removes rows older than MEMORY_TTL
    # ------------------------------------------------------------------
    @tasks.loop(hours=6)
    async def _prune_task(self):
        """Delete any stored messages older than 24 h."""
        cutoff = (datetime.now(timezone.utc) - MEMORY_TTL).isoformat()
        await _AI_DB.execute(
            "DELETE FROM ai_memory WHERE ts_iso < ?",
            cutoff,
        )
        self.log.debug("AIChat memory pruned (cutoff %s)", cutoff)

    @_prune_task.before_loop
    async def _prune_before(self):
        try:
            await self.bot.wait_until_ready()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Core AI invocation (Groq / OpenAI)
    # ------------------------------------------------------------------
    async def _call_openai(self, messages: list[dict]) -> str:
        """Backward-compatible wrapper pointing to _call_ai."""
        return await self._call_ai(messages)

    async def _call_ai(self, messages: list[dict]) -> str:
        """Send the conversation history to the active AI engine (Groq or OpenAI)."""
        if not OPENAI_AVAILABLE or AsyncOpenAI is None:
            return "⚠️ The `openai` python library is not installed. Please run: `pip install openai`."

        provider = await self._get_active_provider()

        if provider == "groq":
            key = os.getenv("GROQ_API_KEY", GROQ_API_KEY).strip()
            key = key.removeprefix("GROQ-").removeprefix("GROQ:").strip(" <>'\"")
            if not key or key.startswith("your_") or key.endswith("...") or "<PASTE" in key or "........" in key:
                return (
                    "🤖 **AI is not connected:** The Groq API key is not configured.\n"
                    "Please ask a server administrator to add `GROQ_API_KEY` in the `.env` file."
                )
            client = AsyncOpenAI(api_key=key, base_url=GROQ_BASE_URL)
            default_model = os.getenv("GROQ_MODEL", GROQ_MODEL)
        else:
            key = os.getenv("OPENAI_API_KEY", OPENAI_API_KEY).strip()
            if not key or key.startswith("your_") or key.endswith("...") or "<PASTE" in key:
                return (
                    "🤖 **AI is not connected:** The OpenAI API key is not configured.\n"
                    "Please ask a server administrator to add `OPENAI_API_KEY` in the `.env` file."
                )
            client = AsyncOpenAI(api_key=key)
            default_model = os.getenv("OPENAI_MODEL", OPENAI_MODEL)

        model = await self._get_config("model", default_model)

        # Prepend a helpful system persona
        full_messages = [
            {
                "role": "system",
                "content": (
                    "You are the official AI assistant for Pixelbones, a creative digital agency and hub "
                    "from Bangladesh founded in 2025. You are helpful, friendly, witty, and concise. "
                    "Keep Discord message formatting readable."
                ),
            }
        ] + messages

        try:
            response = await client.chat.completions.create(
                model=model,
                messages=full_messages,
                temperature=0.7,
            )
            return response.choices[0].message.content or "*(No reply)*"
        except Exception as e:
            self.log.exception("%s API error: %s", provider.capitalize(), e)
            return "🤖 **My brain lagged!** The AI is temporarily disconnected or busy. Please try again in a few moments."

    # ------------------------------------------------------------------
    # Slash command – server usage
    # ------------------------------------------------------------------
    @app_commands.command(name="chat", description="Talk to the Pixelbones AI assistant")
    @app_commands.describe(prompt="Your message to the bot")
    async def chat(self, interaction: discord.Interaction, prompt: str):
        """Handle `/chat` in servers or DMs."""
        await interaction.response.defer(ephemeral=False)
        user_id = str(interaction.user.id)
        history = await self._get_history(user_id)
        messages = history + [{"role": "user", "content": prompt}]

        reply = await self._call_ai(messages)

        await self._add_message(user_id, "user", prompt)
        await self._add_message(user_id, "assistant", reply)

        # Discord message limit is 2000 chars; truncate gracefully if needed
        if len(reply) > 2000:
            chunks = [reply[i:i+1990] for i in range(0, len(reply), 1990)]
            await interaction.followup.send(chunks[0])
            for ch in chunks[1:]:
                await interaction.channel.send(ch)
        else:
            await interaction.followup.send(reply)

    # ------------------------------------------------------------------
    # DM handling – automatic reply
    # ------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Reply to any DM the bot receives (ignores bot messages)."""
        if message.author.bot or message.author == self.bot.user:
            return
        if not isinstance(message.channel, discord.DMChannel):
            return

        user_id = str(message.author.id)
        now = datetime.now(timezone.utc).timestamp()
        last = self._dm_rate_limit.get(user_id, 0)
        if now - last < 2.0:  # 2‑second cooldown per user in DMs
            return
        self._dm_rate_limit[user_id] = now

        prompt = message.content.strip()
        if not prompt or prompt.startswith("/"):
            return

        async with message.channel.typing():
            history = await self._get_history(user_id)
            messages = history + [{"role": "user", "content": prompt}]
            reply = await self._call_ai(messages)

            await self._add_message(user_id, "user", prompt)
            await self._add_message(user_id, "assistant", reply)

            try:
                if len(reply) > 2000:
                    chunks = [reply[i:i+1990] for i in range(0, len(reply), 1990)]
                    for ch in chunks:
                        await message.channel.send(ch)
                else:
                    await message.channel.send(reply)
            except Exception:
                self.log.exception("Failed to send DM reply to %s", user_id)

    # ------------------------------------------------------------------
    # Admin commands for runtime tweaks
    # ------------------------------------------------------------------
    @app_commands.command(name="set_ai_provider", description="[Admin] Choose active AI provider (Groq or OpenAI)")
    @app_commands.describe(provider="Select provider")
    @app_commands.choices(provider=[
        app_commands.Choice(name="Groq (Ultra-fast LLaMA models)", value="groq"),
        app_commands.Choice(name="OpenAI (GPT-4o)", value="openai"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def set_ai_provider(self, interaction: discord.Interaction, provider: app_commands.Choice[str]):
        await self._set_config("provider", provider.value)
        default_model = GROQ_MODEL if provider.value == "groq" else OPENAI_MODEL
        await self._set_config("model", default_model)
        await interaction.response.send_message(
            f"✅ AI Provider switched to **{provider.name}**.\n"
            f"🤖 Default model set to `{default_model}`.",
            ephemeral=True,
        )

    @app_commands.command(name="set_memory_limit", description="[Admin] Set per‑user memory limit for AI chat")
    @app_commands.describe(limit="Maximum number of stored messages per user (1‑200)")
    @app_commands.default_permissions(administrator=True)
    async def set_memory_limit(self, interaction: discord.Interaction, limit: int):
        if not (1 <= limit <= 200):
            await interaction.response.send_message("⚠️ Limit must be between 1 and 200.", ephemeral=True)
            return
        await self._set_config("memory_limit", str(limit))
        await interaction.response.send_message(f"✅ Memory limit set to {limit} messages per user.", ephemeral=True)

    @app_commands.command(name="get_memory_limit", description="Show current per‑user memory limit for AI chat")
    async def get_memory_limit(self, interaction: discord.Interaction):
        current = await self._get_config_int("memory_limit", MEMORY_LIMIT)
        await interaction.response.send_message(f"🔢 Current memory limit: {current} messages per user.", ephemeral=True)

    @app_commands.command(name="set_ai_model", description="[Admin] Select model for the active AI provider")
    @app_commands.describe(model="Model name (e.g., llama-3.3-70b-versatile, llama-3.1-8b-instant, gpt-4o)")
    @app_commands.default_permissions(administrator=True)
    async def set_ai_model(self, interaction: discord.Interaction, model: str):
        cleaned = model.strip()
        await self._set_config("model", cleaned)
        provider = await self._get_active_provider()
        await interaction.response.send_message(
            f"✅ AI model set to `{cleaned}` for provider **{provider.upper()}**.",
            ephemeral=True,
        )

    @app_commands.command(name="get_ai_model", description="Show current AI provider and model")
    async def get_ai_model(self, interaction: discord.Interaction):
        provider = await self._get_active_provider()
        default_model = GROQ_MODEL if provider == "groq" else OPENAI_MODEL
        model = await self._get_config("model", default_model)
        await interaction.response.send_message(
            f"🤖 **Current AI Engine:**\n"
            f"• **Provider:** `{provider.upper()}`\n"
            f"• **Model:** `{model}`",
            ephemeral=True,
        )

    def cog_unload(self):
        if self._prune_task.is_running():
            self._prune_task.cancel()


async def setup(bot: commands.Bot):
    await bot.add_cog(AIChat(bot))
