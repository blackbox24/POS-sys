from decimal import Decimal

from django.db import models
from django.db.models import Sum

from apps.users.models import CustomUser, Store


class Department(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="departments")
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("store", "code")]
        ordering = ["name"]

    def __str__(self):
        return f"{self.code} - {self.name}"


class FinancePolicy(models.Model):
    store = models.OneToOneField(Store, on_delete=models.CASCADE, related_name="finance_policy")
    expense_approval_limit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    updated_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.store.name} finance policy"


class Budget(models.Model):
    class BudgetType(models.TextChoices):
        CAPITAL = "capital", "Capital"
        OPERATIONAL = "operational", "Operational"

    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="budgets")
    fiscal_year = models.PositiveIntegerField()
    budget_type = models.CharField(max_length=20, choices=BudgetType.choices)
    allocated_amount = models.DecimalField(max_digits=14, decimal_places=2)

    # Tracking fields
    reserved_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    used_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("department", "fiscal_year", "budget_type")]
        ordering = ["-fiscal_year", "budget_type"]

    def __str__(self):
        return f"{self.department} | {self.fiscal_year} | {self.budget_type}"

    @property
    def remaining_amount(self):
        return self.allocated_amount - self.reserved_amount - self.used_amount

    def recalculate_totals(self):
        """
        Dynamically recalculates reserved and used amounts from projects and expenses
        to guarantee accuracy and prevent data drift.
        """
        # Sum estimated_cost of APPROVED projects
        approved_projects_total = (
            self.capital_projects.filter(approval_status=CapitalProject.ApprovalStatus.APPROVED).aggregate(total=Sum("estimated_cost"))["total"]
            or Decimal("0.00")
        )

        # Sum estimated_cost of COMPLETED projects
        completed_projects_total = self.capital_projects.filter(approval_status=CapitalProject.ApprovalStatus.COMPLETED).aggregate(total=Sum("estimated_cost"))["total"] or Decimal("0.00")

        # Approved spend requests reserve funds until the purchase is recorded.
        approved_requests_total = self.spend_requests.filter(status=SpendRequest.Status.APPROVED).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        # Sum amount of expenses linked to this budget
        expenses_total = self.expenses.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        self.reserved_amount = approved_projects_total + approved_requests_total
        self.used_amount = completed_projects_total + expenses_total
        self.save(update_fields=["reserved_amount", "used_amount"])


class Vendor(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="vendors")
    name = models.CharField(max_length=200)
    contact_info = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("store", "name")]
        ordering = ["name"]

    def __str__(self):
        return self.name


class CapitalProject(models.Model):
    class ApprovalStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="capital_projects")
    budget = models.ForeignKey(Budget, on_delete=models.PROTECT, related_name="capital_projects")

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    estimated_cost = models.DecimalField(max_digits=14, decimal_places=2)

    approval_status = models.CharField(max_length=20, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING)

    requested_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name="requested_projects")
    approved_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="approved_projects")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [
            ("approve_capitalproject", "Can approve capital project"),
            ("deny_capitalproject", "Can deny capital project"),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # Store reference to check if budget changed or project was newly assigned
        old_budget = None
        if self.pk:
            old_project = CapitalProject.objects.get(pk=self.pk)
            old_budget = old_project.budget

        super().save(*args, **kwargs)

        if self.budget:
            self.budget.recalculate_totals()
        if old_budget and old_budget != self.budget:
            old_budget.recalculate_totals()

    def delete(self, *args, **kwargs):
        budget = self.budget
        super().delete(*args, **kwargs)
        if budget:
            budget.recalculate_totals()


class Asset(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="assets")
    project = models.ForeignKey(CapitalProject, on_delete=models.SET_NULL, null=True, blank=True, related_name="assets")

    name = models.CharField(max_length=200)
    purchase_date = models.DateField()
    initial_value = models.DecimalField(max_digits=14, decimal_places=2)
    current_value = models.DecimalField(max_digits=14, decimal_places=2)

    useful_life_years = models.PositiveIntegerField(null=True, blank=True)
    salvage_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"), blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-purchase_date"]

    def __str__(self):
        return self.name


