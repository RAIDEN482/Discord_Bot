"""
General chat cog.

Non-AI, non-moderation chat behavior:
- Greeting replies in DMs ("hi", "hello", etc.)
- "about pixelbones" / "about bot" info messages in DMs
- The /about slash command (servers and DMs)
- /editabout, /resetabout to change the about texts (admin)
- Welcome messages for new members

There is no free-form AI chat and no '!' text-chat prefix anymore. In
servers the bot only responds to slash commands; plain text is ignored by
this cog (SlangCog still scans servers for profanity).

The "about" texts can be edited at runtime; overrides are stored in
data/about_text.json. If a text has no override, the DEFAULT_ABOUT value
below is used.
"""

import json
import logging
import os
import random

import discord
from discord import app_commands
from discord.ext import commands

from .bot_access import has_bot_access

logger = logging.getLogger("pixelbones.chat")

ABOUT_TEXT_FILE = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "about_text.json")

MAX_ABOUT_LENGTH = 2000

BRAND_COLOR = discord.Color.from_rgb(240, 78, 35)

GAMES_URL = "https://play.pixelbones.com/"
GAMES_DESCRIPTION = "Free browser games by **PIXELBONES**. No Download, Click and Play!"

HELLO_REPLIES = [
    "hey {name}",
    "yo {name}, what's good",
    "sup {name}",
    "{name} 👋",
    "oh hey {name}",
    "wassup {name}",
    "yeah hi {name}",
    "hey, you called?",
    "present 🦊",
]

DEFAULT_ABOUT = {
    "pixelbones": (
        "Pixelbones is a creative hub and digital agency from Bangladesh, founded in 2025 by **Artysleepwalks** and **The Randomizer**.  "
        "A space where artists can create, learn, and collaborate freely.\n\n"
        "We offer 2D and 3D design services, mentor aspiring creatives through Pixelbones Academy, and work closely with clients to bring their visions to life.\n\n"
        "At Pixelbones, creativity, respect, and meaningful storytelling come first — we connect artists and projects in ways that celebrate their craft and purpose."
    ),
    "bot": (
        "**Pixelbones Bot** 🦊\n\n"
        "I keep things running around here — artist dashboards, project tracking, notices, penalties, that kind of thing.\n\n"
        "Everything I do lives in slash commands: type `/` to see what's available. Try `/about` or `/dashboard` any time."
    ),
}

WELCOME_MESSAGES_TEMPLATE = [
    "hey {mention}, welcome to Pixelbones 🦊",
    "{mention} just pulled up. welcome in ✌️",
    "new face alert — welcome {mention}",
    "yo {mention}, glad you're here",
]


