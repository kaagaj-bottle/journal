"""Web journal: a read-only timeline of entries with filters.

Entries are only ever created through the Discord bot; this page just shows them.
The page renders in full on a normal request and returns only the timeline when
htmx makes the request (it sends the ``HX-Request`` header).
"""

from datetime import date

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, QueryDict
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from core.models import Journal, UserDetail

PAGE_SIZE = 20


def _is_staff(user: User) -> bool:
    return user.is_staff or user.is_superuser


def _user_tz(user: User) -> str:
    detail = UserDetail.objects.filter(user=user).first()
    return detail.timezone if detail else timezone.get_current_timezone_name()


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _display_names(users: "QuerySet[User]") -> dict[int, str]:
    names = dict(
        UserDetail.objects.filter(user__in=users)
        .exclude(name="")
        .values_list("user_id", "name")
    )
    return {u.pk: names.get(u.pk, u.username) for u in users}


def _filters(request: HttpRequest, viewer: User) -> dict[str, object]:
    """Read filters from the query string, limited to what the viewer may see."""
    params: QueryDict = request.GET
    selected = str(viewer.pk)
    if _is_staff(viewer):
        wanted = params.get("user", selected)
        if wanted == "all" or (
            wanted.isdigit() and User.objects.filter(pk=int(wanted)).exists()
        ):
            selected = wanted
    return {
        "user": selected,
        "q": params.get("q", "").strip(),
        "start": _parse_date(params.get("start")),
        "end": _parse_date(params.get("end")),
    }


def _entries(filters: dict[str, object]) -> "QuerySet[Journal]":
    qs = Journal.objects.select_related("user").order_by("-date_created", "-pk")
    if filters["user"] != "all":
        qs = qs.filter(user_id=int(str(filters["user"])))
    if filters["q"]:
        qs = qs.filter(message__icontains=filters["q"])
    if filters["start"]:
        qs = qs.filter(date_created__date__gte=filters["start"])
    if filters["end"]:
        qs = qs.filter(date_created__date__lte=filters["end"])
    return qs


@login_required
@require_GET
def journal(request: HttpRequest) -> HttpResponse:
    viewer = request.user
    assert isinstance(viewer, User)
    with timezone.override(_user_tz(viewer)):
        filters = _filters(request, viewer)
        paginator = Paginator(_entries(filters), PAGE_SIZE)
        page = paginator.get_page(request.GET.get("page"))
        query = request.GET.copy()
        query.pop("page", None)
        query["user"] = str(filters["user"])
        entries = list(page.object_list)
        names = _display_names(User.objects.filter(pk__in={e.user_id for e in entries}))
        context: dict[str, object] = {
            "page": page,
            "entries": [(e, names.get(e.user_id, "")) for e in entries],
            "total": paginator.count,
            "query": query.urlencode(),
            "show_author": filters["user"] == "all",
        }

        if request.headers.get("HX-Request"):
            # filter changes and "load more" only need the entries
            template = (
                "core/journal/_more.html"
                if request.GET.get("page")
                else "core/journal/_timeline.html"
            )
            return render(request, template, context)

        staff = _is_staff(viewer)
        users = User.objects.filter(is_active=True).order_by("username")
        context.update(
            filters=filters,
            is_staff_view=staff,
            users=sorted(_display_names(users).items(), key=lambda x: x[1].lower())
            if staff
            else [],
        )
        return render(request, "core/journal/page.html", context)
