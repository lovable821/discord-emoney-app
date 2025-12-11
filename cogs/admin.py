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

    @settings.command(name="successadd")
    async def settings_success_add(self, ctx: commands.Context, channel: discord.TextChannel) -> None:
        """Add a channel to the success channels list."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        # Check if channel is already a success channel
        existing = await self.bot.db.fetchrow(
            "SELECT channel_id FROM success_channels WHERE guild_id=%s AND channel_id=%s",
            (ctx.guild.id, channel.id)
        )
        if existing:
            await ctx.send(embed=warning_embed("Already Added", f"{channel.mention} is already a success channel."))
            return
        
        await self.bot.db.execute(
            "INSERT INTO success_channels (guild_id, channel_id) VALUES (%s, %s)",
            (ctx.guild.id, channel.id)
        )
        embed = success_embed("Success Channel Added", f"{channel.mention} has been added to success channels.")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @settings.command(name="successremove")
    async def settings_success_remove(self, ctx: commands.Context, channel: discord.TextChannel) -> None:
        """Remove a channel from the success channels list."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        result = await self.bot.db.execute_with_rowcount(
            "DELETE FROM success_channels WHERE guild_id=%s AND channel_id=%s",
            (ctx.guild.id, channel.id)
        )
        
        if result > 0:
            embed = success_embed("Success Channel Removed", f"{channel.mention} has been removed from success channels.")
        else:
            embed = warning_embed("Not Found", f"{channel.mention} was not in the success channels list.")
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @settings.command(name="successlist")
    async def settings_success_list(self, ctx: commands.Context) -> None:
        """List all success channels for this guild."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        channels = await self.bot.db.fetchall(
            "SELECT channel_id FROM success_channels WHERE guild_id=%s ORDER BY created_at",
            (ctx.guild.id,)
        )
        
        if not channels:
            embed = warning_embed("No Success Channels", "No success channels are configured. Use `!settings successadd #channel` to add one.")
        else:
            channel_mentions = []
            for row in channels:
                channel_id = int(row[0])
                channel = ctx.guild.get_channel(channel_id)
                if channel:
                    channel_mentions.append(f"• {channel.mention}")
                else:
                    channel_mentions.append(f"• <#{channel_id}> (deleted)")
            
            embed = simple_embed("Success Channels", "\n".join(channel_mentions))
        
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @commands.command(name="apex")
    async def apex_command(self, ctx: commands.Context, action: str, member_or_page: Optional[str] = None) -> None:
        """Manage Apex Reseller badge unlocks."""
        if not isinstance(ctx.author, discord.Member) or not self.is_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "You do not have permission."))
            return
        
        if action.lower() == "unlock":
            if not member_or_page:
                await ctx.send(embed=error_embed("Error", "Please specify a member to unlock the Apex Reseller badge for."))
                return
            
            # Try to parse as member mention or ID
            try:
                member = await commands.MemberConverter().convert(ctx, member_or_page)
            except commands.BadArgument:
                await ctx.send(embed=error_embed("Error", "Could not find that member."))
                return
            
            # Check if Apex role is set up
            apex_role_row = await self.bot.db.fetchrow(
                "SELECT apex_reseller_role_id FROM guild_settings WHERE guild_id=%s",
                (ctx.guild.id,)
            )
            if not apex_role_row or not apex_role_row[0]:
                await ctx.send(embed=error_embed("Error", "No Apex Reseller role set. Use `!apex set @role` first."))
                return
            
            apex_role_id = apex_role_row[0]
            apex_role = ctx.guild.get_role(apex_role_id)
            if not apex_role:
                await ctx.send(embed=error_embed("Error", "Apex Reseller role no longer exists. Please set a new one with `!apex set @role`."))
                return
            
            # Give the user the Apex role
            try:
                await member.add_roles(apex_role, reason="Apex Reseller badge unlocked")
            except discord.Forbidden:
                await ctx.send(embed=error_embed("Error", "I don't have permission to assign the Apex Reseller role."))
                return
            except discord.HTTPException:
                await ctx.send(embed=error_embed("Error", "Failed to assign the Apex Reseller role."))
                return
            
            # Also unlock the badge in database
            await self.bot.db.execute(
                """
                INSERT INTO apex_reseller_unlocks (guild_id, user_id, unlocked, unlocked_by)
                VALUES (%s, %s, 1, %s)
                ON DUPLICATE KEY UPDATE unlocked = 1, unlocked_by = %s, unlocked_at = CURRENT_TIMESTAMP
                """,
                (ctx.guild.id, member.id, ctx.author.id, ctx.author.id)
            )
            
            embed = success_embed(
                "Apex Reseller Badge", 
                f"Unlocked Apex Reseller badge for {member.mention}\n"
                f"Assigned {apex_role.mention} role and unlocked badge."
            )
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            
        elif action.lower() == "lock":
            if not member_or_page:
                await ctx.send(embed=error_embed("Error", "Please specify a member to lock the Apex Reseller badge for."))
                return
            
            # Try to parse as member mention or ID
            try:
                member = await commands.MemberConverter().convert(ctx, member_or_page)
            except commands.BadArgument:
                await ctx.send(embed=error_embed("Error", "Could not find that member."))
                return
            
            # Check if Apex role is set up
            apex_role_row = await self.bot.db.fetchrow(
                "SELECT apex_reseller_role_id FROM guild_settings WHERE guild_id=%s",
                (ctx.guild.id,)
            )
            if apex_role_row and apex_role_row[0]:
                apex_role_id = apex_role_row[0]
                apex_role = ctx.guild.get_role(apex_role_id)
                if apex_role and apex_role in member.roles:
                    # Remove the Apex role
                    try:
                        await member.remove_roles(apex_role, reason="Apex Reseller badge locked")
                    except discord.Forbidden:
                        await ctx.send(embed=error_embed("Error", "I don't have permission to remove the Apex Reseller role."))
                        return
                    except discord.HTTPException:
                        await ctx.send(embed=error_embed("Error", "Failed to remove the Apex Reseller role."))
                        return
            
            # Lock the badge in database
            await self.bot.db.execute(
                """
                INSERT INTO apex_reseller_unlocks (guild_id, user_id, unlocked, unlocked_by)
                VALUES (%s, %s, 0, %s)
                ON DUPLICATE KEY UPDATE unlocked = 0, unlocked_by = %s, unlocked_at = CURRENT_TIMESTAMP
                """,
                (ctx.guild.id, member.id, ctx.author.id, ctx.author.id)
            )
            
            embed = success_embed("Apex Reseller Badge", f"Locked Apex Reseller badge for {member.mention}")
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            
        elif action.lower() == "list":
            # Parse page number if provided
            page = 1
            if member_or_page:
                try:
                    page = int(member_or_page)
                    if page < 1:
                        page = 1
                except ValueError:
                    page = 1
            
            # Get total count
            total_count_row = await self.bot.db.fetchrow(
                "SELECT COUNT(*) FROM apex_reseller_unlocks WHERE guild_id=%s AND unlocked=1",
                (ctx.guild.id,)
            )
            total_users = total_count_row[0] if total_count_row else 0
            
            if total_users == 0:
                embed = warning_embed("Apex Reseller Badge", "No users have the Apex Reseller badge unlocked.")
                embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
                await ctx.send(embed=embed)
                return
            
            # Pagination settings
            users_per_page = 10
            total_pages = max(1, (total_users + users_per_page - 1) // users_per_page)
            
            # Clamp page to valid range
            if page > total_pages:
                page = total_pages
            
            # Get users for current page
            offset = (page - 1) * users_per_page
            unlocked_users = await self.bot.db.fetchall(
                """
                SELECT user_id, unlocked_by, unlocked_at 
                FROM apex_reseller_unlocks 
                WHERE guild_id=%s AND unlocked=1 
                ORDER BY unlocked_at DESC
                LIMIT %s OFFSET %s
                """,
                (ctx.guild.id, users_per_page, offset)
            )
            
            lines = []
            lines.append(f"🏆 **Apex Reseller Badge Holders** (Page {page}/{total_pages})")
            lines.append("")
            
            for i, (user_id, unlocked_by, unlocked_at) in enumerate(unlocked_users):
                user = ctx.guild.get_member(user_id)
                unlocked_by_user = ctx.guild.get_member(unlocked_by) if unlocked_by else None
                user_name = user.display_name if user else f"<@{user_id}>"
                unlocked_by_name = unlocked_by_user.display_name if unlocked_by_user else f"<@{unlocked_by}>"
                rank = offset + i + 1
                lines.append(f"**{rank}.** {user_name} (unlocked by {unlocked_by_name})")
            
            # Add pagination info if multiple pages
            if total_pages > 1:
                lines.append("")
                lines.append(f"Use `!apex list {page + 1}` for next page")
                if page > 1:
                    lines.append(f"Use `!apex list {page - 1}` for previous page")
            
            embed = simple_embed("", "\n".join(lines))
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            
        elif action.lower() == "set":
            if not member_or_page:
                await ctx.send(embed=error_embed("Error", "Please specify a role to set as the Apex Reseller role."))
                return
            
            # Try to parse as role mention or ID
            try:
                role = await commands.RoleConverter().convert(ctx, member_or_page)
            except commands.BadArgument:
                await ctx.send(embed=error_embed("Error", "Could not find that role."))
                return
            
            # Store the role in guild settings
            await self.bot.db.execute(
                """
                INSERT INTO guild_settings (guild_id, apex_reseller_role_id)
                VALUES (%s, %s)
                ON DUPLICATE KEY UPDATE apex_reseller_role_id = VALUES(apex_reseller_role_id)
                """,
                (ctx.guild.id, role.id)
            )
            
            # Auto-unlock badge for all members with this role
            members_with_role = [member for member in ctx.guild.members if role in member.roles]
            unlocked_count = 0
            
            for member in members_with_role:
                await self.bot.db.execute(
                    """
                    INSERT INTO apex_reseller_unlocks (guild_id, user_id, unlocked, unlocked_by)
                    VALUES (%s, %s, 1, %s)
                    ON DUPLICATE KEY UPDATE unlocked = 1, unlocked_by = %s, unlocked_at = CURRENT_TIMESTAMP
                    """,
                    (ctx.guild.id, member.id, ctx.author.id, ctx.author.id)
                )
                unlocked_count += 1
            
            embed = success_embed(
                "Apex Reseller Role Set", 
                f"Set {role.mention} as the Apex Reseller role.\n"
                f"Automatically unlocked badge for {unlocked_count} members with this role."
            )
            embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
            await ctx.send(embed=embed)
            
        else:
            await ctx.send(embed=error_embed("Error", "Usage: `!apex unlock @user`, `!apex lock @user`, `!apex set @role`, or `!apex list`"))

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
    if "Admin" not in bot.cogs:
        await bot.add_cog(Admin(bot))
    else:
        print("Admin cog already loaded, skipping...")


