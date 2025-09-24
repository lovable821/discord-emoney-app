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
                    CREATE TABLE IF NOT EXISTS daily_progress (
                        guild_id BIGINT NOT NULL,
                        user_id BIGINT NOT NULL,
                        day_date DATE NOT NULL,
                        completed TINYINT(1) NOT NULL DEFAULT 0,
                        streak_count INT NOT NULL DEFAULT 0,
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

    async def execute(self, query: str, args: Tuple[Any, ...] = tuple()) -> None:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(query, args)

    async def executemany(self, query: str, rows: Tuple[Tuple[Any, ...], ...]) -> None:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.executemany(query, rows)


