import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime, timezone

import database


def mod_only():
    """Requires the invoker to have Manage Messages permission."""
    async def predicate(interaction: discord.Interaction) -> bool:
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message(
                "You need **Manage Messages** permission to use this command.", ephemeral=True
            )
            return False
        return True
    return app_commands.check(predicate)


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ── Helpers ───────────────────────────────────────────────────────────────

    async def _send_log(self, guild: discord.Guild, embed: discord.Embed):
        channel_id = await database.get_log_channel(guild.id)
        if channel_id:
            channel = guild.get_channel(channel_id)
            if channel:
                try:
                    await channel.send(embed=embed)
                except discord.Forbidden:
                    pass

    # ── /warn ─────────────────────────────────────────────────────────────────

    @app_commands.command(name="warn", description="Issue a warning to a user")
    @app_commands.describe(user="The user to warn", reason="Reason for the warning")
    @mod_only()
    async def warn(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        reason: str,
    ):
        if user.bot:
            return await interaction.response.send_message("Cannot warn bots.", ephemeral=True)

        warn_id = await database.add_warning(
            user.id, interaction.guild_id, interaction.user.id, reason
        )
        total = await database.count_warnings(user.id, interaction.guild_id)

        # DM the warned user
        try:
            dm_embed = discord.Embed(
                title="You have been warned",
                color=discord.Color.orange(),
                timestamp=datetime.now(timezone.utc),
            )
            dm_embed.add_field(name="Server", value=interaction.guild.name, inline=True)
            dm_embed.add_field(name="Moderator", value=str(interaction.user), inline=True)
            dm_embed.add_field(name="Reason", value=reason, inline=False)
            dm_embed.set_footer(text=f"Warning #{total}")
            await user.send(embed=dm_embed)
            dm_status = "DM sent"
        except discord.Forbidden:
            dm_status = "DM blocked"

        # Respond in channel
        embed = discord.Embed(
            title="Warning Issued",
            color=discord.Color.orange(),
            timestamp=datetime.now(timezone.utc),
        )
        embed.add_field(name="User", value=user.mention, inline=True)
        embed.add_field(name="Moderator", value=interaction.user.mention, inline=True)
        embed.add_field(name="Reason", value=reason, inline=False)
        embed.set_footer(text=f"Warning #{warn_id} | Total warnings: {total} | {dm_status}")
        await interaction.response.send_message(embed=embed)

        # Log
        log_embed = discord.Embed(
            title="Member Warned",
            color=discord.Color.orange(),
            timestamp=datetime.now(timezone.utc),
        )
        log_embed.add_field(name="User", value=f"{user} ({user.id})", inline=True)
        log_embed.add_field(name="Moderator", value=str(interaction.user), inline=True)
        log_embed.add_field(name="Reason", value=reason, inline=False)
        log_embed.set_footer(text=f"Warning #{warn_id}")
        await self._send_log(interaction.guild, log_embed)

    # ── /warnings ─────────────────────────────────────────────────────────────

    @app_commands.command(name="warnings", description="Show warning history for a user")
    @app_commands.describe(user="The user to look up")
    @mod_only()
    async def warnings(self, interaction: discord.Interaction, user: discord.Member):
        records = await database.get_warnings(user.id, interaction.guild_id)

        embed = discord.Embed(
            title=f"Warnings for {user}",
            color=discord.Color.orange(),
        )
        embed.set_thumbnail(url=user.display_avatar.url)

        if not records:
            embed.description = "No warnings on record."
        else:
            for rec in records[:10]:  # Cap display at 10
                ts = rec["timestamp"][:10]
                embed.add_field(
                    name=f"#{rec['id']} — {ts}",
                    value=f"**Reason:** {rec['reason']}\n**Mod ID:** {rec['moderator_id']}",
                    inline=False,
                )
            if len(records) > 10:
                embed.set_footer(text=f"Showing 10 of {len(records)} warnings")
            else:
                embed.set_footer(text=f"Total warnings: {len(records)}")

        await interaction.response.send_message(embed=embed)

    # ── /purge ────────────────────────────────────────────────────────────────

    @app_commands.command(name="purge", description="Delete the last N messages in this channel")
    @app_commands.describe(count="Number of messages to delete (1–100)")
    @mod_only()
    async def purge(self, interaction: discord.Interaction, count: app_commands.Range[int, 1, 100]):
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=count)
        await interaction.followup.send(
            f"Deleted **{len(deleted)}** message(s).", ephemeral=True
        )

        log_embed = discord.Embed(
            title="Messages Purged",
            color=discord.Color.red(),
            timestamp=datetime.now(timezone.utc),
        )
        log_embed.add_field(name="Channel", value=interaction.channel.mention, inline=True)
        log_embed.add_field(name="Count", value=str(len(deleted)), inline=True)
        log_embed.add_field(name="Moderator", value=str(interaction.user), inline=True)
        await self._send_log(interaction.guild, log_embed)

    # ── /slowmode ─────────────────────────────────────────────────────────────

    @app_commands.command(name="slowmode", description="Set slowmode delay for this channel")
    @app_commands.describe(seconds="Seconds between messages (0 to disable, max 21600)")
    @mod_only()
    async def slowmode(
        self,
        interaction: discord.Interaction,
        seconds: app_commands.Range[int, 0, 21600],
    ):
        await interaction.channel.edit(slowmode_delay=seconds)
        if seconds == 0:
            msg = "Slowmode has been **disabled** in this channel."
        else:
            msg = f"Slowmode set to **{seconds}s** in this channel."
        await interaction.response.send_message(msg)

        log_embed = discord.Embed(
            title="Slowmode Updated",
            color=discord.Color.blue(),
            timestamp=datetime.now(timezone.utc),
        )
        log_embed.add_field(name="Channel", value=interaction.channel.mention, inline=True)
        log_embed.add_field(name="Delay", value=f"{seconds}s", inline=True)
        log_embed.add_field(name="Moderator", value=str(interaction.user), inline=True)
        await self._send_log(interaction.guild, log_embed)

    # ── /setlogchannel ────────────────────────────────────────────────────────

    @app_commands.command(name="setlogchannel", description="Set the channel for moderation logs")
    @app_commands.describe(channel="The channel to send logs to")
    @app_commands.checks.has_permissions(administrator=True)
    async def setlogchannel(
        self, interaction: discord.Interaction, channel: discord.TextChannel
    ):
        await database.set_log_channel(interaction.guild_id, channel.id)
        await interaction.response.send_message(
            f"Log channel set to {channel.mention}.", ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
