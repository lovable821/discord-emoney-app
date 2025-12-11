from __future__ import annotations

import io
import os
from typing import Optional

import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont, ImageOps
import aiohttp
import asyncio

from utils import simple_embed, brand_embed, total_xp_for_level, xp_required_for_level


class LeaderboardPaginationView(discord.ui.View):
    def __init__(self, bot, ctx, cog, initial_page, total_pages, timeout=60):
        super().__init__(timeout=timeout)
        self.bot = bot
        self.ctx = ctx
        self.cog = cog
        self.page = initial_page
        self.total_pages = total_pages
        self.message = None
        self.lock = asyncio.Lock()
        self.update_buttons()

    def update_buttons(self):
        self.clear_items()
        self.add_item(discord.ui.Button(label="Previous", style=discord.ButtonStyle.secondary, custom_id="prev", disabled=self.page <= 1))
        self.add_item(discord.ui.Button(label=f"Page {self.page}/{self.total_pages}", style=discord.ButtonStyle.gray, disabled=True))
        self.add_item(discord.ui.Button(label="Next", style=discord.ButtonStyle.secondary, custom_id="next", disabled=self.page >= self.total_pages))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        # Only allow the original user
        return interaction.user.id == self.ctx.author.id

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, custom_id="prev", row=0)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with self.lock:
            if self.page > 1:
                self.page -= 1
                await self.update_leaderboard(interaction)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary, custom_id="next", row=0)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with self.lock:
            if self.page < self.total_pages:
                self.page += 1
                await self.update_leaderboard(interaction)

    async def update_leaderboard(self, interaction):
        embed, total_pages = await self.cog.build_leaderboard_embed(self.ctx, self.page)
        self.total_pages = total_pages
        self.update_buttons()
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_timeout(self):
        # Disable all buttons
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass


