from django.test import TestCase
from django.urls import reverse

from apps.billings.models import ManualPaymentDetails, Payment, TierConfig
from apps.sales.models import Sale
from apps.users.models import CustomUser, Store


class WizardPaymentInstructionsTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 St", phone="12345678901")
        self.user = CustomUser.objects.create_user(email="test@test.com", password="password", store=self.store)
        self.tier = TierConfig.objects.create(tier_name="basic", display_name="Basic")
        self.payment = Payment.objects.create(
            store=self.store,
            tier=self.tier,
            amount="100.00",
            method="manual",
            status="pending",
        )
        self.client.force_login(self.user)
        self.url = reverse("core:wizard_instructions", args=[self.payment.pk])

    def test_payment_details_are_loaded_from_admin_managed_configuration(self):
        ManualPaymentDetails.objects.create(
            method_name="Mobile Money",
            provider_name="Example Network",
            recipient_name="Clario Payments",
            recipient_account="0240000000",
            instructions="Use your store name as the reference.",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mobile Money")
        self.assertContains(response, "Example Network")
        self.assertContains(response, "0240000000")
        self.assertContains(response, "Use your store name as the reference.")
        self.assertNotContains(response, "Example Bank")

    def test_missing_payment_details_are_not_replaced_with_sample_values(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Payment instructions are not configured")
        self.assertNotContains(response, "0123456789")
        self.assertNotContains(response, 'name="proof"')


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

        # Test rolling seven-day period label
        response = self.client.get(reverse("core:dashboard") + "?period=week")
        self.assertEqual(response.context["period_label"], "Last 7 days")

        # Test custom
        response = self.client.get(reverse("core:dashboard") + "?period=custom&start=2026-08-01&end=2026-08-02")
        self.assertEqual(response.context["current_period"], "custom")
        self.assertEqual(response.context["custom_start"], "2026-08-01")

    def test_dashboard_shows_empty_states_when_store_has_no_sales(self):
        response = self.client.get(reverse("core:dashboard"))

        self.assertFalse(response.context["has_chart_data"])
        self.assertContains(response, "No transactions for this period")
        self.assertContains(response, "No transactions yet")
        self.assertNotContains(response, 'id="transactionChart"')

    def test_dashboard_renders_chart_when_store_has_sales(self):
        Sale.objects.create(
            store=self.store,
            cashier=self.user,
            total_amount="25.00",
            payment_method="cash",
        )

        response = self.client.get(reverse("core:dashboard"))

        self.assertTrue(response.context["has_chart_data"])
        self.assertContains(response, 'id="transactionChart"')
