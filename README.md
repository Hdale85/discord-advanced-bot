# Discord Advanced Bot

A full-featured Discord bot built with **discord.py 2.x** featuring slash commands, moderation tools, auto-moderation, structured logging, and persistent reminders backed by SQLite.

---

## Features

| Category | Commands / Features |
|---|---|
| **Moderation** | `/warn`, `/warnings`, `/purge`, `/slowmode`, `/setlogchannel` |
| **Utility** | `/userinfo`, `/serverinfo`, `/poll`, `/remind` |
| **Auto-Mod** | Banned-word filter, rate-limit detection, `/addbannedword`, `/removebannedword`, `/listbannedwords` |
| **Logging** | Message deletes/edits, member join/leave, all moderation actions |

---

## Setup

### 1. Clone & install dependencies

```bash
git clone <repo-url>
cd discord-advanced-bot
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Create your bot application

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications).
2. Click **New Application** → give it a name → **Create**.
3. Navigate to **Bot** → click **Add Bot**.
4. Under **Privileged Gateway Intents**, enable:
   - **Server Members Intent**
   - **Message Content Intent**
5. Click **Reset Token** and copy your token.

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```env
DISCORD_TOKEN=your-bot-token-here
GUILD_ID=your-server-id          # Optional but recommended during development
```

To find your Guild ID: enable **Developer Mode** in Discord settings → right-click your server → **Copy ID**.

### 4. Invite the bot to your server

Replace `YOUR_CLIENT_ID` with your application's Client ID (found on the **OAuth2** page):

```
https://discord.com/oauth2/authorize?client_id=YOUR_CLIENT_ID&permissions=8&scope=bot%20applications.commands
```

**Permissions breakdown** (permission integer `8` = Administrator for simplicity; adjust as needed):

| Permission | Why |
|---|---|
| Manage Messages | `/purge`, auto-mod deletion |
| Manage Channels | `/slowmode` |
| Send Messages | Responses, log channel posts |
| Embed Links | Rich embeds |
| Read Message History | `/purge` |
| View Channels | General access |

For production, calculate the minimum permission integer at [discordapi.com/permissions.html](https://discordapi.com/permissions.html).

### 5. Run the bot

```bash
python bot.py
```

On first run the SQLite database (`bot.db`) is created automatically. Slash commands sync to your guild (instant if `GUILD_ID` is set, otherwise global — up to 1 hour).

---

## Project Structure

```
discord-advanced-bot/
├── bot.py              # Entry point, loads cogs, syncs slash commands
├── config.py           # Reads environment variables
├── database.py         # Async SQLite helpers (aiosqlite)
├── cogs/
│   ├── moderation.py   # /warn, /warnings, /purge, /slowmode, /setlogchannel
│   ├── utility.py      # /userinfo, /serverinfo, /poll, /remind + reminder loop
│   ├── automod.py      # Banned-word filter, rate-limit, management commands
│   └── logging_cog.py  # on_message_delete/edit, member join/leave events
├── requirements.txt
├── .env.example
└── README.md
```

---

## Database Schema

```sql
-- Moderation warnings
CREATE TABLE warnings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    guild_id     INTEGER NOT NULL,
    moderator_id INTEGER NOT NULL,
    reason       TEXT    NOT NULL,
    timestamp    TEXT    NOT NULL   -- ISO-8601 UTC
);

-- Per-guild configuration
CREATE TABLE config (
    guild_id       INTEGER PRIMARY KEY,
    log_channel_id INTEGER,
    banned_words   TEXT DEFAULT '[]'  -- JSON array
);

-- Scheduled reminders
CREATE TABLE reminders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    message    TEXT    NOT NULL,
    fire_at    TEXT    NOT NULL  -- ISO-8601 UTC
);
```

---

## Command Reference

### Moderation (requires Manage Messages)

| Command | Description |
|---|---|
| `/warn @user reason` | Issue a warning, DM the user, log to mod channel |
| `/warnings @user` | Display up to 10 most recent warnings for a user |
| `/purge [count]` | Delete 1–100 recent messages in the current channel |
| `/slowmode [seconds]` | Set channel slowmode (0 = disable, max 21600) |
| `/setlogchannel #channel` | Designate a channel for all mod/event logs (Admin only) |

### Utility

| Command | Description |
|---|---|
| `/userinfo [@user]` | Embed: join date, roles, account age, warning count |
| `/serverinfo` | Embed: member count, channels, roles, boost level |
| `/poll "question" "opt1" "opt2" [...]` | Creates a poll with emoji reactions (up to 5 options) |
| `/remind [time] [message]` | Sets a reminder DM; supports `10m`, `1h`, `2d` formats |

### Auto-Mod Management (requires Manage Guild)

| Command | Description |
|---|---|
| `/addbannedword [word]` | Add a word to the guild's banned-word list |
| `/removebannedword [word]` | Remove a word from the banned-word list |
| `/listbannedwords` | Show all currently banned words |

---

## Auto-Mod Behavior

- **Banned words**: Any message containing a listed word is deleted and the user receives an automatic warning + DM notification.
- **Rate limiting**: If a user sends **5+ messages within 10 seconds**, their counter resets and they receive an automatic warning. A notice is posted in the channel.
- Moderators (users with **Manage Messages**) are exempt from auto-mod checks.

---

## Logging Events

When a log channel is configured with `/setlogchannel`, the following events are posted:

- Message deleted (content, author, channel)
- Message edited (before/after content, jump link)
- Member joined (account age)
- Member left (roles held)
- Warn issued (manual or auto-mod)
- Messages purged
- Slowmode changed

---

## Development Tips

- Set `GUILD_ID` in `.env` while developing so slash commands sync **instantly** to your test server.
- Remove `GUILD_ID` (or leave blank) for production global deployment.
- The reminder loop polls every **30 seconds**; reminders fire within that window of their scheduled time.
- `bot.db` is created in the working directory on first run — add it to `.gitignore`.
