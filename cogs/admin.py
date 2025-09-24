from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Optional

import discord
from discord.ext import commands


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def is_admin(self, member: discord.Member) -> bool:
        return member.guild_permissions.manage_guild

    @commands.command(name="stageadd")
    async def stageadd(self, ctx: commands.Context, points: Optional[int] = 5) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send("You do not have permission.")
            return

        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send("Join a stage/voice channel to use this.")
            return

        channel = ctx.author.voice.channel
        members = [m for m in channel.members if not m.bot]
        if not members:
            await ctx.send("No members in channel.")
            return

        rows = tuple((ctx.guild.id, m.id, points, 0, 0, None) for m in members)
        await self.bot.db.executemany(
            """
            INSERT INTO users (guild_id, user_id, points, power_level, xp, last_message_ts)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE points = points + VALUES(points)
            """,
            rows,
        )

        names = ", ".join(m.display_name for m in members)
        await ctx.send(f"Added {points} points to: {names}")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Admin(bot))


