"""
Helper functions/constants for the artist dashboard feature.
Ported from artist_bot/helpers.py.
"""

import discord

# --- Role validation ---

ARTIST_ROLES = {"2D Artist", "3D Artist"}
ALL_ROLES = {"2D Artist", "3D Artist", "Video Editor",
             "UI/UX Designer", "Web Dev", "Game Dev"}

ROLE_EMOJIS = {
    "2D Artist":      "🎨",
    "3D Artist":      "🧱",
    "Video Editor":   "🎬",
    "UI/UX Designer": "🖥️",
    "Web Dev":        "🌐",
    "Game Dev":       "🎮",
}

BRAND_COLOR = discord.Color.from_rgb(240, 78, 35)

# --- Leagues (min projects, emoji, name) ---

LEAGUES = [
    (700,  "🐉", "Dragon"),
    (351,  "🧠", "Mastermind"),
    (151,  "🎯", "Creative Force"),
    (51,   "🛠️", "Studio Division"),
    (11,   "🚀", "Rising Division"),
    (0,    "🌱", "Initiate Division"),
]

LEAGUE_FEEDBACK = {
    "Dragon":           "🔥 700+ projects and counting — you're basically a legend. The creative forest bows to your pixel power!",
    "Mastermind":       "🧠 Sharp as a fox's fang! {projects} projects and a brain that's always scheming. Keep outsmarting the competition!",
    "Creative Force":   "🎯 Zoom zoom! {projects} projects — you're blasting through the creative cosmos. Fox-approved momentum!",
    "Studio Division":  "🛠️ Steady paws, {role}. {projects} projects show you're crafting greatness one pixel at a time. Let's level up!",
    "Rising Division":  "🚀 You're on the rise, {role}! {projects} projects — the forest is watching your glow-up. Keep moving!",
    "Initiate Division": "🌱 A fresh sprout! {projects} projects so far — the creative forest is yours to explore. Let's make some magic!",
}


def get_level(projects: int) -> int:
    return projects // 10


def get_progress_bar(projects: int) -> str:
    for i, (threshold, _, _) in enumerate(LEAGUES):
        if projects >= threshold:
            if i == 0:
                return "🟧" * 10 + " MAX"
            next_threshold = LEAGUES[i - 1][0]
            span = next_threshold - threshold
            done = projects - threshold
            filled = max(0, min(10, round(10 * done / span)))
            return "🟧" * filled + "⬛" * (10 - filled) + f" {projects}/{next_threshold}"
    return "⬛" * 10 + " 0/11"


def get_league(projects: int) -> tuple:
    for threshold, emoji, name in LEAGUES:
        if projects >= threshold:
            return emoji, name
    return "🌱", "Initiate Division"


def get_next_rank(projects: int) -> str:
    for i, (threshold, emoji, name) in enumerate(LEAGUES):
        if projects >= threshold:
            if i == 0:
                return "🐉 You've reached the highest division!"
            next_threshold, next_emoji, next_name = LEAGUES[i - 1]
            needed = next_threshold - projects
            return f"{projects}/{next_threshold} — **{needed} more** for {next_emoji} {next_name}"
    return ""


def get_feedback(role: str, projects: int) -> str:
    _, name = get_league(projects)
    template = LEAGUE_FEEDBACK.get(name, "")
    return template.format(role=role, projects=projects)


def build_dashboard_embed(row: tuple, member: discord.Member) -> discord.Embed:
    role, projects = row
    level = get_level(projects)
    emoji, league = get_league(projects)
    feedback = get_feedback(role, projects)
    role_emoji = ROLE_EMOJIS.get(role, "")
    next_rank = get_next_rank(projects)

    embed = discord.Embed(
        title=f"{member.display_name}'s Dashboard",
        color=BRAND_COLOR
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="Role",
                    value=f"{role_emoji} {role}",     inline=True)
    embed.add_field(name="Level",
                    value=f"⭐ {level}",               inline=True)
    embed.add_field(name="League",
                    value=f"{emoji} {league}",        inline=True)
    embed.add_field(name="Projects",
                    value=f"📁 {projects}",           inline=True)
    embed.add_field(name="Division Progress",
                    value=get_progress_bar(projects), inline=False)
    embed.add_field(name="Next Division", value=next_rank,
                    inline=False)
    embed.add_field(name="🦊 Feedback",   value=feedback,
                    inline=False)
    embed.set_footer(text="Pixelbones Bot")

    return embed


def build_leaderboard_embed(rows: list, guild: discord.Guild) -> discord.Embed:
    embed = discord.Embed(
        title="🏆 Pixelbones Leaderboard",
        color=BRAND_COLOR
    )

    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = []

    for rank, (user_id, projects, role) in enumerate(rows, start=1):
        member = guild.get_member(user_id)
        name = member.display_name if member else f"User {user_id}"
        role_emoji = ROLE_EMOJIS.get(role, "❓")
        medal = medals.get(rank, f"`{rank}.`")
        lines.append(f"{medal} {role_emoji} **{name}** — {projects} projects")

    embed.description = "\n".join(lines)
    embed.set_footer(text="Pixelbones Bot")
    return embed


def has_role(member: discord.Member, allowed: set) -> bool:
    return any(r.name in allowed for r in member.roles)
