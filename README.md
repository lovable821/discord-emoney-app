# Discord Gamify Bot

A Discord bot built with discord.py 2.x that gamifies participation with XP, levels, roles, daily/weekly quests, badges, a profile image, and a leaderboard. Uses MySQL for persistence and Pillow for image rendering.

## Features
- Slash commands only
  - `/powerlevel` — Show a user's profile with badges and stats (image)
  - `/quest` — Show daily and weekly quest progress
  - `/leaderboard` — Show server leaderboard with pagination
  - `/powerhelp` — Show available commands
- XP and levels with cooldowns and bonus XP in a designated success channel
- Level role assignment/removal when users level up or down
- Daily and weekly quests with persistent progress in the database and idempotent completion logic
- Styled quest completion and level up banners (transparent backgrounds, improved visuals)
- Messages (level-up and quest complete) routed to the configured streak channel

## Requirements
- Python 3.10+
- MySQL 8.x (or compatible)
- A Discord bot application/token with message content intent enabled

Install Python dependencies:

```bash
pip install -r requirements.txt
```

## Configuration
Copy `ENV.EXAMPLE` to `.env` and fill in values:

```env
# Discord Bot
DISCORD_TOKEN=
GUILD_ID=
SUCCESS_CHANNEL_ID=
STREAK_CHANNEL_ID=

# MySQL Database
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=discord_gamify

# XP settings
XP_PER_MESSAGE=5
XP_PER_MESSAGE_IN_SUCCESS=10
MESSAGE_XP_COOLDOWN_SECONDS=30

# Daily quest reward
DAILY_QUEST_XP=25
POINTS_PER_DAILY=1

# Timezone for resets
TIMEZONE=America/New_York

# Map of power levels to role IDs (comma separated: level:roleId)
# Example: 5:123456789012345678,10:223456789012345678,20:323456789012345678
POWER_LEVEL_ROLES=
```

Notes:
- `GUILD_ID` should be your server's ID for global sync convenience.
- `SUCCESS_CHANNEL_ID` is where messages count for the “success” quest goal and bonus XP.
- `STREAK_CHANNEL_ID` is where the bot posts level-up and quest completion banners.
- `POWER_LEVEL_ROLES` maps power levels to Discord role IDs. The bot will add/remove these based on the member's level.

## Database
The bot manages its own schema on startup via migrations. Provide a database with a user that has DDL/DML privileges.

Example MySQL setup:
```sql
CREATE DATABASE discord_gamify CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'botuser'@'%' IDENTIFIED BY 'strongpassword';
GRANT ALL PRIVILEGES ON discord_gamify.* TO 'botuser'@'%';
FLUSH PRIVILEGES;
```
Update `.env` with `DB_HOST`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME` accordingly.

## Running the bot
From the project root:
```bash
python bot.py
```
On first run, the bot:
- Connects to MySQL and runs migrations
- Loads all cogs
- Syncs slash commands (`/powerlevel`, `/quest`, `/leaderboard`, `/powerhelp`)

If slash commands don’t appear, ensure the bot is in your server and wait a minute for global sync, or temporarily set guild-only sync logic if needed.

## Discord bot settings
Required intents (Developer Portal → Bot → Privileged Gateway Intents):
- Message Content Intent: ON
- Server Members Intent: ON

Recommended permissions when inviting the bot:
- Send Messages, Read Message History
- Attach Files, Embed Links, Use External Emojis
- Manage Roles (for level role assignment)

## Commands
- `/powerlevel [member]` — Show profile with badges and stats as an image
- `/quest [member]` — Show daily and weekly quest progress
- `/leaderboard [page]` — Show leaderboard with interactive pagination buttons
- `/powerhelp` — Show available commands

Notes:
- Prefix commands like `!power`, `!powerlevel`, `!quest`, `!leaderboard` have been removed.
- The leaderboard shows the caller’s rank even if not on the current page and uses mentions.

## Images and Fonts
- Profile and banners are generated with Pillow and use a transparent canvas.
- Badge images are processed to remove backgrounds and honor locked/unlocked states.
- If you want to customize fonts, place your `.ttf` font file under an assets/fonts directory and update the image generation code to load it. The current setup already uses a bold, fantasy-style font bundled in the project where applicable.

## Troubleshooting
- Slash commands not appearing
  - Ensure the bot has synced commands (on boot we call sync). Wait up to a few minutes for global commands.
  - Verify the bot is in the server and `DISCORD_TOKEN` is correct.
- `AttributeError: module 'discord' has no attribute 'slash_command'`
  - discord.py 2.x uses `discord.app_commands.command`. The codebase is already updated.
- `ModuleNotFoundError: No module named 'discord_slash'`
  - Not required for this project (we use discord.py 2.x app commands). Ensure `discord.py==2.4.0` is installed from `requirements.txt`.
- `AttributeError: 'NoneType' object has no attribute 'id'` when syncing
  - Resolved by removing deprecated `copy_global_to`. Current code uses `self.tree.sync()` only.
- `TypeError: 'Command' object is not callable`
  - Do not call command objects like functions. Handled in current implementation.
- Weekly progress shows 0/100 while DB has counts
  - Week start calculation standardized to Sunday in both message handler and status command.
- Quest completion banners spam
  - Completion logic uses idempotent updates; ensure DB user has proper privileges and migrations ran.
- “Image unavailable” for quest banners
  - Now reads counts from DB and logs generation errors. Check bot logs and ensure PIL is installed.
- Large XP additions cause lag
  - Admin XP add warns about very large values to prevent tight loops in level computation.

## Project Structure
- `bot.py` — Bot entrypoint, loads cogs, syncs slash commands
- `config.py` — Loads configuration from environment
- `db.py` — Async MySQL wrapper and migrations
- `cogs/` — Bot features
  - `leveling.py` — XP, levels, and role assignment
  - `quests.py` — Daily/weekly quest logic and progress tracking
  - `profile.py` — Profile image generation, leaderboard, and image helpers
  - `help.py` — Prefix help for legacy; slash help at `/powerhelp`
  - `slash.py` — Slash commands: `/powerlevel`, `/quest`, `/leaderboard`, `/powerhelp`
- `imagegen.py` — Image rendering utilities for banners and profiles
- `ENV.EXAMPLE` — Template for `.env`
- `requirements.txt` — Python dependencies

## License
Proprietary. All rights reserved.


