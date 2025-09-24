import os
from dataclasses import dataclass
from typing import Dict
from dotenv import load_dotenv


@dataclass
class Config:
    guild_id: int
    success_channel_id: int
    streak_channel_id: int
    db_host: str
    db_port: int
    db_user: str
    db_password: str
    db_name: str
    xp_per_message: int
    xp_per_message_in_success: int
    message_xp_cooldown_seconds: int
    daily_quest_xp: int
    points_per_daily: int
    timezone: str
    power_level_roles: Dict[int, int]

    @staticmethod
    def parse_power_roles(value: str) -> Dict[int, int]:
        result: Dict[int, int] = {}
        if not value:
            return result
        pairs = [p.strip() for p in value.split(",") if p.strip()]
        for pair in pairs:
            lvl_str, role_str = pair.split(":", 1)
            result[int(lvl_str)] = int(role_str)
        return result

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        return cls(
            guild_id=int(os.getenv("GUILD_ID", "0")),
            success_channel_id=int(os.getenv("SUCCESS_CHANNEL_ID", "0")),
            streak_channel_id=int(os.getenv("STREAK_CHANNEL_ID", "0")),
            db_host=os.getenv("DB_HOST", "localhost"),
            db_port=int(os.getenv("DB_PORT", "3306")),
            db_user=os.getenv("DB_USER", "root"),
            db_password=os.getenv("DB_PASSWORD", ""),
            db_name=os.getenv("DB_NAME", "discord_gamify"),
            xp_per_message=int(os.getenv("XP_PER_MESSAGE", "5")),
            xp_per_message_in_success=int(os.getenv("XP_PER_MESSAGE_IN_SUCCESS", "10")),
            message_xp_cooldown_seconds=int(os.getenv("MESSAGE_XP_COOLDOWN_SECONDS", "30")),
            daily_quest_xp=int(os.getenv("DAILY_QUEST_XP", "25")),
            points_per_daily=int(os.getenv("POINTS_PER_DAILY", "1")),
            timezone=os.getenv("TIMEZONE", "America/New_York"),
            power_level_roles=cls.parse_power_roles(os.getenv("POWER_LEVEL_ROLES", "")),
        )


