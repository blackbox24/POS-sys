from django.contrib.auth.models import Permission
from django.test import TestCase

from apps.sales.models import Customer, Sale
from apps.users.models import CustomUser, Store


class SalesTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 St", phone="12345678901")
        self.user = CustomUser.objects.create_user(email="test@test.com", password="password", store=self.store)

    def test_customer_creation(self):
        customer = Customer.objects.create(store=self.store, name="Test Customer")
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(customer.name, "Test Customer")

    def test_sale_creation(self):
        sale = Sale.objects.create(store=self.store, total_amount=100, payment_method="cash", cashier=self.user)
        self.assertEqual(Sale.objects.count(), 1)
        self.assertEqual(sale.total_amount, 100)

    def test_export_sale_permission_exists(self):
        # Check if permission exists in the database
        self.assertTrue(Permission.objects.filter(codename="export_sale").exists())

        # Assign permission
        perm = Permission.objects.get(codename="export_sale")
        self.user.user_permissions.add(perm)
        self.assertTrue(self.user.has_perm("sales.export_sale"))
