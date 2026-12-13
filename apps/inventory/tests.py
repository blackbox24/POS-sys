from datetime import timedelta
from decimal import Decimal
from html import escape

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.billings.models import Subscription, TierConfig
from apps.finance.models import Budget, Department, Expense, FinancePolicy, SpendRequest
from apps.inventory.models import Product, Purchase, PurchaseItem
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

    def test_category_select_includes_cross_industry_categories(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:add"))

        self.assertEqual(response.status_code, 200)
        category_names = set(response.context["form"].fields["category"].queryset.values_list("name", flat=True))
        for category_name in [
            "Electronics",
            "Agriculture & Farming",
            "Digital Products & Software",
            "Professional Services",
            "Services",
            "Wholesale & Distribution",
            "Other",
        ]:
            self.assertIn(category_name, category_names)
            self.assertContains(response, escape(category_name))
        self.assertContains(response, "Search the list or choose Other")
        self.assertContains(response, "product-category-select")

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

    def build_purchase_data(self, items, supplier_name="Wholesale Supplier"):
        data = {
            "supplier_name": supplier_name,
            "items-TOTAL_FORMS": str(len(items)),
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "1",
            "items-MAX_NUM_FORMS": "1000",
        }
        for index, (product, quantity, cost_price, deleted) in enumerate(items):
            data.update(
                {
                    f"items-{index}-product": str(product.pk),
                    f"items-{index}-quantity": str(quantity),
                    f"items-{index}-cost_price": str(cost_price),
                }
            )
            if deleted:
                data[f"items-{index}-DELETE"] = "on"
        return data

    def test_purchase_history_shows_store_scoped_summary_and_empty_state(self):
        self.client.force_login(self.user)
        empty_response = self.client.get(reverse("inventory:list_purchases"))
        self.assertEqual(empty_response.context["purchase_count"], 0)
        self.assertContains(empty_response, "No purchases recorded")
        self.assertNotContains(empty_response, 'id="purchaseTable"')

        product = Product.objects.create(name="Stock item", store=self.store)
        purchase = Purchase.objects.create(store=self.store, supplier_name="Local Supplier", total_cost=12.50)
        PurchaseItem.objects.create(purchase=purchase, product=product, quantity=2, cost_price=6.25, subtotal=12.50)
        other_store = Store.objects.create(name="Other Store", address="456 St", phone="12345678902")
        Purchase.objects.create(store=other_store, supplier_name="Other supplier", total_cost=900)

        response = self.client.get(reverse("inventory:list_purchases"))

        self.assertEqual(response.context["purchase_count"], 1)
        self.assertEqual(response.context["total_purchase_value"], 12.50)
        self.assertContains(response, "Local Supplier")
        self.assertContains(response, "1 line")
        self.assertNotContains(response, "Other supplier")

    def test_purchase_detail_shows_items_and_received_totals(self):
        product = Product.objects.create(name="Notebook", store=self.store)
        purchase = Purchase.objects.create(store=self.store, supplier_name="Paper Supplier", total_cost=25)
        PurchaseItem.objects.create(purchase=purchase, product=product, quantity=5, cost_price=5, subtotal=25)
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:purchase_detail", kwargs={"pk": purchase.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["item_count"], 1)
        self.assertEqual(response.context["total_units"], 5)
        self.assertContains(response, "Paper Supplier")
        self.assertContains(response, "Notebook")
        self.assertContains(response, "Total units received")

    def test_add_purchase_scopes_product_choices_to_current_store(self):
        own_product = Product.objects.create(name="Own product", store=self.store)
        other_store = Store.objects.create(name="Other Store", address="456 St", phone="12345678902")
        other_product = Product.objects.create(name="Other product", store=other_store)
        self.client.force_login(self.user)

        response = self.client.get(reverse("inventory:add_purchase"))

        self.assertEqual(response.status_code, 200)
        product_choices = response.context["formset"].forms[0].fields["product"].queryset
        empty_product_choices = response.context["formset"].empty_form.fields["product"].queryset
        self.assertEqual(len(response.context["formset"].forms), 1)
        self.assertEqual(list(product_choices), [own_product])
        self.assertEqual(list(empty_product_choices), [own_product])
        self.assertNotIn(other_product, product_choices)
        self.assertContains(response, "purchase-product-select")
        self.assertContains(response, "Estimated purchase total")

    def test_record_purchase_updates_stock_and_calculates_total(self):
        product = Product.objects.create(name="Rice", store=self.store, stock_quantity=2)
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("inventory:add_purchase"),
            self.build_purchase_data([(product, 3, "4.50", False)]),
        )

        self.assertRedirects(response, reverse("inventory:list_purchases"))
        product.refresh_from_db()
        purchase = Purchase.objects.get(store=self.store)
        self.assertEqual(product.stock_quantity, 5)
        self.assertEqual(product.current_cost_price, 4.50)
        self.assertEqual(purchase.total_cost, 13.50)
        self.assertEqual(purchase.items.count(), 1)

    def test_advanced_purchase_is_recorded_as_inventory_expense(self):
        self.tier.features = {"advanced_finance": True}
        self.tier.save(update_fields=["features"])
        FinancePolicy.objects.create(store=self.store, expense_approval_limit=1000)
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=timezone.localdate().year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=1000,
        )
        product = Product.objects.create(name="Rice", store=self.store)
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("inventory:add_purchase"),
            {**self.build_purchase_data([(product, 3, "4.50", False)]), "budget": str(budget.pk)},
        )

        self.assertRedirects(response, reverse("inventory:list_purchases"))
        expense = Expense.objects.get(store=self.store)
        self.assertEqual(expense.category, Expense.Category.INVENTORY)

    def test_inventory_purchase_requires_approval_when_over_limit_and_fulfills_request(self):
        self.tier.features = {"advanced_finance": True}
        self.tier.save(update_fields=["features"])
        FinancePolicy.objects.create(store=self.store, expense_approval_limit=10)
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=timezone.localdate().year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=100,
        )
        spend_request = SpendRequest.objects.create(
            store=self.store,
            department=department,
            budget=budget,
            requested_by=self.user,
            amount=20,
            expected_date=timezone.localdate(),
            category=Expense.Category.INVENTORY,
            description="Restock rice",
            status=SpendRequest.Status.APPROVED,
        )
        product = Product.objects.create(name="Rice", store=self.store)
        self.client.force_login(self.user)
        purchase_data = {
            **self.build_purchase_data([(product, 3, "4.50", False)]),
            "budget": str(budget.pk),
        }

        blocked_response = self.client.post(reverse("inventory:add_purchase"), purchase_data)

        self.assertEqual(blocked_response.status_code, 200)
        self.assertIn("spending request first", str(blocked_response.context["form"].non_field_errors()))
        self.assertFalse(Purchase.objects.filter(store=self.store).exists())
        self.assertFalse(Expense.objects.filter(store=self.store).exists())
        product.refresh_from_db()
        self.assertEqual(product.stock_quantity, 0)

        fulfilled_response = self.client.post(
            reverse("inventory:add_purchase"),
            {**purchase_data, "spend_request": str(spend_request.pk)},
        )

        self.assertRedirects(fulfilled_response, reverse("inventory:list_purchases"))
        spend_request.refresh_from_db()
        expense = Expense.objects.get(store=self.store)
        product.refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.COMPLETED)
        self.assertEqual(expense.spend_request, spend_request)
        self.assertEqual(expense.amount, Decimal("13.50"))
        self.assertEqual(product.stock_quantity, 3)
        self.assertEqual(budget.used_amount, Decimal("13.50"))

    def test_deleted_purchase_item_keeps_formset_indexes_and_does_not_update_stock(self):
        first_product = Product.objects.create(name="First product", store=self.store)
        deleted_product = Product.objects.create(name="Deleted product", store=self.store)
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("inventory:add_purchase"),
            self.build_purchase_data(
                [
                    (first_product, 2, "3.00", False),
                    (deleted_product, 8, "10.00", True),
                ]
            ),
        )

        self.assertRedirects(response, reverse("inventory:list_purchases"))
        purchase = Purchase.objects.get(store=self.store)
        first_product.refresh_from_db()
        deleted_product.refresh_from_db()
        self.assertEqual(purchase.items.count(), 1)
        self.assertEqual(purchase.total_cost, 6)
        self.assertEqual(first_product.stock_quantity, 2)
        self.assertEqual(deleted_product.stock_quantity, 0)

    def test_purchase_requires_at_least_one_valid_item(self):
        product = Product.objects.create(name="Sample product", store=self.store)
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("inventory:add_purchase"),
            self.build_purchase_data([(product, 1, "2.00", True)]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Purchase.objects.filter(store=self.store).exists())
        self.assertContains(response, "Please review the highlighted fields.")
        self.assertTrue(response.context["formset"].non_form_errors())

    def test_purchase_rejects_zero_quantity_and_negative_cost(self):
        product = Product.objects.create(name="Sample product", store=self.store)
        self.client.force_login(self.user)

        for quantity, cost_price, error_field in [
            (0, "2.00", "quantity"),
            (1, "-2.00", "cost_price"),
        ]:
            with self.subTest(quantity=quantity, cost_price=cost_price):
                response = self.client.post(
                    reverse("inventory:add_purchase"),
                    self.build_purchase_data([(product, quantity, cost_price, False)]),
                )

                self.assertEqual(response.status_code, 200)
                self.assertIn(error_field, response.context["formset"].forms[0].errors)

        self.assertFalse(Purchase.objects.filter(store=self.store).exists())

    def test_purchase_rejects_products_from_another_store(self):
        other_store = Store.objects.create(name="Other Store", address="456 St", phone="12345678902")
        other_product = Product.objects.create(name="Other product", store=other_store)
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("inventory:add_purchase"),
            self.build_purchase_data([(other_product, 1, "2.00", False)]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Purchase.objects.filter(store=self.store).exists())
        self.assertTrue(response.context["formset"].errors)
