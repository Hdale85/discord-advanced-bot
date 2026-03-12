import time
from collections import defaultdict
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

import database

# Rate-limit config: 5 messages within 10 seconds triggers a warning
RATE_LIMIT_MESSAGES = 5
RATE_LIMIT_WINDOW = 10  # seconds


class AutoMod(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # {guild_id: {user_id: [timestamps]}}
        self._message_times: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))

    # ── Helper: send log ──────────────────────────────────────────────────────

    async def _send_log(self, guild: discord.Guild, embed: discord.Embed):
        channel_id = await database.get_log_channel(guild.id)
        if channel_id:
            channel = guild.get_channel(channel_id)
            if channel:
                try:
                    await channel.send(embed=embed)
                except discord.Forbidden:
                    pass

    # ── Helper: auto-warn ─────────────────────────────────────────────────────

    async def _auto_warn(self, member: discord.Member, reason: str):
        guild = member.guild
        bot_member = guild.me
        warn_id = await database.add_warning(
            member.id, guild.id, bot_member.id, reason
        )
        total = await database.count_warnings(member.id, guild.id)

        try:
            embed = discord.Embed(
                title="You have been automatically warned",
                color=discord.Color.red(),
                timestamp=datetime.now(timezone.utc),
            )
            embed.add_field(name="Server", value=guild.name, inline=True)
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.set_footer(text=f"Warning #{total}")
            await member.send(embed=embed)
        except discord.Forbidden:
            pass

        log_embed = discord.Embed(
            title="[AutoMod] Member Warned",
            color=discord.Color.red(),
            timestamp=datetime.now(timezone.utc),
        )
        log_embed.add_field(name="User", value=f"{member} ({member.id})", inline=True)
        log_embed.add_field(name="Reason", value=reason, inline=False)
        log_embed.set_footer(text=f"Warning #{warn_id}")
        await self._send_log(guild, log_embed)

    # ── on_message: banned words + rate limit ─────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        # Skip users with Manage Messages (moderators)
        if message.author.guild_permissions.manage_messages:
            return

        guild_id = message.guild.id
        member = message.author

        # 1. Banned words check
        banned_words = await database.get_banned_words(guild_id)
        content_lower = message.content.lower()
        triggered_word = next((w for w in banned_words if w.lower() in content_lower), None)

        if triggered_word:
            try:
                await message.delete()
            except discord.Forbidden:
                pass

            try:
                await message.channel.send(
                    f"{member.mention} Your message was removed for containing a banned word.",
                    delete_after=5,
                )
            except discord.Forbidden:
                pass

            await self._auto_warn(member, f"Used a banned word: `{triggered_word}`")
            return  # Don't double-warn from rate limit in same message

        # 2. Rate limiting
        now = time.monotonic()
        times = self._message_times[guild_id][member.id]
        times.append(now)
        # Prune old timestamps outside the window
        self._message_times[guild_id][member.id] = [
            t for t in times if now - t <= RATE_LIMIT_WINDOW
        ]
        if len(self._message_times[guild_id][member.id]) >= RATE_LIMIT_MESSAGES:
            # Reset their counter after warning to avoid spamming warnings
            self._message_times[guild_id][member.id] = []
            await self._auto_warn(
                member,
                f"Sending messages too quickly ({RATE_LIMIT_MESSAGES}+ in {RATE_LIMIT_WINDOW}s)",
            )
            try:
                await message.channel.send(
                    f"{member.mention} Slow down! You're sending messages too quickly.",
                    delete_after=5,
                )
            except discord.Forbidden:
                pass

    # ── /addbannedword ────────────────────────────────────────────────────────

    @app_commands.command(name="addbannedword", description="Add a word to the auto-mod banned list")
    @app_commands.describe(word="Word to ban")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def addbannedword(self, interaction: discord.Interaction, word: str):
        words = await database.get_banned_words(interaction.guild_id)
        word = word.lower().strip()
        if word in words:
            return await interaction.response.send_message(
                f"`{word}` is already banned.", ephemeral=True
            )
        words.append(word)
        await database.set_banned_words(interaction.guild_id, words)
        await interaction.response.send_message(
            f"Added `{word}` to the banned words list. Total: {len(words)}.", ephemeral=True
        )

    # ── /removebannedword ─────────────────────────────────────────────────────

    @app_commands.command(name="removebannedword", description="Remove a word from the banned list")
    @app_commands.describe(word="Word to unban")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def removebannedword(self, interaction: discord.Interaction, word: str):
        words = await database.get_banned_words(interaction.guild_id)
        word = word.lower().strip()
        if word not in words:
            return await interaction.response.send_message(
                f"`{word}` is not in the banned words list.", ephemeral=True
            )
        words.remove(word)
        await database.set_banned_words(interaction.guild_id, words)
        await interaction.response.send_message(
            f"Removed `{word}` from the banned words list.", ephemeral=True
        )

    # ── /listbannedwords ──────────────────────────────────────────────────────

    @app_commands.command(name="listbannedwords", description="Show the current banned words list")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def listbannedwords(self, interaction: discord.Interaction):
        words = await database.get_banned_words(interaction.guild_id)
        if not words:
            return await interaction.response.send_message(
                "No banned words configured.", ephemeral=True
            )
        formatted = ", ".join(f"`{w}`" for w in words)
        await interaction.response.send_message(
            f"**Banned words ({len(words)}):** {formatted}", ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(AutoMod(bot))
