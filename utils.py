import discord
from datetime import datetime, timezone
import math
from typing import Optional


def simple_embed(title: str, description: str, color: int = 0x5865F2) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=color)
    embed.set_footer(text="Emoney Power Levels")
    embed.timestamp = datetime.now(timezone.utc)
    return embed


def success_embed(title: str, description: str) -> discord.Embed:
    return simple_embed(title, description, color=0x2ECC71)


def warning_embed(title: str, description: str) -> discord.Embed:
    return simple_embed(title, description, color=0xF1C40F)


def error_embed(title: str, description: str) -> discord.Embed:
    return simple_embed(title, description, color=0xE74C3C)


def brand_embed(
    embed: discord.Embed,
    bot: discord.Client,
    guild: Optional[discord.Guild] = None,
    user: Optional[discord.abc.User] = None,
) -> discord.Embed:
    """Brand embeds like profile: user avatar as thumbnail, server icon as author.

    Falls back to server icon thumbnail if user is not provided.
    """
    guild_icon_url: Optional[str] = None
    bot_avatar_url: Optional[str] = None
    author_name: Optional[str] = None

    if guild and guild.icon:
        try:
            guild_icon_url = guild.icon.with_format("png").url  # type: ignore[attr-defined]
        except Exception:
            try:
                guild_icon_url = guild.icon.url  # type: ignore[attr-defined]
            except Exception:
                guild_icon_url = None
        author_name = guild.name

    if bot.user:
        try:
            bot_avatar_url = bot.user.display_avatar.url  # type: ignore[assignment]
        except Exception:
            bot_avatar_url = None

    try:
        # Prefer invoking user's avatar for thumbnail when provided
        if user is not None:
            try:
                embed.set_thumbnail(url=user.display_avatar.url)
            except Exception:
                if guild_icon_url:
                    embed.set_thumbnail(url=guild_icon_url)
        elif guild_icon_url:
            embed.set_thumbnail(url=guild_icon_url)
        if author_name and guild_icon_url:
            embed.set_author(name=author_name, icon_url=guild_icon_url)
        if bot_avatar_url:
            footer_text = embed.footer.text or "Emoney Power Levels"
            embed.set_footer(text=footer_text, icon_url=bot_avatar_url)
    except Exception:
        pass
    return embed


def render_progress_bar(current: int, maximum: int, length: int = 20, fill_char: str = "█", empty_char: str = "—") -> str:
    if maximum <= 0:
        maximum = 1
    current = max(0, min(current, maximum))
    filled = int(round((current / maximum) * length))
    return fill_char * filled + empty_char * (length - filled)


def format_level_progress(xp: int, level: int, bar_len: int = 20) -> str:
    """Return a one-line progress string toward the next level (increasing cost).

    Level cost grows linearly by 100 per level:
      L1 needs 100, L2 needs 200, L3 needs 300, ...
    """
    base_xp = total_xp_for_level(level)  # XP at start of current level
    need = xp_required_for_level(level + 1)
    progress = max(0, xp - base_xp)
    bar = render_progress_bar(progress, need, length=bar_len)
    return f"[{bar}] {progress}/{need} XP"


def xp_required_for_level(level: int) -> int:
    """XP required to advance from level-1 to level (level >= 1)."""
    if level <= 0:
        return 0
    return level * 100


def total_xp_for_level(level: int) -> int:
    """Total XP required to reach a given level (threshold to be at level L).

    Level 1: 100 XP
    Level 2: 100 + 200 = 300 XP  
    Level 3: 100 + 200 + 300 = 600 XP
    Level 4: 100 + 200 + 300 + 400 = 1000 XP
    etc.
    """
    if level <= 0:
        return 0
    return sum(i * 100 for i in range(1, level + 1))


def level_from_xp(xp: int) -> int:
    """Compute current level from XP using the increasing-cost model."""
    if xp <= 0:
        return 0
    
    # Find the highest level where total_xp_for_level(level) <= xp
    level = 0
    while total_xp_for_level(level + 1) <= xp:
        level += 1
    return level


