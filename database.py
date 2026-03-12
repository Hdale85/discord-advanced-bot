import aiosqlite
import json
from datetime import datetime

DB_PATH = "bot.db"


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                guild_id INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS config (
                guild_id INTEGER PRIMARY KEY,
                log_channel_id INTEGER,
                banned_words TEXT DEFAULT '[]'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                fire_at TEXT NOT NULL
            )
        """)
        await db.commit()


# ── Warnings ──────────────────────────────────────────────────────────────────

async def add_warning(user_id: int, guild_id: int, moderator_id: int, reason: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO warnings (user_id, guild_id, moderator_id, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
            (user_id, guild_id, moderator_id, reason, datetime.utcnow().isoformat()),
        )
        await db.commit()
        return cursor.lastrowid


async def get_warnings(user_id: int, guild_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM warnings WHERE user_id = ? AND guild_id = ? ORDER BY timestamp DESC",
            (user_id, guild_id),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def count_warnings(user_id: int, guild_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM warnings WHERE user_id = ? AND guild_id = ?",
            (user_id, guild_id),
        )
        row = await cursor.fetchone()
        return row[0] if row else 0


# ── Config ────────────────────────────────────────────────────────────────────

async def _ensure_guild_config(db: aiosqlite.Connection, guild_id: int):
    await db.execute(
        "INSERT OR IGNORE INTO config (guild_id, log_channel_id, banned_words) VALUES (?, NULL, '[]')",
        (guild_id,),
    )


async def get_log_channel(guild_id: int) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT log_channel_id FROM config WHERE guild_id = ?", (guild_id,)
        )
        row = await cursor.fetchone()
        return row[0] if row else None


async def set_log_channel(guild_id: int, channel_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_guild_config(db, guild_id)
        await db.execute(
            "UPDATE config SET log_channel_id = ? WHERE guild_id = ?",
            (channel_id, guild_id),
        )
        await db.commit()


async def get_banned_words(guild_id: int) -> list[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT banned_words FROM config WHERE guild_id = ?", (guild_id,)
        )
        row = await cursor.fetchone()
        return json.loads(row[0]) if row and row[0] else []


async def set_banned_words(guild_id: int, words: list[str]):
    async with aiosqlite.connect(DB_PATH) as db:
        await _ensure_guild_config(db, guild_id)
        await db.execute(
            "UPDATE config SET banned_words = ? WHERE guild_id = ?",
            (json.dumps(words), guild_id),
        )
        await db.commit()


# ── Reminders ─────────────────────────────────────────────────────────────────

async def add_reminder(user_id: int, channel_id: int, message: str, fire_at: datetime) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO reminders (user_id, channel_id, message, fire_at) VALUES (?, ?, ?, ?)",
            (user_id, channel_id, message, fire_at.isoformat()),
        )
        await db.commit()
        return cursor.lastrowid


async def get_due_reminders(now: datetime) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM reminders WHERE fire_at <= ?", (now.isoformat(),)
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def delete_reminder(reminder_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        await db.commit()
