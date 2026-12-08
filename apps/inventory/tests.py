from datetime import timedelta

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.billings.models import Subscription, TierConfig
from apps.inventory.models import Product
from apps.users.models import CustomUser, Store


class InventoryTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 St", phone="12345678901")
        self.user = CustomUser.objects.create(email="test@test.com", password="password", store=self.store)
        self.tier = TierConfig.objects.create(tier_name="basic", display_name="Basic")

        # Create active subscription using timezone-aware datetimes
        now = timezone.now()
        Subscription.objects.create(store=self.store, tier=self.tier, status="active", current_period_start=now, current_period_end=now + timedelta(days=365))

        # Give necessary permissions
        for codename in ["view_product", "add_product", "change_product", "add_purchase", "view_purchase"]:
            perm = Permission.objects.get(codename=codename)
            self.user.user_permissions.add(perm)

    def test_inventory_list_view_login_perm(self):
        # Test login required
        response = self.client.get(reverse("inventory:list"))
        self.assertEqual(response.status_code, 302)

        # Test perm required
        self.client.force_login(self.user)
        self.user.user_permissions.remove(Permission.objects.get(codename="view_product"))
        response = self.client.get(reverse("inventory:list"))
        self.assertEqual(response.status_code, 403)

    def test_regular_inventory_shows_empty_state_when_no_products_exist(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_product_count"], 0)
        self.assertEqual(response.context["low_stock_count"], 0)
        self.assertEqual(response.context["out_of_stock_count"], 0)
        self.assertContains(response, "No products added yet")
        self.assertContains(response, "Add first product")
        self.assertNotContains(response, 'id="productTable"')

    def test_regular_inventory_shows_scoped_stock_counts(self):
        Product.objects.create(
            name="Healthy product",
            store=self.store,
            stock_quantity=12,
            reorder_level=5,
        )
        Product.objects.create(
            name="Low product",
            store=self.store,
            stock_quantity=2,
            reorder_level=5,
        )
        Product.objects.create(
            name="Out product",
            store=self.store,
            stock_quantity=0,
            reorder_level=5,
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:list"))

        self.assertEqual(response.context["total_product_count"], 3)
        self.assertEqual(response.context["low_stock_count"], 2)
        self.assertEqual(response.context["out_of_stock_count"], 1)
        self.assertContains(response, 'id="productTable"')
        self.assertContains(response, "Healthy product")
        self.assertContains(response, "Low product")
        self.assertContains(response, "Out product")

    def test_low_stock_page_shows_empty_inventory_guidance(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:list_low_stock"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["low_stock_count"], 0)
        self.assertEqual(response.context["total_product_count"], 0)
        self.assertContains(response, "No products in inventory yet")
        self.assertContains(response, "Add first product")
        self.assertNotContains(response, "Critical Stock")
        self.assertNotContains(response, 'id="productTable"')

    def test_low_stock_page_confirms_when_inventory_is_healthy(self):
        Product.objects.create(
            name="Healthy product",
            store=self.store,
            stock_quantity=12,
            reorder_level=5,
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:list_low_stock"))

        self.assertEqual(response.context["low_stock_count"], 0)
        self.assertEqual(response.context["total_product_count"], 1)
        self.assertContains(response, "You're all caught up")
        self.assertContains(response, "Your only product is above its reorder point.")
        self.assertContains(response, "No products need restocking")

    def test_low_stock_page_distinguishes_healthy_and_restock_products(self):
        healthy_product = Product.objects.create(
            name="Healthy product",
            store=self.store,
            stock_quantity=12,
            reorder_level=5,
        )
        out_product = Product.objects.create(
            name="Out product",
            store=self.store,
            stock_quantity=0,
            reorder_level=5,
        )
        low_product = Product.objects.create(
            name="Low product",
            store=self.store,
            stock_quantity=2,
            reorder_level=5,
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:list_low_stock"))

        self.assertEqual(response.context["total_product_count"], 3)
        self.assertEqual(response.context["low_stock_count"], 2)
        self.assertEqual(response.context["out_of_stock_count"], 1)
        self.assertContains(response, "1 product out of stock")
        self.assertContains(response, out_product.name)
        self.assertContains(response, low_product.name)
        self.assertNotContains(response, healthy_product.name)
        self.assertContains(response, 'id="productTable"')

    def test_add_product_view_subscription_constraint(self):
        # Remove subscription for this specific test case
        Subscription.objects.all().delete()

        self.client.force_login(self.user)
        # Should redirect if no subscription
        response = self.client.get(reverse("inventory:add"))
        self.assertEqual(response.status_code, 302)

        # Add subscription back
        now = timezone.now()
        Subscription.objects.create(store=self.store, tier=self.tier, status="active", current_period_start=now, current_period_end=now + timedelta(days=365))
        response = self.client.get(reverse("inventory:add"))
        self.assertEqual(response.status_code, 200)

    def test_add_product_page_clarifies_requirements_and_stock_flow(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:add"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Product information")
        self.assertContains(response, "Pricing and stock control")
        self.assertContains(response, "Selling Price (GHS)")
        self.assertContains(response, "Generated automatically when saved")
        self.assertContains(response, "Stock starts at zero")
        self.assertContains(response, "Required")
        self.assertContains(response, "Optional")

    def test_add_product_view_valid_invalid(self):
        self.client.force_login(self.user)

        # Valid data
        data = {"name": "Product 1", "category": "", "barcode": "123456", "current_selling_price": 20, "reorder_level": 2}
        response = self.client.post(reverse("inventory:add"), data)
        self.assertRedirects(response, reverse("inventory:list"))
        self.assertTrue(Product.objects.filter(name="Product 1", store=self.store).exists())

        # Invalid data (missing name)
        response = self.client.post(reverse("inventory:add"), {"barcode": "123456"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertContains(response, "Please review the highlighted fields.")
        self.assertContains(response, "This field is required.")

    def test_edit_product_view(self):
        product = Product.objects.create(name="Product 1", store=self.store, current_cost_price=10, current_selling_price=20, reorder_level=2)
        self.client.force_login(self.user)

        get_response = self.client.get(reverse("inventory:edit", kwargs={"pk": product.pk}))
        self.assertEqual(get_response.status_code, 200)
        self.assertContains(get_response, "Edit Product")
        self.assertContains(get_response, product.sku)

        # Valid data
        data = {"name": "Product 1 Updated", "category": "", "barcode": "123456", "current_selling_price": 25, "reorder_level": 2}
        response = self.client.post(reverse("inventory:edit", kwargs={"pk": product.pk}), data)
        self.assertRedirects(response, reverse("inventory:list"))
        product.refresh_from_db()
        self.assertEqual(product.name, "Product 1 Updated")
