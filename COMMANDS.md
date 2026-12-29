# 🦊 Pixelbones Bot — Complete Command Directory & User Guide

This document provides a comprehensive reference for all slash commands (`/`), behavior, and administration tools available in the Pixelbones Bot.

---

## 📑 Table of Contents
1. [AI Chat & Assistant](#1-ai-chat--assistant)
2. [Artist Dashboard & Leaderboard](#2-artist-dashboard--leaderboard)
3. [Notice & Calling System](#3-notice--calling-system)
4. [Asset Browser & Showcase](#4-asset-browser--showcase)
5. [Slang Moderation & Penalty System](#5-slang-moderation--penalty-system)
6. [General Chat & Information](#6-general-chat--information)
7. [Bot Access Management](#7-bot-access-management)
8. [Web Dashboard Access](#8-web-dashboard-access)

---

## 1. 🤖 AI Chat & Assistant
**Cog:** `cogs/ai_chat.py`  
**Powered by:** Groq (LLaMA 3.3 70B, LLaMA 3.1 8B, etc.) or OpenAI (GPT-4o, etc.)

* **In Servers:** The bot only replies to messages when invoked using the `/chat` slash command.
* **In Direct Messages (DMs):** The bot chats naturally and automatically without needing commands.
* **Memory & Retention:** Retains up to 50 messages per user (configurable) with an automatic 24-hour expiration window.

| Command | Permissions | Description & Parameters |
| :--- | :--- | :--- |
| `/chat <prompt>` | **Everyone** | Chat with the Pixelbones AI assistant.<br>• `prompt`: Your message or question. |
| `/set_ai_provider <provider>` | **Admin Only** | Switch active AI provider between Groq and OpenAI.<br>• `provider`: `groq` or `openai`. |
| `/set_ai_model <model>` | **Admin Only** | Change active model at runtime.<br>• `model`: e.g., `llama-3.3-70b-versatile`, `llama-3.1-8b-instant`, `gpt-4o`. |
| `/get_ai_model` | **Everyone** | Display active provider and model. |
| `/set_memory_limit <limit>` | **Admin Only** | Set maximum stored messages per user in DB.<br>• `limit`: Integer between 1 and 200 (Default: 50). |
| `/get_memory_limit` | **Everyone** | Check the current per-user conversation memory limit. |

---

## 2. 🎨 Artist Dashboard & Leaderboard
**Cogs:** `cogs/artist.py` & `cogs/notice_commands.py`  
**Database:** `data/pixelbones_artist_dashboard.db`

Tracks artist projects, ranks contributors, and provides automated daily broadcast updates to the server.

| Command | Permissions | Description & Parameters |
| :--- | :--- | :--- |
| `/dashboard [user]` | **Everyone** | View an artist profile card embed.<br>• `user` *(optional)*: Inspect another artist's dashboard. |
| `/leaderboard` | **Everyone** | View the server's top 10 artists ranked by completed projects. |
| `/postleaderboard` | **Admin Only** | Manually trigger and post the official leaderboard embed to the current channel. |
| `/artistregister <user> <role>` | **Admin Only** | Register a new artist in the dashboard database.<br>• `user`: The Discord member.<br>• `role`: Assigned role/discipline (e.g. 2D Artist, 3D Modeler). |
| `/cancelregister <user>` | **Admin Only** | Remove an artist from the dashboard registry.<br>• `user`: The Discord member to unregister. |
| `/addproject <user> [count]` | **Admin Only** | Credit completed project(s) to an artist.<br>• `user`: The artist receiving credit.<br>• `count` *(optional)*: Number of projects (default: 1). |
| `/removeproject <user> [count]` | **Admin Only** | Deduct completed project(s) from an artist.<br>• `user`: The artist.<br>• `count` *(optional)*: Number of projects to remove. |
| `/artistreset <user>` | **Admin Only** | Reset an artist's project counter back to 0.<br>• `user`: The artist to reset. |

*Automated Schedule:* The bot automatically resolves `#general` (or the primary writable channel) and broadcasts an updated leaderboard daily.

---

## 3. 📢 Notice & Calling System
**Cog:** `cogs/call_system.py`  
**Database:** `data/pixelbones_notice_bot.db`

Allows teachers, leaders, or authorized roles to send customized direct message notices in bulk without tagging `@everyone`.

| Command | Permissions | Description & Parameters |
| :--- | :--- | :--- |
| `/notify <target>` | **Permitted Roles / Admin** | Open a popup modal to draft and dispatch a direct message notice.<br>• `target`: A specific member or an entire role. |
| `/grantnotify` | **Admin Only** | Open an interactive dropdown to authorize a server role to use `/notify`. |
| `/revokenotify` | **Admin Only** | Open an interactive dropdown to revoke `/notify` permissions from a role. |
| `/listnotifyaccess` | **Admin Only** | Display an embed listing all server roles currently authorized to use `/notify`. |

---

## 4. 🔗 Asset Browser & Showcase
**Cog:** `cogs/assets.py`  
**Storage:** `data/assets.json`

Provides an organized directory for brand assets, project templates, guides, and download links.

| Command | Permissions | Description & Parameters |
| :--- | :--- | :--- |
| `/assetbrowse` | **Everyone** | Interactive category dropdown menu to browse saved asset links. |
| `/assetshowcase` | **Everyone** | Paginated visual showcase of all asset links across all categories. |
| `/assetadd` | **Admin Only** | Interactive menu to add a new asset link under a selected category. |
| `/assetremove` | **Admin Only** | Open a modal to remove an asset link by supplying its URL. |

---

## 5. 🛡️ Slang Moderation & Penalty System
**Cog:** `cogs/slang.py`  
**Database:** `data/pixelbones.db`

Pattern-based profanity scanner and context-aware penalty tracking with Bengali/English comebacks and cumulative fines (৳).

| Command | Permissions | Description & Parameters |
| :--- | :--- | :--- |
| `/penaltyshow [user]` | **Everyone** | View your penalty total, check another user's fine, or view the penalty leaderboard if no user is specified. |
| `/penalize <user> [amount] [reason]` | **Admin / Permitted** | Manually issue a penalty fine to a member.<br>• `user`: Target member.<br>• `amount` *(optional)*: Fine in ৳ (default: ৳20).<br>• `reason` *(optional)*: Explanation for the fine. |
| `/clearpenalty <user>` | **Admin Only** | Clear all fines for a member (or mention the bot to clear everyone's fines). |
| `/setpenaltychannel <channel>` | **Admin Only** | Designate a specific channel where penalty alerts and roasts will be sent. |
| `/unsetpenaltychannel` | **Admin Only** | Revert penalty announcements back to the active channel where the slang occurred. |
| `/grantpenaltyperm <user>` | **Admin Only** | Grant penalty management permissions to a specific user. |
| `/revokepenaltyperm <user>` | **Admin Only** | Revoke delegated penalty management permissions. |

---

## 6. ℹ️ General Chat & Information
**Cog:** `cogs/chat.py`  
**Storage:** `data/about_text.json`

Official agency info, customizable narratives, and welcome greetings.

| Command | Permissions | Description & Parameters |
| :--- | :--- | :--- |
| `/about [topic]` | **Everyone** | Learn about Pixelbones or this bot.<br>• `topic` *(optional)*: Choose `pixelbones` or `bot`. |
| `/editabout <topic> <text>` | **Admin Only** | Edit the official text displayed by `/about`.<br>• `topic`: Which topic to modify.<br>• `text`: New description (up to 2,000 characters). |
| `/resetabout <topic>` | **Admin Only** | Reset the about text back to factory defaults.<br>• `topic`: Choose `pixelbones`, `bot`, or `all`. |
| `/games` | **Everyone** | Display links and instructions for free Pixelbones browser games. |

---

## 7. 🔐 Bot Access Management
**Cog:** `cogs/bot_access.py`  
**Database:** `data/pixelbones.db`

Allows server owners to delegate bot-admin rights to trusted staff without giving them full Discord Administrator server permissions.

| Command | Permissions | Description & Parameters |
| :--- | :--- | :--- |
| `/grantadmin <user>` | **Admin Only** | Grant bot-admin privileges to a user. |
| `/revokeadmin <user>` | **Admin Only** | Revoke bot-admin privileges from a user. |
| `/listadmins` | **Admin Only** | View all users who currently have bot-admin status. |

---

## 8. 🌐 Web Dashboard Access
**Cog:** `cogs/web_dashboard.py`  
**Front-end:** `web/index.html`

When the bot is running, an admin web interface is automatically hosted:
* **Dashboard URL:** [http://localhost:8080/](http://localhost:8080/)
* **JSON Endpoints:**
  * `GET /api/leaderboard` — Real-time artist project rankings in JSON format.
  * `GET /api/notices?guild_id=<ID>&user_id=<ID>` — Stored user notice query.
