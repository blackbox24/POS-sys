from django.test import TestCase
from django.urls import reverse

from apps.users.models import CustomUser, Store


class CoreDashboardTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 St", phone="12345678901")
        self.user = CustomUser.objects.create_user(email="test@test.com", password="password", store=self.store)
        self.client.force_login(self.user)

    def test_dashboard_filtering(self):
        # Test default (month)
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.context["current_period"], "month")

        # Test today
        response = self.client.get(reverse("core:dashboard") + "?period=today")
        self.assertEqual(response.context["current_period"], "today")

        # Test custom
        response = self.client.get(reverse("core:dashboard") + "?period=custom&start=2026-08-01&end=2026-08-02")
        self.assertEqual(response.context["current_period"], "custom")
        self.assertEqual(response.context["custom_start"], "2026-08-01")
