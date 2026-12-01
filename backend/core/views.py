from datetime import date, datetime, timedelta
from typing import cast

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Min, OuterRef, Subquery
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from core.attendance import count_working_days, missed_check_ins
from core.journal_views import display_names, is_staff, user_tz
from core.models import Absence, CheckIn, Holiday, Journal
from project.env import ENV

# a latest journal this many working days old (or older) is flagged as stale
STALE_WORKING_DAYS = 3


def _when(moment: datetime) -> str:
    """Short label for a past moment, relative to today in the active timezone."""
    local = timezone.localtime(moment)
    days_ago = (timezone.localdate() - local.date()).days
    if days_ago == 0:
        return local.strftime("%H:%M")
    if days_ago == 1:
        return f"Yesterday {local:%H:%M}"
    return local.strftime("%d %b %H:%M")


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    """Everyone sees the whole team; staff and admins see everyone's absences,
    a regular user only their own."""
    viewer = request.user
    assert isinstance(viewer, User)
    is_staff_view = is_staff(viewer)

    with timezone.override(user_tz(viewer)):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)

        latest = Journal.objects.filter(user=OuterRef("pk")).order_by(
            "-date_created", "-pk"
        )
        users = list(
            User.objects.filter(is_active=True).annotate(
                last_message=Subquery(latest.values("message")[:1]),
                last_at=Subquery(latest.values("date_created")[:1]),
            )
        )
        names = display_names(User.objects.filter(pk__in=[u.pk for u in users]))

        checked_in_at = dict(
            CheckIn.objects.filter(date_created__date=today)
            .values("user_id")
            .annotate(first=Min("date_created"))
            .values_list("user_id", "first")
        )
        journals_today = dict(
            Journal.objects.filter(date_created__date=today)
            .values("user_id")
            .annotate(n=Count("pk"))
            .values_list("user_id", "n")
        )
        month_holidays = list(
            Holiday.objects.filter(date__gte=month_start, date__lt=next_month).order_by(
                "date"
            )
        )
        is_day_off = today.weekday() in ENV.weekly_off_days or any(
            h.date == today for h in month_holidays
        )

        # absence = a working day this month (before today) with no check-in;
        # private: staff see everyone's, a regular user only their own
        missed = missed_check_ins(
            users if is_staff_view else [viewer],
            month_start,
            today - timedelta(days=1),
            {h.date for h in month_holidays},
        )
        absence_month = {pk: len(days) for pk, days in missed.items()}

        rows: list[dict[str, object]] = []
        for u in users:
            first = checked_in_at.get(u.pk)
            last_at = cast("datetime | None", u.last_at)  # type: ignore[attr-defined]
            last_message = cast("str | None", u.last_message)  # type: ignore[attr-defined]
            stale = bool(
                last_at
                and count_working_days(
                    timezone.localtime(last_at).date() + timedelta(days=1), today
                )
                >= STALE_WORKING_DAYS
            )
            rows.append(
                {
                    "pk": u.pk,
                    "name": names.get(u.pk, u.username),
                    "username": u.username,
                    "is_me": u.pk == viewer.pk,
                    "checked_in_at": timezone.localtime(first) if first else None,
                    "journals_today": journals_today.get(u.pk, 0),
                    "absence_days": absence_month.get(u.pk, 0) if is_staff_view else 0,
                    "last_message": last_message,
                    "last_when": _when(last_at) if last_at else "",
                    "last_stale": stale,
                }
            )
        # who needs attention first: not checked in, then by name
        rows.sort(
            key=lambda r: (
                not (r["is_me"] and not is_staff_view),
                r["checked_in_at"] is not None or is_day_off,
                str(r["name"]).lower(),
            )
        )

        checked_in = len(checked_in_at)
        tiles = {
            "users": len(rows),
            "checked_in": checked_in,
            "not_yet": max(len(rows) - checked_in, 0),
            "checked_in_pct": round(100 * checked_in / len(rows)) if rows else 0,
            "journals": sum(journals_today.values()),
            "journal_authors": len(journals_today),
            "holidays": len(month_holidays),
            "next_holiday": next((h for h in month_holidays if h.date >= today), None),
            "my_absence": absence_month.get(viewer.pk, 0),
        }
        upcoming = Holiday.objects.filter(
            date__gte=today, date__lt=today + timedelta(days=60)
        ).order_by("date")

        return render(
            request,
            "core/dashboard.html",
            {
                "today": today,
                "tiles": tiles,
                "rows": rows,
                "upcoming": upcoming,
                "is_staff_view": is_staff_view,
                "is_day_off": is_day_off,
            },
        )


@login_required
def absences(request: HttpRequest, pk: int) -> HttpResponse:
    """One person's absences this month, with the messages they left.
    Staff can open anyone's; a regular user only their own."""
    viewer = request.user
    assert isinstance(viewer, User)
    if not is_staff(viewer) and viewer.pk != pk:
        raise PermissionDenied
    person = get_object_or_404(User, pk=pk)

    with timezone.override(user_tz(viewer)):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        holidays = set(
            Holiday.objects.filter(
                date__gte=month_start, date__lt=next_month
            ).values_list("date", flat=True)
        )
        missed = missed_check_ins(
            [person], month_start, today - timedelta(days=1), holidays
        )[person.pk]
        notes: dict[date, Absence] = {
            a.date: a
            for a in Absence.objects.filter(
                user=person, date__gte=month_start, date__lt=next_month
            ).order_by("date_created")
            if a.date is not None
        }
        days = [
            {
                "date": d,
                "missed": d in missed,
                "upcoming": d >= today,
                "note": notes[d].message if d in notes else "",
            }
            for d in sorted(missed | set(notes))
        ]
        later = Absence.objects.filter(user=person, date__gte=next_month).order_by(
            "date"
        )

        return render(
            request,
            "core/absences.html",
            {
                "person": person,
                "name": display_names(User.objects.filter(pk=pk))[pk],
                "today": today,
                "days": days,
                "missed": len(missed),
                "later": later,
            },
        )
