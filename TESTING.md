# Pixelbones Bot — Test Checklist

Manual test plan for verifying every feature works on a real Discord server
and in DMs. Work top to bottom; each item has a step and the expected result.

## 0. Before you start

- [ ] Bot is invited to a test server with **Administrator** (simplest) or at
      minimum: Manage Roles, Send Messages, Embed Links, Manage Server not
      required.
- [ ] **Server Members Intent** and **Message Content Intent** are ON in the
      Discord Developer Portal (Bot settings).
- [ ] `.env` contains only `DISCORD_TOKEN=...`; run `python main.py` and confirm:
  - [ ] Startup banner prints the `.env` path and a masked token.
  - [ ] No error about a missing token.
  - [ ] Log shows `Synced N slash command(s)`.
- [ ] Type `/` in a channel and confirm the full command list loads (29 commands).
- [ ] You have a second (non-admin) test account for permission tests, with DMs
      from the server enabled unless you specifically test "DMs off".

## 1. Regression: no AI, no `!`, no double replies

- [ ] Send plain text in a server: `hello there` → bot does **not** reply.
- [ ] Send `!hi` in a server → bot does **not** reply (the `!` prefix is gone).
- [ ] Send a message with only a serious slur (e.g. one in the slang list) in a
      server → bot replies **once** at most (no double reply from two cogs).
- [ ] Confirm the bot never says "my brain lagged", "AI's not connected", or
      anything AI-generated. All slang replies are fixed/hardcoded.
- [ ] Watch the console while testing: no `HTTP 4xx`, no Groq/OpenRouter calls.

## 2. DMs

- [ ] DM `hi` → receives a short greeting (random from the hello list).
- [ ] DM `hello`, `hey`, `sup`, `yo` → each gets a greeting.
- [ ] DM `about pixelbones` → receives the Pixelbones agency paragraph.
- [ ] DM `about bot` → receives the bot intro (slash-command wording).
- [ ] DM `who are you` → same bot intro.
- [ ] DM an unrelated message, e.g. `what is 2+2` → bot stays silent (no
      free-form chat anymore).
- [ ] Confirm the bot does not spam replies while you type plain sentences.

## 3. `/about`

- [ ] `/about` with no option → Pixelbones agency info.
- [ ] `/about topic: This bot` → bot intro mentioning `/about`, `/dashboard`.
- [ ] Works in both a server channel and a DM with the bot.
- [ ] `/games` → embed with "Free browser games by **PIXELBONES**" and a
      play.pixelbones.com link.
- [ ] `/editabout topic: Pixelbones text: <custom text>` as admin → confirmation;
      `/about` then shows the custom text.
- [ ] `/editabout` by a non-admin → denied.
- [ ] `/resetabout topic: Both` → both texts restored to the defaults.

## 4. bot_access (admin gate for everything else)

- [ ] `/grantadmin @user` as server admin → success message.
- [ ] `/grantadmin @user` again → "already has bot-admin access".
- [ ] `/grantadmin` targeting a bot → "Can't grant bot access to another bot".
- [ ] `/grantadmin` targeting another admin → "already a server admin".
- [ ] `/listadmins` as admin → shows the granted user(s).
- [ ] As the granted non-admin user, try a restricted command (e.g. `/penalize`):
      run it and confirm the *code-level* check passes (see note in Section 12).
- [ ] `/revokeadmin @user` → success; `/listadmins` no longer shows them.

## 5. artist dashboard

- [ ] Create a role named exactly `2D Artist` (and others like `Game Dev`) on
      the server first.
- [ ] `/artistregister @user role: 2D Artist` as admin → success; user gets the
      role and is added to the dashboard.
- [ ] Run `/artistregister` for a role name that does **not** exist → error
      "No role named ... found".
- [ ] `/dashboard` (no option) → your own dashboard embed (role, level, league,
      projects, progress bar, next division, feedback).
- [ ] `/dashboard @user` for a registered artist → their embed.
- [ ] `/dashboard` for a **non-registered** user → "Artist not registered".
- [ ] `/addproject @user count: 5` → success; `/dashboard` shows Projects = 5.
- [ ] `/addproject @user count: 0` (or negative) → "Count must be greater than zero".
- [ ] `/removeproject @user count: 3` → Projects drops to 2.
- [ ] `/removeproject @user count: 100` → never goes below 0.
- [ ] `/addproject` for a non-registered user → "not registered in the dashboard".
- [ ] `/leaderboard` → ranked list with medals; reflects project counts.
- [ ] `/artistreset @user` → projects reset to 0 (role kept).
- [ ] `/cancelregister @user` → removed from dashboard; `/dashboard` fails.
- [ ] Project counts crossing league thresholds (11, 51, 151, 351, 700) update
      the League and "Next Division" text correctly.

## 6. assets

- [ ] `/assetbrowse` → dropdown of categories (transparent, images, vectors,
      icons, sounds, videos, fonts, mockups, inspiration, 3d, qr, free software,
      game assets). Pick one → numbered link list.
- [ ] `/assetshowcase` → paginated showcase; Prev/Next buttons work and
      disable at the ends.
- [ ] `/assetadd` as admin → "Step 1" category dropdown → pick category →
      modal → paste a valid `https://...` URL → success.
- [ ] `/assetadd` with an invalid URL (e.g. `notaurl`) → validation error.
- [ ] `/assetadd` adding a duplicate URL → "already in ...".
- [ ] `/assetremove` as admin → modal → paste a URL that exists → removed.
- [ ] `/assetremove` with a URL that isn't stored → "was not found in any category".
- [ ] Non-admin running `/assetadd` / `/assetremove` → permission denied.

