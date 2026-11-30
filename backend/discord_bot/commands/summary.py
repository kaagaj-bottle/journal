import discord
from asgiref.sync import sync_to_async
from django.contrib.auth.models import User

from core.attendance import get_days_to_cover
from core.models import Absence
from discord_bot.commands.holidays import get_upcoming_holidays_text


async def summary(user: User, message: discord.Message):
    output = ""

    # attendence table
    table: list[str] = []
    async for u in User.objects.filter(is_active=True):
        days_to_cover = await sync_to_async(get_days_to_cover)(u)
        day = "day" if days_to_cover == 1 else "days"
        table.append(f"{u.username} has {days_to_cover} {day} to cover.")
    table_str = "\n".join(table)
    output += f"**Attendance:**\n{table_str}\n\n"

    # upcoming holiday
    content = await get_upcoming_holidays_text(days=30)
    output += f"**Upcoming holidays:**\n{content}\n\n"

    # list absence
    absences = Absence.objects.filter(user=user)
    if await absences.acount() <= 0:
        content = "No results."
    else:
        content = "\n".join(
            [
                f"{a.date_created.date()}, {a.days} day(s), {a.message}"
                async for a in absences
            ]
        )
    output += f"**Absences for user {user.username}:**\n{content}\n\n"

    await message.channel.send(
        embed=discord.Embed(
            title="🎉 Summary",
            description=output,
            color=discord.Color.green(),
        )
    )