class Profile(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # Removed !powerlevel, !power, !profile commands - only /power slash command remains

    async def build_leaderboard_embed(self, ctx, page: int):
        if page < 1:
            page = 1
        rows = await self.bot.db.fetchall(
            """
            SELECT user_id, xp, power_level 
            FROM users 
            WHERE guild_id = %s AND power_level > 0
            ORDER BY power_level DESC, xp DESC
            LIMIT %s OFFSET %s
            """,
            (ctx.guild.id, 10, (page - 1) * 10)
        )
        total_count_row = await self.bot.db.fetchrow(
            "SELECT COUNT(*) FROM users WHERE guild_id = %s AND power_level > 0",
            (ctx.guild.id,)
        )
        total_users = total_count_row[0] if total_count_row else 0
        total_pages = max(1, (total_users + 9) // 10)
        lines = []
        lines.append(f"🏆 **Power Level Leaderboard** (Page {page}/{total_pages})")
        lines.append("")
        user_id_to_highlight = ctx.author.id if ctx.author else None
        user_found_in_page = False
        for i, (user_id, xp, power_level) in enumerate(rows):
            rank = (page - 1) * 10 + i + 1
            mention = f"<@{user_id}>"
            if rank == 1:
                rank_emoji = "🥇"
            elif rank == 2:
                rank_emoji = "🥈"
            elif rank == 3:
                rank_emoji = "🥉"
            else:
                rank_emoji = f"**{rank}.**"
            if user_id_to_highlight and user_id == user_id_to_highlight:
                user_found_in_page = True
                lines.append(f"📍 {rank_emoji} {mention} — Level {power_level} ({xp:,} XP)")
            else:
                lines.append(f"{rank_emoji} {mention} — Level {power_level} ({xp:,} XP)")
        if ctx.author:
            user_rank_row = await self.bot.db.fetchrow(
                """
                SELECT COUNT(*) + 1 
                FROM users 
                WHERE guild_id = %s AND (power_level > (
                    SELECT power_level FROM users WHERE guild_id = %s AND user_id = %s
                ) OR (power_level = (
                    SELECT power_level FROM users WHERE guild_id = %s AND user_id = %s
                ) AND xp > (
                    SELECT xp FROM users WHERE guild_id = %s AND user_id = %s
                )))
                """,
                (ctx.guild.id, ctx.guild.id, ctx.author.id, ctx.guild.id, ctx.author.id, ctx.guild.id, ctx.author.id)
            )
            user_xp_row = await self.bot.db.fetchrow(
                "SELECT xp, power_level FROM users WHERE guild_id = %s AND user_id = %s",
                (ctx.guild.id, ctx.author.id)
            )
            if user_rank_row and user_xp_row:
                user_rank = user_rank_row[0]
                user_xp, user_level = user_xp_row
                current_page_ranks = list(range((page - 1) * 10 + 1, min(page * 10 + 1, total_users + 1)))
                if not user_found_in_page and user_rank not in current_page_ranks:
                    lines.append("")
                    lines.append(f"📍 **Your Rank:** #{user_rank} — <@{ctx.author.id}> — Level {user_level} ({user_xp:,} XP)")
        description = "\n".join(lines)
        embed = simple_embed("", description)
        embed = brand_embed(embed, self.bot, ctx.guild, user=ctx.author)
        if total_pages > 1:
            embed.set_footer(text=f"Use the buttons below to navigate • Total users: {total_users}")
        return embed, total_pages

    # Removed !leaderboard command; slash version lives in cogs.slash

    async def generate_profile_image(self, member: discord.Member, xp: int, level: int, page: int = 1) -> io.BytesIO:
        """Generate a profile image with banner, PFP, stats, and badges."""
        # Image dimensions
        width, height = 800, 600
        
        # Create base image (we'll draw a dark purple gradient like the reference)
        img = Image.new('RGB', (width, height), (25, 10, 40))
        draw = ImageDraw.Draw(img)
        
        # Draw dark purple gradient background with wave accents
        self.draw_full_gradient_background(img, draw, width, height)

        # Load banner image with padding
        banner_path = "assets/@1.png"
        banner_padding = 20  # Padding around banner
        banner_width = width - (banner_padding * 2)
        banner_height = 180
        
        if os.path.exists(banner_path):
            try:
                banner = Image.open(banner_path)
                # Resize banner to fit with padding
                banner = banner.resize((banner_width, banner_height), Image.Resampling.LANCZOS)
                img.paste(banner, (banner_padding, banner_padding))
            except Exception:
                # If banner fails to load, draw a gradient background for banner area
                self.draw_banner_gradient(draw, banner_padding, banner_padding, banner_width, banner_height)
        else:
            self.draw_banner_gradient(draw, banner_padding, banner_padding, banner_width, banner_height)

        # Download and process user avatar
        avatar = await self.get_user_avatar(member)
        if avatar:
            # Resize avatar to circular profile picture
            avatar = avatar.resize((120, 120), Image.Resampling.LANCZOS)
            # Create circular mask
            mask = Image.new('L', (120, 120), 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.ellipse((0, 0, 120, 120), fill=255)
            
            # Create circular avatar
            circular_avatar = Image.new('RGBA', (120, 120), (0, 0, 0, 0))
            circular_avatar.paste(avatar, (0, 0))
            circular_avatar.putalpha(mask)
            
            # Paste avatar on image (overlapping banner with padding adjustment)
            avatar_x = 50
            avatar_y = banner_padding + banner_height - 60  # Overlap with banner
            img.paste(circular_avatar, (avatar_x, avatar_y), circular_avatar)

        # Try to load fonts from assets/font folder, fallback to default if not available
        try:
            print("Attempting to load custom fonts from assets/font/...")
            title_font = ImageFont.truetype("assets/font/arial.ttf", 30)
            text_font = ImageFont.truetype("assets/font/comicbd.ttf", 17)
            stat_header_font = ImageFont.truetype("assets/font/comicbd.ttf", 38)
            small_font = ImageFont.truetype("assets/font/comicbd.ttf", 24)
            stat_value_font = ImageFont.truetype("assets/font/comicbd.ttf", 26)
            badges_font = ImageFont.truetype("assets/font/comicbd.ttf", 24)  # Bold font for BADGES
            print("✅ Successfully loaded custom fonts!")
        except Exception as e:
            print(f"❌ Failed to load assets/font/ fonts: {e}")
            # Fallback to system fonts if assets fonts not found
            try:
                print("Attempting to load system fonts...")
                title_font = ImageFont.truetype("arial.ttf", 30)
                text_font = ImageFont.truetype("comicbd.ttf", 17)
                stat_header_font = ImageFont.truetype("comicbd.ttf", 38)
                small_font = ImageFont.truetype("comicbd.ttf", 24)
                stat_value_font = ImageFont.truetype("comicbd.ttf", 26)
                badges_font = ImageFont.truetype("comicbd.ttf", 24)
                print("✅ Successfully loaded system fonts!")
            except Exception as e2:
                print(f"❌ Failed to load system fonts: {e2}, using default fonts")
                # Final fallback to default fonts
                title_font = ImageFont.load_default()
                text_font = ImageFont.load_default()
                stat_header_font = ImageFont.load_default()
                small_font = ImageFont.load_default()
                stat_value_font = ImageFont.load_default()
                badges_font = ImageFont.load_default()

        # Theme colors (dark purple background)
        text_color = (240, 240, 245)
        sub_text_color = (190, 190, 200)

        # Draw username with role-based color (use actual username, not display name)
        username = f"@{member.name}"
        
        # Get user's highest role color (excluding @everyone)
        username_color = (255, 255, 255)  # Default white
        if member.roles:
            # Sort roles by position (highest first) and get the first non-everyone role
            sorted_roles = sorted([role for role in member.roles if role.name != "@everyone"], 
                                key=lambda r: r.position, reverse=True)
            if sorted_roles and sorted_roles[0].color != discord.Color.default():
                username_color = sorted_roles[0].color.to_rgb()
        
        draw.text((200, avatar_y + 20), username, fill=(255, 255, 255), font=title_font)
        
        # Add a subtle glow effect around the username using the role color
        glow_color = tuple(max(0, c - 50) for c in username_color)  # Darker version for glow
        for offset in [(1, 1), (-1, -1), (1, -1), (-1, 1)]:
            draw.text((200 + offset[0], avatar_y + 20 + offset[1]), username, 
                     fill=(255, 255, 255), font=title_font)

        # Draw a large XP bar just under the banner/username area
        current_level_total_xp = total_xp_for_level(level)
        next_level_total_xp = total_xp_for_level(level + 1)
        progress_xp = xp - current_level_total_xp
        needed_xp = xp_required_for_level(level + 1)
        progress_ratio = min(progress_xp / needed_xp, 1.0) if needed_xp > 0 else 1.0

        # Reduce bar length and shift right (as per mockup)
        xp_bar_margin_x = 190
        right_margin = 70
        xp_bar_width = width - xp_bar_margin_x - right_margin
        xp_bar_height = 28
        xp_bar_y = (banner_padding + banner_height + 10) + 40  # visibly below banner

        draw.text((xp_bar_margin_x, xp_bar_y - 30), "XP", fill=text_color, font=stat_value_font)

        # Background of the large XP bar
        draw.rounded_rectangle(
            (xp_bar_margin_x, xp_bar_y, xp_bar_margin_x + xp_bar_width, xp_bar_y + xp_bar_height),
            radius=14,
            fill=(45, 25, 65),
            outline=(90, 70, 120)
        )

        # Progress fill
        progress_width_large = int(xp_bar_width * progress_ratio)
        if progress_width_large > 0:
            for i in range(progress_width_large):
                t = i / max(progress_width_large, 1)
                r = int(210 + (150 - 210) * t)
                g = int(110 + (70 - 110) * t)
                b = int(250 + (205 - 250) * t)
                draw.line([(xp_bar_margin_x + i, xp_bar_y), (xp_bar_margin_x + i, xp_bar_y + xp_bar_height)], fill=(r, g, b))

        # Progress label centered
        progress_text_big = f"{progress_xp}/{needed_xp}"
        tb = draw.textbbox((0, 0), progress_text_big, font=small_font)
        tw = tb[2] - tb[0]
        th = tb[3] - tb[1]
        draw.text((xp_bar_margin_x + (xp_bar_width - tw) // 2, xp_bar_y + (xp_bar_height - th) // 2 - 5), progress_text_big, fill=(250, 245, 255), font=small_font)

        # Move TOTAL XP label closer to the big bar
        total_xp_text = f"TOTAL XP: {xp}"
        tb2 = draw.textbbox((0, 0), total_xp_text, font=stat_value_font)
        draw.text(
            (xp_bar_margin_x, xp_bar_y + xp_bar_height + 10),
            total_xp_text,
            fill=sub_text_color,
            font=stat_value_font,
        )

    
        
        # Draw statistics section
        stats_x, stats_y = 50, xp_bar_y + xp_bar_height + 70
        # draw.text((stats_x, stats_y), "STATISTICS", fill=text_color, font=stat_header_font)
        
        # Read guild-configured power role mapping from DB (level -> role_id) - moved up for unlock logic
        role_map: dict[str, int] = {}
        try:
            row = await self.bot.db.fetchrow(
                "SELECT power_roles_json FROM guild_settings WHERE guild_id=%s",
                (member.guild.id,),
            )
            if row and row[0]:
                import json
                data = json.loads(row[0])
                # Normalize to str keys for safe lookups later
                role_map = {str(k): int(v) for k, v in data.items()}
        except Exception:
            role_map = {}

        # Levels to consider for badges come from DB JSON keys (sorted ascending)
        try:
            badge_levels = sorted([int(k) for k in role_map.keys()])
        except Exception:
            badge_levels = []

        # Level (bigger)
        draw.text((stats_x, stats_y + 50), f"POWER LEVEL: {level}", fill=text_color, font=stat_header_font)
        
        # Next unlock level or Power Level if max
        next_unlock_y = stats_y + 100
        if badge_levels:
            # Find next unlock level
            next_unlock = None
            for badge_level in badge_levels:
                if badge_level > level:
                    next_unlock = badge_level
                    break
            
            if next_unlock:
                unlock_text = f"NEXT UNLOCK AT LEVEL {next_unlock}"
                
                # Color based on next unlock level (matching badge colors)
                badge_colors_by_index = [
                    (205, 127, 50),    # Bronze
                    (192, 192, 192),   # Silver
                    (255, 215, 0),     # Gold
                    (229, 228, 226),   # Platinum
                    (255, 69, 0),      # Apex / highest
                ]
                try:
                    idx = sorted(badge_levels).index(next_unlock)
                except ValueError:
                    idx = 0
                if idx >= len(badge_colors_by_index):
                    idx = len(badge_colors_by_index) - 1
                unlock_color = badge_colors_by_index[idx]
                
                draw.text((stats_x, next_unlock_y), unlock_text, fill=unlock_color, font=stat_value_font)
            else:
                # User has highest level - show Power Level
                draw.text((stats_x, next_unlock_y), "Power Level", fill=(255, 215, 0), font=stat_value_font)
        else:
            # No badge levels configured
            draw.text((stats_x, next_unlock_y), "No unlocks configured", fill=sub_text_color, font=stat_value_font)
        
        # (moved) Total XP label now shown near the big XP bar
        
        # Removed the small XP progress bar under statistics (per request)

        # Draw BADGES section with pagination (moved to the right side)
        badges_x, badges_y = 420, stats_y  # Right column next to stats
        # Build badges list dynamically based on DB levels
        # Use available badge images, cycling through them if there are more levels than images
        available_badge_images = [
            os.path.join("assets", "badge", "1.png"),
            os.path.join("assets", "badge", "2.png"),
            os.path.join("assets", "badge", "3.png"),
            os.path.join("assets", "badge", "4.png"),
            os.path.join("assets", "badge", "5.png"),
        ]
        ordered_badge_images = []
        
        # Add level-based badges (first 4 slots)
        for i in range(len(badge_levels)):
            if i < 4:  # Only use first 4 slots for level-based badges
                if i < len(available_badge_images):
                    ordered_badge_images.append(available_badge_images[i])
                else:
                    # Cycle through available images if more levels than images
                    ordered_badge_images.append(available_badge_images[i % len(available_badge_images)])
        
        # Always add Apex badge as 5th badge (index 4)
        if len(ordered_badge_images) < 5:
            # Pad with empty slots if needed to reach 5th position
            while len(ordered_badge_images) < 4:
                ordered_badge_images.append(None)  # Empty slot
            # Add Apex badge as 5th badge
            ordered_badge_images.append(available_badge_images[4])  # Apex badge
        
        badges_per_page = min(5, len(ordered_badge_images))  # Max 5 per page, but adapt to actual badge count
        start_badge = (page - 1) * badges_per_page

        # Build a quick set of member role IDs for membership checks
        member_role_ids = {r.id for r in member.roles}
        # Show badges based on DB configuration
        total_badges = len(ordered_badge_images)

        # Draw BADGES header with page info - light purple, bold font like reference
        badges_header = f"BADGES"
        badges_color = (200, 150, 255)  # Light purple color like the reference
        draw.text((badges_x, badges_y), badges_header, fill=badges_color, font=badges_font)

        # Grid: 2 rows x 3 cols
        for i in range(badges_per_page):
            row = i // 3
            col = i % 3
            badge_x = badges_x + col * 90
            badge_y = badges_y + 50 + row * 90

            idx = start_badge + i

            # Check if this badge is unlocked
            has_badge = False
            image_path = None
            if idx < total_badges:
                image_path = ordered_badge_images[idx]
                
                # Special case: 5th badge (Apex Reseller) is manually controlled
                if idx == 4:  # 5th badge (0-indexed)
                    # Check if user has manual apex reseller unlock
                    apex_unlock = await self.bot.db.fetchrow(
                        "SELECT unlocked FROM apex_reseller_unlocks WHERE guild_id=%s AND user_id=%s",
                        (member.guild.id, member.id)
                    )
                    has_badge = bool(apex_unlock and apex_unlock[0])
                    
                    # Also check if user has the apex reseller role
                    if not has_badge:
                        apex_role_row = await self.bot.db.fetchrow(
                            "SELECT apex_reseller_role_id FROM guild_settings WHERE guild_id=%s",
                            (member.guild.id,)
                        )
                        if apex_role_row and apex_role_row[0]:
                            apex_role_id = apex_role_row[0]
                            has_badge = apex_role_id in member_role_ids
                else:
                    # Regular badge logic - check if user has the corresponding role
                    if idx < len(badge_levels):
                        level_key = str(badge_levels[idx])
                        role_id = role_map.get(level_key)
                        has_badge = bool(role_id and role_id in member_role_ids)

            if idx < total_badges and image_path:
                # Simple approach: just show the badge image
                try:
                    bimg = Image.open(image_path).convert("RGBA")
                    bimg = bimg.resize((64, 64), Image.Resampling.LANCZOS)
                    
                    # Remove black background
                    bimg = self.remove_black_background(bimg)
                    
                    if has_badge:
                        # Unlocked badge - show in full color
                        img.paste(bimg, (badge_x, badge_y), bimg)
                    else:
                        r, g, b, a = bimg.split()

# Convert RGB to grayscale
                        gray = Image.merge("RGB", (r, g, b)).convert("L")

# Merge grayscale with original alpha (transparency)
                        bimg_gray = Image.merge("RGBA", (gray, gray, gray, a))

# Paste with transparency preserved
                        img.paste(bimg_gray, (badge_x, badge_y), bimg_gray)
                        
                except Exception:
                    # If image fails, don't draw anything - just leave empty space
                    pass
            else:
                # Empty slot: no background, no placeholder - just empty space
                pass
        
        # Add navigation hint if there are more pages
        if (start_badge + badges_per_page) < total_badges:
            next_x = badges_x
            next_y = badges_y + 2 * 90 + 10
            draw.text((next_x, next_y), "→ Next Page", fill=sub_text_color, font=small_font)
            draw.text((next_x, next_y + 15), f"!profile {member.name} {page + 1}", 
                     fill=(120, 120, 120), font=small_font)

        # Convert to bytes
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        return img_bytes

    def draw_full_gradient_background(self, img: Image.Image, draw: ImageDraw.Draw, width: int, height: int) -> None:
        """Draw a deep purple vertical gradient with subtle wave lines (like the reference)."""
        import math

        # Base gradient: dark violet at top to deeper purple at bottom
        for y in range(height):
            ratio = y / height
            r = int(45 + (25 - 45) * ratio)
            g = int(20 + (10 - 20) * ratio)
            b = int(80 + (50 - 80) * ratio)
            draw.line([(0, y), (width, y)], fill=(r, g, b))

        # Wave overlay on separate transparent layer
        overlay = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        o = ImageDraw.Draw(overlay)

        wave_color = (90, 60, 130, 40)  # subtle lighter purple with alpha
        spacing = 18
        amplitude = 8
        frequency = 2 * math.pi / 280  # wavelength

        for base_y in range(120, height + 60, spacing):
            points = []
            phase = (base_y % 50) / 50.0 * math.pi
            for x in range(0, width, 4):
                y = base_y + int(math.sin(x * frequency + phase) * amplitude)
                points.append((x, y))
            # Draw as polyline
            for i in range(len(points) - 1):
                o.line([points[i], points[i + 1]], fill=wave_color, width=2)

        # Composite waves onto the base image
        img.paste(overlay, (0, 0), overlay)

    def draw_banner_gradient(self, draw: ImageDraw.Draw, x: int, y: int, width: int, height: int) -> None:
        """Fallback: draw a nebula-like purple banner gradient."""
        import random

        for i in range(height):
            ratio = i / height
            base_r = int(70 + (120 - 70) * ratio)
            base_g = int(30 + (40 - 30) * ratio)
            base_b = int(110 + (160 - 110) * ratio)

            variation = 8
            r = max(0, min(255, base_r + random.randint(-variation, variation)))
            g = max(0, min(255, base_g + random.randint(-variation, variation)))
            b = max(0, min(255, base_b + random.randint(-variation, variation)))
            draw.line([(x, y + i), (x + width, y + i)], fill=(r, g, b))

    async def get_user_avatar(self, member: discord.Member) -> Optional[Image.Image]:
        """Download and return user's avatar as PIL Image."""
        try:
            avatar_url = member.display_avatar.url
            async with aiohttp.ClientSession() as session:
                async with session.get(avatar_url) as response:
                    if response.status == 200:
                        avatar_data = await response.read()
                        return Image.open(io.BytesIO(avatar_data))
        except Exception:
            pass
        return None

    def remove_black_background(self, img: Image.Image) -> Image.Image:
        """Remove ALL background colors from badge images using PIL's quantize method."""
        # Convert to RGBA if not already
        if img.mode != 'RGBA':
            img = img.convert('RGBA')
        
        # Use PIL's quantize to reduce colors and then remove background
        # First, convert to P mode with transparency
        img_p = img.convert('P', palette=Image.ADAPTIVE, colors=255)
        
        # Create a mask for the background (assuming black is the most common color)
        # Get the most common color (likely the background)
        colors = img_p.getcolors(maxcolors=256)
        if colors:
            # Sort by count, most common first
            colors.sort(key=lambda x: x[0], reverse=True)
            background_color = colors[0][1]  # Most common color
            
            # Create mask - everything that's NOT the background color
            mask = Image.new('L', img_p.size, 0)
            for y in range(img_p.size[1]):
                for x in range(img_p.size[0]):
                    if img_p.getpixel((x, y)) != background_color:
                        mask.putpixel((x, y), 255)
            
            # Apply mask to original RGBA image
            img.putalpha(mask)
        
        return img

    async def get_user_rank(self, guild_id: int, user_id: int, user_xp: int) -> int:
        """Calculate user's rank based on XP."""
        try:
            # Count users with higher XP
            result = await self.bot.db.fetchrow(
                "SELECT COUNT(*) FROM users WHERE guild_id=%s AND xp > %s",
                (guild_id, user_xp)
            )
            if result:
                return int(result[0]) + 1
        except Exception:
            pass
        return 1


async def setup(bot: commands.Bot) -> None:
    if "Profile" not in bot.cogs:
        await bot.add_cog(Profile(bot))
    else:
        print("Profile cog already loaded, skipping...")
