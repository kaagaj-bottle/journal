from datetime import date, datetime, time, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.attendance import working_dates
from core.models import Absence, CheckIn, Journal
from discord_bot.utils import parse_absence_date
from project.env import ENV

HX = {"HX-Request": "true"}


class JournalPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice", password="pw")
        cls.bob = User.objects.create_user("bob", password="pw")
        cls.boss = User.objects.create_user("boss", password="pw", is_staff=True)
        Journal.objects.create(user=cls.alice, message="alice fixed the bug")
        Journal.objects.create(user=cls.bob, message="bob wrote docs")

    def test_requires_login(self):
        r = self.client.get(reverse("journal"))
        self.assertEqual(r.status_code, 302)

    def test_defaults_to_own_entries(self):
        self.client.force_login(self.alice)
        r = self.client.get(reverse("journal"))
        self.assertContains(r, "alice fixed the bug")
        self.assertNotContains(r, "bob wrote docs")

    def test_user_can_read_others_entries(self):
        self.client.force_login(self.alice)
        r = self.client.get(reverse("journal"), {"user": self.bob.pk})
        self.assertContains(r, "bob wrote docs")
        self.assertNotContains(r, "alice fixed the bug")

    def test_staff_can_view_everyone(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("journal"), {"user": "all"})
        self.assertContains(r, "alice fixed the bug")
        self.assertContains(r, "bob wrote docs")

    def test_page_is_read_only(self):
        self.client.force_login(self.alice)
        r = self.client.post(reverse("journal"), {"message": "hi"})
        self.assertEqual(r.status_code, 405)
        self.assertEqual(Journal.objects.count(), 2)

    def test_filters_and_htmx_partial(self):
        Journal.objects.create(
            user=self.alice,
            message="old entry",
            date_created=timezone.now() - timedelta(days=30),
        )
        self.client.force_login(self.alice)
        start = (timezone.localdate() - timedelta(days=1)).isoformat()
        r = self.client.get(reverse("journal"), {"start": start}, headers=HX)
        self.assertContains(r, "alice fixed the bug")
        self.assertNotContains(r, "old entry")
        self.assertNotContains(r, "<html")
        r = self.client.get(reverse("journal"), {"q": "OLD"}, headers=HX)
        self.assertContains(r, "old entry")
        self.assertNotContains(r, "alice fixed the bug")

    def test_pagination_load_more(self):
        for i in range(25):
            Journal.objects.create(user=self.alice, message=f"entry {i}")
        self.client.force_login(self.alice)
        r = self.client.get(reverse("journal"))
        self.assertContains(r, "Load more")
        r = self.client.get(reverse("journal"), {"page": 2}, headers=HX)
        self.assertContains(r, 'class="entry"', count=6)


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice", password="pw")
        cls.bob = User.objects.create_user("bob", password="pw")
        cls.boss = User.objects.create_user("boss", password="pw", is_staff=True)
        CheckIn.objects.create(user=cls.alice)
        Journal.objects.create(
            user=cls.alice,
            message="old alice note",
            date_created=timezone.now() - timedelta(days=10),
        )
        Journal.objects.create(user=cls.alice, message="alice is fixing the bug")
        Journal.objects.create(user=cls.bob, message="bob is writing docs")
        Absence.objects.create(user=cls.bob, days=3, message="SECRET-ABSENCE")

    def test_requires_login(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_regular_user_sees_team_but_not_absences(self):
        self.client.force_login(self.alice)
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, "bob is writing docs")
        self.assertContains(r, "alice is fixing the bug")
        self.assertNotContains(r, "old alice note")  # only the latest one
        self.assertNotContains(r, "Absence (")  # no column of everyone's absences
        self.assertContains(r, "Your absence (")
        self.assertFalse(any(row["absence_days"] for row in r.context["rows"]))
        self.assertNotContains(r, reverse("absences", args=[self.bob.pk]))

    def test_staff_sees_missed_check_ins_this_month(self):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        User.objects.filter(pk=self.bob.pk).update(
            date_joined=timezone.now() - timedelta(days=40)
        )
        # bob checks in on the first working day of the month (if it's past)
        expected = working_dates(month_start, today - timedelta(days=1), set())
        if expected:
            first = min(expected)
            CheckIn.objects.create(
                user=self.bob,
                date_created=timezone.make_aware(datetime.combine(first, time(12))),
            )
        self.client.force_login(self.boss)
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, "Absence (")
        bob = next(row for row in r.context["rows"] if row["username"] == "bob")
        self.assertEqual(bob["absence_days"], max(len(expected) - 1, 0))

    def test_today_counts_and_journal_link(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("dashboard"))
        tiles = r.context["tiles"]
        self.assertEqual(tiles["checked_in"], 1)
        self.assertEqual(tiles["journals"], 2)
        self.assertEqual(tiles["journal_authors"], 2)
        today = timezone.localdate().isoformat()
        self.assertContains(
            r, f"?user={self.alice.pk}&amp;start={today}&amp;end={today}"
        )


