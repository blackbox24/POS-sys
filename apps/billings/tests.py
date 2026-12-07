from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.billings.models import Subscription, TierConfig
from apps.users.models import CustomUser, Store
from utils.decorators import check_subscription


class BillingTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 St", phone="12345678901")
        self.user = CustomUser.objects.create_user(email="test@test.com", password="password", store=self.store)
        self.tier = TierConfig.objects.create(tier_name="basic", display_name="Basic")
        self.factory = RequestFactory()

    def test_check_subscription_decorator_no_subscription(self):
        # A dummy view to test the decorator
        @check_subscription
        def dummy_view(request):
            return HttpResponse("OK")

        request = self.factory.get("/")
        request.user = self.user

        # Patch messages to avoid MessageFailure
        with patch("django.contrib.messages.error"):
            response = dummy_view(request)
            # Should redirect if no subscription
            self.assertEqual(response.status_code, 302)

    def test_check_subscription_decorator_with_subscription(self):
        # Create an active subscription
        Subscription.objects.create(store=self.store, tier=self.tier, status="active", current_period_start="2026-01-01", current_period_end="2026-12-31")

        @check_subscription
        def dummy_view(request):
            return HttpResponse("OK")

        request = self.factory.get("/")
        request.user = self.user

        response = dummy_view(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.decode(), "OK")

    def test_payment_history_view_login_required(self):
        response = self.client.get(reverse("billings:payment_history"))
        self.assertEqual(response.status_code, 302)

    def test_payment_history_view_permission_required(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("billings:payment_history"))
        # Should be forbidden because user doesn't have permission
        self.assertEqual(response.status_code, 403)

        # Add permission
        perm = Permission.objects.get(codename="view_payment")
        self.user.user_permissions.add(perm)

        response = self.client.get(reverse("billings:payment_history"))
        self.assertEqual(response.status_code, 200)

    def test_switch_tier_creates_subscription_when_none_exists(self):
        perm = Permission.objects.get(codename="change_subscription")
        self.user.user_permissions.add(perm)
        self.client.force_login(self.user)

        response = self.client.post(reverse("billings:switch_tier", args=[self.tier.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("billings:subscription"))

        subscription = Subscription.objects.get(store=self.store)
        self.assertEqual(subscription.tier, self.tier)
        self.assertEqual(subscription.status, "active")
        self.assertTrue(subscription.is_active)

    def test_switch_tier_without_store_does_not_crash(self):
        self.user.store = None
        self.user.save(update_fields=["store"])
        perm = Permission.objects.get(codename="change_subscription")
        self.user.user_permissions.add(perm)
        self.client.force_login(self.user)

        response = self.client.post(reverse("billings:switch_tier", args=[self.tier.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("billings:subscription"))
        self.assertFalse(Subscription.objects.exists())
