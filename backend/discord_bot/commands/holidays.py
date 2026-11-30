from datetime import timedelta

import discord
import httpx
from django.contrib.auth.models import User
from django.utils import timezone

from core.models import Holiday, Message, Webhook
from discord_bot.utils import get_date_from_message


async def get_upcoming_holidays_text(days: int | None = None) -> str:
    """Holidays from today onwards, one per line; limited to `days` if given."""
    today = timezone.localdate()
    holidays = Holiday.objects.filter(date__gte=today).order_by("date")
    if days is not None:
        holidays = holidays.filter(date__lt=today + timedelta(days=days))

    lines = [
        f"{h.date} ({h.date.strftime('%a')}): {h.description}" async for h in holidays
    ]
    return "\n".join(lines) if lines else "No results."


async def list_upcoming_holidays(message: discord.Message):
    await message.channel.send(
        embed=discord.Embed(
            title="📅 Upcoming holidays",
            description=await get_upcoming_holidays_text(),
            color=discord.Color.green(),
        )
    )


async def create_holiday(user: User, message: discord.Message):
    date = get_date_from_message(message.content)

    if await Holiday.objects.filter(date=date).aexists():
        return await message.channel.send(
            embed=discord.Embed(
                title="❌ Oops!",
                description=f"Holiday already exists for date {date}.",
                color=discord.Color.orange(),
            )
        )

    holiday = await Holiday.objects.acreate(
        created_by=user, description=message.content, date=date
    )
    await Message.objects.acreate(id=message.id, holiday=holiday)

    webhooks: list[Webhook] = []
    async for webhook in Webhook.objects.all():
        webhooks.append(webhook)

    if webhooks:
        payload = {
            "username": "Sandbox Check Ins",
            "content": f"holiday - {message.content}",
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

    return await message.add_reaction("👍")
