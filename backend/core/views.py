from datetime import timedelta

from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.db.models import Count, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from core.attendance import get_days_to_cover
from core.models import Absence, CheckIn, Holiday, Journal, UserDetail


@staff_member_required
def dashboard(request: HttpRequest) -> HttpResponse:
    today = timezone.localdate()
    month_start = today.replace(day=1)

    names = dict(UserDetail.objects.exclude(name="").values_list("user_id", "name"))
    users = User.objects.filter(is_active=True).annotate(
        check_in_count=Count("checkin", distinct=True),
        journal_count=Count("journal", distinct=True),
    )
    paid_days: dict[int, int] = {}
    unpaid_days: dict[int, int] = {}
    for user_id, paid, unpaid in Absence.objects.values_list("user").annotate(
        paid=Sum("days", filter=Q(is_paid=True)),
        unpaid=Sum("days", filter=Q(is_paid=False)),
    ):
        paid_days[user_id] = paid or 0
        unpaid_days[user_id] = unpaid or 0
    checked_in_today = set(
        CheckIn.objects.filter(date_created__date=today).values_list(
            "user_id", flat=True
        )
    )

    rows: list[dict[str, object]] = [
        {
            "name": names.get(u.pk, u.username),
            "username": u.username,
            "check_ins": u.check_in_count,  # type: ignore[attr-defined]
            "journals": u.journal_count,  # type: ignore[attr-defined]
            "paid_absences": paid_days.get(u.pk, 0),
            "unpaid_absences": unpaid_days.get(u.pk, 0),
            "days_to_cover": get_days_to_cover(u),
            "checked_in_today": u.pk in checked_in_today,
        }
        for u in users.order_by("username")
    ]

    totals = {
        "users": len(rows),
        "check_ins": CheckIn.objects.count(),
        "check_ins_today": len(checked_in_today),
        "absence_days": Absence.objects.aggregate(Sum("days"))["days__sum"] or 0,
        "absence_days_month": Absence.objects.filter(
            date_created__date__gte=month_start
        ).aggregate(Sum("days"))["days__sum"]
        or 0,
        "journals": Journal.objects.count(),
        "holidays": Holiday.objects.count(),
        "upcoming_holidays": Holiday.objects.filter(date__gte=today).count(),
    }
    upcoming = Holiday.objects.filter(
        date__gte=today, date__lt=today + timedelta(days=60)
    ).order_by("date")

    return render(
        request,
        "core/dashboard.html",
        {"today": today, "totals": totals, "rows": rows, "upcoming": upcoming},
    )
