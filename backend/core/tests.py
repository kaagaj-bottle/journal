from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Absence, CheckIn, Journal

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
        self.assertNotContains(r, "Absence")
        self.assertFalse(any(row["absence_days"] for row in r.context["rows"]))

    def test_staff_sees_absences_this_month(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, "Absence (")
        bob = next(row for row in r.context["rows"] if row["username"] == "bob")
        self.assertEqual(bob["absence_days"], 3)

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