class WorkingDatesTests(TestCase):
    def test_skips_days_off_and_holidays(self):
        # 2026-12-01 is a Tuesday; one week is 7 days
        start, end = date(2026, 12, 1), date(2026, 12, 7)
        days = working_dates(start, end, {date(2026, 12, 2)})
        self.assertNotIn(date(2026, 12, 2), days)
        week = {start + timedelta(days=i) for i in range(7)}
        expected = {
            d
            for d in week
            if d.weekday() not in ENV.weekly_off_days and d != date(2026, 12, 2)
        }
        self.assertEqual(days, expected)


class AbsenceDateParsingTests(TestCase):
    def test_accepts_short_and_long_dates(self):
        self.assertEqual(parse_absence_date("off 26-12-05 dentist"), date(2026, 12, 5))
        self.assertEqual(parse_absence_date("2026-12-05: sick"), date(2026, 12, 5))

    def test_rejects_missing_or_invalid_dates(self):
        self.assertIsNone(parse_absence_date("sick today"))
        self.assertIsNone(parse_absence_date("off 26-13-05"))
        self.assertIsNone(parse_absence_date("call 555-12-05-99"))


class AbsencePageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice", password="pw")
        cls.boss = User.objects.create_user("boss", password="pw", is_staff=True)
        Absence.objects.create(
            user=cls.alice, date=timezone.localdate(), message="ALICE-AT-DENTIST"
        )

    def test_staff_sees_absence_messages(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("absences", args=[self.alice.pk]))
        self.assertContains(r, "ALICE-AT-DENTIST")

    def test_regular_user_sees_own_absences_only(self):
        self.client.force_login(self.alice)
        r = self.client.get(reverse("absences", args=[self.alice.pk]))
        self.assertContains(r, "ALICE-AT-DENTIST")
        r = self.client.get(reverse("absences", args=[self.boss.pk]))
        self.assertEqual(r.status_code, 403)

    def test_dashboard_links_to_own_absences(self):
        url = reverse("absences", args=[self.alice.pk])
        self.client.force_login(self.boss)
        self.assertContains(self.client.get(reverse("dashboard")), url)
        self.client.force_login(self.alice)
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, url)
        self.assertNotContains(r, reverse("absences", args=[self.boss.pk]))


class PasswordChangeTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", password="old-pass-123")
        self.client.force_login(self.alice)

    def test_nav_links_to_password_change(self):
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, reverse("password_change"))

    def test_changes_password_and_stays_logged_in(self):
        r = self.client.post(
            reverse("password_change"),
            {
                "old_password": "old-pass-123",
                "new_password1": "brand-new-pass-456",
                "new_password2": "brand-new-pass-456",
            },
        )
        self.assertRedirects(r, reverse("password_change_done"))
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.check_password("brand-new-pass-456"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_wrong_old_password_is_rejected(self):
        r = self.client.post(
            reverse("password_change"),
            {
                "old_password": "nope",
                "new_password1": "brand-new-pass-456",
                "new_password2": "brand-new-pass-456",
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'class="error"')
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.check_password("old-pass-123"))


class NavRoleTests(TestCase):
    def test_role_badge_only_for_staff_and_admins(self):
        cases: list[tuple[User, str | None]] = [
            (User.objects.create_user("reg", password="pw"), None),
            (User.objects.create_user("st", password="pw", is_staff=True), "staff"),
            (
                User.objects.create_user(
                    "su", password="pw", is_staff=True, is_superuser=True
                ),
                "staff",
            ),
        ]
        for user, role in cases:
            self.client.force_login(user)
            r = self.client.get(reverse("dashboard"))
            if role:
                self.assertContains(r, f'<span class="role">{role}</span>')
            else:
                self.assertNotContains(r, 'class="role"')
