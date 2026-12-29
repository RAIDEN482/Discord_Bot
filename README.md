# Pixelbones Bot

One Discord bot, one command to start it. This merges what used to be five
separate standalone scripts into a single process, each as a "cog" (a
discord.py plugin module).

## What changed from before

You previously had 5 files that each called `bot.run(TOKEN)` on their own:
`api_bot_basic.py`, `artist_bot/bot.py`, `assets/assets.py`,
`call_system.py`, `slang_sys.py`. Discord only allows **one live connection
per bot token**, so these could never actually all run together — only one
would stay connected at a time.

They're now all loaded as cogs by a single `main.py`:

```
main.py                  <- the only file you run
cogs/
  bot_access.py          <- grants members bot-admin access to restricted commands
  chat.py                <- DM greetings, "about" replies, /about, welcomes
  artist.py              <- artist dashboard (register, projects, leaderboard)
  artist_db.py           <- artist dashboard data layer
  artist_helpers.py      <- artist dashboard embeds/leagues/helpers
  assets.py              <- asset link browser (/assetbrowse, /assetadd, ...)
  call_system.py         <- /notify notice system
  slang.py               <- slang detection + penalty system
data/                    <- all databases & assets.json now live here
  artist_dashboard.db
  pixelbones.db          <- created automatically on first run
  notice_bot.db          <- created automatically on first run
  assets.json
  about_text.json        <- created automatically on first /editabout
.env                     <- YOU CREATE THIS (see below) — not committed to git
example.env              <- shows the expected format
requirements.txt
```

## Setup

1. Install dependencies:

   ```
   pip install -r requirements.txt
   ```

2. Create your `.env` file **in this same folder, right next to `main.py`**
   (not inside `cogs/` or `data/`). It only needs your bot token:

   ```
   DISCORD_TOKEN=your-bot-token-here
   ```

   `example.env` shows the expected format.

3. Run it:

   ```
   python main.py
   ```

That's it — one command, every feature (chat, artist dashboard, asset
browser, call/notice system, slang & penalty system) comes up together.

## Commands

Everything is a **slash command** — type `/` in Discord to see the list.
There is no `!` text-chat prefix anymore, and no free-form AI chat.

- `/about` — info about Pixelbones, or about the bot.
- `/games` — play free browser games by Pixelbones (play.pixelbones.com).
- `/editabout`, `/resetabout` — [Admin] change or restore the `/about` texts.
- `/grantadmin`, `/revokeadmin`, `/listadmins` — manage who can
  use the bot's admin commands.
- `/artistregister`, `/addproject`, `/removeproject`, `/artistreset`,
  `/cancelregister`, `/dashboard`, `/leaderboard` — artist dashboard.
- `/assetbrowse`, `/assetshowcase`, `/assetadd`, `/assetremove` — asset links.
- `/notify`, `/grantnotify`, `/revokenotify`, `/listnotifyaccess` — DM notices.
- `/penalize`, `/penaltyshow`, `/clearpenalty`,
  `/setpenaltychannel`, `/unsetpenaltychannel`,
  `/grantpenaltyperm`, `/revokepenaltyperm` — slang & penalties.

DMs still get simple greeting replies and "about" replies; servers use slash
commands only.

## Required bot permissions / intents

In the Discord Developer Portal, under your bot's settings, make sure
**Server Members Intent** and **Message Content Intent** are both turned
on (the code already requests them — Discord also needs them enabled on
the portal side or login will fail).

## How the chat/slang split works

- `cogs/chat.py` only acts in **DMs** (greetings, "about ...") and on the
  `/about` slash command. It also posts welcome messages when someone joins.
- `cogs/slang.py` scans every message in a server for slang/profanity using
  word-list patterns (English + Bangla/Hindi). Flagged messages get an
  automatic penalty and may get a hardcoded encouragement/roast/nudge reply.

Because chat no longer responds to server text, the old double-reply overlap
between the two cogs is gone.

## Adding/removing features

Each feature is independent. To turn one off, comment it out in the
`INITIAL_COGS` list near the top of `main.py`:

```python
INITIAL_COGS = [
    "cogs.bot_access",
    "cogs.chat",
    "cogs.artist",
    "cogs.assets",
    "cogs.call_system",
    "cogs.slang",
]
```
