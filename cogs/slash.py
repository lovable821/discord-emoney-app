from __future__ import annotations

import discord
from discord.ext import commands
from typing import Optional, List
from datetime import timedelta
from utils import simple_embed, brand_embed


class SlashCommands(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _is_admin(self, member: discord.Member) -> bool:
        return member.guild_permissions.manage_guild

    @discord.app_commands.command(name="powerhelp", description="Show available commands")
    async def help_slash(self, interaction: discord.Interaction) -> None:
        """Show help information."""
        is_admin = isinstance(interaction.user, discord.Member) and self._is_admin(interaction.user)

        lines: List[str] = []
        lines.append("### General Commands:")
        lines.append("- **/power** — Show user's profile with badges and stats")
        lines.append("- **/quest** — Show daily and weekly quest progress")
        lines.append("- **/powerhelp** — Show this help message")
        lines.append("- **/leaderboard** — Show the leaderboard")
        if is_admin:
            lines.append("")

        description = "\n".join(lines)
        embed = simple_embed("Help", description)
        embed = brand_embed(embed, self.bot, interaction.guild, user=interaction.user)
        await interaction.response.send_message(embed=embed)

    @discord.app_commands.command(name="quest", description="Show daily and weekly quest progress")
    async def quest_slash(
        self, 
        interaction: discord.Interaction, 
        member: Optional[discord.Member] = None
    ) -> None:
        """Display daily and weekly quest progress."""
        # Defer the response to prevent timeout
        await interaction.response.defer()
        
        if member is None:
            member = interaction.user
        
        # Get quest status using the existing quest cog logic
        quest_cog = self.bot.get_cog("Quests")
        if quest_cog:
            try:
                # Use the same logic as the removed !quests command
                today = quest_cog.now_local().date()
                
                # Get daily progress
                daily_row = await self.bot.db.fetchrow(
                    "SELECT messages_completed, success_completed, streak_count FROM daily_progress WHERE guild_id=%s AND user_id=%s AND day_date=%s",
                    (interaction.guild.id, member.id, today)
                )
                
                # Get weekly progress (use same calculation as on_message)
                now = quest_cog.now_local()
                weekday = now.weekday()
                days_since_sunday = (weekday + 1) % 7
                start_of_week = (now - timedelta(days=days_since_sunday)).replace(hour=0, minute=0, second=0, microsecond=0).date()
                weekly_row = await self.bot.db.fetchrow(
                    "SELECT messages_completed, success_completed FROM weekly_progress WHERE guild_id=%s AND user_id=%s AND week_start=%s",
                    (interaction.guild.id, member.id, start_of_week)
                )
                
                # Get current counts from database
                daily_count_row = await self.bot.db.fetchrow(
                    "SELECT message_count, success_count FROM daily_progress WHERE guild_id=%s AND user_id=%s AND day_date=%s",
                    (interaction.guild.id, member.id, today)
                )
                daily_messages = int(daily_count_row[0]) if daily_count_row and daily_count_row[0] else 0
                daily_success = int(daily_count_row[1]) if daily_count_row and daily_count_row[1] else 0
                
                weekly_count_row = await self.bot.db.fetchrow(
                    "SELECT message_count, success_count FROM weekly_progress WHERE guild_id=%s AND user_id=%s AND week_start=%s",
                    (interaction.guild.id, member.id, start_of_week)
                )
                weekly_messages = int(weekly_count_row[0]) if weekly_count_row and weekly_count_row[0] else 0
                weekly_success = int(weekly_count_row[1]) if weekly_count_row and weekly_count_row[1] else 0
                
                # Build status message
                status_lines = [f"**Quest Status for {member.display_name}**\n"]
                
                # Daily quests
                if daily_row:
                    messages_done = "✅" if daily_row[0] else ("⌛" if daily_messages > 0 else "❌")
                    success_done = "✅" if daily_row[1] else ("⌛" if daily_success > 0 else "❌")
                    if daily_messages > 10:
                        daily_messages = 10
                    if daily_success > 1:
                        daily_success = 1
                    status_lines.append(f"• Send 10 messages: {messages_done} ({daily_messages}/10)")
                    status_lines.append(f"• Post 1 success: {success_done} ({daily_success}/1)")
                else:
                    messages_done = "⌛" if daily_messages > 0 else "❌"
                    success_done = "⌛" if daily_success > 0 else "❌"
                    if daily_messages > 10:
                        daily_messages = 10
                    if daily_success > 1:
                        daily_success = 1
                    status_lines.append(f"• Send 10 messages: {messages_done} ({daily_messages}/10)")
                    status_lines.append(f"• Post 1 success: {success_done} ({daily_success}/1)")
                
                # Weekly quests
                status_lines.append("\n📊 **Weekly Quests:**")
                if weekly_row:
                    messages_done = "✅" if weekly_row[0] else ("⌛" if weekly_messages > 0 else "❌")
                    success_done = "✅" if weekly_row[1] else ("⌛" if weekly_success > 0 else "❌")
                    if weekly_messages > 100:
                        weekly_messages = 100
                    if weekly_success > 10:
                        weekly_success = 10
                    status_lines.append(f"• Send 100 messages: {messages_done} ({weekly_messages}/100)")
                    status_lines.append(f"• Post 10 success: {success_done} ({weekly_success}/10)")
                else:
                    messages_done = "⌛" if weekly_messages > 0 else "❌"
                    success_done = "⌛" if weekly_success > 0 else "❌"
                    if weekly_messages > 100:
                        weekly_messages = 100
                    if weekly_success > 10:
                        weekly_success = 10
                    status_lines.append(f"• Send 100 messages: {messages_done} ({weekly_messages}/100)")
                    status_lines.append(f"• Post 10 success: {success_done} ({weekly_success}/10)")
                
                # Progress bars - each task is 50% of total progress
                daily_messages_progress = min(daily_messages / 10, 1.0) * 0.5
                daily_success_progress = min(daily_success / 1, 1.0) * 0.5
                daily_progress = daily_messages_progress + daily_success_progress
                
                weekly_messages_progress = min(weekly_messages / 100, 1.0) * 0.5
                weekly_success_progress = min(weekly_success / 10, 1.0) * 0.5
                weekly_progress = weekly_messages_progress + weekly_success_progress
                
                status_lines.append(f"\n📈 **Progress:**")
                status_lines.append(f"Daily: {'█' * int(daily_progress * 10)}{'░' * (10 - int(daily_progress * 10))} {int(daily_progress * 100)}%")
                status_lines.append(f"Weekly: {'█' * int(weekly_progress * 10)}{'░' * (10 - int(weekly_progress * 10))} {int(weekly_progress * 100)}%")
                
                embed = simple_embed("Quest Status", "\n".join(status_lines))
                embed = brand_embed(embed, self.bot, interaction.guild, user=interaction.user)
                await interaction.followup.send(embed=embed)
            except Exception as e:
                await interaction.followup.send(f"Error getting quest status: {e}", ephemeral=True)
        else:
            await interaction.followup.send("Quest system not available.", ephemeral=True)

    @discord.app_commands.command(name="powerlevel", description="Show user's profile with badges and stats (alias for powerlevel)")
    async def power_slash(
        self, 
        interaction: discord.Interaction, 
        member: Optional[discord.Member] = None
    ) -> None:
        """Display a user's profile with stats and badges (alias for powerlevel)."""
        try:
            # Defer the response to prevent timeout
            await interaction.response.defer()
            
            if member is None:
                member = interaction.user
            
            # Set page to 1 (first page)
            page = 1

            # Get user data from database
            user_data = await self.bot.db.fetchrow(
                "SELECT xp, power_level, points FROM users WHERE guild_id=%s AND user_id=%s",
                (interaction.guild.id, member.id)
            )

            if not user_data:
                # Initialize user if they don't exist
                await self.bot.db.execute(
                    """
                    INSERT INTO users (guild_id, user_id, xp, power_level, points, last_message_ts)
                    VALUES (%s, %s, 0, 0, 0, NULL)
                    ON DUPLICATE KEY UPDATE user_id = user_id
                    """,
                    (interaction.guild.id, member.id)
                )
                xp, level, points = 0, 0, 0
            else:
                xp, level, points = user_data

            # Generate profile image using the existing profile cog
            profile_cog = self.bot.get_cog("Profile")
            if profile_cog:
                try:
                    profile_image = await profile_cog.generate_profile_image(member, xp, level, page)
                    
                    # Send only the image (no embed)
                    file = discord.File(profile_image, filename="profile.png")
                    await interaction.followup.send(file=file)
                except Exception as e:
                    print(f"Error generating profile image: {e}")
                    await interaction.followup.send(f"Error generating profile: {e}", ephemeral=True)
            else:
                await interaction.followup.send("Profile system not available.", ephemeral=True)
        except discord.NotFound:
            # Interaction already expired, can't respond
            print("Interaction expired before response could be sent")
        except Exception as e:
            print(f"Unexpected error in powerlevel command: {e}")
            try:
                await interaction.followup.send(f"An error occurred: {e}", ephemeral=True)
            except discord.NotFound:
                print("Could not send error response - interaction expired")

    @discord.app_commands.command(name="leaderboard", description="Show the top users by power level")
    async def leaderboard_slash(self, interaction: discord.Interaction, page: int = 1) -> None:
        """Slash version of the leaderboard (replaces !leaderboard)."""
        try:
            profile_cog = self.bot.get_cog("Profile")
            if not profile_cog:
                await interaction.response.send_message("Profile system not available.", ephemeral=True)
                return
            # Build a lightweight ctx-like object expected by build_leaderboard_embed
            ctx_like = type("Ctx", (), {})()
            setattr(ctx_like, "guild", interaction.guild)
            setattr(ctx_like, "author", interaction.user)
            embed, total_pages = await profile_cog.build_leaderboard_embed(ctx_like, page)
            await interaction.response.send_message(embed=embed)
        except Exception as e:
            await interaction.response.send_message(f"Error building leaderboard: {e}", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    if "SlashCommands" not in bot.cogs:
        await bot.add_cog(SlashCommands(bot))
    else:
        print("SlashCommands cog already loaded, skipping...")