## 7. call_system

- [ ] `/setpenaltychannel` style admin setup not needed here; start with
      `/grantnotify` as admin → role picker → pick a role → success.
- [ ] `/listnotifyaccess` → shows the role(s).
- [ ] `/revokenotify` → pick the same role → removed.
- [ ] `/notify @user` → modal opens; submit a message → the user gets a DM.
- [ ] `/notify @role` → every non-bot member of that role gets a DM; summary embed
      shows Sent / Failed counts.
- [ ] `/notify` a user with DMs closed → counted under "Failed (DMs off)".
- [ ] Leave the message blank → default notice text is sent.
- [ ] Message containing `@everyone` → the mention is stripped from the DM.
- [ ] A member WITHOUT notify access runs `/notify` → "You don't have permission".
- [ ] A member WITH the granted role runs `/notify` → allowed.
- [ ] Confirm admins can always use `/notify`.

## 8. slang detection + penalties

- [ ] `/setpenaltychannel #channel` as admin → success + a "Penalty
      System Activated" post appears in that channel.
- [ ] Send a **severe/attack** message in a server, e.g. `you are an idiot`:
  - [ ] Bot replies once with a roast (or a Bangla comeback).
  - [ ] A penalty notice is posted: `@{you} penalized for ৳20`.
- [ ] Send a **self-negative** message, e.g. `I'm such an idiot`:
  - [ ] Bot replies with encouragement + the "keep it clean" line.
  - [ ] Penalty posted with reason "self-directed language".
- [ ] Send an **attack on the bot**, e.g. `you stupid bot`:
  - [ ] Roast reply.
- [ ] Send a **hypothetical**, e.g. `what does chutiya mean`:
  - [ ] Playful deflection reply; penalty still applied.
- [ ] Send a **mild curse**, e.g. `damn this` → penalty applied, but no reply.
- [ ] Send **two slang messages within 2 seconds** → the second is skipped
      (cooldown); wait 3s and it works again.
- [ ] Send a **clean** message → no reply, no penalty.
- [ ] Try a **Bangla/Hindi slang** word from the list (e.g. `harami`) → detected.
- [ ] Confirm `lewra` and `randi` are both detected on their own (comma fix).

## 9. slang commands

- [ ] `/penalize @user reason: spam` as admin → penalty posted for ৳20; user cannot be penalized if admin/owner/self.
- [ ] `/penalize @user reason: x amount: 500` → posts ৳500.
- [ ] `/penalize ... amount: 0` → "must be greater than 0".
- [ ] `/penalize ... amount: 99999` → "cannot exceed ৳10,000".
- [ ] `/penalize @admin` → "Administrators and the server owner cannot be penalized".
- [ ] `/penalize` yourself → "You cannot penalize yourself".
- [ ] `/grantpenaltyperm @user` → success; that user can then `/penalize`.
- [ ] A user **without** penalty permission runs `/penalize` → denied.
- [ ] `/revokepenaltyperm @user` → removed; `/penalize` denied again.
- [ ] `/penaltyshow` (no option) → your own total.
- [ ] `/penaltyshow @user` → that user's total.
- [ ] `/penaltyshow` **mentioning the bot** → everyone's totals, paginated
      (Prev/Next). *(The "everyone" view is triggered by passing the bot, not
      @everyone.)*
- [ ] `/clearpenalty @user` → clears one user.
- [ ] `/clearpenalty` **mentioning the bot** → clears everyone (**no undo** —
      test last, on a throwaway value).
- [ ] `/unsetpenaltychannel` → penalties still computed but no notice
      channel (falls back to the message channel).

## 10. Welcome messages

- [ ] Have a new account join the server.
- [ ] If a `#welcome` channel exists → randomized welcome message posted there.
- [ ] If no `#welcome`, falls back to `#general`, then to the first text channel.
- [ ] Bot itself joining / another bot joining → no welcome (bots ignored).

## 11. Permission gating (non-admin account)

- [ ] As a regular member: `/grantadmin`, `/penalize`, `/clearpenalty`,
      `/setpenaltychannel`, `/assetadd`, `/assetremove`,
      `/artistregister` are all denied with a clear message.
- [ ] Public commands still work for everyone: `/about`, `/dashboard`,
      `/leaderboard`, `/assetbrowse`, `/assetshowcase`, `/penaltyshow`.

## 12. Known quirks (not bugs, but test around them)

- [ ] **Bot-access users and hidden commands:** admin commands are declared
      with Discord's `default_permissions(administrator=True)`, so a granted
      non-admin may not *see* them in the `/` menu even though the code allows
      them. If you need granted users to see them, adjust under **Server
      Settings → Integrations → Pixelbones** and confirm the command runs.
- [ ] **`/penaltyshow` & `/clearpenalty` "everyone" mode** works by passing the
      **bot** as the user, despite the option text mentioning `@everyone`.
- [ ] **Message length limits:** messages under 3 or over 500 characters are
      checked by pattern only (no context classification), so they may be
      penalized without a contextual reply.
- [ ] **`/notify` to a large role** DMs every member (rate-limited, 10 at a time).
      Expect a few "Failed" entries for members with DMs off.
- [ ] **`data/` databases** persist real data (penalties, artists, memory of
      old chat). Use a test server / throwaway users before clearing anything.

## 13. Shutdown

- [ ] Stop with `Ctrl+C` → prints "Shutting down..." and exits cleanly.
- [ ] Restart → commands sync again, existing data (penalties, artists, assets)
      is still present.
