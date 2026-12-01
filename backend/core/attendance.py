from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db.models import Sum
from django.utils import timezone

from core.models import Absence, CheckIn, Holiday
from project.env import ENV


def count_working_days(start: date, end: date) -> int:
    """Days from start to end (inclusive) that are not weekly days off."""
    off_days = ENV.weekly_off_days
    return sum(
        1
        for i in range((end - start).days + 1)
        if (start + timedelta(days=i)).weekday() not in off_days
    )


def working_dates(start: date, end: date, holidays: set[date]) -> set[date]:
    """Dates from start to end (inclusive) that are neither weekly days off nor holidays."""
    off_days = ENV.weekly_off_days
    return {
        d
        for i in range((end - start).days + 1)
        if (d := start + timedelta(days=i)).weekday() not in off_days
        and d not in holidays
    }


def get_days_to_cover(user: User) -> int:
    """Working days since joining not covered by holidays, check-ins or paid absences."""
    joined = timezone.localdate(user.date_joined)
    today = timezone.localdate()
    total_days = count_working_days(joined, today)
    # holidays falling on a weekly day off are already excluded above
    holidays_count = sum(
        1
        for d in Holiday.objects.filter(date__gte=joined, date__lte=today).values_list(
            "date", flat=True
        )
        if d.weekday() not in ENV.weekly_off_days
    )
    check_ins = CheckIn.objects.filter(user=user).count()
    absences = (
        Absence.objects.filter(user=user, is_paid=True).aggregate(Sum("days"))[
            "days__sum"
        ]
        or 0
    )
    return total_days - holidays_count - check_ins - absences
