import csv
import datetime
from decimal import Decimal
from io import StringIO
from typing import TYPE_CHECKING, cast

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.billings.models import Subscription, TierConfig
from apps.finance.forms import ExpenseFilterForm, ExpenseForm
from apps.finance.models import Asset, Budget, CapitalProject, Department, Expense, Vendor
from apps.sales.models import Sale
from apps.users.models import CustomUser, Store

if TYPE_CHECKING:
    from collections.abc import Iterable

    from django import forms


class FinanceTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Sunrise Supermarket", address="123 Main St", phone="1234567890")
        self.user = CustomUser.objects.create_user(email="manager@example.com", password="password", store=self.store, role="manager")

        self.dept = Department.objects.create(store=self.store, name="Operations", code="OPS")
        self.budget = Budget.objects.create(department=self.dept, fiscal_year=2026, budget_type=Budget.BudgetType.CAPITAL, allocated_amount=Decimal("1000000.00"))

    def test_capital_project_lifecycle(self):
        # 1. Create Project
        project = CapitalProject.objects.create(department=self.dept, budget=self.budget, title="Industrial Freezer", estimated_cost=Decimal("450000.00"))
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.reserved_amount, Decimal("0.00"))

        # 2. Approve Project
        project.approval_status = CapitalProject.ApprovalStatus.APPROVED
        project.save()
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.reserved_amount, Decimal("450000.00"))

        # 3. Create Asset
        Asset.objects.create(store=self.store, project=project, name="Industrial Freezer", purchase_date=datetime.date.today(), initial_value=Decimal("450000.00"), current_value=Decimal("450000.00"))
        project.approval_status = CapitalProject.ApprovalStatus.COMPLETED
        project.save()

        self.budget.refresh_from_db()
        self.assertEqual(self.budget.reserved_amount, Decimal("0.00"))
        self.assertEqual(self.budget.used_amount, Decimal("450000.00"))

    def test_expense_lifecycle(self):
        # 1. Create Expense
        Expense.objects.create(store=self.store, department=self.dept, budget=self.budget, amount=Decimal("85000.00"), expense_date=datetime.date.today())
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.used_amount, Decimal("85000.00"))

    def test_expense_capitalization(self):
        # 1. Create Expense
        expense = Expense.objects.create(store=self.store, department=self.dept, budget=self.budget, amount=Decimal("180000.00"), expense_date=datetime.date.today(), is_capitalized=False)

        # 2. Convert to Asset
        asset = Asset.objects.create(store=self.store, name="Laptop", purchase_date=datetime.date.today(), initial_value=Decimal("180000.00"), current_value=Decimal("180000.00"))
        expense.is_capitalized = True
        expense.asset = asset
        expense.save()

        self.budget.refresh_from_db()
        self.assertEqual(self.budget.used_amount, Decimal("180000.00"))

    def test_expense_categories_cover_common_business_costs(self):
        category_choices = dict(Expense.Category.choices)
        filter_choices = cast("Iterable[tuple[str, str]]", cast("forms.ChoiceField", ExpenseFilterForm().fields["category"]).choices)

        self.assertEqual(category_choices[Expense.Category.INVENTORY], "Inventory / Stock Purchases")
        self.assertEqual(category_choices[Expense.Category.PAYROLL], "Salaries & Wages")
        self.assertEqual(category_choices[Expense.Category.PROFESSIONAL], "Professional Services")
        self.assertEqual(category_choices[Expense.Category.SUPPLIES], "Supplies & Consumables")
        self.assertIn((Expense.Category.INVENTORY, "Inventory / Stock Purchases"), list(filter_choices))


class FinanceDashboardTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Ledger Store", address="1 Main St", phone="1234567890")
        self.user = CustomUser.objects.create_user(email="finance@example.com", password="password", store=self.store, role="manager")
        tier = TierConfig.objects.create(tier_name="enterprise", display_name="Enterprise", features={"advanced_finance": True})
        Subscription.objects.create(
            store=self.store,
            tier=tier,
            status="active",
            current_period_end=timezone.now() + datetime.timedelta(days=30),
        )
        self.client.force_login(self.user)

    def test_dashboard_summarizes_period_activity_and_reserved_budget(self):
        today = timezone.localdate()
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        current_budget = Budget.objects.create(
            department=department,
            fiscal_year=today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("1000.00"),
        )
        Budget.objects.create(
            department=Department.objects.create(store=self.store, name="Other", code="OTH"),
            fiscal_year=today.year - 1,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("5000.00"),
        )

        sale = Sale.objects.create(
            store=self.store,
            cashier=self.user,
            total_amount=Decimal("500.00"),
            paid_amount=Decimal("250.00"),
            balance_due=Decimal("250.00"),
            payment_method="cash",
            status="partially_paid",
        )
        old_sale = Sale.objects.create(
            store=self.store,
            cashier=self.user,
            total_amount=Decimal("100.00"),
            paid_amount=Decimal("80.00"),
            balance_due=Decimal("20.00"),
            payment_method="cash",
        )
        Sale.objects.filter(pk=old_sale.pk).update(created_at=timezone.now() - datetime.timedelta(days=45))

        Expense.objects.create(store=self.store, amount=Decimal("120.00"), expense_date=today, description="Office supplies")
        Expense.objects.create(
            store=self.store,
            amount=Decimal("300.00"),
            expense_date=today - datetime.timedelta(days=45),
            description="Older expense",
        )
        Asset.objects.create(
            store=self.store,
            name="Delivery van",
            purchase_date=today,
            initial_value=Decimal("1000.00"),
            current_value=Decimal("750.00"),
        )
        pending_project = CapitalProject.objects.create(
            department=department,
            budget=current_budget,
            title="New equipment",
            estimated_cost=Decimal("100.00"),
        )
        current_budget.reserved_amount = Decimal("650.00")
        current_budget.used_amount = Decimal("300.00")
        current_budget.save(update_fields=["reserved_amount", "used_amount"])

        response = self.client.get(reverse("finance:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["sales_total"], Decimal("500.00"))
        self.assertEqual(response.context["sales_collected"], Decimal("250.00"))
        self.assertEqual(response.context["open_receivables"], Decimal("270.00"))
        self.assertEqual(response.context["expense_total"], Decimal("120.00"))
        self.assertEqual(response.context["total_asset_value"], Decimal("750.00"))
        self.assertEqual(response.context["total_budget_remaining"], Decimal("50.00"))
        self.assertEqual(response.context["pending_project_count"], 1)
        self.assertEqual(response.context["pending_project_total"], pending_project.estimated_cost)
        self.assertEqual(response.context["budget_chart_data"]["committed"], [950.0])
        self.assertEqual(response.context["overspending_alerts"][0]["percentage"], Decimal("95.0"))
        self.assertEqual([item["title"] for item in response.context["activity"]], ["Office supplies", f"Sale #{sale.pk}"])
        self.assertContains(response, 'id="budgetChart"')
        self.assertContains(response, 'id="expenseChart"')
        self.assertContains(response, "profit and cash flow are not estimated")

    def test_dashboard_period_selector_uses_quarter_start_and_falls_back_safely(self):
        today = timezone.localdate()
        quarter_start = datetime.date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)

        response = self.client.get(reverse("finance:dashboard"), {"period": "quarter"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["period_start"], quarter_start)
        self.assertEqual(response.context["period_label"], "Quarter to date")

        invalid_response = self.client.get(reverse("finance:dashboard"), {"period": "custom"})
        self.assertEqual(invalid_response.context["period"], "month")

    def test_dashboard_flags_budget_commitments_without_an_allocation(self):
        department = Department.objects.create(store=self.store, name="Unbudgeted", code="UNB")
        Budget.objects.create(
            department=department,
            fiscal_year=timezone.localdate().year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("0.00"),
            used_amount=Decimal("40.00"),
            reserved_amount=Decimal("20.00"),
        )

        response = self.client.get(reverse("finance:dashboard"))

        self.assertTrue(response.context["overspending_alerts"][0]["is_unbudgeted"])
        self.assertContains(response, "has commitments without an allocation")


class ExpensePageTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Expense Store", address="1 Main St", phone="1234567890")
        self.user = CustomUser.objects.create_user(email="expense@example.com", password="password", store=self.store, role="manager")
        tier = TierConfig.objects.create(tier_name="enterprise", display_name="Enterprise", features={"advanced_finance": True})
        Subscription.objects.create(
            store=self.store,
            tier=tier,
            status="active",
            current_period_end=timezone.now() + datetime.timedelta(days=30),
        )
        self.client.force_login(self.user)
        self.today = timezone.localdate()

    def grant_permissions(self, *codenames):
        permissions = Permission.objects.filter(content_type__app_label="finance", codename__in=codenames)
        self.user.user_permissions.add(*permissions)

    def test_expense_list_filters_records_and_exports_only_matching_rows(self):
        self.grant_permissions("view_expense")
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        vendor = Vendor.objects.create(store=self.store, name="Office Mart")
        matching = Expense.objects.create(
            store=self.store,
            department=department,
            vendor=vendor,
            amount=Decimal("125.50"),
            expense_date=self.today,
            category=Expense.Category.SUPPLIES,
            description='=HYPERLINK("example","receipt")',
        )
        Expense.objects.create(
            store=self.store,
            amount=Decimal("40.00"),
            expense_date=self.today,
            category=Expense.Category.TRAVEL,
            description="Taxi",
        )

        filters = {
            "date_from": self.today.isoformat(),
            "date_to": self.today.isoformat(),
            "category": Expense.Category.SUPPLIES,
            "department": str(department.pk),
            "capitalization": "expense",
        }
        response = self.client.get(reverse("finance:expenses"), filters)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["expense_count"], 1)
        self.assertEqual(response.context["expense_total"], Decimal("125.50"))
        self.assertContains(response, f"EXP-{matching.pk}")

        export_response = self.client.get(reverse("finance:export_expenses"), filters)
        rows = list(csv.reader(StringIO(export_response.content.decode("utf-8-sig"))))
        self.assertEqual(export_response["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], f"EXP-{matching.pk}")
        self.assertTrue(rows[1][3].startswith("'="))

    def test_expense_form_rejects_mismatched_budget_and_allows_unchanged_budget_amount(self):
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        other_department = Department.objects.create(store=self.store, name="Sales", code="SAL")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("1000.00"),
        )
        expense = Expense.objects.create(
            store=self.store,
            department=department,
            budget=budget,
            amount=Decimal("100.00"),
            expense_date=self.today,
            category=Expense.Category.SUPPLIES,
        )
        valid_data = {
            "department": str(department.pk),
            "budget": str(budget.pk),
            "vendor": "",
            "amount": "100.00",
            "expense_date": self.today.isoformat(),
            "category": Expense.Category.SUPPLIES,
            "description": "",
            "is_capitalized": "",
        }

        unchanged_form = ExpenseForm(valid_data, instance=expense)
        mismatched_form = ExpenseForm({**valid_data, "department": str(other_department.pk)}, instance=expense)

        self.assertTrue(unchanged_form.is_valid(), unchanged_form.errors)
        self.assertFalse(mismatched_form.is_valid())
        self.assertIn("budget", mismatched_form.errors)

    def test_capitalized_expense_redirects_to_create_asset(self):
        self.grant_permissions("add_expense", "add_asset")
        response = self.client.post(
            reverse("finance:add_expense"),
            {
                "department": "",
                "budget": "",
                "vendor": "",
                "amount": "275.00",
                "expense_date": self.today.isoformat(),
                "category": Expense.Category.SUPPLIES,
                "description": "Replacement freezer",
                "is_capitalized": "on",
            },
        )

        expense = Expense.objects.get(store=self.store)
        self.assertTrue(expense.is_capitalized)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], f"{reverse('finance:add_asset')}?expense_id={expense.pk}")

    def test_expense_form_rejects_references_from_another_store(self):
        self.grant_permissions("add_expense")
        other_store = Store.objects.create(name="Other Store", address="2 Main St", phone="0987654321")
        other_department = Department.objects.create(store=other_store, name="Other Operations", code="OPS")
        other_budget = Budget.objects.create(
            department=other_department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("1000.00"),
        )
        other_vendor = Vendor.objects.create(store=other_store, name="Other Vendor")

        response = self.client.post(
            reverse("finance:add_expense"),
            {
                "amount": "20.00",
                "expense_date": self.today.isoformat(),
                "category": Expense.Category.OTHER,
                "description": "Cross-store reference",
                "vendor": str(other_vendor.pk),
                "department": str(other_department.pk),
                "budget": str(other_budget.pk),
                "is_capitalized": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Expense.objects.filter(store=self.store).exists())
        self.assertIn("department", response.context["form"].errors)
        self.assertIn("budget", response.context["form"].errors)
        self.assertIn("vendor", response.context["form"].errors)

    def test_expense_delete_requires_post(self):
        self.grant_permissions("delete_expense")
        expense = Expense.objects.create(
            store=self.store,
            amount=Decimal("20.00"),
            expense_date=self.today,
            category=Expense.Category.OTHER,
        )
        url = reverse("finance:expense_delete", args=[expense.pk])

        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(Expense.objects.filter(pk=expense.pk).exists())
