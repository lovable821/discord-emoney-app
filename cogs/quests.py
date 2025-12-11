from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytz
from typing import Optional, Dict

import discord
from discord.ext import commands, tasks
from utils import simple_embed, success_embed, warning_embed, brand_embed
from imagegen import render_quest_complete_banner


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
        
        today = self.now_local().date()
        user_key = f"{message.guild.id}_{message.author.id}_{today}"
        
        # Get current week start for weekly tracking
        now = self.now_local()
        weekday = now.weekday()
        days_since_sunday = (weekday + 1) % 7
        start_of_week = (now - timedelta(days=days_since_sunday)).replace(hour=0, minute=0, second=0, microsecond=0)
        weekly_key = f"{message.guild.id}_{message.author.id}_{start_of_week.date()}"
        
        # Check if this is a success channel message (support multiple success channels)
        success_channels = await self.bot.db.fetchall(
            "SELECT channel_id FROM success_channels WHERE guild_id=%s",
            (message.guild.id,),
        )
        success_channel_ids = [int(row[0]) for row in success_channels]
        
        # Also check legacy single success channel from guild_settings and config
        row_cfg = await self.bot.db.fetchrow(
            "SELECT success_channel_id FROM guild_settings WHERE guild_id=%s",
            (message.guild.id,),
        )
        if row_cfg and row_cfg[0]:
            success_channel_ids.append(int(row_cfg[0]))
        if self.bot.config.success_channel_id:
            success_channel_ids.append(self.bot.config.success_channel_id)
        
        is_success_channel = message.channel.id in success_channel_ids
        
        # Update daily message count in database
        await self.bot.db.execute(
            """
            INSERT INTO daily_progress (guild_id, user_id, day_date, message_count, success_count)
            VALUES (%s, %s, %s, 1, 0)
            ON DUPLICATE KEY UPDATE message_count = message_count + 1
            """,
            (message.guild.id, message.author.id, today)
        )
        
        # Update weekly message count in database
        await self.bot.db.execute(
            """
            INSERT INTO weekly_progress (guild_id, user_id, week_start, message_count, success_count)
            VALUES (%s, %s, %s, 1, 0)
            ON DUPLICATE KEY UPDATE message_count = message_count + 1
            """,
            (message.guild.id, message.author.id, start_of_week.date())
        )
        
        # Update success counts if in success channel
        if is_success_channel:
            # Update daily success count
            await self.bot.db.execute(
                """
                INSERT INTO daily_progress (guild_id, user_id, day_date, message_count, success_count)
                VALUES (%s, %s, %s, 0, 1)
                ON DUPLICATE KEY UPDATE success_count = success_count + 1
                """,
                (message.guild.id, message.author.id, today)
            )
            
            # Update weekly success count
            await self.bot.db.execute(
                """
                INSERT INTO weekly_progress (guild_id, user_id, week_start, message_count, success_count)
                VALUES (%s, %s, %s, 0, 1)
                ON DUPLICATE KEY UPDATE success_count = success_count + 1
                """,
                (message.guild.id, message.author.id, start_of_week.date())
            )
        
        # Check daily quests
        await self.check_daily_quests(message, today, user_key)
        
        # Check weekly quests
        await self.check_weekly_quests(message, today, user_key)

    async def check_daily_quests(self, message: discord.Message, today, user_key: str) -> None:
        """Check and complete daily quests.

        Requirements (separate):
        - At least 10 messages today (any channel) - fires once
        - At least 1 message today in the configured success channel - fires once
        """
        guild_id = message.guild.id
        user_id = message.author.id
        
        # Check if user has already completed daily quests today
        row = await self.bot.db.fetchrow(
            "SELECT messages_completed, success_completed FROM daily_progress WHERE guild_id=%s AND user_id=%s AND day_date=%s",
            (guild_id, user_id, today),
        )
        
        # Initialize user progress if not exists
        if not row:
            await self.bot.db.execute(
                """
                INSERT INTO daily_progress (guild_id, user_id, day_date, completed, streak_count, messages_completed, success_completed)
                VALUES (%s, %s, %s, 0, 0, 0, 0)
                ON DUPLICATE KEY UPDATE user_id = user_id
                """,
                (guild_id, user_id, today)
            )
            # Re-fetch after insert
            row = await self.bot.db.fetchrow(
                "SELECT messages_completed, success_completed FROM daily_progress WHERE guild_id=%s AND user_id=%s AND day_date=%s",
                (guild_id, user_id, today),
            )
        
        messages_completed = int(row[0]) if row and row[0] else 0
        success_completed = int(row[1]) if row and row[1] else 0
        
        # Get current counts from database
        count_row = await self.bot.db.fetchrow(
            "SELECT message_count, success_count FROM daily_progress WHERE guild_id=%s AND user_id=%s AND day_date=%s",
            (guild_id, user_id, today)
        )
        message_count_today = int(count_row[0]) if count_row and count_row[0] else 0
        success_count_today = int(count_row[1]) if count_row and count_row[1] else 0

        # Check 10 messages quest (idempotent, only fire when we flip 0 -> 1)
        if not messages_completed and message_count_today >= 10:
            updated = await self.bot.db.execute_with_rowcount(
                "UPDATE daily_progress SET messages_completed=1 WHERE guild_id=%s AND user_id=%s AND day_date=%s AND messages_completed=0",
                (guild_id, user_id, today),
            )
            if updated == 1:
                await self.complete_daily_quest(message, "messages", 15)

        # Check 1 success post quest (idempotent)
        if not success_completed and success_count_today >= 1:
            updated = await self.bot.db.execute_with_rowcount(
                "UPDATE daily_progress SET success_completed=1 WHERE guild_id=%s AND user_id=%s AND day_date=%s AND success_completed=0",
                (guild_id, user_id, today),
            )
            if updated == 1:
                await self.complete_daily_quest(message, "success", 10)

    async def check_weekly_quests(self, message: discord.Message, today, user_key: str) -> None:
        """Check and complete weekly quests.
        
        Requirements (separate):
        - At least 100 messages this week - fires once
        - At least 10 success posts this week - fires once
        """
        guild_id = message.guild.id
        user_id = message.author.id
        
        # Get current week start
        now = self.now_local()
        weekday = now.weekday()
        days_since_sunday = (weekday + 1) % 7
        start_of_week = (now - timedelta(days=days_since_sunday)).replace(hour=0, minute=0, second=0, microsecond=0)
        
        # Check if user has already completed weekly quests this week
        row = await self.bot.db.fetchrow(
            "SELECT messages_completed, success_completed FROM weekly_progress WHERE guild_id=%s AND user_id=%s AND week_start=%s",
            (guild_id, user_id, start_of_week.date()),
        )
        
        # Initialize user weekly progress if not exists
        if not row:
            await self.bot.db.execute(
                """
                INSERT INTO weekly_progress (guild_id, user_id, week_start, joined_stage_seconds, completed, messages_completed, success_completed)
                VALUES (%s, %s, %s, 0, 0, 0, 0)
                ON DUPLICATE KEY UPDATE user_id = user_id
                """,
                (guild_id, user_id, start_of_week.date())
            )
            # Re-fetch after insert
            row = await self.bot.db.fetchrow(
                "SELECT messages_completed, success_completed FROM weekly_progress WHERE guild_id=%s AND user_id=%s AND week_start=%s",
                (guild_id, user_id, start_of_week.date()),
            )
        
        messages_completed = int(row[0]) if row and row[0] else 0
        success_completed = int(row[1]) if row and row[1] else 0
        
        # Get weekly counts from database
        weekly_count_row = await self.bot.db.fetchrow(
            "SELECT message_count, success_count FROM weekly_progress WHERE guild_id=%s AND user_id=%s AND week_start=%s",
            (guild_id, user_id, start_of_week.date())
        )
        weekly_messages = int(weekly_count_row[0]) if weekly_count_row and weekly_count_row[0] else 0
        weekly_success = int(weekly_count_row[1]) if weekly_count_row and weekly_count_row[1] else 0
        
        # Check 100 messages quest (idempotent)
        if not messages_completed and weekly_messages >= 100:
            updated = await self.bot.db.execute_with_rowcount(
                "UPDATE weekly_progress SET messages_completed=1 WHERE guild_id=%s AND user_id=%s AND week_start=%s AND messages_completed=0",
                (guild_id, user_id, start_of_week.date()),
            )
            if updated == 1:
                await self.complete_weekly_quest(message, "messages", 50)

        # Check 10 success posts quest (idempotent)
        if not success_completed and weekly_success >= 10:
            updated = await self.bot.db.execute_with_rowcount(
                "UPDATE weekly_progress SET success_completed=1 WHERE guild_id=%s AND user_id=%s AND week_start=%s AND success_completed=0",
                (guild_id, user_id, start_of_week.date()),
            )
            if updated == 1:
                await self.complete_weekly_quest(message, "success", 50)

    async def complete_daily_quest(self, message: discord.Message, quest_type: str, xp_reward: int) -> None:
        """Complete a daily quest and send hype message."""
        # Grant XP
        await self.bot.db.execute(
            """
            INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
            VALUES (%s, %s, %s, 0, 0, NULL)
            ON DUPLICATE KEY UPDATE xp = xp + VALUES(xp)
            """,
            (message.guild.id, message.author.id, xp_reward),
        )
        
        # Send super HYPE message
        if quest_type == "messages":
            quest_name = "Send 10 Messages"
            hype_messages = [
                f"🏆 **{message.author.mention} JUST COMPLETED THE 10 MESSAGES DAILY QUEST!** 🏆",
                f"💎 **ABSOLUTE LEGEND!** {message.author.mention} is a messaging machine! 💎",
                f"👑 **MASTERCLASS!** {message.author.mention} just dominated the message quest! 👑",
                f"🌟 **PHENOMENAL!** {message.author.mention} is unstoppable! 10 messages crushed! 🌟",
                f"🔥 **UNSTOPPABLE!** {message.author.mention} just achieved messaging greatness! 🔥"
            ]
        elif quest_type == "success":
            quest_name = "Post 1 Success"
            hype_messages = [
                f"🏆 **{message.author.mention} JUST COMPLETED THE SUCCESS POST DAILY QUEST!** 🏆",
                f"💎 **ABSOLUTE LEGEND!** {message.author.mention} is a success posting machine! 💎",
                f"👑 **MASTERCLASS!** {message.author.mention} just dominated the success quest! 👑",
                f"🌟 **PHENOMENAL!** {message.author.mention} is unstoppable! Success quest crushed! 🌟",
                f"🔥 **UNSTOPPABLE!** {message.author.mention} just achieved success greatness! 🔥"
            ]
        else:
            quest_name = "Daily Quest"
            hype_messages = [
                f"🔥 **{message.author.mention} JUST COMPLETED A DAILY QUEST!** 🔥",
                f"💥 **BOOM!** {message.author.mention} is on FIRE! Quest completed! 💥",
                f"🚀 **LEGENDARY!** {message.author.mention} just crushed the quest! 🚀",
                f"⚡ **INCREDIBLE!** {message.author.mention} is unstoppable! Quest done! ⚡",
                f"🎯 **PERFECT!** {message.author.mention} just nailed the quest! 🎯"
            ]
        
        import random
        hype_message = random.choice(hype_messages)
        
        # Try to render an image banner (send image only, no embeds)
        file = None
        try:
            # Fetch avatar
            avatar_bytes = await message.author.display_avatar.read()
            from PIL import Image
            import io
            avatar_img = Image.open(io.BytesIO(avatar_bytes))
            # Get success count from database for pill display
            today_local = self.now_local().date()
            success_row = await self.bot.db.fetchrow(
                "SELECT success_count FROM daily_progress WHERE guild_id=%s AND user_id=%s AND day_date=%s",
                (message.guild.id, message.author.id, today_local)
            )
            success_count_today = int(success_row[0]) if success_row and success_row[0] else 0
            banner = render_quest_complete_banner(
                background_path="assets/@1.png",
                username=message.author.display_name,
                quest_type="daily",
                quest_text=f"Daily: {quest_name}",
                rewards_text=f"+{xp_reward} XP",
                avatar_image=avatar_img,
                success_count=success_count_today,
            )
            file = discord.File(banner, filename="@1.png")
        except Exception as e:
            print("[DAILY QUEST IMAGE ERROR]", e)

        # Send to streak channel if configured; fallback to current channel
        target_channel = None
        try:
            cfg_row = await self.bot.db.fetchrow(
                "SELECT streak_channel_id FROM guild_settings WHERE guild_id=%s",
                (message.guild.id,),
            )
            streak_override = int(cfg_row[0]) if cfg_row and cfg_row[0] else None
            target_channel = message.guild.get_channel(
                streak_override or self.bot.config.streak_channel_id
            )
        except Exception:
            target_channel = None
        if target_channel is None:
            target_channel = message.channel

        try:
            if file:
                await target_channel.send(content=f"{message.author.mention} daily quest completed!", file=file)
            else:
                await target_channel.send(f"{message.author.mention}\nDaily quest completed! (image unavailable)")
        except discord.Forbidden:
            pass

    async def complete_weekly_quest(self, message: discord.Message, quest_type: str, xp_reward: int) -> None:
        """Complete a weekly quest and send hype message."""
        # Grant XP
        await self.bot.db.execute(
            """
            INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
            VALUES (%s, %s, %s, 0, 0, NULL)
            ON DUPLICATE KEY UPDATE xp = xp + VALUES(xp)
            """,
            (message.guild.id, message.author.id, xp_reward),
        )
        
        # Send super HYPE message
        if quest_type == "messages":
            quest_name = "Send 100 Messages"
            hype_messages = [
                f"👑 **{message.author.mention} JUST COMPLETED THE 100 MESSAGES WEEKLY QUEST!** 👑",
                f"💎 **LEGENDARY ACHIEVEMENT!** {message.author.mention} is a messaging GOD! 💎",
                f"🏆 **MASTERCLASS PERFORMANCE!** {message.author.mention} just dominated 100 messages! 🏆",
                f"🌟 **PHENOMENAL MASTERY!** {message.author.mention} achieved messaging perfection! 🌟",
                f"🔥 **UNSTOPPABLE LEGEND!** {message.author.mention} is on another dimension! 🔥"
            ]
        elif quest_type == "success":
            quest_name = "Post 10 Success Posts"
            hype_messages = [
                f"👑 **{message.author.mention} JUST COMPLETED THE 10 SUCCESS POSTS WEEKLY QUEST!** 👑",
                f"💎 **LEGENDARY ACHIEVEMENT!** {message.author.mention} is a success posting GOD! 💎",
                f"🏆 **MASTERCLASS PERFORMANCE!** {message.author.mention} just dominated 10 success posts! 🏆",
                f"🌟 **PHENOMENAL MASTERY!** {message.author.mention} achieved success perfection! 🌟",
                f"🔥 **UNSTOPPABLE LEGEND!** {message.author.mention} is on another dimension! 🔥"
            ]
        else:
            quest_name = "Weekly Quest"
            hype_messages = [
                f"🏆 **{message.author.mention} JUST COMPLETED A WEEKLY QUEST!** 🏆",
                f"👑 **ABSOLUTE LEGEND!** {message.author.mention} just dominated the quest! 👑",
                f"💎 **MASTERCLASS!** {message.author.mention} is a quest completion machine! 💎",
                f"🌟 **PHENOMENAL!** {message.author.mention} just achieved quest greatness! 🌟",
                f"🔥 **UNSTOPPABLE!** {message.author.mention} is on another level! Quest done! 🔥"
            ]
        
        import random
        hype_message = random.choice(hype_messages)
        
        # Try to render an image banner for weekly as well (image only)
        file = None
        try:
            avatar_bytes = await message.author.display_avatar.read()
            from PIL import Image
            import io
            avatar_img = Image.open(io.BytesIO(avatar_bytes))
            from imagegen import render_quest_complete_banner
            banner = render_quest_complete_banner(
                background_path="assets/@1.png",
                username=message.author.display_name,
                quest_type="weekly",
                quest_text=f"Weekly: {quest_name}",
                rewards_text=f"+{xp_reward} XP",
                avatar_image=avatar_img,
                success_count=None,
            )
            file = discord.File(banner, filename="@1.png")
        except Exception:
            pass

        # Send to streak channel if configured; fallback to current channel
        target_channel = None
        try:
            cfg_row = await self.bot.db.fetchrow(
                "SELECT streak_channel_id FROM guild_settings WHERE guild_id=%s",
                (message.guild.id,),
            )
            streak_override = int(cfg_row[0]) if cfg_row and cfg_row[0] else None
            target_channel = message.guild.get_channel(
                streak_override or self.bot.config.streak_channel_id
            )
        except Exception:
            target_channel = None
        if target_channel is None:
            target_channel = message.channel

        try:
            if file:
                await target_channel.send(content=f"{message.author.mention} weekly quest completed!", file=file)
            else:
                await target_channel.send(f"{message.author.mention}\nWeekly quest completed! (image unavailable)")
        except discord.Forbidden:
            pass


    @tasks.loop(minutes=5)
    async def daily_reset_loop(self) -> None:
        # Only ensure a new daily row exists per user if referenced elsewhere; no streak logic or FOMO messages.
        now = self.now_local()
        today = now.date()
        # Create placeholder rows for any users who had entries yesterday to avoid first-message race, but do not mutate streaks
        yesterday = today - timedelta(days=1)
        await self.bot.db.execute(
            """
            INSERT INTO daily_progress (guild_id, user_id, day_date, completed, streak_count, messages_completed, success_completed)
            SELECT guild_id, user_id, %s as day_date, 0, streak_count, 0, 0
            FROM daily_progress
            WHERE day_date = %s
            ON DUPLICATE KEY UPDATE day_date=VALUES(day_date)
            """,
            (today, yesterday),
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
        
        # Weekly tracking is now handled by database, no need to clear memory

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


    # Removed !quests command - only /quest slash command remains


    # @commands.command(name="profile")
    # async def profile(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
    #     member = member or ctx.author
    #     row = await self.bot.db.fetchrow(
    #         "SELECT xp, power_level, points FROM users WHERE guild_id=%s AND user_id=%s",
    #         (ctx.guild.id, member.id),
    #     )
    #     if not row:
    #         await ctx.send(embed=simple_embed("Profile", f"{member.mention} has no data yet."))
    #         return
    #     xp, lvl, pts = int(row[0]), int(row[1]), int(row[2])
    #     from utils import format_level_progress
    #     prog = format_level_progress(xp, lvl)
        
    #     # Generate profile image
    #     profile_image = await self.profile_generator.generate_profile_image(
    #         member, xp, lvl, pts, prog
    #     )
        
    #     if profile_image:
    #         # Send the generated image
    #         embed = simple_embed("Profile", f"{member.display_name}'s Profile")
    #         embed = brand_embed(embed, self.bot, ctx.guild, user=member)
    #         embed.set_image(url=f"attachment://{profile_image.filename}")
    #         await ctx.send(embed=embed, file=profile_image)
    #     else:
    #         # Fallback to text embed if image generation fails
    #         embed = simple_embed(
    #             "Profile",
    #             f"{member.display_name}:\nXP: {xp}\nPower: {lvl}\nPoints: {pts}\nProgress: {prog}",
    #         )
    #         embed = brand_embed(embed, self.bot, ctx.guild, user=member)
    #         try:
    #             embed.set_thumbnail(url=member.display_avatar.url)
    #             embed.set_image(url=discord.Embed.Empty)
    #         except Exception:
    #             pass
    #         await ctx.send(embed=embed)


async def setup(bot: commands.Bot) -> None:
    if "Quests" not in bot.cogs:
        await bot.add_cog(Quests(bot))
    else:
        print("Quests cog already loaded, skipping...")


