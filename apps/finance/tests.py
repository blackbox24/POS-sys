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
from apps.finance.forms import BudgetForm, DepartmentForm, ExpenseFilterForm, ExpenseForm, SpendRequestForm, VendorForm
from apps.finance.models import Asset, Budget, CapitalProject, Department, Expense, FinancePolicy, SpendRequest, Vendor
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

    def test_budget_reservations_are_recomputed_from_approved_projects_and_requests(self):
        CapitalProject.objects.create(
            department=self.dept,
            budget=self.budget,
            title="Equipment",
            estimated_cost=Decimal("75.00"),
            approval_status=CapitalProject.ApprovalStatus.APPROVED,
        )
        SpendRequest.objects.create(
            store=self.store,
            department=self.dept,
            budget=self.budget,
            requested_by=self.user,
            amount=Decimal("125.00"),
            expected_date=timezone.localdate(),
            category=Expense.Category.SUPPLIES,
            description="Office supplies",
            status=SpendRequest.Status.APPROVED,
        )

        for _ in range(3):
            self.budget.recalculate_totals()
            self.budget.refresh_from_db()
            self.assertEqual(self.budget.reserved_amount, Decimal("200.00"))

    def test_spend_request_with_an_explicit_new_primary_key_can_be_saved(self):
        spend_request = SpendRequest(
            pk=9001,
            store=self.store,
            department=self.dept,
            requested_by=self.user,
            amount=Decimal("50.00"),
            expected_date=timezone.localdate(),
            category=Expense.Category.SUPPLIES,
            description="Office supplies",
        )

        spend_request.save()

        self.assertTrue(SpendRequest.objects.filter(pk=9001).exists())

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

    def test_capitalized_purchase_is_routed_to_spending_approval(self):
        self.grant_permissions("add_expense", "add_asset")
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        response = self.client.post(
            reverse("finance:request_spending"),
            {
                "department": str(department.pk),
                "budget": "",
                "vendor": "",
                "amount": "275.00",
                "expected_date": self.today.isoformat(),
                "category": Expense.Category.SUPPLIES,
                "description": "Replacement freezer",
                "is_capitalized": "on",
            },
        )

        spend_request = SpendRequest.objects.get(store=self.store)
        self.assertTrue(spend_request.is_capitalized)
        self.assertEqual(spend_request.status, SpendRequest.Status.PENDING)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("finance:spend_requests"))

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

    def test_expense_linked_to_approved_spend_keeps_approved_details_locked(self):
        self.grant_permissions("change_expense")
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("500.00"),
        )
        spend_request = SpendRequest.objects.create(
            store=self.store,
            department=department,
            budget=budget,
            requested_by=self.user,
            amount=Decimal("100.00"),
            expected_date=self.today,
            category=Expense.Category.SUPPLIES,
            description="Approved supplies",
            status=SpendRequest.Status.COMPLETED,
        )
        expense = Expense.objects.create(
            store=self.store,
            department=department,
            budget=budget,
            spend_request=spend_request,
            amount=Decimal("80.00"),
            expense_date=self.today,
            category=Expense.Category.SUPPLIES,
            description="Approved supplies",
        )

        response = self.client.post(
            reverse("finance:expense_edit", args=[expense.pk]),
            {
                "amount": "999.00",
                "expense_date": (self.today - datetime.timedelta(days=1)).isoformat(),
                "category": Expense.Category.OTHER,
                "description": "Altered after approval",
                "vendor": "",
                "department": str(department.pk),
                "budget": str(budget.pk),
                "is_capitalized": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        expense.refresh_from_db()
        self.assertEqual(expense.amount, Decimal("80.00"))
        self.assertEqual(expense.category, Expense.Category.SUPPLIES)
        self.assertEqual(expense.description, "Approved supplies")
        self.assertEqual(expense.expense_date, self.today - datetime.timedelta(days=1))

    def test_inventory_expense_linked_to_received_stock_cannot_be_deleted(self):
        self.grant_permissions("delete_expense")
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        spend_request = SpendRequest.objects.create(
            store=self.store,
            department=department,
            requested_by=self.user,
            amount=Decimal("80.00"),
            expected_date=self.today,
            category=Expense.Category.INVENTORY,
            description="Rice restock",
            status=SpendRequest.Status.COMPLETED,
        )
        expense = Expense.objects.create(
            store=self.store,
            department=department,
            spend_request=spend_request,
            amount=Decimal("80.00"),
            expense_date=self.today,
            category=Expense.Category.INVENTORY,
            description="Rice restock",
        )

        response = self.client.post(reverse("finance:expense_delete", args=[expense.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Expense.objects.filter(pk=expense.pk).exists())
        spend_request.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.COMPLETED)

    def test_routine_expense_under_policy_limit_records_directly(self):
        self.grant_permissions("add_expense")
        FinancePolicy.objects.create(store=self.store, expense_approval_limit=Decimal("100.00"))
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("500.00"),
        )

        response = self.client.post(
            reverse("finance:add_expense"),
            {
                "department": str(department.pk),
                "budget": str(budget.pk),
                "vendor": "",
                "amount": "75.00",
                "expense_date": self.today.isoformat(),
                "category": Expense.Category.SUPPLIES,
                "description": "Cleaning supplies",
                "is_capitalized": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        expense = Expense.objects.get(store=self.store)
        self.assertEqual(expense.amount, Decimal("75.00"))
        self.assertEqual(budget.expenses.count(), 1)

    def test_direct_expense_over_policy_limit_must_use_request_workflow(self):
        self.grant_permissions("add_expense")
        FinancePolicy.objects.create(store=self.store, expense_approval_limit=Decimal("100.00"))
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("500.00"),
        )

        response = self.client.post(
            reverse("finance:add_expense"),
            {
                "department": str(department.pk),
                "budget": str(budget.pk),
                "vendor": "",
                "amount": "150.00",
                "expense_date": self.today.isoformat(),
                "category": Expense.Category.SUPPLIES,
                "description": "Replacement equipment",
                "is_capitalized": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Submit a spending request instead")
        self.assertFalse(Expense.objects.filter(store=self.store).exists())

    def test_unbudgeted_spend_cannot_be_recorded_directly_and_requires_review_note(self):
        self.grant_permissions("add_expense")
        FinancePolicy.objects.create(store=self.store, expense_approval_limit=Decimal("100.00"))
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        expense_data = {
            "department": str(department.pk),
            "budget": "",
            "vendor": "",
            "amount": "75.00",
            "expense_date": self.today.isoformat(),
            "category": Expense.Category.SUPPLIES,
            "description": "Cleaning supplies",
            "is_capitalized": "",
        }

        direct_response = self.client.post(reverse("finance:add_expense"), expense_data)

        self.assertEqual(direct_response.status_code, 200)
        self.assertFalse(Expense.objects.filter(store=self.store).exists())

        request_response = self.client.post(
            reverse("finance:request_spending"),
            {**expense_data, "expected_date": self.today.isoformat()},
        )
        self.assertEqual(request_response.status_code, 302)
        spend_request = SpendRequest.objects.get(store=self.store)
        reviewer = CustomUser.objects.create_user(
            email="unbudgeted-approver@example.com",
            password="password",
            store=self.store,
            role="manager",
        )
        self.client.force_login(reviewer)
        self.client.post(
            reverse("finance:review_spend_request", args=[spend_request.pk]),
            {"action": "approve", "review_note": ""},
        )
        spend_request.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.PENDING)
        self.client.post(
            reverse("finance:review_spend_request", args=[spend_request.pk]),
            {"action": "approve", "review_note": "Approved as an operational exception."},
        )
        spend_request.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.APPROVED)

    def test_spending_request_is_reserved_only_after_approval_and_recorded_at_actual_amount(self):
        self.grant_permissions("add_expense")
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("500.00"),
        )
        request_data = {
            "department": str(department.pk),
            "budget": str(budget.pk),
            "vendor": "",
            "amount": "200.00",
            "expected_date": self.today.isoformat(),
            "category": Expense.Category.SUPPLIES,
            "description": "Printer paper",
            "is_capitalized": "",
        }
        response = self.client.post(reverse("finance:request_spending"), request_data)
        self.assertEqual(response.status_code, 302)
        spend_request = SpendRequest.objects.get(store=self.store)
        self.assertEqual(spend_request.status, SpendRequest.Status.PENDING)
        budget.refresh_from_db()
        self.assertEqual(budget.reserved_amount, Decimal("0.00"))

        self.client.post(
            reverse("finance:review_spend_request", args=[spend_request.pk]),
            {"action": "approve", "review_note": ""},
        )
        spend_request.refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.PENDING)
        self.assertEqual(budget.reserved_amount, Decimal("0.00"))

        reviewer = CustomUser.objects.create_user(
            email="approver@example.com",
            password="password",
            store=self.store,
            role="manager",
        )
        reviewer.user_permissions.add(Permission.objects.get(codename="add_expense", content_type__app_label="finance"))
        self.client.force_login(reviewer)
        review_response = self.client.post(
            reverse("finance:review_spend_request", args=[spend_request.pk]),
            {"action": "approve", "review_note": ""},
        )
        self.assertEqual(review_response.status_code, 302)
        spend_request.refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.APPROVED)
        self.assertEqual(budget.reserved_amount, Decimal("200.00"))

        record_url = reverse("finance:record_approved_spend", args=[spend_request.pk])
        over_limit_response = self.client.post(
            record_url,
            {"amount": "201.00", "expense_date": self.today.isoformat()},
        )
        self.assertEqual(over_limit_response.status_code, 200)
        self.assertFalse(Expense.objects.filter(spend_request=spend_request).exists())

        record_response = self.client.post(
            record_url,
            {"amount": "175.00", "expense_date": self.today.isoformat()},
        )
        self.assertEqual(record_response.status_code, 302)
        spend_request.refresh_from_db()
        budget.refresh_from_db()
        expense = Expense.objects.get(spend_request=spend_request)
        self.assertEqual(spend_request.status, SpendRequest.Status.COMPLETED)
        self.assertEqual(expense.amount, Decimal("175.00"))
        self.assertEqual(budget.reserved_amount, Decimal("0.00"))
        self.assertEqual(budget.used_amount, Decimal("175.00"))

        expense.delete()
        spend_request.refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.APPROVED)
        self.assertEqual(budget.reserved_amount, Decimal("200.00"))
        self.assertEqual(budget.used_amount, Decimal("0.00"))

    def test_over_budget_request_requires_a_reason_and_reserves_funds_after_approval(self):
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("100.00"),
        )
        spend_request = SpendRequest.objects.create(
            store=self.store,
            department=department,
            budget=budget,
            requested_by=self.user,
            amount=Decimal("150.00"),
            expected_date=self.today,
            category=Expense.Category.SUPPLIES,
            description="Urgent repair",
        )
        reviewer = CustomUser.objects.create_user(
            email="second-approver@example.com",
            password="password",
            store=self.store,
            role="manager",
        )
        self.client.force_login(reviewer)
        review_url = reverse("finance:review_spend_request", args=[spend_request.pk])

        self.client.post(review_url, {"action": "approve", "review_note": ""})
        spend_request.refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.PENDING)
        self.assertEqual(budget.reserved_amount, Decimal("0.00"))

        self.client.post(
            review_url,
            {"action": "approve", "review_note": "Urgent repair required for safe operation."},
        )
        spend_request.refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(spend_request.status, SpendRequest.Status.APPROVED)
        self.assertEqual(budget.reserved_amount, Decimal("150.00"))
        self.assertEqual(budget.remaining_amount, Decimal("-50.00"))

    def test_spend_request_requires_a_future_purchase_date_and_store_scoped_references(self):
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=self.today.year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("500.00"),
        )
        valid_data = {
            "department": str(department.pk),
            "budget": str(budget.pk),
            "vendor": "",
            "amount": "75.00",
            "expected_date": (self.today - datetime.timedelta(days=1)).isoformat(),
            "category": Expense.Category.SUPPLIES,
            "description": "Cleaning supplies",
            "is_capitalized": "",
        }

        past_date_form = SpendRequestForm(valid_data, store=self.store)
        self.assertFalse(past_date_form.is_valid())
        self.assertIn("expected_date", past_date_form.errors)

        other_store = Store.objects.create(name="Another Store", address="2 Main St", phone="0987654321")
        other_department = Department.objects.create(store=other_store, name="Other", code="OTH")
        cross_store_form = SpendRequestForm(
            {**valid_data, "department": str(other_department.pk)},
            store=self.store,
        )
        self.assertFalse(cross_store_form.is_valid())
        self.assertIn("department", cross_store_form.errors)

    def test_policy_limit_can_only_be_changed_by_store_admin(self):
        response = self.client.post(
            reverse("finance:policy"),
            {"expense_approval_limit": "250.00"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(FinancePolicy.objects.filter(store=self.store).exists())

        admin = CustomUser.objects.create_user(
            email="admin@example.com",
            password="password",
            store=self.store,
            role="admin",
        )
        self.client.force_login(admin)
        response = self.client.post(
            reverse("finance:policy"),
            {"expense_approval_limit": "250.00"},
        )

        self.assertEqual(response.status_code, 302)
        policy = FinancePolicy.objects.get(store=self.store)
        self.assertEqual(policy.expense_approval_limit, Decimal("250.00"))
        self.assertEqual(policy.updated_by, admin)

    def test_spending_workflow_screens_render_for_requesters_and_administrators(self):
        self.grant_permissions("add_expense")
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")

        request_form_response = self.client.get(reverse("finance:request_spending"))
        request_list_response = self.client.get(reverse("finance:spend_requests"))

        self.assertEqual(request_form_response.status_code, 200)
        self.assertContains(request_form_response, "Submit for approval")
        self.assertEqual(request_list_response.status_code, 200)
        self.assertContains(request_list_response, "No spending requests yet")

        spend_request = SpendRequest.objects.create(
            store=self.store,
            department=department,
            requested_by=self.user,
            amount=Decimal("50.00"),
            expected_date=self.today,
            category=Expense.Category.SUPPLIES,
            description="Printer paper",
            status=SpendRequest.Status.APPROVED,
        )
        fulfillment_response = self.client.get(reverse("finance:record_approved_spend", args=[spend_request.pk]))
        self.assertEqual(fulfillment_response.status_code, 200)
        self.assertContains(fulfillment_response, "Record expense")

        admin = CustomUser.objects.create_user(
            email="workflow-admin@example.com",
            password="password",
            store=self.store,
            role="admin",
        )
        self.client.force_login(admin)
        policy_response = self.client.get(reverse("finance:policy"))

        self.assertEqual(policy_response.status_code, 200)
        self.assertContains(policy_response, "Direct-spend limit")


class FinanceRegisterPageTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Register Store", address="1 Main St", phone="1234567890")
        self.user = CustomUser.objects.create_user(email="register@example.com", password="password", store=self.store, role="admin")
        tier = TierConfig.objects.create(tier_name="enterprise", display_name="Enterprise", features={"advanced_finance": True})
        Subscription.objects.create(
            store=self.store,
            tier=tier,
            status="active",
            current_period_end=timezone.now() + datetime.timedelta(days=30),
        )
        self.client.force_login(self.user)
        permissions = Permission.objects.filter(
            content_type__app_label="finance",
            codename__in=[
                "view_asset",
                "view_capitalproject",
                "change_department",
                "change_budget",
                "change_vendor",
            ],
        )
        self.user.user_permissions.add(*permissions)

    def test_asset_and_project_registers_render_store_summary(self):
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        budget = Budget.objects.create(
            department=department,
            fiscal_year=timezone.localdate().year,
            budget_type=Budget.BudgetType.CAPITAL,
            allocated_amount=Decimal("1000.00"),
        )
        project = CapitalProject.objects.create(
            department=department,
            budget=budget,
            title="Replace delivery van",
            estimated_cost=Decimal("500.00"),
            approval_status=CapitalProject.ApprovalStatus.PENDING,
        )
        Asset.objects.create(
            store=self.store,
            project=project,
            name="Delivery van",
            purchase_date=timezone.localdate(),
            initial_value=Decimal("500.00"),
            current_value=Decimal("450.00"),
        )

        assets_response = self.client.get(reverse("finance:assets"))
        projects_response = self.client.get(reverse("finance:projects"))

        self.assertEqual(assets_response.status_code, 200)
        self.assertEqual(assets_response.context["asset_summary"]["total"], 1)
        self.assertEqual(assets_response.context["asset_summary"]["current_value"], Decimal("450.00"))
        self.assertContains(assets_response, "Asset register")
        self.assertContains(assets_response, "Delivery van")
        self.assertEqual(projects_response.status_code, 200)
        self.assertEqual(projects_response.context["project_summary"]["pending"], 1)
        self.assertContains(projects_response, "Capital projects")
        self.assertContains(projects_response, "Awaiting approval")

    def test_department_budget_and_vendor_pages_render_empty_states(self):
        for route_name, empty_message in (
            ("finance:departments", "No departments yet"),
            ("finance:budgets", "No budgets yet"),
            ("finance:vendors", "No vendors yet"),
        ):
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, empty_message)


class FinanceSetupWizardTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Setup Store", address="1 Main St", phone="1234567890")
        self.admin = CustomUser.objects.create_user(email="setup-admin@example.com", password="password", store=self.store, role="admin")
        tier = TierConfig.objects.create(tier_name="enterprise", display_name="Enterprise", features={"advanced_finance": True})
        Subscription.objects.create(
            store=self.store,
            tier=tier,
            status="active",
            current_period_end=timezone.now() + datetime.timedelta(days=30),
        )
        self.client.force_login(self.admin)
        self.current_year = timezone.localdate().year

    def payload(self, departments=None, budgets=None, vendors=None):
        departments = departments or []
        budgets = budgets or []
        vendors = vendors or []
        data = {"policy-expense_approval_limit": "250.00"}

        for prefix, rows, row_fields, max_forms in (
            ("departments", departments, ("name", "code"), 50),
            ("budgets", budgets, ("department_code", "fiscal_year", "budget_type", "allocated_amount"), 100),
            ("vendors", vendors, ("name", "contact_info"), 100),
        ):
            total_forms = len(rows) + 1
            data.update(
                {
                    f"{prefix}-TOTAL_FORMS": str(total_forms),
                    f"{prefix}-INITIAL_FORMS": "0",
                    f"{prefix}-MIN_NUM_FORMS": "0",
                    f"{prefix}-MAX_NUM_FORMS": str(max_forms),
                }
            )
            for index, row in enumerate(rows):
                for field_name in row_fields:
                    data[f"{prefix}-{index}-{field_name}"] = str(row.get(field_name, ""))
        return data

    def test_setup_wizard_saves_all_steps_atomically_and_allows_names_used_by_other_stores(self):
        other_store = Store.objects.create(name="Other Setup Store", address="2 Main St", phone="0987654321")
        Department.objects.create(store=other_store, name="Operations", code="OPS")
        Vendor.objects.create(store=other_store, name="Office Mart")
        setup_response = self.client.get(reverse("finance:setup_wizard"))
        self.assertEqual(setup_response.status_code, 200)
        self.assertContains(setup_response, "Set up Finance")
        self.assertContains(setup_response, "Save Finance setup")
        for help_text in (
            "Required when adding a department. Use a name staff recognize",
            "Required for each department. Use a short code such as OPS or IT",
            "Choose an existing department or one added in Step 2",
            "Enter the year this budget covers, for example",
            "Capital is for long-term purchases; Operational is for day-to-day running costs",
            "Enter the total funds available for this budget",
            "Required when adding a vendor. Use the supplier name shown on invoices",
            "Optional phone number, email, or address",
        ):
            with self.subTest(help_text=help_text):
                self.assertContains(setup_response, help_text)
        self.assertContains(
            setup_response,
            'aria-describedby="id_departments-0-name-help id_departments-0-name-error id_departments-0-name-client-error"',
            html=False,
        )
        dashboard_response = self.client.get(reverse("finance:dashboard"))
        self.assertContains(dashboard_response, "Start guided setup")

        response = self.client.post(
            reverse("finance:setup_wizard"),
            self.payload(
                departments=[
                    {"name": "Operations", "code": "ops"},
                    {"name": "Sales", "code": "sal"},
                ],
                budgets=[
                    {"department_code": "OPS", "fiscal_year": self.current_year, "budget_type": Budget.BudgetType.OPERATIONAL, "allocated_amount": "5000.00"},
                    {"department_code": "SAL", "fiscal_year": self.current_year, "budget_type": Budget.BudgetType.CAPITAL, "allocated_amount": "1250.00"},
                ],
                vendors=[{"name": "Office Mart", "contact_info": "accounts@example.test"}],
            ),
        )

        self.assertRedirects(response, reverse("finance:dashboard"))
        self.assertEqual(Department.objects.filter(store=self.store).count(), 2)
        self.assertEqual(Budget.objects.filter(department__store=self.store).count(), 2)
        self.assertEqual(Vendor.objects.filter(store=self.store).count(), 1)
        self.assertEqual(FinancePolicy.objects.get(store=self.store).expense_approval_limit, Decimal("250.00"))
        self.assertTrue(Budget.objects.filter(department__store=self.store, department__code="OPS", budget_type=Budget.BudgetType.OPERATIONAL).exists())
        self.assertContains(self.client.get(reverse("finance:dashboard")), "Finance overview")
        self.assertNotContains(self.client.get(reverse("finance:dashboard")), "Start guided setup")

    def test_setup_wizard_rejects_case_insensitive_store_duplicates_without_partial_saves(self):
        Department.objects.create(store=self.store, name="Operations", code="OPS")
        Budget.objects.create(
            department=Department.objects.get(store=self.store),
            fiscal_year=self.current_year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("1000.00"),
        )
        Vendor.objects.create(store=self.store, name="Office Mart")

        response = self.client.post(
            reverse("finance:setup_wizard"),
            self.payload(
                departments=[{"name": " operations ", "code": "ops"}],
                budgets=[
                    {"department_code": "ops", "fiscal_year": self.current_year, "budget_type": Budget.BudgetType.OPERATIONAL, "allocated_amount": "2000.00"}
                ],
                vendors=[{"name": "office mart"}],
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Correct the highlighted fields")
        self.assertIn("code", response.context["department_formset"].forms[0].errors)
        self.assertIn("budget_type", response.context["budget_formset"].forms[0].errors)
        self.assertIn("name", response.context["vendor_formset"].forms[0].errors)
        self.assertEqual(Department.objects.filter(store=self.store).count(), 1)
        self.assertEqual(Budget.objects.filter(department__store=self.store).count(), 1)
        self.assertEqual(Vendor.objects.filter(store=self.store).count(), 1)
        self.assertFalse(FinancePolicy.objects.filter(store=self.store).exists())

    def test_setup_wizard_is_limited_to_store_administrators(self):
        staff_user = CustomUser.objects.create_user(email="setup-staff@example.com", password="password", store=self.store, role="manager")
        self.client.force_login(staff_user)

        response = self.client.get(reverse("finance:setup_wizard"))

        self.assertEqual(response.status_code, 403)

    def test_existing_setup_forms_check_duplicates_within_the_store(self):
        department = Department.objects.create(store=self.store, name="Operations", code="OPS")
        Budget.objects.create(
            department=department,
            fiscal_year=self.current_year,
            budget_type=Budget.BudgetType.OPERATIONAL,
            allocated_amount=Decimal("1000.00"),
        )
        Vendor.objects.create(store=self.store, name="Office Mart")
        other_store = Store.objects.create(name="Form Other Store", address="2 Main St", phone="0987654322")
        Department.objects.create(store=other_store, name="Shared Operations", code="OPS")

        duplicate_department_name = DepartmentForm(
            {"name": " operations ", "code": "NEW"},
            store=self.store,
        )
        duplicate_department_code = DepartmentForm(
            {"name": "Finance", "code": "ops"},
            store=self.store,
        )
        duplicate_budget = BudgetForm(
            {
                "department": str(department.pk),
                "fiscal_year": str(self.current_year),
                "budget_type": Budget.BudgetType.OPERATIONAL,
                "allocated_amount": "500.00",
            },
            store=self.store,
        )
        duplicate_vendor = VendorForm({"name": "office mart", "contact_info": ""}, store=self.store)
        cross_store_names = DepartmentForm(
            {"name": "Shared Operations", "code": "SHARED"},
            store=self.store,
        )
        cross_store_budget_department = BudgetForm(
            {
                "department": str(Department.objects.get(store=other_store).pk),
                "fiscal_year": str(self.current_year),
                "budget_type": Budget.BudgetType.OPERATIONAL,
                "allocated_amount": "500.00",
            },
            store=self.store,
        )

        self.assertFalse(duplicate_department_name.is_valid())
        self.assertIn("name", duplicate_department_name.errors)
        self.assertFalse(duplicate_department_code.is_valid())
        self.assertIn("code", duplicate_department_code.errors)
        self.assertFalse(duplicate_budget.is_valid())
        self.assertIn("budget_type", duplicate_budget.errors)
        self.assertFalse(duplicate_vendor.is_valid())
        self.assertIn("name", duplicate_vendor.errors)
        self.assertTrue(cross_store_names.is_valid(), cross_store_names.errors)
        self.assertFalse(cross_store_budget_department.is_valid())
        self.assertIn("department", cross_store_budget_department.errors)
