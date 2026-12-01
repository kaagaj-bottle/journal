import discord
import httpx
from django.contrib.auth.models import User
from django.db.models import Sum
from django.utils import timezone

from core.models import Absence, Message, Webhook
from discord_bot.utils import parse_absence_date
from project.env import ENV

DATE_HELP = (
    "Absence not registered: include the date you'll be away as YY-MM-DD,"
    " e.g. `26-12-05 dentist appointment`."
)


async def reject_absence(message: discord.Message, reason: str):
    await message.add_reaction("❌")
    await message.channel.send(
        embed=discord.Embed(
            title="❌ Oops!", description=reason, color=discord.Color.orange()
        )
    )


async def create_absence(user: User, message: discord.Message):
    absent_on = parse_absence_date(message.content)
    if absent_on is None:
        return await reject_absence(message, DATE_HELP)
    if await Absence.objects.filter(user=user, date=absent_on).aexists():
        return await reject_absence(
            message, f"Absence not registered: you already have one for {absent_on}."
        )

    now = timezone.now()
    start_of_month = now.replace(day=1)
    total_absences = (
        await Absence.objects.filter(
            user=user,
            date_created__gt=start_of_month,
        ).aaggregate(Sum("days"))
    )["days__sum"] or 0

    is_paid = total_absences < ENV.ABSENCES_ALLOWED_PER_MONTH
    absence = await Absence.objects.acreate(
        user=user,
        message=message.content,
        date=absent_on,
        is_paid=is_paid,
    )
    await Message.objects.acreate(id=message.id, absence=absence)
    await message.add_reaction("🫡" if is_paid else "❌")

    webhooks: list[Webhook] = []
    async for webhook in Webhook.objects.all():
        webhooks.append(webhook)

    if webhooks:
        payload = {
            "username": "Sandbox Journal",
            "content": f"absence - {user.username} - {message.content}",
        }
        headers = {"Content-Type": "application/json"}

        async with httpx.AsyncClient() as client:
            for webhook in webhooks:
                try:
                    response = await client.post(
                        webhook.webhook_url, json=payload, headers=headers
                    )
                    response.raise_for_status()
                except httpx.HTTPStatusError as e:
                    return await message.channel.send(
                        embed=discord.Embed(
                            title="❌ Oops!",
                            description=(
                                "Failed to send webhook:"
                                f" {e.response.status_code}, {e.response.text}"
                            ),
                        )
                    )
                except httpx.RequestError as e:
                    return await message.channel.send(
                        embed=discord.Embed(
                            title="❌ Oops!",
                            description=f"An error occurred while requesting {e}.",
                        )
                    )
