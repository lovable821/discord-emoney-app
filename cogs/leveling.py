from __future__ import annotations

import time
from typing import Dict

import discord
from discord.ext import commands


def calculate_power_level(xp: int) -> int:
    # Simple linear level: each 100 xp is a power level
    return int(xp // 100)


class Leveling(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._message_cooldown: Dict[int, int] = {}

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if not message.guild or message.author.bot:
            return

        now = int(time.time())
        last = self._message_cooldown.get(message.author.id, 0)
        cooldown = self.bot.config.message_xp_cooldown_seconds
        if now - last < cooldown:
            return
        self._message_cooldown[message.author.id] = now

        in_success = message.channel.id == self.bot.config.success_channel_id
        xp_gain = (
            self.bot.config.xp_per_message_in_success if in_success else self.bot.config.xp_per_message
        )

        await self.bot.db.execute(
            """
            INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE xp = xp + VALUES(xp), last_message_ts = VALUES(last_message_ts)
            """,
            (
                message.guild.id,
                message.author.id,
                xp_gain,
                0,
                0,
                now,
            ),
        )

        row = await self.bot.db.fetchrow(
            "SELECT xp, power_level FROM users WHERE guild_id=%s AND user_id=%s",
            (message.guild.id, message.author.id),
        )
        if not row:
            return
        xp, previous_level = int(row[0]), int(row[1])
        new_level = calculate_power_level(xp)
        if new_level > previous_level:
            await self.bot.db.execute(
                "UPDATE users SET power_level=%s WHERE guild_id=%s AND user_id=%s",
                (new_level, message.guild.id, message.author.id),
            )
            await self._assign_roles(message.author, new_level)
            try:
                await message.channel.send(
                    f"🎉 {message.author.mention} reached power level {new_level}!"
                )
            except discord.Forbidden:
                pass

    async def _assign_roles(self, member: discord.Member, level: int) -> None:
        role_map = self.bot.config.power_level_roles
        if not role_map:
            return
        to_grant = [rid for lvl, rid in role_map.items() if level >= lvl]
        if not to_grant:
            return
        roles = [member.guild.get_role(rid) for rid in to_grant]
        roles = [r for r in roles if r is not None]
        if roles:
            try:
                await member.add_roles(*roles, reason="Power level rewards")
            except discord.Forbidden:
                pass


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Leveling(bot))


