# Changes: AI system removal & `!` prefix removal

A written record of the changes made to the bot so far, specifically the
**AI chat system** and the **`!` text-command prefix**.

## Summary

The bot used to have (1) a free-form **AI chat system** backed by an external
LLM API (Groq / OpenRouter) and (2) a classic **`!` text-command prefix** in
servers. Both were removed. The bot is now **slash-command only** and uses
**no AI at all** — every reply is hardcoded / rule-based.

## 1. AI system — removed

**Before**
- Free-form AI chat: the bot called an external LLM API (Groq / OpenRouter) to
  generate conversational replies.
- Slang moderation used AI to classify context of a message.
- If the API failed, the bot could say things like "my brain lagged" or
  "AI's not connected".

**After**
- No AI anywhere. No external API calls, no API keys needed beyond
  `DISCORD_TOKEN`.
- `cogs/chat.py` — header now reads "Non-AI, non-moderation chat behavior".
  It only does: DM greetings, "about" replies, `/about`, and welcome messages.
- `cogs/slang.py` — detection is **purely pattern-based** (word-list regex,
  English + Bangla/Hindi). Context classification is **rule-based**
  (self / attacking / hypothetical). All replies are **hardcoded**
  (encouragement / roast / nudge, incl. Bangla comebacks).
- `requirements.txt` — contains only what's needed now:
  ```
  discord.py>=2.3.2
  python-dotenv>=1.0.1
  aiosqlite>=0.20.0
  ```
  No AI/SDK/HTTP-client libraries remain.

## 2. `!` prefix — removed

**Before**
- Commands were triggered with a `!` text prefix in servers (e.g. `!hi`).

**After**
- **Slash commands only** — type `/` in Discord to see the list (29 commands).
- Plain server text (including `!hi`) gets **no reply**.
- `cogs/chat.py` ignores all server messages; it only acts in DMs.
- Leftover (harmless, currently unused) code in `main.py`:
  - `main.py:75` still sets `command_prefix="!"`
  - `main.py:104-105` still calls `bot.process_commands(message)`
  These no longer do anything because **no prefix commands are defined**, but
  they were left in place.

## 3. Side effects / related fixes

- **No double replies:** `chat.py` only listens in **DMs**; `slang.py` only
  listens in **servers**. The old overlap where two cogs both replied to the
  same server message is gone.
- **DMs still work** for simple greeting / "about" replies only.
- **Slang replies** are now fixed/hardcoded; no AI-generated text ever appears.

## 4. How to verify

- Send `hello there` in a server → no reply.
- Send `!hi` in a server → no reply.
- Send a slur in a server → at most **one** reply, hardcoded.
- Watch the console → no `HTTP 4xx`, no Groq/OpenRouter calls.
- DM `hi` → short greeting; DM `what is 2+2` → silence.

See `README.md` and `TESTING.md` for the full feature list and test plan.
