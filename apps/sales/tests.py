from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from apps.billings.models import Subscription, TierConfig
from apps.inventory.models import Product
from apps.sales.models import Customer, Sale, SaleItem
from apps.users.models import CustomUser, Store


class SalesTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 St", phone="12345678901")
        self.user = CustomUser.objects.create_user(email="test@test.com", password="password", store=self.store)

        # Create subscription with PDF invoices feature enabled
        self.tier = TierConfig.objects.create(tier_name="professional", display_name="Professional", features={"pdf_invoices": True})
        Subscription.objects.create(store=self.store, tier=self.tier, status="active", current_period_start="2026-01-01", current_period_end="2026-12-31")

        # Assign necessary permissions to user for viewing sales
        perm_view = Permission.objects.get(codename="view_sale")
        self.user.user_permissions.add(perm_view)

        self.customer = Customer.objects.create(store=self.store, name="Test Customer", email="customer@example.com")
        self.product = Product.objects.create(store=self.store, name="Widget", current_selling_price=10.00, stock_quantity=100)

        self.sale_paid = Sale.objects.create(store=self.store, total_amount=50.00, paid_amount=50.00, balance_due=0.00, payment_method="cash", cashier=self.user, status="paid")
        self.sale_partial = Sale.objects.create(store=self.store, total_amount=100.00, paid_amount=40.00, balance_due=60.00, payment_method="cash", cashier=self.user, status="partially_paid", customer=self.customer)

        SaleItem.objects.create(sale=self.sale_paid, product=self.product, quantity=5, unit_price=10.00, subtotal=50.00)
        SaleItem.objects.create(sale=self.sale_partial, product=self.product, quantity=10, unit_price=10.00, subtotal=100.00)

    def test_customer_creation(self):
        Customer.objects.create(store=self.store, name="Another Customer")
        self.assertEqual(Customer.objects.count(), 2)

    def test_sale_creation(self):
        self.assertEqual(Sale.objects.count(), 2)

    def test_sale_detail_shows_items_payment_summary_and_invoice_actions(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:detail", kwargs={"pk": self.sale_partial.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"Sale #{self.sale_partial.pk}")
        self.assertContains(response, "Partially Paid")
        self.assertContains(response, "Items sold")
        self.assertContains(response, "GHS 100.00")
        self.assertContains(response, "GHS 40.00")
        self.assertContains(response, "GHS 60.00")
        self.assertContains(response, "Settle balance")
        self.assertContains(response, "SALE INVOICE")
        self.assertContains(response, reverse("sales:invoice_pdf", args=[self.sale_partial.pk, "a4"]))
        self.assertContains(response, reverse("sales:invoice_email", args=[self.sale_partial.pk]))

        paid_response = self.client.get(reverse("sales:detail", kwargs={"pk": self.sale_paid.pk}))

        self.assertEqual(paid_response.status_code, 200)
        self.assertContains(paid_response, "SALES RECEIPT")
        self.assertContains(paid_response, "Download receipt")
        self.assertNotContains(paid_response, "Email invoice")
        self.assertNotContains(paid_response, "Settle balance")

    def test_settle_credit_page_shows_balance_and_payment_form(self):
        self.tier.features = {"pdf_invoices": True, "credit_sales": True}
        self.tier.save(update_fields=["features"])
        self.user.user_permissions.add(Permission.objects.get(codename="change_sale"))
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:settle_credit", kwargs={"pk": self.sale_partial.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Settle outstanding balance")
        self.assertContains(response, "Outstanding balance")
        self.assertContains(response, "GHS 60.00")
        self.assertContains(response, 'max="60.00"')
        self.assertContains(response, "Use full balance")
        self.assertContains(response, "Balance after payment")

    def test_export_sale_permission_exists(self):
        self.assertTrue(Permission.objects.filter(codename="export_sale").exists())

    def test_sales_history_shows_store_summary_and_transaction_table(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["transaction_count"], 2)
        self.assertEqual(response.context["total_sales_value"], 150)
        self.assertEqual(response.context["outstanding_balance"], 60)
        self.assertContains(response, "GHS 150.00")
        self.assertContains(response, "GHS 60.00")
        self.assertContains(response, 'id="saleTable"')
        self.assertContains(response, "Partially Paid")

    def test_sales_history_shows_a_useful_empty_state(self):
        Sale.objects.all().delete()
        self.user.user_permissions.add(Permission.objects.get(codename="add_sale"))
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["transaction_count"], 0)
        self.assertContains(response, "No sales recorded yet")
        self.assertContains(response, "Record your first sale")
        self.assertNotContains(response, 'id="saleTable"')

    def test_customer_directory_shows_store_summary_and_searchable_profiles(self):
        self.user.user_permissions.add(Permission.objects.get(codename="view_customer"))
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:customers"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["customer_count"], 1)
        self.assertEqual(response.context["active_customer_count"], 1)
        self.assertEqual(response.context["lifetime_sales_value"], 100)
        self.assertContains(response, "Customer directory")
        self.assertContains(response, "Test Customer")
        self.assertContains(response, "GHS 100.00")
        self.assertContains(response, 'id="customerTable"')
        self.assertContains(response, reverse("sales:customer_detail", kwargs={"pk": self.customer.pk}))

    def test_customer_detail_shows_lifetime_metrics_history_and_top_items(self):
        self.user.user_permissions.add(Permission.objects.get(codename="view_customer"))
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:customer_detail", kwargs={"pk": self.customer.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_spent"], 100)
        self.assertEqual(response.context["total_orders"], 1)
        self.assertEqual(response.context["average_order"], 100)
        self.assertEqual(response.context["outstanding_balance"], 60)
        self.assertContains(response, "Purchase history")
        self.assertContains(response, "Frequently purchased")
        self.assertContains(response, "Widget")
        self.assertContains(response, "GHS 60.00")

    def test_customer_without_purchases_has_clear_empty_states(self):
        customer = Customer.objects.create(store=self.store, name="New Customer")
        self.user.user_permissions.add(Permission.objects.get(codename="view_customer"))
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:customer_detail", kwargs={"pk": customer.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_orders"], 0)
        self.assertContains(response, "No purchases yet")
        self.assertContains(response, "No item history")
        self.assertContains(response, "No contact details recorded")

    def test_sale_form_lists_only_store_products_with_price_and_stock(self):
        other_store = Store.objects.create(name="Other Store", address="456 St", phone="12345678902")
        Product.objects.create(
            store=other_store,
            name="Other Store Product",
            current_selling_price=99.00,
            stock_quantity=4,
        )
        self.user.user_permissions.add(Permission.objects.get(codename="add_sale"))
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:add"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-price="10.00"')
        self.assertContains(response, 'data-stock="100"')
        self.assertNotContains(response, "Other Store Product")

    def test_sale_form_renders_three_progressive_steps(self):
        self.user.user_permissions.add(Permission.objects.get(codename="add_sale"))
        self.client.force_login(self.user)

        response = self.client.get(reverse("sales:add"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Step 1 of 3")
        self.assertContains(response, "Fields saved with this sale")
        self.assertContains(response, "Customer full name, optional email and phone")
        self.assertContains(response, "Customer full name:")
        self.assertContains(response, "Required")
        self.assertContains(response, "Optional")
        self.assertContains(response, 'data-step-panel="0"')
        self.assertRegex(response.content.decode(), r'data-step-panel="1"[^>]*hidden')
        self.assertContains(response, 'data-step-panel="2"')

    def test_sale_form_submission_creates_sale_and_updates_stock(self):
        self.user.user_permissions.add(Permission.objects.get(codename="add_sale"))
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("sales:add"),
            {
                "payment_method": "cash",
                "paid_amount": "5.00",
                "customer_name": "Test Customer",
                "customer_email": "",
                "customer_phone": "",
                "items-TOTAL_FORMS": "1",
                "items-INITIAL_FORMS": "0",
                "items-MIN_NUM_FORMS": "0",
                "items-MAX_NUM_FORMS": "1000",
                "items-0-product": str(self.product.pk),
                "items-0-quantity": "2",
                "items-0-DELETE": "",
            },
        )

        self.assertRedirects(response, reverse("sales:list"))
        sale = Sale.objects.latest("pk")
        self.assertEqual(sale.total_amount, 20)
        self.assertEqual(sale.paid_amount, 5)
        self.assertEqual(sale.balance_due, 15)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 98)

    def test_sale_form_requires_customer_full_name(self):
        self.user.user_permissions.add(Permission.objects.get(codename="add_sale"))
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("sales:add"),
            {
                "payment_method": "cash",
                "paid_amount": "0.00",
                "customer_name": "",
                "customer_email": "",
                "customer_phone": "",
                "items-TOTAL_FORMS": "1",
                "items-INITIAL_FORMS": "0",
                "items-MIN_NUM_FORMS": "1",
                "items-MAX_NUM_FORMS": "1000",
                "items-0-product": str(self.product.pk),
                "items-0-quantity": "1",
                "items-0-DELETE": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("customer_name", response.context["form"].errors)
        self.assertEqual(Sale.objects.count(), 2)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 100)

    def test_sale_submission_rejects_duplicate_lines_over_available_stock(self):
        self.product.stock_quantity = 3
        self.product.save(update_fields=["stock_quantity"])
        self.user.user_permissions.add(Permission.objects.get(codename="add_sale"))
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("sales:add"),
            {
                "payment_method": "cash",
                "paid_amount": "0.00",
                "customer_name": "Test Customer",
                "customer_email": "",
                "customer_phone": "",
                "items-TOTAL_FORMS": "2",
                "items-INITIAL_FORMS": "0",
                "items-MIN_NUM_FORMS": "1",
                "items-MAX_NUM_FORMS": "1000",
                "items-0-product": str(self.product.pk),
                "items-0-quantity": "2",
                "items-0-DELETE": "",
                "items-1-product": str(self.product.pk),
                "items-1-quantity": "2",
                "items-1-DELETE": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Insufficient stock for Widget. Available: 3.")
        self.assertEqual(Sale.objects.count(), 2)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)

    def test_sale_form_requires_at_least_one_item(self):
        self.user.user_permissions.add(Permission.objects.get(codename="add_sale"))
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("sales:add"),
            {
                "payment_method": "cash",
                "paid_amount": "0.00",
                "customer_name": "Test Customer",
                "customer_email": "",
                "customer_phone": "",
                "items-TOTAL_FORMS": "1",
                "items-INITIAL_FORMS": "0",
                "items-MIN_NUM_FORMS": "1",
                "items-MAX_NUM_FORMS": "1000",
                "items-0-product": "",
                "items-0-quantity": "",
                "items-0-DELETE": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["formset"].non_form_errors())
        self.assertEqual(Sale.objects.count(), 2)

    @patch("apps.sales.views.HTML")
    def test_generate_invoice_pdf_a4(self, mock_html):
        self.client.force_login(self.user)
        mock_html.return_value.write_pdf.return_value = b"%PDF-1.4 mock data"
        url = reverse("sales:invoice_pdf", kwargs={"sale_id": self.sale_partial.id, "template_type": "a4"})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["content-type"], "application/pdf")
        invoice_html = mock_html.call_args.kwargs["string"]
        self.assertIn("INVOICE", invoice_html)
        self.assertIn("Balance due", invoice_html)
        self.assertIn("GHS 60.00", invoice_html)
        self.assertNotIn("Due Date", invoice_html)

    @patch("apps.sales.views.HTML")
    def test_generate_invoice_pdf_thermal(self, mock_html):
        self.client.force_login(self.user)
        mock_html.return_value.write_pdf.return_value = b"%PDF-1.4 mock data"
        url = reverse("sales:invoice_pdf", kwargs={"sale_id": self.sale_paid.id, "template_type": "thermal"})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["content-type"], "application/pdf")
        receipt_html = mock_html.call_args.kwargs["string"]
        self.assertIn("SALES RECEIPT", receipt_html)
        self.assertIn("Balance due", receipt_html)
        self.assertIn("GHS 50.00", receipt_html)
        self.assertIn("GHS 10.00", receipt_html)

    @patch("django.core.mail.EmailMessage.send")
    @patch("weasyprint.HTML")
    def test_send_invoice_email(self, mock_html, mock_send):
        self.client.force_login(self.user)
        mock_html.return_value.write_pdf.return_value = b"%PDF-1.4 mock data"
        url = reverse("sales:invoice_email", kwargs={"sale_id": self.sale_partial.id})
        response = self.client.get(url)
        self.assertRedirects(response, reverse("sales:detail", kwargs={"pk": self.sale_partial.id}))
        mock_send.assert_called_once()
