import asyncio
import discord
from discord.ext import commands

import config
import database

COGS = [
    "cogs.moderation",
    "cogs.utility",
    "cogs.automod",
    "cogs.logging_cog",
]


class Bot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.guilds = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        await database.init_db()
        for cog in COGS:
            await self.load_extension(cog)
            print(f"Loaded cog: {cog}")

        # Sync slash commands — guild-scoped for instant dev updates if GUILD_ID set,
        # else global (takes up to 1 hour to propagate).
        if config.GUILD_ID:
            guild = discord.Object(id=int(config.GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            print(f"Slash commands synced to guild {config.GUILD_ID}")
        else:
            await self.tree.sync()
            print("Slash commands synced globally")

    async def on_ready(self):
        print(f"Logged in as {self.user} (ID: {self.user.id})")
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching, name="over the server"
            )
        )


async def main():
    bot = Bot()
    async with bot:
        await bot.start(config.DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
