"""
Asset link browser cog.

Ported from assets/assets.py. Provides:
  /assetbrowse, /assetshowcase                (everyone)
  /assetadd, /assetremove                     (admin)

Data is stored in data/assets.json.
"""

import asyncio
import json
import os
from urllib.parse import urlparse

import discord
from discord import app_commands
from discord.ext import commands
from discord.ui import Modal, Select, TextInput, View

from .bot_access import has_bot_access

ASSET_FILE = os.path.join(os.path.dirname(
    os.path.dirname(__file__)), "data", "assets.json")

_file_lock = asyncio.Lock()

BRAND_COLOR = discord.Color.from_rgb(240, 78, 35)


async def is_admin(interaction: discord.Interaction) -> bool:
    return await has_bot_access(interaction)


def load_assets() -> dict:
    try:
        with open(ASSET_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


async def save_assets(asset_links: dict) -> bool:
    async with _file_lock:
        try:
            os.makedirs(os.path.dirname(ASSET_FILE), exist_ok=True)
            with open(ASSET_FILE, "w", encoding="utf-8") as f:
                json.dump(asset_links, f, indent=4)
            return True
        except OSError as e:
            print(f"[AssetCog] Failed to save assets: {e}")
            return False


def is_valid_url(url: str) -> bool:
    try:
        result = urlparse(url)
        return result.scheme in ("http", "https") and bool(result.netloc)
    except ValueError:
        return False


def chunk_message(text: str, limit: int = 900) -> list[str]:
    chunks, current = [], ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > limit:
            chunks.append(current)
            current = ""
        current += line
    if current:
        chunks.append(current)
    return chunks


# --- Pagination View ---
class ShowcaseView(View):
    def __init__(self, pages: list[str]):
        super().__init__(timeout=180)
        self.pages = pages
        self.current = 0

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current > 0:
            self.current -= 1
        embed = discord.Embed(
            title="🦊 Asset Showcase",
            description=self.pages[self.current],
            color=BRAND_COLOR
        )
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current < len(self.pages) - 1:
            self.current += 1
        embed = discord.Embed(
            title="🦊 Asset Showcase",
            description=self.pages[self.current],
            color=BRAND_COLOR
        )
        await interaction.response.edit_message(embed=embed, view=self)


# --- Dropdown for /assetbrowse ---
class AssetDropdown(View):
    def __init__(self, asset_links: dict):
        super().__init__(timeout=180)
        categories = list(asset_links.keys())[:25]
        options = [
            discord.SelectOption(label=cat, description=f"Get {cat} websites")
            for cat in categories
        ]
        select = Select(placeholder="Choose a category...", options=options)
        select.callback = self.select_callback
        self.add_item(select)

    async def select_callback(self, interaction: discord.Interaction):
        category = interaction.data["values"][0]
        current_assets = load_assets()
        links = current_assets.get(category, [])
        if links:
            formatted = "\n".join(
                f"{i}. [{urlparse(link).netloc.replace('www.', '')}]({link})"
                for i, link in enumerate(links, start=1)
            )
            embed = discord.Embed(
                title=f"🦊 {category.title()}",
                description=formatted,
                color=BRAND_COLOR
            )
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message(
                f"No links found for `{category}` yet.",
                ephemeral=True
            )


# --- Modal for /assetadd (step 2: paste URL) ---
class AssetAddModal(Modal, title="Add Asset Link"):
    url_input = TextInput(
        label="Asset URL",
        placeholder="https://example.com",
        style=discord.TextStyle.short,
        required=True,
        max_length=500
    )

    def __init__(self, category: str):
        super().__init__()
        self.category = category

    async def on_submit(self, interaction: discord.Interaction):
        url = self.url_input.value.strip()
        if not is_valid_url(url):
            await interaction.response.send_message(
                "❌ That doesn't look like a valid URL. Make sure it starts with `http://` or `https://`.",
                ephemeral=True
            )
            return

        current_assets = load_assets()
        if self.category not in current_assets:
            current_assets[self.category] = []

        if url in current_assets[self.category]:
            await interaction.response.send_message(
                f"⚠️ `{url}` is already in `{self.category}`.",
                ephemeral=True
            )
            return

        current_assets[self.category].append(url)
        success = await save_assets(current_assets)
        if success:
            domain = urlparse(url).netloc.replace("www.", "")
            await interaction.response.send_message(
                f"✅ Added [{domain}]({url}) to **{self.category}**.",
                suppress_embeds=True
            )
        else:
            await interaction.response.send_message("❌ Failed to save. Try again.", ephemeral=True)


# --- Dropdown for /assetadd (step 1: pick category) ---
class AssetAddCategoryDropdown(View):
    def __init__(self, asset_links: dict):
        super().__init__(timeout=180)
        categories = list(asset_links.keys())[:25]
        options = [
            discord.SelectOption(label=cat, description=f"Add a link to {cat}")
            for cat in categories
        ]
        select = Select(
            placeholder="Choose a category to add to...", options=options)
        select.callback = self.select_callback
        self.add_item(select)

    async def select_callback(self, interaction: discord.Interaction):
        category = interaction.data["values"][0]
        await interaction.response.send_modal(AssetAddModal(category))


# --- Modal for /assetremove (paste URL to remove) ---
class AssetRemoveModal(Modal, title="Remove Asset Link"):
    url_input = TextInput(
        label="Asset URL to remove",
        placeholder="https://example.com",
        style=discord.TextStyle.short,
        required=True,
        max_length=500
    )

    async def on_submit(self, interaction: discord.Interaction):
        url = self.url_input.value.strip()
        current_assets = load_assets()

        found_category = None
        for category, links in current_assets.items():
            if url in links:
                found_category = category
                break

        if not found_category:
            await interaction.response.send_message(
                f"⚠️ `{url}` was not found in any category.",
                ephemeral=True
            )
            return

        current_assets[found_category].remove(url)
        success = await save_assets(current_assets)
        if success:
            await interaction.response.send_message(
                f"🗑️ Removed `{url}` from **{found_category}**.",
                suppress_embeds=True
            )
        else:
            await interaction.response.send_message("❌ Failed to save changes.", ephemeral=True)


class AssetCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="assetbrowse", description="Browse asset websites by category")
    async def asset_browse(self, interaction: discord.Interaction):
        asset_links = load_assets()
        if not asset_links:
            await interaction.response.send_message("No categories available yet.", suppress_embeds=True)
            return
        await interaction.response.send_message(
            "Pick a category:",
            view=AssetDropdown(asset_links),
            suppress_embeds=True
        )

    @app_commands.command(name="assetshowcase", description="Showcase all asset categories and links")
    async def asset_showcase(self, interaction: discord.Interaction):
        asset_links = load_assets()
        if not asset_links:
            await interaction.response.send_message("No assets stored yet.", suppress_embeds=True)
            return

        showcase_text = ""
        for category, links in asset_links.items():
            showcase_text += f"**{category.title()}**\n"
            for i, link in enumerate(links, start=1):
                domain = urlparse(link).netloc.replace("www.", "")
                showcase_text += f"{i}. [{domain}]({link})\n"
            showcase_text += "\n"

        pages = chunk_message(showcase_text, limit=900)
        embed = discord.Embed(
            title="🦊 Asset Showcase",
            description=pages[0],
            color=BRAND_COLOR
        )
        view = ShowcaseView(pages)
        await interaction.response.send_message(embed=embed, view=view)

    @app_commands.command(name="assetadd", description="[Admin] Add a new asset link to a category")
    @app_commands.default_permissions(administrator=True)
    async def asset_add(self, interaction: discord.Interaction):
        if not await is_admin(interaction):
            await interaction.response.send_message(
                "🚫 You need **Administrator** permissions to use this command.",
                ephemeral=True
            )
            return

        asset_links = load_assets()
        if not asset_links:
            await interaction.response.send_message(
                "⚠️ No categories exist yet. Please create a category in `data/assets.json` first.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            "**Step 1:** Pick a category to add the link to:",
            view=AssetAddCategoryDropdown(asset_links),
            ephemeral=True
        )

    @app_commands.command(name="assetremove", description="[Admin] Remove an asset link by pasting its URL")
    @app_commands.default_permissions(administrator=True)
    async def asset_remove(self, interaction: discord.Interaction):
        if not await is_admin(interaction):
            await interaction.response.send_message(
                "🚫 You need **Administrator** permissions to use this command.",
                ephemeral=True
            )
            return

        await interaction.response.send_modal(AssetRemoveModal())


async def setup(bot: commands.Bot):
    await bot.add_cog(AssetCog(bot))
