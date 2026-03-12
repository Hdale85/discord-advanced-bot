import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")  # Optional: for instant slash command sync in dev

if not DISCORD_TOKEN:
    raise ValueError("DISCORD_TOKEN is not set in environment variables")