class Expense(models.Model):
    class Category(models.TextChoices):
        INVENTORY = "inventory", "Inventory / Stock Purchases"
        PAYROLL = "payroll", "Salaries & Wages"
        RENT = "rent", "Rent & Occupancy"
        UTILITIES = "utilities", "Utilities"
        COMMUNICATIONS = "communications", "Communications & Internet"
        SUPPLIES = "supplies", "Supplies & Consumables"
        MAINTENANCE = "maintenance", "Repairs & Maintenance"
        TRAVEL = "travel", "Travel & Transport"
        MARKETING = "marketing", "Marketing & Advertising"
        PROFESSIONAL = "professional", "Professional Services"
        INSURANCE = "insurance", "Insurance"
        TAXES = "taxes", "Taxes & Licenses"
        BANK_FEES = "bank_fees", "Bank & Payment Fees"
        LOGISTICS = "logistics", "Delivery & Logistics"
        SOFTWARE = "software", "Software & Subscriptions"
        TRAINING = "training", "Training & Development"
        STAFF_WELFARE = "staff_welfare", "Employee Benefits & Welfare"
        OTHER = "other", "Other"

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="expenses")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, null=True, blank=True, related_name="expenses")
    budget = models.ForeignKey(Budget, on_delete=models.PROTECT, null=True, blank=True, related_name="expenses")
    vendor = models.ForeignKey(Vendor, on_delete=models.SET_NULL, null=True, blank=True, related_name="expenses")

    amount = models.DecimalField(max_digits=14, decimal_places=2)
    expense_date = models.DateField()
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    description = models.TextField(blank=True)

    # Optional: if this expense later becomes an asset
    is_capitalized = models.BooleanField(default=False)
    asset = models.ForeignKey(Asset, on_delete=models.SET_NULL, null=True, blank=True, related_name="source_expenses")
    spend_request = models.OneToOneField("SpendRequest", on_delete=models.SET_NULL, null=True, blank=True, related_name="expense")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-expense_date"]

    def __str__(self):
        return f"{self.category} - {self.amount}"

    def save(self, *args, **kwargs):
        old_budget = None
        if self.pk:
            old_expense = Expense.objects.get(pk=self.pk)
            old_budget = old_expense.budget

        super().save(*args, **kwargs)

        if self.budget:
            self.budget.recalculate_totals()
        if old_budget and old_budget != self.budget:
            old_budget.recalculate_totals()

    def delete(self, *args, **kwargs):
        budget = self.budget
        spend_request = SpendRequest.objects.filter(pk=self.spend_request_id).first() if self.spend_request_id else None
        super().delete(*args, **kwargs)
        if spend_request:
            spend_request.status = SpendRequest.Status.APPROVED
            spend_request.save()
        elif budget:
            budget.recalculate_totals()


class SpendRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting approval"
        APPROVED = "approved", "Approved - awaiting purchase"
        REJECTED = "rejected", "Declined"
        COMPLETED = "completed", "Purchase recorded"

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="spend_requests")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="spend_requests")
    budget = models.ForeignKey(Budget, on_delete=models.PROTECT, null=True, blank=True, related_name="spend_requests")
    vendor = models.ForeignKey(Vendor, on_delete=models.SET_NULL, null=True, blank=True, related_name="spend_requests")
    requested_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, related_name="spend_requests")
    reviewed_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_spend_requests")

    amount = models.DecimalField(max_digits=14, decimal_places=2)
    expected_date = models.DateField()
    category = models.CharField(max_length=20, choices=Expense.Category.choices, default=Expense.Category.OTHER)
    description = models.TextField()
    is_capitalized = models.BooleanField(default=False)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    review_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Request #{self.pk} - {self.description[:60]} (GH₵ {self.amount:.2f})"

    def save(self, *args, **kwargs):
        old_budget = None
        if self.pk:
            old_request = SpendRequest.objects.filter(pk=self.pk).first()
            if old_request:
                old_budget = old_request.budget

        super().save(*args, **kwargs)

        if self.budget:
            self.budget.recalculate_totals()
        if old_budget and old_budget != self.budget:
            old_budget.recalculate_totals()

    def delete(self, *args, **kwargs):
        budget = self.budget
        super().delete(*args, **kwargs)
        if budget:
            budget.recalculate_totals()
