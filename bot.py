import asyncio
import logging
import os
from discord.ext import commands
import discord

from config import Config
from db import Database


logging.basicConfig(level=logging.INFO)


intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True
intents.voice_states = True


class GamifyBot(commands.Bot):
    def __init__(self, config: Config, db: Database) -> None:
        super().__init__(command_prefix="!", intents=intents, help_command=None)
        self.config = config
        self.db = db

    async def setup_hook(self) -> None:
        await self.db.connect()
        await self.db.migrate()
        
        # Load extensions with error handling
        extensions = [
            "cogs.leveling",
            "cogs.quests", 
            "cogs.admin",
            "cogs.help",
            "cogs.profile",
            "cogs.slash"
        ]
        
        for ext in extensions:
            try:
                await self.load_extension(ext)
                print(f"Loaded {ext}")
            except Exception as e:
                print(f"Failed to load {ext}: {e}")
        
        # Sync slash commands
        synced = await self.tree.sync()
        print(f"Synced {len(synced)} slash commands")

    async def close(self) -> None:
        await super().close()
        await self.db.disconnect()


async def main() -> None:
    config = Config.from_env()
    db = Database(config)
    bot = GamifyBot(config, db)

    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("DISCORD_TOKEN is not set")

    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())


