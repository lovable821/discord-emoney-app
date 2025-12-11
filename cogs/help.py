from __future__ import annotations

from typing import List

import discord
from discord.ext import commands
from utils import simple_embed, brand_embed


class Help(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _is_admin(self, member: discord.Member) -> bool:
        return member.guild_permissions.manage_guild

    @commands.command(name="help")
    async def help(self, ctx: commands.Context) -> None:
        is_admin = isinstance(ctx.author, discord.Member) and self._is_admin(ctx.author)

        lines: List[str] = []
        lines.append("### General Commands:")
        lines.append("- **/power** — Show user's profile with badges and stats")
        lines.append("- **/quest** — Show daily and weekly quest progress")
        lines.append("- **/leaderboard** — Show the leaderboard")
        lines.append("- **/help** — Show this help message")

        description = "\n".join(lines)
        embed = simple_embed("Help", description)
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)

    @commands.command(name="adminhelp")
    async def admin_help(self, ctx: commands.Context) -> None:
        """Show admin commands."""
        if not self._is_admin(ctx.author):
            await ctx.send("You don't have permission to use this command.")
            return

        lines: List[str] = []
        lines.append("### Admin Commands:")
        lines.append("**Level Management:**")
        lines.append("- **!level add @user <amount>** — Add XP to user")
        lines.append("- **!level remove @user <amount>** — Remove XP from user")
        lines.append("- **!level set @user <amount>** — Set user's XP")
        lines.append("- **!level reset @user** — Reset user's XP to 0")
        lines.append("- **!level info @user** — Show user's level details")
        lines.append("")
        lines.append("**Chat Management:**")
        lines.append("- **!chat [topic]** — Open a private thread to talk")
        lines.append("- **!chatadd @user** — Invite someone to your private thread")
        lines.append("")
        lines.append("**Server Settings:**")
        lines.append("- **!settings** — Show current success/streak channels")
        lines.append("- **!settings success #channel** — Set legacy success channel")
        lines.append("- **!settings successadd #channel** — Add success channel")
        lines.append("- **!settings successremove #channel** — Remove success channel")
        lines.append("- **!settings successlist** — List all success channels")
        lines.append("- **!settings streak #channel** — Set streak channel")
        lines.append("- **!powerroles** — Show power level role mappings")
        lines.append("- **!powerroles set <level> @role** — Map level to role")
        lines.append("- **!powerroles clear <level>** — Remove mapping")
        lines.append("")
        lines.append("**Apex Reseller Badge:**")
        lines.append("- **!apex set @role** — Set Apex Reseller role (required first)")
        lines.append("- **!apex unlock @user** — Give user Apex role + unlock badge")
        lines.append("- **!apex lock @user** — Remove Apex role + lock badge")
        lines.append("- **!apex list [page]** — List users with Apex Reseller badge (paginated)")
        lines.append("")
        lines.append("**Other Admin:**")
        lines.append("- **!stageadd [points]** — Add points to everyone in your voice channel")
        lines.append("- **!sync** — Sync slash commands with Discord")

        description = "\n".join(lines)
        embed = simple_embed("Admin Help", description)
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot) -> None:
    if "Help" not in bot.cogs:
        await bot.add_cog(Help(bot))
    else:
        print("Help cog already loaded, skipping...")


