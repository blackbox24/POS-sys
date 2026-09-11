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
        self.tier = TierConfig.objects.create(
            tier_name="professional",
            display_name="Professional",
            features={"pdf_invoices": True}
        )
        Subscription.objects.create(
            store=self.store,
            tier=self.tier,
            status="active",
            current_period_start="2026-01-01",
            current_period_end="2026-12-31"
        )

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

    def test_export_sale_permission_exists(self):
        self.assertTrue(Permission.objects.filter(codename="export_sale").exists())

    @patch("weasyprint.HTML")
    def test_generate_invoice_pdf_a4(self, mock_html):
        self.client.force_login(self.user)
        mock_html.return_value.write_pdf.return_value = b"%PDF-1.4 mock data"
        url = reverse("sales:invoice_pdf", kwargs={"sale_id": self.sale_partial.id, "template_type": "a4"})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["content-type"], "application/pdf")

    @patch("weasyprint.HTML")
    def test_generate_invoice_pdf_thermal(self, mock_html):
        self.client.force_login(self.user)
        mock_html.return_value.write_pdf.return_value = b"%PDF-1.4 mock data"
        url = reverse("sales:invoice_pdf", kwargs={"sale_id": self.sale_paid.id, "template_type": "thermal"})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["content-type"], "application/pdf")

    @patch("django.core.mail.EmailMessage.send")
    @patch("weasyprint.HTML")
    def test_send_invoice_email(self, mock_html, mock_send):
        self.client.force_login(self.user)
        mock_html.return_value.write_pdf.return_value = b"%PDF-1.4 mock data"
        url = reverse("sales:invoice_email", kwargs={"sale_id": self.sale_partial.id})
        response = self.client.get(url)
        self.assertRedirects(response, reverse("sales:detail", kwargs={"pk": self.sale_partial.id}))
        mock_send.assert_called_once()
