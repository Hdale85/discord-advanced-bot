import re
import asyncio
from datetime import datetime, timezone, timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

import database

# Emoji reactions for poll options
POLL_EMOJIS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]

# Supported time suffixes: 10m, 1h, 2d
TIME_PATTERN = re.compile(r"^(\d+)([mhd])$")


def parse_duration(raw: str) -> timedelta | None:
    m = TIME_PATTERN.match(raw.strip().lower())
    if not m:
        return None
    value, unit = int(m.group(1)), m.group(2)
    if unit == "m":
        return timedelta(minutes=value)
    if unit == "h":
        return timedelta(hours=value)
    if unit == "d":
        return timedelta(days=value)
    return None


class Utility(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.reminder_loop.start()

    def cog_unload(self):
        self.reminder_loop.cancel()

    # ── /userinfo ─────────────────────────────────────────────────────────────

    @app_commands.command(name="userinfo", description="Show info about a user")
    @app_commands.describe(user="The user to look up (defaults to you)")
    async def userinfo(
        self,
        interaction: discord.Interaction,
        user: discord.Member | None = None,
    ):
        member = user or interaction.user
        warn_count = await database.count_warnings(member.id, interaction.guild_id)

        now = datetime.now(timezone.utc)
        account_age = now - member.created_at
        join_age = now - member.joined_at if member.joined_at else None

        roles = [r.mention for r in reversed(member.roles) if r.name != "@everyone"]

        embed = discord.Embed(
            title=str(member),
            color=member.color if member.color.value else discord.Color.blurple(),
            timestamp=now,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="ID", value=str(member.id), inline=True)
        embed.add_field(name="Nickname", value=member.nick or "None", inline=True)
        embed.add_field(name="Bot", value="Yes" if member.bot else "No", inline=True)
        embed.add_field(
            name="Account Created",
            value=f"<t:{int(member.created_at.timestamp())}:F>\n({account_age.days} days ago)",
            inline=True,
        )
        embed.add_field(
            name="Joined Server",
            value=(
                f"<t:{int(member.joined_at.timestamp())}:F>\n({join_age.days} days ago)"
                if join_age else "Unknown"
            ),
            inline=True,
        )
        embed.add_field(name="Warnings", value=str(warn_count), inline=True)
        embed.add_field(
            name=f"Roles ({len(roles)})",
            value=" ".join(roles[:20]) or "None",
            inline=False,
        )
        embed.set_footer(text=f"Requested by {interaction.user}")
        await interaction.response.send_message(embed=embed)

    # ── /serverinfo ───────────────────────────────────────────────────────────

    @app_commands.command(name="serverinfo", description="Show information about this server")
    async def serverinfo(self, interaction: discord.Interaction):
        guild = interaction.guild
        now = datetime.now(timezone.utc)
        age = now - guild.created_at

        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels)
        categories = len(guild.categories)

        boost_tiers = {0: "None", 1: "Level 1", 2: "Level 2", 3: "Level 3"}

        embed = discord.Embed(
            title=guild.name,
            color=discord.Color.blurple(),
            timestamp=now,
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.add_field(name="Owner", value=f"<@{guild.owner_id}>", inline=True)
        embed.add_field(name="ID", value=str(guild.id), inline=True)
        embed.add_field(
            name="Created",
            value=f"<t:{int(guild.created_at.timestamp())}:F>\n({age.days} days ago)",
            inline=True,
        )
        embed.add_field(name="Members", value=str(guild.member_count), inline=True)
        embed.add_field(name="Roles", value=str(len(guild.roles)), inline=True)
        embed.add_field(name="Boost Level", value=boost_tiers.get(guild.premium_tier, "Unknown"), inline=True)
        embed.add_field(name="Boosts", value=str(guild.premium_subscription_count), inline=True)
        embed.add_field(name="Text Channels", value=str(text_channels), inline=True)
        embed.add_field(name="Voice Channels", value=str(voice_channels), inline=True)
        embed.add_field(name="Categories", value=str(categories), inline=True)
        embed.add_field(
            name="Verification Level",
            value=str(guild.verification_level).replace("_", " ").title(),
            inline=True,
        )
        embed.set_footer(text=f"Requested by {interaction.user}")
        await interaction.response.send_message(embed=embed)

    # ── /poll ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="poll", description="Create a poll with up to 5 options")
    @app_commands.describe(
        question="Poll question",
        option1="Option 1",
        option2="Option 2",
        option3="Option 3 (optional)",
        option4="Option 4 (optional)",
        option5="Option 5 (optional)",
    )
    async def poll(
        self,
        interaction: discord.Interaction,
        question: str,
        option1: str,
        option2: str,
        option3: str | None = None,
        option4: str | None = None,
        option5: str | None = None,
    ):
        options = [o for o in [option1, option2, option3, option4, option5] if o]

        embed = discord.Embed(
            title=f"📊 {question}",
            color=discord.Color.green(),
            timestamp=datetime.now(timezone.utc),
        )
        description_lines = []
        for i, option in enumerate(options):
            description_lines.append(f"{POLL_EMOJIS[i]} {option}")
        embed.description = "\n".join(description_lines)
        embed.set_footer(text=f"Poll by {interaction.user}")

        await interaction.response.send_message(embed=embed)
        message = await interaction.original_response()

        for i in range(len(options)):
            await message.add_reaction(POLL_EMOJIS[i])

    # ── /remind ───────────────────────────────────────────────────────────────

    @app_commands.command(name="remind", description="Set a reminder (e.g. 10m, 1h, 2d)")
    @app_commands.describe(time="Duration until reminder (e.g. 10m, 1h, 2d)", message="What to remind you about")
    async def remind(self, interaction: discord.Interaction, time: str, message: str):
        delta = parse_duration(time)
        if delta is None:
            return await interaction.response.send_message(
                "Invalid time format. Use `10m`, `1h`, or `2d`.", ephemeral=True
            )

        fire_at = datetime.now(timezone.utc) + delta
        await database.add_reminder(interaction.user.id, interaction.channel_id, message, fire_at)

        ts = int(fire_at.timestamp())
        await interaction.response.send_message(
            f"Got it! I'll remind you at <t:{ts}:F> (<t:{ts}:R>): **{message}**",
            ephemeral=True,
        )

    # ── Reminder task loop ────────────────────────────────────────────────────

    @tasks.loop(seconds=30)
    async def reminder_loop(self):
        now = datetime.now(timezone.utc)
        due = await database.get_due_reminders(now)
        for reminder in due:
            await database.delete_reminder(reminder["id"])
            user = self.bot.get_user(reminder["user_id"])
            if user is None:
                try:
                    user = await self.bot.fetch_user(reminder["user_id"])
                except discord.NotFound:
                    continue
            try:
                embed = discord.Embed(
                    title="⏰ Reminder",
                    description=reminder["message"],
                    color=discord.Color.blurple(),
                    timestamp=now,
                )
                await user.send(embed=embed)
            except discord.Forbidden:
                # If DM fails, try the original channel
                channel = self.bot.get_channel(reminder["channel_id"])
                if channel:
                    try:
                        await channel.send(
                            f"{user.mention} ⏰ Reminder: {reminder['message']}"
                        )
                    except discord.Forbidden:
                        pass

    @reminder_loop.before_loop
    async def before_reminder_loop(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(Utility(bot))
