import datetime
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from apps.users.models import Store, CustomUser
from apps.finance.models import Department, Budget, Vendor, CapitalProject, Asset, Expense

class FinanceTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Sunrise Supermarket", address="123 Main St", phone="1234567890")
        self.user = CustomUser.objects.create_user(email="manager@example.com", password="password", store=self.store, role="manager")
        
        self.dept = Department.objects.create(store=self.store, name="Operations", code="OPS")
        self.budget = Budget.objects.create(
            department=self.dept, 
            fiscal_year=2026, 
            budget_type=Budget.BudgetType.CAPITAL, 
            allocated_amount=Decimal("1000000.00")
        )

    def test_capital_project_lifecycle(self):
        # 1. Create Project
        project = CapitalProject.objects.create(
            department=self.dept,
            budget=self.budget,
            title="Industrial Freezer",
            estimated_cost=Decimal("450000.00")
        )
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.reserved_amount, Decimal("0.00"))
        
        # 2. Approve Project
        project.approval_status = CapitalProject.ApprovalStatus.APPROVED
        project.save()
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.reserved_amount, Decimal("450000.00"))
        
        # 3. Create Asset
        asset = Asset.objects.create(
            store=self.store,
            project=project,
            name="Industrial Freezer",
            purchase_date=datetime.date.today(),
            initial_value=Decimal("450000.00"),
            current_value=Decimal("450000.00")
        )
        project.approval_status = CapitalProject.ApprovalStatus.COMPLETED
        project.save()
        
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.reserved_amount, Decimal("0.00"))
        self.assertEqual(self.budget.used_amount, Decimal("450000.00"))

    def test_expense_lifecycle(self):
        # 1. Create Expense
        expense = Expense.objects.create(
            store=self.store,
            department=self.dept,
            budget=self.budget,
            amount=Decimal("85000.00"),
            expense_date=datetime.date.today()
        )
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.used_amount, Decimal("85000.00"))

    def test_expense_capitalization(self):
        # 1. Create Expense
        expense = Expense.objects.create(
            store=self.store,
            department=self.dept,
            budget=self.budget,
            amount=Decimal("180000.00"),
            expense_date=datetime.date.today(),
            is_capitalized=False
        )
        
        # 2. Convert to Asset
        asset = Asset.objects.create(
            store=self.store,
            name="Laptop",
            purchase_date=datetime.date.today(),
            initial_value=Decimal("180000.00"),
            current_value=Decimal("180000.00")
        )
        expense.is_capitalized = True
        expense.asset = asset
        expense.save()
        
        self.budget.refresh_from_db()
        self.assertEqual(self.budget.used_amount, Decimal("180000.00"))
