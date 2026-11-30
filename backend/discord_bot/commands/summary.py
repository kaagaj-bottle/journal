import discord
from django.contrib.auth.models import User
from django.db.models import Sum
from django.utils import timezone
from django.utils.timezone import localdate

from core.models import Absence, CheckIn, Holiday
from discord_bot.commands.holidays import get_upcoming_holidays_text
from discord_bot.utils import count_working_days
from project.env import ENV


async def summary(user: User, message: discord.Message):
    output = ""

    # attendence table
    table: list[str] = []
    async for u in User.objects.filter(is_active=True):
        joined = localdate(u.date_joined)
        today = localdate(timezone.now())
        total_days = count_working_days(joined, today)
        # holidays falling on a weekly day off are already excluded above
        holidays_count = len(
            [
                d
                async for d in Holiday.objects.filter(
                    date__gte=joined, date__lte=today
                ).values_list("date", flat=True)
                if d.weekday() not in ENV.weekly_off_days
            ]
        )
        check_ins = await CheckIn.objects.filter(user=u).acount()
        absences = (
            await Absence.objects.filter(user=u, is_paid=True).aaggregate(Sum("days"))
        )["days__sum"] or 0
        days_to_cover = total_days - holidays_count - check_ins - absences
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
