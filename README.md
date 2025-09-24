## Discord Gamification Bot

Features:
- XP and power levels with role rewards
- Daily quests with bonus XP and redeemable points
- Streak tracking in a specific channel
- Weekly quests and stage attendance tracking (15 minutes)
- Admin command `!stageadd` to add points to current call attendees
- Scheduled resets: daily at midnight EST, weekly Sunday midnight EST

### Setup
1. Create a Discord application and bot, add it to your server with privileged intents (Members, Message Content, Presences, Guild Voice States).
2. Copy `.env.example` to `.env` and fill in values.
3. Create the database (MySQL 8+). The bot auto-creates tables on first run.
4. Run:
```bash
py -3 -m venv .venv
. \.venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

### Admin Commands
- `!profile [@user]`: Show XP, power level, points, and streak
- `!stageadd [points]`: Adds points to members in the current Stage/Voice channel

### Notes
- Timezone is America/New_York for resets.
- Power level role thresholds are configurable in `.env`.


