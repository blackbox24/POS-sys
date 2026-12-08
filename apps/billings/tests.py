from datetime import timedelta
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import Permission
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.billings.admin import PaymentAdmin
from apps.billings.models import Payment, Subscription, TierConfig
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
        self.assertContains(response, "No payments yet")
        self.assertNotContains(response, 'id="paymentTable"')

    def test_payment_history_shows_store_scoped_payment_summaries(self):
        self.user.user_permissions.add(Permission.objects.get(codename="view_payment"))
        self.client.force_login(self.user)
        Payment.objects.create(
            store=self.store,
            tier=self.tier,
            amount="100.00",
            method="manual",
            status="success",
        )
        Payment.objects.create(
            store=self.store,
            tier=self.tier,
            amount="100.00",
            method="manual",
            status="manual_review",
        )
        other_store = Store.objects.create(name="Other Store", address="456 St", phone="12345678902")
        Payment.objects.create(
            store=other_store,
            tier=self.tier,
            amount="200.00",
            method="manual",
            status="success",
        )

        response = self.client.get(reverse("billings:payment_history"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["payment_stats"], {"total": 2, "successful": 1, "needs_attention": 1})
        self.assertEqual(list(response.context["payments"].values_list("store_id", flat=True)), [self.store.pk] * 2)

    def test_switch_tier_creates_pending_subscription_and_payment_when_none_exists(self):
        perm = Permission.objects.get(codename="change_subscription")
        self.user.user_permissions.add(perm)
        self.client.force_login(self.user)

        response = self.client.post(reverse("billings:switch_tier", args=[self.tier.pk]))
        self.assertEqual(response.status_code, 302)
        payment = Payment.objects.get(store=self.store)
        self.assertEqual(response["Location"], reverse("core:payment_instructions", args=[payment.pk]))

        subscription = Subscription.objects.get(store=self.store)
        self.assertEqual(subscription.tier, self.tier)
        self.assertEqual(subscription.status, "pending_payment")
        self.assertIsNone(subscription.current_period_start)
        self.assertIsNone(subscription.current_period_end)
        self.assertFalse(subscription.is_active)
        self.assertEqual(payment.status, "pending")

    def test_expired_subscription_requires_payment_to_restart(self):
        now = timezone.now()
        subscription = Subscription.objects.create(
            store=self.store,
            tier=self.tier,
            status="active",
            current_period_start=now - timedelta(days=60),
            current_period_end=now - timedelta(days=30),
        )
        self.user.user_permissions.add(Permission.objects.get(codename="change_subscription"))
        self.client.force_login(self.user)

        response = self.client.post(reverse("billings:switch_tier", args=[self.tier.pk]))

        payment = Payment.objects.get(store=self.store)
        subscription.refresh_from_db()
        self.assertEqual(response["Location"], reverse("core:payment_instructions", args=[payment.pk]))
        self.assertEqual(payment.status, "pending")
        self.assertEqual(subscription.status, "pending_payment")
        self.assertIsNone(subscription.current_period_start)
        self.assertIsNone(subscription.current_period_end)

    def test_subscription_period_starts_after_manual_payment_is_approved(self):
        subscription = Subscription.objects.create(
            store=self.store,
            tier=self.tier,
            status="pending_payment",
        )
        payment = Payment.objects.create(
            store=self.store,
            tier=self.tier,
            amount="100.00",
            method="manual",
            status="manual_review",
        )
        payment_admin = PaymentAdmin(Payment, AdminSite())

        with patch.object(payment_admin, "message_user"):
            payment_admin.approve_manual_payments(self.factory.post("/"), Payment.objects.filter(pk=payment.pk))

        payment.refresh_from_db()
        subscription.refresh_from_db()
        self.assertEqual(payment.status, "success")
        self.assertIsNotNone(payment.paid_at)
        self.assertEqual(subscription.status, "active")
        assert payment.paid_at is not None
        assert subscription.current_period_start is not None
        assert subscription.current_period_end is not None
        self.assertEqual(subscription.current_period_start, payment.paid_at)
        self.assertEqual(subscription.current_period_end - subscription.current_period_start, timedelta(days=30))
        self.assertEqual(subscription.activated_by_payment, payment)

    def test_subscription_cannot_activate_from_an_unconfirmed_payment(self):
        subscription = Subscription.objects.create(
            store=self.store,
            tier=self.tier,
            status="pending_payment",
        )
        payment = Payment.objects.create(
            store=self.store,
            tier=self.tier,
            amount="100.00",
            method="manual",
            status="pending",
        )

        with self.assertRaises(ValueError):
            subscription.activate(payment=payment)

        subscription.refresh_from_db()
        self.assertEqual(subscription.status, "pending_payment")
        self.assertIsNone(subscription.current_period_end)

    def test_pending_subscription_page_hides_valid_until(self):
        self.user.user_permissions.add(Permission.objects.get(codename="view_subscription"))
        self.client.force_login(self.user)
        Subscription.objects.create(store=self.store, tier=self.tier, status="pending_payment")
        Payment.objects.create(
            store=self.store,
            tier=self.tier,
            amount="100.00",
            method="manual",
            status="pending",
        )

        response = self.client.get(reverse("billings:subscription"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending Payment")
        self.assertContains(response, "Your plan validity starts when the payment is confirmed.")
        self.assertContains(response, "Continue to payment")
        self.assertNotContains(response, "Valid Until:")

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
