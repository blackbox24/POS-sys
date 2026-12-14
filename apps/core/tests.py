from datetime import datetime
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.db import DatabaseError, connection
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from redis.exceptions import RedisError

from apps.billings.models import ManualPaymentDetails, Payment, TierConfig
from apps.core.views import server_error
from apps.inventory.models import Product
from apps.sales.models import Sale, SaleItem
from apps.users.models import CustomUser, Store


class FlashMessageTests(TestCase):
    def test_flash_messages_use_severity_and_only_auto_dismiss_success(self):
        rendered = render_to_string(
            "includes/flash_messages.html",
            {
                "messages": [
                    Message(constants.SUCCESS, "Sale recorded."),
                    Message(constants.ERROR, "Not enough stock."),
                ]
            },
        )

        self.assertIn('role="status"', rendered)
        self.assertIn('data-auto-dismiss="6000"', rendered)
        self.assertIn('role="alert"', rendered)
        self.assertIn('data-auto-dismiss="false"', rendered)
        self.assertIn("Sale recorded.", rendered)
        self.assertIn("Not enough stock.", rendered)

    def test_flash_messages_escape_untrusted_message_content(self):
        rendered = render_to_string(
            "includes/flash_messages.html",
            {"messages": [Message(constants.SUCCESS, "<script>unsafe()</script>")]},
        )

        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;unsafe()&lt;/script&gt;", rendered)


class ErrorPageTests(TestCase):
    @override_settings(DEBUG=False)
    def test_not_found_page_explains_the_error_and_shows_requested_path(self):
        response = self.client.get("/missing/example/")

        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "We couldn't find that page", status_code=404)
        self.assertContains(response, "/missing/example/", status_code=404)
        self.assertNotContains(response, "Traceback", status_code=404)

    def test_server_error_page_shows_safe_diagnostics_without_exception_details(self):
        request = RequestFactory().get("/explode/")

        response = server_error(request)

        self.assertEqual(response.status_code, 500)
        self.assertContains(response, "Something went wrong on our end", status_code=500)
        self.assertContains(response, "500 Internal Server Error", status_code=500)
        self.assertContains(response, "/explode/", status_code=500)
        self.assertNotContains(response, "Traceback", status_code=500)


class HealthCheckTests(TestCase):
    def test_health_endpoint_checks_database_and_cache(self):
        response = self.client.get(reverse("core:health"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")

    def test_health_endpoint_returns_generic_unavailable_when_database_is_down(self):
        with patch("apps.core.views.connection.cursor", side_effect=DatabaseError("private details")):
            response = self.client.get(reverse("core:health"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b"unavailable")
        self.assertNotIn(b"private details", response.content)

    def test_health_endpoint_returns_generic_unavailable_when_cache_is_down(self):
        with patch("apps.core.views.cache.set", side_effect=RedisError("private details")):
            response = self.client.get(reverse("core:health"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b"unavailable")
        self.assertNotIn(b"private details", response.content)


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

    def test_billing_payment_instructions_do_not_claim_setup_is_complete(self):
        response = self.client.get(reverse("core:payment_instructions", args=[self.payment.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Complete your payment")
        self.assertNotContains(response, "Account created")
        self.assertContains(response, "Go to dashboard")

    def test_plan_signup_has_no_subscription_period_before_payment(self):
        session = self.client.session
        session["wizard_data"] = {
            "store": {"name": "New Store", "address": "123 St", "phone": "12345678902"},
            "user": {
                "first_name": "New",
                "last_name": "Owner",
                "email": "new-owner@test.com",
                "password": "safe-test-password",
            },
        }
        session.save()

        response = self.client.post(reverse("core:wizard_plan"), {"tier_id": self.tier.pk})

        self.assertEqual(response.status_code, 302)
        store = Store.objects.get(name="New Store")
        subscription = store.subscription.get()
        payment = store.payments.get()
        self.assertEqual(subscription.status, "pending_payment")
        self.assertIsNone(subscription.current_period_start)
        self.assertIsNone(subscription.current_period_end)
        self.assertEqual(payment.status, "pending")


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

    def test_custom_date_filter_includes_the_entire_end_date(self):
        sale = Sale.objects.create(
            store=self.store,
            cashier=self.user,
            total_amount="25.00",
            payment_method="cash",
        )
        Sale.objects.filter(pk=sale.pk).update(
            created_at=timezone.make_aware(datetime(2026, 8, 2, 23, 59))
        )

        response = self.client.get(
            reverse("core:dashboard") + "?period=custom&start=2026-08-01&end=2026-08-02"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_revenue"], "25.00")

    def test_invalid_custom_date_filter_falls_back_to_month_with_a_message(self):
        for date_params in (
            "start=invalid&end=2026-08-02",
            "start=2026-08-03&end=2026-08-02",
            "start=2026-08-01",
        ):
            with self.subTest(date_params=date_params):
                response = self.client.get(
                    reverse("core:dashboard") + f"?period=custom&{date_params}"
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["current_period"], "month")
                self.assertContains(response, "Enter valid dates")

    def test_dashboard_cogs_uses_bounded_related_queries(self):
        product = Product.objects.create(
            store=self.store,
            name="Dashboard product",
            sku="DASH-001",
            current_cost_price="5.00",
            current_selling_price="10.00",
        )
        for _ in range(3):
            sale = Sale.objects.create(
                store=self.store,
                cashier=self.user,
                total_amount="10.00",
                payment_method="cash",
            )
            SaleItem.objects.create(
                sale=sale,
                product=product,
                quantity=2,
                unit_price="5.00",
                subtotal="10.00",
            )

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(reverse("core:dashboard"))

        item_queries = [
            query for query in queries.captured_queries if "sales_saleitem" in query["sql"].lower()
        ]
        self.assertEqual(len(item_queries), 1)
        self.assertEqual(response.context["total_cogs"], "30.00")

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


class SettingsPageTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Settings Store", address="123 Main Street", phone="12345678901")
        self.user = CustomUser.objects.create_user(
            email="settings@test.com",
            password="password",
            first_name="Casey",
            last_name="Owner",
            store=self.store,
        )
        self.client.force_login(self.user)
        self.url = reverse("core:settings")

    def test_settings_shows_account_controls_and_viewable_store_details(self):
        self.user.user_permissions.add(Permission.objects.get(codename="view_store"))

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Store profile")
        self.assertContains(response, "Settings Store")
        self.assertContains(response, "123 Main Street")
        self.assertContains(response, "Your profile")
        self.assertContains(response, "Sign-in &amp; security")
        self.assertContains(response, reverse("users:edit_profile"))
        self.assertContains(response, "#profile-details")
        self.assertContains(response, reverse("account_change_password"))
        self.assertNotContains(response, reverse("users:edit_store"))

    def test_store_edit_action_requires_change_permission(self):
        self.user.user_permissions.add(
            Permission.objects.get(codename="view_store"),
            Permission.objects.get(codename="change_store"),
        )

        response = self.client.get(self.url)

        self.assertContains(response, reverse("users:edit_store"))
        self.assertContains(response, "Edit store details")
