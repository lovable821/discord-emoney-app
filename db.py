from __future__ import annotations

import aiomysql
from typing import Any, Dict, Optional, Tuple

from config import Config


class Database:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._pool: Optional[aiomysql.Pool] = None

    async def connect(self) -> None:
        if self._pool is not None:
            return
        self._pool = await aiomysql.create_pool(
            host=self._config.db_host,
            port=self._config.db_port,
            user=self._config.db_user,
            password=self._config.db_password,
            db=self._config.db_name,
            autocommit=True,
            minsize=1,
            maxsize=10,
            charset="utf8mb4",
        )

    async def disconnect(self) -> None:
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()
            self._pool = None

    async def migrate(self) -> None:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                async def ensure_column(table: str, column: str, ddl: str) -> None:
                    try:
                        await cur.execute(
                            """
                            SELECT COUNT(*) FROM information_schema.COLUMNS
                            WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME=%s
                            """,
                            (self._config.db_name, table, column),
                        )
                        row = await cur.fetchone()
                        exists = bool(row and int(row[0]) > 0)
                        if not exists:
                            await cur.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")
                    except Exception:
                        pass
                await cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        guild_id BIGINT NOT NULL,
                        user_id BIGINT NOT NULL,
                        xp BIGINT NOT NULL DEFAULT 0,
                        power_level INT NOT NULL DEFAULT 0,
                        points BIGINT NOT NULL DEFAULT 0,
                        last_message_ts BIGINT NULL,
                        PRIMARY KEY (guild_id, user_id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                    """
                )
                await cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS guild_settings (
                        guild_id BIGINT NOT NULL PRIMARY KEY,
                        dashboard_channel_id BIGINT NULL,
                        dashboard_message_id BIGINT NULL,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                    """
                )
                # Ensure columns exist when table was created before these fields were added
                await ensure_column("guild_settings", "success_channel_id", "success_channel_id BIGINT NULL")
                await ensure_column("guild_settings", "streak_channel_id", "streak_channel_id BIGINT NULL")
                await ensure_column("guild_settings", "power_roles_json", "power_roles_json TEXT NULL")
                await ensure_column("guild_settings", "apex_reseller_role_id", "apex_reseller_role_id BIGINT NULL")
                await ensure_column("daily_progress", "messages_completed", "messages_completed TINYINT(1) NOT NULL DEFAULT 0")
                await ensure_column("daily_progress", "success_completed", "success_completed TINYINT(1) NOT NULL DEFAULT 0")
                await ensure_column("daily_progress", "message_count", "message_count INT NOT NULL DEFAULT 0")
                await ensure_column("daily_progress", "success_count", "success_count INT NOT NULL DEFAULT 0")
                await ensure_column("weekly_progress", "messages_completed", "messages_completed TINYINT(1) NOT NULL DEFAULT 0")
                await ensure_column("weekly_progress", "success_completed", "success_completed TINYINT(1) NOT NULL DEFAULT 0")
                await ensure_column("weekly_progress", "message_count", "message_count INT NOT NULL DEFAULT 0")
                await ensure_column("weekly_progress", "success_count", "success_count INT NOT NULL DEFAULT 0")
                await cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS success_channels (
                        guild_id BIGINT NOT NULL,
                        channel_id BIGINT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (guild_id, channel_id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                    """
                )
                await cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS apex_reseller_unlocks (
                        guild_id BIGINT NOT NULL,
                        user_id BIGINT NOT NULL,
                        unlocked TINYINT(1) NOT NULL DEFAULT 1,
                        unlocked_by BIGINT NULL,
                        unlocked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (guild_id, user_id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                    """
                )
                await cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS daily_progress (
                        guild_id BIGINT NOT NULL,
                        user_id BIGINT NOT NULL,
                        day_date DATE NOT NULL,
                        completed TINYINT(1) NOT NULL DEFAULT 0,
                        streak_count INT NOT NULL DEFAULT 0,
                        messages_completed TINYINT(1) NOT NULL DEFAULT 0,
                        success_completed TINYINT(1) NOT NULL DEFAULT 0,
                        message_count INT NOT NULL DEFAULT 0,
                        success_count INT NOT NULL DEFAULT 0,
                        PRIMARY KEY (guild_id, user_id, day_date)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                    """
                )
                await cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS weekly_progress (
                        guild_id BIGINT NOT NULL,
                        user_id BIGINT NOT NULL,
                        week_start DATE NOT NULL,
                        joined_stage_seconds INT NOT NULL DEFAULT 0,
                        completed TINYINT(1) NOT NULL DEFAULT 0,
                        messages_completed TINYINT(1) NOT NULL DEFAULT 0,
                        success_completed TINYINT(1) NOT NULL DEFAULT 0,
                        message_count INT NOT NULL DEFAULT 0,
                        success_count INT NOT NULL DEFAULT 0,
                        PRIMARY KEY (guild_id, user_id, week_start)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                    """
                )

    async def fetchrow(self, query: str, args: Tuple[Any, ...]) -> Optional[Tuple[Any, ...]]:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(query, args)
                return await cur.fetchone()

    async def fetchall(self, query: str, args: Tuple[Any, ...]) -> list[Tuple[Any, ...]]:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(query, args)
                return await cur.fetchall()

    async def execute(self, query: str, args: Tuple[Any, ...] = tuple()) -> None:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(query, args)

    async def execute_with_rowcount(self, query: str, args: Tuple[Any, ...] = tuple()) -> int:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(query, args)
                return int(cur.rowcount)

    async def executemany(self, query: str, rows: Tuple[Tuple[Any, ...], ...]) -> None:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.executemany(query, rows)