def _load_about() -> dict:
    try:
        with open(ABOUT_TEXT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def _save_about(data: dict) -> None:
    os.makedirs(os.path.dirname(ABOUT_TEXT_FILE), exist_ok=True)
    with open(ABOUT_TEXT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_about(topic: str) -> str:
    return _load_about().get(topic) or DEFAULT_ABOUT[topic]


class ChatCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # --- /about ---
    @app_commands.command(name="about", description="Learn about Pixelbones or this bot")
    @app_commands.describe(topic="What to show (default: Pixelbones)")
    @app_commands.choices(topic=[
        app_commands.Choice(name="Pixelbones", value="pixelbones"),
        app_commands.Choice(name="This bot", value="bot"),
    ])
    async def about(self, interaction: discord.Interaction, topic: app_commands.Choice[str] = None):
        if topic is not None and topic.value == "bot":
            await interaction.response.send_message(get_about("bot"))
        else:
            await interaction.response.send_message(get_about("pixelbones"))

    # --- /editabout ---
    @app_commands.command(name="editabout", description="[Admin] Edit the text shown by /about")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        topic="Which about text to change",
        text="The new text (max 2000 characters)",
    )
    @app_commands.choices(topic=[
        app_commands.Choice(name="Pixelbones", value="pixelbones"),
        app_commands.Choice(name="This bot", value="bot"),
    ])
    async def editabout(self, interaction: discord.Interaction, topic: app_commands.Choice[str], text: str):
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ You don't have permission to edit the about text.", ephemeral=True
            )
            return

        text = text.strip()
        if not text:
            await interaction.response.send_message(
                "❌ The text can't be empty.", ephemeral=True
            )
            return
        if len(text) > MAX_ABOUT_LENGTH:
            await interaction.response.send_message(
                f"❌ Too long — keep it under {MAX_ABOUT_LENGTH} characters "
                f"(you sent {len(text)}).", ephemeral=True
            )
            return

        data = _load_about()
        data[topic.value] = text
        _save_about(data)
        logger.info(f"About text '{topic.value}' updated by {interaction.user}")

        preview = text if len(text) <= 200 else text[:200] + "…"
        await interaction.response.send_message(
            f"✅ Updated the **{topic.name}** about text.\n\n{preview}",
            ephemeral=True,
        )

    # --- /resetabout ---
    @app_commands.command(name="resetabout", description="[Admin] Restore the default /about text")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(topic="Which about text to restore to default")
    @app_commands.choices(topic=[
        app_commands.Choice(name="Pixelbones", value="pixelbones"),
        app_commands.Choice(name="This bot", value="bot"),
        app_commands.Choice(name="Both", value="all"),
    ])
    async def resetabout(self, interaction: discord.Interaction, topic: app_commands.Choice[str]):
        if not await has_bot_access(interaction):
            await interaction.response.send_message(
                "❌ You don't have permission to reset the about text.", ephemeral=True
            )
            return

        data = _load_about()
        if topic.value == "all":
            data.pop("pixelbones", None)
            data.pop("bot", None)
        else:
            data.pop(topic.value, None)
        _save_about(data)
        logger.info(f"About text '{topic.value}' reset by {interaction.user}")

        await interaction.response.send_message(
            f"✅ Restored the **{topic.name}** about text to default.", ephemeral=True
        )

    # --- /games ---
    @app_commands.command(name="games", description="Play free browser games by PIXELBONES")
    async def games(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="🎮 PIXELBONES Games",
            description=GAMES_DESCRIPTION,
            url=GAMES_URL,
            color=BRAND_COLOR,
        )
        embed.add_field(
            name="▶️ Play now",
            value=f"[click and play]({GAMES_URL})",
            inline=False,
        )
        embed.set_footer(text="Pixelbones Bot")
        await interaction.response.send_message(embed=embed)

    # --- Welcome new members ---
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        welcome_channel = discord.utils.get(
            member.guild.text_channels, name="welcome")
        if not welcome_channel:
            welcome_channel = discord.utils.get(
                member.guild.text_channels, name="general")
        if not welcome_channel and member.guild.text_channels:
            welcome_channel = member.guild.text_channels[0]

        if welcome_channel:
            msg = random.choice(WELCOME_MESSAGES_TEMPLATE).format(
                mention=member.mention)
            await welcome_channel.send(msg)

    # --- DM only: greetings + about ---
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author == self.bot.user or message.author.bot:
            return

        # Servers use slash commands only — this cog stays out of them.
        if not isinstance(message.channel, discord.DMChannel):
            return

        if message_content == "about pixelbones":
            await message.channel.send(get_about("pixelbones"))
            return

        if message_content in ["about bot", "about pixelbones bot", "about pixelbonesbot", "about you", "who are you"]:
            await message.channel.send(get_about("bot"))
            return

        # If AIChat is active, let AI handle freeform greetings and conversations
        if self.bot.get_cog("AIChat"):
            return

        if any(word in message_content.split() for word in ["hi", "hello", "hey", "sup", "yo"]):
            reply = random.choice(HELLO_REPLIES).replace(
                "{name}", message.author.name)
            await message.channel.send(reply)
            return


async def setup(bot: commands.Bot):
    await bot.add_cog(ChatCog(bot))
