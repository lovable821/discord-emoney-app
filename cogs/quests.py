from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytz
from typing import Optional, Dict

import discord
from discord.ext import commands, tasks


class Quests(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.tz = pytz.timezone(self.bot.config.timezone)
        self.daily_reset_loop.start()
        self.weekly_reset_loop.start()
        self._voice_joined_at: Dict[int, datetime] = {}

    def cog_unload(self) -> None:
        self.daily_reset_loop.cancel()
        self.weekly_reset_loop.cancel()

    def now_local(self) -> datetime:
        return datetime.now(self.tz)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if not message.guild or message.author.bot:
            return
        if message.channel.id != self.bot.config.streak_channel_id:
            return
        today = self.now_local().date()
        # If not completed today yet, grant daily rewards and mark completed
        row = await self.bot.db.fetchrow(
            "SELECT completed FROM daily_progress WHERE guild_id=%s AND user_id=%s AND day_date=%s",
            (message.guild.id, message.author.id, today),
        )
        if not row or int(row[0]) == 0:
            await self.bot.db.execute(
                """
                INSERT INTO daily_progress (guild_id, user_id, day_date, completed, streak_count)
                VALUES (%s, %s, %s, 1, 1)
                ON DUPLICATE KEY UPDATE completed=1
                """,
                (message.guild.id, message.author.id, today),
            )
            # Grant XP and points once per day for completing the daily
            await self.bot.db.execute(
                """
                INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
                VALUES (%s, %s, %s, 0, %s, NULL)
                ON DUPLICATE KEY UPDATE xp = xp + VALUES(xp), points = points + VALUES(points)
                """,
                (
                    message.guild.id,
                    message.author.id,
                    self.bot.config.daily_quest_xp,
                    self.bot.config.points_per_daily,
                ),
            )
            try:
                await message.add_reaction("🔥")
            except discord.Forbidden:
                pass

    @tasks.loop(minutes=5)
    async def daily_reset_loop(self) -> None:
        # Check every 5 minutes if we've crossed midnight in TZ and apply streak logic once per day
        now = self.now_local()
        today = now.date()
        # For each user with yesterday entry, compute streak
        await self.bot.db.execute(
            """
            INSERT INTO daily_progress (guild_id, user_id, day_date, completed, streak_count)
            SELECT guild_id, user_id, %s as day_date, 0, 
                   CASE WHEN MAX(CASE WHEN day_date=%s AND completed=1 THEN 1 ELSE 0 END)=1 THEN
                        MAX(streak_count) + 1 ELSE 0 END
            FROM daily_progress
            WHERE day_date IN (%s, %s)
            GROUP BY guild_id, user_id
            ON DUPLICATE KEY UPDATE streak_count=VALUES(streak_count)
            """,
            (today, today - timedelta(days=1), today - timedelta(days=1), today),
        )

    @tasks.loop(minutes=10)
    async def weekly_reset_loop(self) -> None:
        # Determine current week start (Sunday 00:00 local)
        now = self.now_local()
        weekday = now.weekday()  # Monday=0 ... Sunday=6
        # Convert to Sunday as start
        days_since_sunday = (weekday + 1) % 7
        start_of_week = (now - timedelta(days=days_since_sunday)).replace(hour=0, minute=0, second=0, microsecond=0)
        # On first tick after new week start, clear completed flags
        await self.bot.db.execute(
            """
            UPDATE weekly_progress SET completed=0, joined_stage_seconds=0
            WHERE week_start < %s
            """,
            (start_of_week.date(),),
        )

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if member.bot or not member.guild:
            return
        now = self.now_local()

        was_in = before.channel is not None
        is_in = after.channel is not None

        # Track join time
        if not was_in and is_in:
            self._voice_joined_at[member.id] = now
            return

        # On leave or move to None, compute duration
        if was_in and not is_in:
            joined_at = self._voice_joined_at.pop(member.id, None)
            if not joined_at:
                return
            seconds = int((now - joined_at).total_seconds())
            # Update weekly progress for this user/week
            weekday = now.weekday()
            days_since_sunday = (weekday + 1) % 7
            start_of_week = (now - timedelta(days=days_since_sunday)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            await self.bot.db.execute(
                """
                INSERT INTO weekly_progress (guild_id, user_id, week_start, joined_stage_seconds, completed)
                VALUES (%s, %s, %s, %s, CASE WHEN %s >= 900 THEN 1 ELSE 0 END)
                ON DUPLICATE KEY UPDATE 
                    joined_stage_seconds = joined_stage_seconds + VALUES(joined_stage_seconds),
                    completed = CASE WHEN joined_stage_seconds + VALUES(joined_stage_seconds) >= 900 THEN 1 ELSE completed END
                """,
                (member.guild.id, member.id, start_of_week.date(), seconds, seconds),
            )

    @commands.command(name="profile")
    async def profile(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        member = member or ctx.author
        row = await self.bot.db.fetchrow(
            "SELECT xp, power_level, points FROM users WHERE guild_id=%s AND user_id=%s",
            (ctx.guild.id, member.id),
        )
        if not row:
            await ctx.send(f"{member.mention} has no data yet.")
            return
        xp, lvl, pts = int(row[0]), int(row[1]), int(row[2])
        await ctx.send(f"{member.display_name}: XP {xp}, Power {lvl}, Points {pts}")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Quests(bot))


