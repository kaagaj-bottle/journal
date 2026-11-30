from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Count, Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from core.models import Absence, CheckIn, Holiday, Journal, UserDetail


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    """Staff and admins see everyone's data; other users only see their own."""
    assert isinstance(request.user, User)
    is_staff_view = request.user.is_staff or request.user.is_superuser
    today = timezone.localdate()
    month_start = today.replace(day=1)

    users = User.objects.filter(is_active=True)
    check_ins = CheckIn.objects.all()
    absences = Absence.objects.all()
    journals = Journal.objects.all()
    if not is_staff_view:
        users = users.filter(pk=request.user.pk)
        check_ins = check_ins.filter(user=request.user)
        absences = absences.filter(user=request.user)
        journals = journals.filter(user=request.user)

    names = dict(
        UserDetail.objects.filter(user__in=users)
        .exclude(name="")
        .values_list("user_id", "name")
    )
    checked_in_today = set(
        check_ins.filter(date_created__date=today).values_list("user_id", flat=True)
    )
    rows: list[dict[str, object]] = [
        {
            "name": names.get(u.pk, u.username),
            "username": u.username,
            "check_ins": u.check_in_count,  # type: ignore[attr-defined]
            "journals": u.journal_count,  # type: ignore[attr-defined]
            "checked_in_today": u.pk in checked_in_today,
        }
        for u in users.annotate(
            check_in_count=Count("checkin", distinct=True),
            journal_count=Count("journal", distinct=True),
        ).order_by("username")
    ]

    totals = {
        "users": len(rows),
        "check_ins": check_ins.count(),
        "check_ins_today": len(checked_in_today),
        "absence_days": absences.aggregate(Sum("days"))["days__sum"] or 0,
        "absence_days_month": absences.filter(
            date_created__date__gte=month_start
        ).aggregate(Sum("days"))["days__sum"]
        or 0,
        "journals": journals.count(),
        # holidays apply to everyone
        "holidays": Holiday.objects.count(),
        "upcoming_holidays": Holiday.objects.filter(date__gte=today).count(),
    }
    upcoming = Holiday.objects.filter(
        date__gte=today, date__lt=today + timedelta(days=60)
    ).order_by("date")

    return render(
        request,
        "core/dashboard.html",
        {
            "today": today,
            "totals": totals,
            "rows": rows,
            "upcoming": upcoming,
            "is_staff_view": is_staff_view,
        },
    )
