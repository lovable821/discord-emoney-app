from __future__ import annotations

import time
from typing import Dict, Optional

import discord
from discord.ext import commands
from utils import simple_embed, success_embed, brand_embed, format_level_progress, level_from_xp
from imagegen import render_level_up_banner


def calculate_power_level(xp: int) -> int:
    # Increasing-cost levels using utils.level_from_xp
    return level_from_xp(int(xp))


class Leveling(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._message_cooldown: Dict[int, int] = {}

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot or not member.guild:
            return
        # Pre-register the user profile with zeroed stats
        try:
            await self.bot.db.execute(
                """
                INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
                VALUES (%s, %s, 0, 0, 0, NULL)
                ON DUPLICATE KEY UPDATE user_id = user_id
                """,
                (member.guild.id, member.id),
            )
        except Exception:
            pass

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

        # Check if this is a success channel message (support multiple success channels)
        success_channels = await self.bot.db.fetchall(
            "SELECT channel_id FROM success_channels WHERE guild_id=%s",
            (message.guild.id,),
        )
        success_channel_ids = [int(row[0]) for row in success_channels]
        
        # Also check legacy single success channel from guild_settings and config
        db_row = await self.bot.db.fetchrow(
            "SELECT success_channel_id, power_roles_json FROM guild_settings WHERE guild_id=%s",
            (message.guild.id,),
        )
        if db_row and db_row[0]:
            success_channel_ids.append(int(db_row[0]))
        if self.bot.config.success_channel_id:
            success_channel_ids.append(self.bot.config.success_channel_id)
        
        in_success = message.channel.id in success_channel_ids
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
                # Try to build an image banner
                file = None
                try:
                    avatar_bytes = await message.author.display_avatar.read()
                    from PIL import Image
                    import io
                    avatar_img = Image.open(io.BytesIO(avatar_bytes))
                    # Read DB-configured level->role mapping first
                    role_map = {}
                    try:
                        row = await self.bot.db.fetchrow(
                            "SELECT power_roles_json FROM guild_settings WHERE guild_id=%s",
                            (message.guild.id,),
                        )
                        if row and row[0]:
                            import json
                            data = json.loads(row[0])
                            role_map = {int(k): int(v) for k, v in data.items()}
                    except Exception:
                        role_map = {}
                    
                    # Get badge levels from DB (sorted ascending)
                    try:
                        badge_levels = sorted([int(k) for k in role_map.keys()])
                    except Exception:
                        badge_levels = []
                    
                    # Build badges list dynamically based on DB levels
                    # Use available badge images, cycling through them if there are more levels than images
                    available_badge_images = [
                        "assets/badge/1.png",
                        "assets/badge/2.png",
                        "assets/badge/3.png",
                        "assets/badge/4.png",
                        "assets/badge/5.png",
                    ]
                    ordered_badge_images = []
                    for i in range(len(badge_levels)):
                        if i < len(available_badge_images):
                            ordered_badge_images.append(available_badge_images[i])
                        else:
                            # Cycle through available images if more levels than images
                            ordered_badge_images.append(available_badge_images[i % len(available_badge_images)])
                    member_role_ids = {r.id for r in message.author.roles}
                    badge_slots: list[Optional[str]] = []
                    unlocked_flags: list[bool] = []
                    for idx, lvl in enumerate(badge_levels):
                        img = ordered_badge_images[idx]
                        rid = role_map.get(lvl)
                        # Always include the image path; locked ones will be grayed by renderer
                        badge_slots.append(img)
                        if rid and rid in member_role_ids:
                            unlocked_flags.append(True)
                        else:
                            unlocked_flags.append(False)

                    banner = render_level_up_banner(
                        background_path="assets/logo.png",
                        username=message.author.display_name,
                        new_level=new_level,
                        avatar_image=avatar_img,
                        badge_slots=badge_slots,
                        unlocked_flags=unlocked_flags,
                    )
                    file = discord.File(banner, filename="logo.png")
                except Exception:
                    file = None

                # Resolve target channel: streak channel (DB override > .env) falling back to current channel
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

                if file:
                    # Send image and ping the user explicitly
                    await target_channel.send(content=f"{message.author.mention}", file=file)
                else:
                    # Fallback to plain embed
                    desc = f"🎉 {message.author.mention} reached power level {new_level}!"
                    embed = success_embed("Level Up", desc)
                    embed = brand_embed(embed, self.bot, message.guild, user=message.author)
                    await target_channel.send(embed=embed)
            except discord.Forbidden:
                pass

    async def _assign_roles(self, member: discord.Member, level: int) -> None:
        # Merge DB-configured power roles if present
        role_map = dict(self.bot.config.power_level_roles)
        try:
            row = await self.bot.db.fetchrow(
                "SELECT power_roles_json FROM guild_settings WHERE guild_id=%s",
                (member.guild.id,),
            )
            if row and row[0]:
                import json
                data = json.loads(row[0])
                for k, v in data.items():
                    role_map[int(k)] = int(v)
        except Exception:
            pass
        
        # Add default level-based roles if not configured
        if not role_map:
            # Default level-based roles (you can configure these in your .env file)
            role_map = {
                10: 0,  # Role X - Level 10
                15: 0,  # Role Y - Level 15  
                20: 0,  # Role Z - Level 20
            }
        
        # Determine which roles to grant and which to remove
        current_role_ids = {r.id for r in member.roles}
        roles_to_grant = [rid for lvl, rid in role_map.items() if level >= lvl and rid != 0]
        roles_to_remove = [rid for lvl, rid in role_map.items() if level < lvl and rid != 0 and rid in current_role_ids]
        
        # Remove roles that user no longer qualifies for
        if roles_to_remove:
            roles_to_remove_objects = [member.guild.get_role(rid) for rid in roles_to_remove]
            roles_to_remove_objects = [r for r in roles_to_remove_objects if r is not None]
            if roles_to_remove_objects:
                try:
                    await member.remove_roles(*roles_to_remove_objects, reason="Power level adjustment")
                except discord.Forbidden:
                    pass
        
        # Add roles that user now qualifies for
        roles_to_grant_objects = [member.guild.get_role(rid) for rid in roles_to_grant]
        roles_to_grant_objects = [r for r in roles_to_grant_objects if r is not None and r not in member.roles]
        if roles_to_grant_objects:
            try:
                await member.add_roles(*roles_to_grant_objects, reason="Power level rewards")
            except discord.Forbidden:
                pass


async def setup(bot: commands.Bot) -> None:
    if "Leveling" not in bot.cogs:
        await bot.add_cog(Leveling(bot))
    else:
        print("Leveling cog already loaded, skipping...")


