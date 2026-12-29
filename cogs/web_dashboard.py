# cogs/web_dashboard.py
"""Web dashboard cog – serves a minimal admin panel via aiohttp.

Features:
- Hosts static HTML/JS assets from the `web/` directory.
- Provides JSON API endpoints for:
  * `/api/leaderboard` – top 10 artists (uses artist_db).
  * `/api/notices?guild_id=...&user_id=...` – notices for a user.
- Runs as a background web task when the cog is loaded; cleanly stops on cog unload.
- Configurable port via `WEB_DASHBOARD_PORT` env var (default 8080).
"""

import asyncio
import os
import logging
from typing import List

import discord
from discord.ext import commands
import aiohttp
from aiohttp import web

from .common.base import PixelCog
from .common.db import AsyncDB
from .artist_db import fetch_leaderboard

# Port can be overridden via .env for flexibility in container deployments.
WEB_DASHBOARD_PORT = int(os.getenv("WEB_DASHBOARD_PORT", "8080"))

# Re‑use the same DB helper; the prefix ensures we get `pixelbones_notice_bot.db`.
_dash_db = AsyncDB("notice_bot")

logger = logging.getLogger("pixelbones.web_dashboard")


class WebDashboard(PixelCog):
    """Cog that launches an aiohttp web server for the admin UI and APIs."""

    def __init__(self, bot: commands.Bot):
        super().__init__(bot)
        self._runner: web.AppRunner | None = None
        self._server_task = None

    async def _init_db(self):
        schema = """
        CREATE TABLE IF NOT EXISTS notices (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_notices_created ON notices(created_at);
        """
        await _dash_db.init(schema)
        self.log.info("WebDashboard DB tables ensured")

    async def cog_load(self):
        await super().cog_load()
        self._server_task = asyncio.create_task(self._start_server())

    async def _start_server(self):
        """Start the aiohttp web server in the background."""
        app = web.Application()

        # Static files – the directory `web` sits alongside the project root.
        static_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "web"))
        os.makedirs(static_path, exist_ok=True)

        async def index_handler(request: web.Request):
            index_file = os.path.join(static_path, "index.html")
            if os.path.isfile(index_file):
                return web.FileResponse(index_file)
            return web.Response(text="Pixelbones Dashboard is running.", content_type="text/plain")

        app.router.add_get("/", index_handler)
        app.router.add_static("/assets", static_path)

        # API routes
        app.router.add_get("/api/leaderboard", self._api_leaderboard)
        app.router.add_get("/api/notices", self._api_notices)

        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "0.0.0.0", WEB_DASHBOARD_PORT)
        try:
            await site.start()
            self.log.info(f"Web dashboard listening on http://0.0.0.0:{WEB_DASHBOARD_PORT}")
        except Exception as e:
            self.log.error(f"Failed to bind web dashboard to port {WEB_DASHBOARD_PORT}: {e}")

    async def _api_leaderboard(self, request: web.Request):
        """Return the top 10 artists as JSON using the actual artist_db."""
        try:
            rows = await asyncio.to_thread(fetch_leaderboard, 10)
            data = [
                {"user_id": r[0], "projects": r[1], "role": r[2]} for r in rows
            ]
            return web.json_response({"leaderboard": data})
        except Exception:
            self.log.exception("Error fetching leaderboard for web dashboard")
            return web.json_response({"error": "Failed to fetch leaderboard"}, status=500)

    async def _api_notices(self, request: web.Request):
        """Return notices for a given guild/user."""
        guild_id = request.query.get("guild_id")
        user_id = request.query.get("user_id")
        if not guild_id or not user_id:
            return web.json_response({"error": "Missing guild_id or user_id"}, status=400)
        try:
            rows = await _dash_db.fetch_all(
                "SELECT message, created_at FROM notices WHERE guild_id = ? AND user_id = ? ORDER BY created_at DESC",
                (guild_id, user_id),
            )
            data = [{"message": m, "created_at": ts} for m, ts in rows]
            return web.json_response({"notices": data})
        except Exception:
            self.log.exception("Error fetching notices for web dashboard")
            return web.json_response({"error": "Failed to fetch notices"}, status=500)

    async def cog_unload(self):
        """Gracefully shutdown the aiohttp server when the cog is unloaded."""
        if self._runner:
            await self._runner.cleanup()
            self.log.info("Web dashboard server stopped")


async def setup(bot: commands.Bot):
    await bot.add_cog(WebDashboard(bot))
