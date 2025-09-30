from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Optional

import discord
from discord.ext import commands
from utils import simple_embed, success_embed, warning_embed, error_embed, brand_embed


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def is_admin(self, member: discord.Member) -> bool:
        return member.guild_permissions.manage_guild

    async def _get_dashboard_channel(self, guild: discord.Guild) -> Optional[discord.TextChannel]:
        row = await self.bot.db.fetchrow(
            "SELECT dashboard_channel_id FROM guild_settings WHERE guild_id=%s",
            (guild.id,),
        )
        if not row or not row[0]:
            return None
        channel_id = int(row[0])
        return guild.get_channel(channel_id)  # type: ignore

    @commands.group(name="dashboard", invoke_without_command=True)
    async def dashboard(self, ctx: commands.Context) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        channel = await self._get_dashboard_channel(ctx.guild)
        if channel:
            embed = simple_embed("Dashboard", f"Current channel: {channel.mention}")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
        else:
            embed = warning_embed("Dashboard", "No dashboard channel set.")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)

    @dashboard.command(name="set")
    async def dashboard_set(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        channel = channel or ctx.channel
        await self.bot.db.execute(
            """
            INSERT INTO guild_settings (guild_id, dashboard_channel_id, dashboard_message_id)
            VALUES (%s, %s, NULL)
            ON DUPLICATE KEY UPDATE dashboard_channel_id=VALUES(dashboard_channel_id)
            """,
            (ctx.guild.id, channel.id),
        )
        embed = success_embed("Dashboard", f"Dashboard channel set to {channel.mention}")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @commands.group(name="settings", invoke_without_command=True)
    async def settings(self, ctx: commands.Context) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        row = await self.bot.db.fetchrow(
            "SELECT success_channel_id, streak_channel_id FROM guild_settings WHERE guild_id=%s",
            (ctx.guild.id,),
        )
        success = ctx.guild.get_channel(int(row[0])) if row and row[0] else None  # type: ignore[arg-type]
        streak = ctx.guild.get_channel(int(row[1])) if row and row[1] else None  # type: ignore[arg-type]
        desc = f"Success channel: {getattr(success, 'mention', 'not set')}\nStreak channel: {getattr(streak, 'mention', 'not set')}"
        embed = simple_embed("Settings", desc)
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @settings.command(name="success")
    async def settings_success(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        channel = channel or ctx.channel
        await self.bot.db.execute(
            """
            INSERT INTO guild_settings (guild_id, success_channel_id)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE success_channel_id=VALUES(success_channel_id)
            """,
            (ctx.guild.id, channel.id),
        )
        embed = success_embed("Settings", f"Success channel set to {channel.mention}")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @settings.command(name="streak")
    async def settings_streak(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        channel = channel or ctx.channel
        await self.bot.db.execute(
            """
            INSERT INTO guild_settings (guild_id, streak_channel_id)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE streak_channel_id=VALUES(streak_channel_id)
            """,
            (ctx.guild.id, channel.id),
        )
        embed = success_embed("Settings", f"Streak channel set to {channel.mention}")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @commands.group(name="powerroles", invoke_without_command=True)
    async def powerroles(self, ctx: commands.Context) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        row = await self.bot.db.fetchrow(
            "SELECT power_roles_json FROM guild_settings WHERE guild_id=%s",
            (ctx.guild.id,),
        )
        mapping = row[0] if row and row[0] else "{}"
        # Build a human-readable list using role mentions
        try:
            import json
            data = json.loads(mapping) if mapping else {}
        except Exception:
            data = {}
        if isinstance(data, dict) and data:
            try:
                sorted_items = sorted(((int(k), v) for k, v in data.items()), key=lambda kv: kv[0])
            except Exception:
                sorted_items = list(data.items())
            lines = []
            for lvl, rid in sorted_items:
                try:
                    role_id = int(rid)
                except Exception:
                    role_id = None
                role = ctx.guild.get_role(role_id) if role_id else None
                mention = role.mention if role else (f"<@&{rid}>" if rid else "(missing)")
                lines.append(f"Level {lvl}: {mention}")
            pretty = "\n".join(lines)
        else:
            pretty = "(no mappings)"
        embed = simple_embed("Power Roles", f"Current mapping:\n{pretty}\n\nRaw JSON:\n```json\n{mapping}\n```")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @powerroles.command(name="set")
    async def powerroles_set(self, ctx: commands.Context, level: int, role: discord.Role) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        # Fetch, modify, save JSON
        row = await self.bot.db.fetchrow(
            "SELECT power_roles_json FROM guild_settings WHERE guild_id=%s",
            (ctx.guild.id,),
        )
        import json
        data = {}
        if row and row[0]:
            try:
                data = json.loads(row[0])
            except Exception:
                data = {}
        data[str(level)] = role.id
        await self.bot.db.execute(
            """
            INSERT INTO guild_settings (guild_id, power_roles_json)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE power_roles_json=VALUES(power_roles_json)
            """,
            (ctx.guild.id, json.dumps(data)),
        )
        embed = success_embed("Power Roles", f"Mapped level {level} -> {role.mention}")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @powerroles.command(name="clear")
    async def powerroles_clear(self, ctx: commands.Context, level: int) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        row = await self.bot.db.fetchrow(
            "SELECT power_roles_json FROM guild_settings WHERE guild_id=%s",
            (ctx.guild.id,),
        )
        import json
        data = {}
        if row and row[0]:
            try:
                data = json.loads(row[0])
            except Exception:
                data = {}
        if str(level) in data:
            del data[str(level)]
        await self.bot.db.execute(
            """
            INSERT INTO guild_settings (guild_id, power_roles_json)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE power_roles_json=VALUES(power_roles_json)
            """,
            (ctx.guild.id, json.dumps(data)),
        )
        embed = success_embed("Power Roles", f"Removed mapping for level {level}")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @dashboard.command(name="post")
    async def dashboard_post(self, ctx: commands.Context) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        channel = await self._get_dashboard_channel(ctx.guild)
        if not channel:
            await ctx.send(embed=warning_embed("Dashboard", "Set a dashboard channel first."))
            return
        # Build initial message; content will be updated by Quests/Leveling loop
        init_embed = simple_embed("Server Dashboard", "Initializing...")
        init_embed = brand_embed(init_embed, self.bot, ctx.guild)
        msg = await channel.send(embed=init_embed)
        await self.bot.db.execute(
            """
            INSERT INTO guild_settings (guild_id, dashboard_channel_id, dashboard_message_id)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE dashboard_message_id=VALUES(dashboard_message_id), dashboard_channel_id=VALUES(dashboard_channel_id)
            """,
            (ctx.guild.id, channel.id, msg.id),
        )
        # Trigger an immediate refresh so admins see results right away
        try:
            cog = self.bot.get_cog("Quests")
            if cog and hasattr(cog, "refresh_dashboard"):
                await getattr(cog, "refresh_dashboard")(ctx.guild)
        except Exception:
            pass

        embed = success_embed("Dashboard", "Dashboard message created.")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @commands.command(name="chat")
    async def chat(self, ctx: commands.Context, *, topic: str = "Chat") -> None:
        """Create a private chat thread and ensure participants can send messages."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission to use this command."))
            return
        try:
            parent = ctx.channel
            thread = await parent.create_thread(name=f"{ctx.author.display_name} — {topic}", type=discord.ChannelType.private_thread)
            await thread.add_user(ctx.author)
            try:
                await thread.set_permissions(
                    ctx.author,
                    overwrite=discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=True),
                )
            except Exception:
                pass
            # Ensure the user has parent "Send Messages in Threads" perm (required by Discord)
            try:
                perms = parent.permissions_for(ctx.author)
                if hasattr(perms, "send_messages_in_threads") and not perms.send_messages_in_threads:
                    await parent.set_permissions(ctx.author, overwrite=discord.PermissionOverwrite(send_messages_in_threads=True))
            except Exception:
                pass
            await thread.send(embed=brand_embed(simple_embed("Chat Opened", "Feel free to type here!"), self.bot, ctx.guild, user=ctx.author))
            await thread.send("Invited user can now type. Use `!chatadd @user` to invite others.")
        except Exception as e:
            embed = error_embed("Chat", f"Couldn't create thread: {e}")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)

    @commands.command(name="chatadd")
    async def chat_add(self, ctx: commands.Context, member: discord.Member) -> None:
        """Invite a member to the current private thread."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission to use this command."))
            return
        if not isinstance(ctx.channel, discord.Thread):
            embed = warning_embed("Chat", "Run this inside a thread.")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            return
        thread: discord.Thread = ctx.channel
        if thread.type != discord.ChannelType.private_thread:
            embed = warning_embed("Chat", "This thread is not private; no invite needed.")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            return
        try:
            await thread.add_user(member)
            try:
                await thread.set_permissions(
                    member,
                    overwrite=discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=True),
                )
            except Exception:
                pass
            await ctx.send(embed=brand_embed(success_embed("Chat", f"Invited {member.mention} to this thread."), self.bot, ctx.guild, user=ctx.author))
        except Exception as e:
            await ctx.send(embed=brand_embed(error_embed("Chat", f"Failed to add user: {e}"), self.bot, ctx.guild, user=ctx.author))

    @commands.command(name="sync")
    async def sync(self, ctx: commands.Context) -> None:
        """Sync slash commands with Discord."""
        if not self._is_admin(ctx.author):
            await ctx.send("You don't have permission to use this command.")
            return
        
        try:
            synced = await self.bot.tree.sync()
            await ctx.send(f"Synced {len(synced)} slash commands.")
        except Exception as e:
            await ctx.send(f"Failed to sync commands: {e}")

    @commands.command(name="stageadd")
    async def stageadd(self, ctx: commands.Context, points: Optional[int] = 5) -> None:
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            embed = error_embed("Permission Denied", "You do not have permission.")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            return

        if not ctx.author.voice or not ctx.author.voice.channel:
            embed = warning_embed("Not In Channel", "Join a stage/voice channel to use this.")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            return

        channel = ctx.author.voice.channel
        members = [m for m in channel.members if not m.bot]
        if not members:
            embed = warning_embed("No Members", "No members in channel.")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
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
        embed = success_embed("Points Added", f"+{points} points to: {names}")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @commands.group(name="level", invoke_without_command=True)
    async def level_management(self, ctx: commands.Context) -> None:
        """Manage user levels and XP."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        embed = simple_embed(
            "Level Management", 
            "**Commands:**\n"
            "`!level add <@user> <amount>` - Add XP to user\n"
            "`!level remove <@user> <amount>` - Remove XP from user\n"
            "`!level set <@user> <amount>` - Set user's XP\n"
            "`!level reset <@user>` - Reset user's XP to 0\n"
            "`!level info <@user>` - Show user's current level info"
        )
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @level_management.command(name="add")
    async def level_add(self, ctx: commands.Context, member: discord.Member, amount: int) -> None:
        """Add XP to a user."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        if amount <= 0:
            await ctx.send(embed=error_embed("Invalid Amount", "Amount must be positive."))
            return
        
        # Prevent absurdly large XP additions
        MAX_XP_ADD = 1_000_000
        if amount > MAX_XP_ADD:
            await ctx.send(embed=error_embed("XP Too Large", f"The amount is too large. Please add less than {MAX_XP_ADD:,} XP at a time."))
            return

        # Get current XP
        row = await self.bot.db.fetchrow(
            "SELECT xp, power_level FROM users WHERE guild_id=%s AND user_id=%s",
            (ctx.guild.id, member.id)
        )
        
        if not row:
            # Initialize user if they don't exist
            await self.bot.db.execute(
                """
                INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
                VALUES (%s, %s, %s, 0, 0, NULL)
                ON DUPLICATE KEY UPDATE user_id = user_id
                """,
                (ctx.guild.id, member.id, amount)
            )
            current_xp = amount
            old_level = 0
        else:
            current_xp, old_level = row
            new_xp = current_xp + amount
            await self.bot.db.execute(
                "UPDATE users SET xp = %s WHERE guild_id = %s AND user_id = %s",
                (new_xp, ctx.guild.id, member.id)
            )
            current_xp = new_xp
        
        # Calculate new level
        from utils import level_from_xp
        new_level = level_from_xp(current_xp)
        
        # Update power level if it changed
        if new_level != old_level:
            await self.bot.db.execute(
                "UPDATE users SET power_level = %s WHERE guild_id = %s AND user_id = %s",
                (new_level, ctx.guild.id, member.id)
            )
            
            # Update roles based on level change (up or down)
            try:
                from cogs.leveling import Leveling
                leveling_cog = self.bot.get_cog("Leveling")
                if leveling_cog:
                    await leveling_cog._assign_roles(member, new_level)
            except Exception:
                pass
        
        embed = success_embed(
            "XP Added", 
            f"Added **{amount} XP** to {member.mention}\n"
            f"**New Level:** {new_level} (was {old_level})\n"
            f"**Total XP:** {current_xp}"
        )
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @level_management.command(name="remove")
    async def level_remove(self, ctx: commands.Context, member: discord.Member, amount: int) -> None:
        """Remove XP from a user."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        if amount <= 0:
            await ctx.send(embed=error_embed("Invalid Amount", "Amount must be positive."))
            return
        
        # Get current XP
        row = await self.bot.db.fetchrow(
            "SELECT xp, power_level FROM users WHERE guild_id=%s AND user_id=%s",
            (ctx.guild.id, member.id)
        )
        
        if not row:
            await ctx.send(embed=warning_embed("User Not Found", f"{member.mention} has no XP data."))
            return
        
        current_xp, old_level = row
        new_xp = max(0, current_xp - amount)  # Don't go below 0
        
        await self.bot.db.execute(
            "UPDATE users SET xp = %s WHERE guild_id = %s AND user_id = %s",
            (new_xp, ctx.guild.id, member.id)
        )
        
        # Calculate new level
        from utils import level_from_xp
        new_level = level_from_xp(new_xp)
        
        # Update power level if it changed
        if new_level != old_level:
            await self.bot.db.execute(
                "UPDATE users SET power_level = %s WHERE guild_id = %s AND user_id = %s",
                (new_level, ctx.guild.id, member.id)
            )
            
            # Update roles based on level change (up or down)
            try:
                from cogs.leveling import Leveling
                leveling_cog = self.bot.get_cog("Leveling")
                if leveling_cog:
                    await leveling_cog._assign_roles(member, new_level)
            except Exception:
                pass
        
        embed = success_embed(
            "XP Removed", 
            f"Removed **{amount} XP** from {member.mention}\n"
            f"**New Level:** {new_level} (was {old_level})\n"
            f"**Total XP:** {new_xp}"
        )
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @level_management.command(name="set")
    async def level_set(self, ctx: commands.Context, member: discord.Member, amount: int) -> None:
        """Set a user's XP to a specific amount."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        if amount < 0:
            await ctx.send(embed=error_embed("Invalid Amount", "Amount cannot be negative."))
            return
        
        # Get current XP
        row = await self.bot.db.fetchrow(
            "SELECT xp, power_level FROM users WHERE guild_id=%s AND user_id=%s",
            (ctx.guild.id, member.id)
        )
        
        old_xp = row[0] if row else 0
        old_level = row[1] if row else 0
        
        # Set new XP
        await self.bot.db.execute(
            """
            INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
            VALUES (%s, %s, %s, 0, 0, NULL)
            ON DUPLICATE KEY UPDATE xp = VALUES(xp)
            """,
            (ctx.guild.id, member.id, amount)
        )
        
        # Calculate new level
        from utils import level_from_xp
        new_level = level_from_xp(amount)
        
        # Update power level
        await self.bot.db.execute(
            "UPDATE users SET power_level = %s WHERE guild_id = %s AND user_id = %s",
            (new_level, ctx.guild.id, member.id)
        )
        
        # Update roles based on level change
        try:
            from cogs.leveling import Leveling
            leveling_cog = self.bot.get_cog("Leveling")
            if leveling_cog:
                # Always recalculate roles when level changes (up or down)
                await leveling_cog._assign_roles(member, new_level)
        except Exception:
            pass
        
        embed = success_embed(
            "XP Set", 
            f"Set {member.mention}'s XP to **{amount}**\n"
            f"**New Level:** {new_level} (was {old_level})\n"
            f"**XP Change:** {amount - old_xp:+d}"
        )
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @level_management.command(name="reset")
    async def level_reset(self, ctx: commands.Context, member: discord.Member) -> None:
        """Reset a user's XP to 0."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        # Get current data
        row = await self.bot.db.fetchrow(
            "SELECT xp, power_level FROM users WHERE guild_id=%s AND user_id=%s",
            (ctx.guild.id, member.id)
        )
        
        if not row:
            await ctx.send(embed=warning_embed("User Not Found", f"{member.mention} has no XP data."))
            return
        
        old_xp, old_level = row
        
        # Reset to 0
        await self.bot.db.execute(
            "UPDATE users SET xp = 0, power_level = 0 WHERE guild_id = %s AND user_id = %s",
            (ctx.guild.id, member.id)
        )
        
        # Update roles (remove all level-based roles)
        try:
            from cogs.leveling import Leveling
            leveling_cog = self.bot.get_cog("Leveling")
            if leveling_cog:
                await leveling_cog._assign_roles(member, 0)
        except Exception:
            pass
        
        embed = success_embed(
            "XP Reset", 
            f"Reset {member.mention}'s XP to **0**\n"
            f"**Previous Level:** {old_level}\n"
            f"**Previous XP:** {old_xp}"
        )
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @level_management.command(name="info")
    async def level_info(self, ctx: commands.Context, member: discord.Member) -> None:
        """Show a user's current level information."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        # Get user data
        row = await self.bot.db.fetchrow(
            "SELECT xp, power_level, points FROM users WHERE guild_id=%s AND user_id=%s",
            (ctx.guild.id, member.id)
        )
        
        if not row:
            await ctx.send(embed=warning_embed("User Not Found", f"{member.mention} has no data."))
            return
        
        xp, level, points = row
        
        # Calculate progress to next level
        from utils import total_xp_for_level, xp_required_for_level
        current_level_xp = total_xp_for_level(level)
        next_level_xp = total_xp_for_level(level + 1)
        progress_xp = xp - current_level_xp
        needed_xp = xp_required_for_level(level + 1)
        progress_percent = (progress_xp / needed_xp * 100) if needed_xp > 0 else 100
        
        embed = simple_embed(
            f"{member.display_name}'s Level Info",
            f"**Power Level:** {level}\n"
            f"**Total XP:** {xp:,}\n"
            f"**Points:** {points}\n"
            f"**Progress to Level {level + 1}:** {progress_xp}/{needed_xp} ({progress_percent:.1f}%)"
        )
        embed = brand_embed(embed, self.bot, ctx.guild, user=member)
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Admin(bot))


