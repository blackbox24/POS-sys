import datetime
from decimal import Decimal
from typing import cast

from django import forms
from django.utils import timezone

from .models import Asset, Budget, CapitalProject, Department, Expense, FinancePolicy, SpendRequest, Vendor


def _attach_help_text_descriptions(form):
    for field_name in form.fields:
        bound_field = form[field_name]
        form.fields[field_name].widget.attrs["aria-describedby"] = (
            f"{bound_field.auto_id}-help {bound_field.auto_id}-error {bound_field.auto_id}-client-error"
        )


class ExpenseFilterForm(forms.Form):
    date_from = forms.DateField(
        required=False,
        label="From",
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    date_to = forms.DateField(
        required=False,
        label="To",
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    category = forms.ChoiceField(
        required=False,
        label="Category",
        choices=[("", "All categories"), *Expense.Category.choices],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    department = forms.ModelChoiceField(
        queryset=Department.objects.none(),
        required=False,
        empty_label="All departments",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    capitalization = forms.ChoiceField(
        required=False,
        label="Accounting treatment",
        choices=[("", "All entries"), ("expense", "Not capitalized"), ("asset", "Capitalized as asset")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, store=None, **kwargs):
        super().__init__(*args, **kwargs)
        if store is not None:
            cast("forms.ModelChoiceField[Department]", self.fields["department"]).queryset = Department.objects.filter(store=store).order_by("name")

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data is None:
            return cleaned_data
        date_from = cleaned_data.get("date_from")
        date_to = cleaned_data.get("date_to")
        if date_from and date_to and date_from > date_to:
            self.add_error("date_to", "The end date must be on or after the start date.")
        return cleaned_data


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["amount", "expense_date", "category", "description", "vendor", "department", "budget", "is_capitalized"]
        widgets = {
            "expense_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "amount": forms.NumberInput(attrs={"class": "form-control", "min": "0.01", "step": "0.01"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "budget": forms.Select(attrs={"class": "form-select"}),
            "vendor": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "is_capitalized": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        help_texts = {
            "department": "The team or department responsible for this entry.",
            "budget": "The selected budget is charged and must belong to the selected department.",
            "vendor": "The supplier or payee, if known.",
            "amount": "Enter a positive amount in Ghana cedis.",
            "expense_date": "Use the date the expense occurred, not the date you are entering it.",
            "category": "Choose the closest accounting category.",
            "description": "Add enough detail to identify the purpose of this entry.",
            "is_capitalized": "Use for an item treated as a long-term asset. You will be asked to complete the asset record after saving.",
        }

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data is None:
            return cleaned_data
        department = cleaned_data.get("department")
        budget = cleaned_data.get("budget")
        amount = cleaned_data.get("amount")

        if amount is not None and amount <= 0:
            self.add_error("amount", "Enter an amount greater than zero.")

        if budget and not department:
            self.add_error("department", "Select the department responsible for this budget.")
        if budget and department and budget.department_id != department.pk:
            self.add_error("budget", "Choose a budget that belongs to the selected department.")

        if budget and amount and not self.instance.spend_request_id:
            available_amount = max(budget.remaining_amount, 0)
            if self.instance.pk and self.instance.budget_id == budget.pk:
                available_amount += self.instance.amount
            if amount > available_amount:
                self.add_error("budget", f"Insufficient funds in the selected budget. Remaining: GH₵ {available_amount:.2f}. Submit a spending request for approval before purchasing.")
        return cleaned_data


class FinancePolicyForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _attach_help_text_descriptions(self)

    class Meta:
        model = FinancePolicy
        fields = ["expense_approval_limit"]
        widgets = {
            "expense_approval_limit": forms.NumberInput(attrs={"class": "form-control", "min": "0", "step": "0.01"}),
        }
        labels = {"expense_approval_limit": "Direct-spend limit"}
        help_texts = {
            "expense_approval_limit": "Amounts above this limit need approval before purchase. Unbudgeted, over-budget, and asset purchases always need approval.",
        }

    def clean_expense_approval_limit(self):
        limit = self.cleaned_data["expense_approval_limit"]
        if limit < Decimal("0.00"):
            raise forms.ValidationError("The direct-spend limit cannot be negative.")
        return limit


class FinanceSetupForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _attach_help_text_descriptions(self)


class FinanceSetupDepartmentForm(FinanceSetupForm):
    name = forms.CharField(
        required=False,
        max_length=100,
        label="Department name",
        help_text="Required when adding a department. Use a name staff recognize; it must be unique in this store.",
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off"}),
    )
    code = forms.CharField(
        required=False,
        max_length=20,
        label="Short code",
        help_text="Required for each department. Use a short code such as OPS or IT. It is saved in uppercase and must be unique in this store.",
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data or cleaned_data.get("DELETE") or not self.has_changed():
            return cleaned_data

        name = " ".join(cleaned_data.get("name", "").split())
        code = cleaned_data.get("code", "").strip().upper()
        if not name:
            self.add_error("name", "Enter a department name.")
        if not code:
            self.add_error("code", "Enter a short code.")
        cleaned_data["name"] = name
        cleaned_data["code"] = code
        return cleaned_data


class FinanceSetupBudgetForm(FinanceSetupForm):
    department_code = forms.CharField(
        required=False,
        max_length=20,
        label="Department code",
        help_text="Choose an existing department or one added in Step 2. The code must belong to this store.",
        widget=forms.TextInput(attrs={"class": "form-control", "list": "finance-department-codes", "autocomplete": "off"}),
    )
    fiscal_year = forms.IntegerField(
        required=False,
        min_value=1900,
        max_value=9999,
        label="Fiscal year",
        help_text="Enter the year this budget covers, for example 2026.",
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "1900", "max": "9999"}),
    )
    budget_type = forms.ChoiceField(
        required=False,
        choices=[("", "Choose a budget type"), *Budget.BudgetType.choices],
        label="Budget type",
        help_text="Capital is for long-term purchases; Operational is for day-to-day running costs.",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    allocated_amount = forms.DecimalField(
        required=False,
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
        label="Allocated amount (GH₵)",
        help_text="Enter the total funds available for this budget. The amount must be greater than zero.",
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "0.01", "step": "0.01"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data or cleaned_data.get("DELETE") or not self.has_changed():
            return cleaned_data

        department_code = cleaned_data.get("department_code", "").strip().upper()
        cleaned_data["department_code"] = department_code
        for field_name in ("department_code", "fiscal_year", "budget_type", "allocated_amount"):
            if cleaned_data.get(field_name) in (None, ""):
                self.add_error(field_name, "Complete every field for this budget row.")
        return cleaned_data


class FinanceSetupVendorForm(FinanceSetupForm):
    name = forms.CharField(
        required=False,
        max_length=200,
        label="Vendor name",
        help_text="Required when adding a vendor. Use the supplier name shown on invoices; it must be unique in this store.",
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "organization"}),
    )
    contact_info = forms.CharField(
        required=False,
        label="Contact information (optional)",
        help_text="Optional phone number, email, or address to help staff identify and contact this supplier.",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data or cleaned_data.get("DELETE") or not self.has_changed():
            return cleaned_data

        name = " ".join(cleaned_data.get("name", "").split())
        cleaned_data["name"] = name
        if not name:
            self.add_error("name", "Enter a vendor name, or remove this blank row.")
        cleaned_data["contact_info"] = cleaned_data.get("contact_info", "").strip()
        return cleaned_data


FinanceSetupDepartmentFormSet = forms.formset_factory(
    FinanceSetupDepartmentForm,
    extra=1,
    can_delete=True,
    max_num=50,
    validate_max=True,
    absolute_max=50,
)
FinanceSetupBudgetFormSet = forms.formset_factory(
    FinanceSetupBudgetForm,
    extra=1,
    can_delete=True,
    max_num=100,
    validate_max=True,
    absolute_max=100,
)
FinanceSetupVendorFormSet = forms.formset_factory(
    FinanceSetupVendorForm,
    extra=1,
    can_delete=True,
    max_num=100,
    validate_max=True,
    absolute_max=100,
)


class SpendRequestForm(forms.ModelForm):
    class Meta:
        model = SpendRequest
        fields = ["department", "budget", "vendor", "amount", "expected_date", "category", "description", "is_capitalized"]
        widgets = {
            "department": forms.Select(attrs={"class": "form-select"}),
            "budget": forms.Select(attrs={"class": "form-select"}),
            "vendor": forms.Select(attrs={"class": "form-select"}),
            "amount": forms.NumberInput(attrs={"class": "form-control", "min": "0.01", "step": "0.01"}),
            "expected_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "is_capitalized": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        labels = {
            "expected_date": "When do you expect to make this purchase?",
            "is_capitalized": "This will be a long-term asset",
        }
        help_texts = {
            "department": "The team responsible for this purchase.",
            "budget": "Choose the budget to use, if one is available. Requests without a budget need approval.",
            "vendor": "The supplier or payee, if known.",
            "amount": "Enter the amount you expect to spend in Ghana cedis.",
            "category": "Choose the closest business category.",
            "description": "Explain what you need and why. Include enough detail for a manager to decide.",
            "is_capitalized": "Capital equipment must be approved before purchase.",
        }

    def __init__(self, *args, store, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(store=store).order_by("name")
        self.fields["budget"].queryset = Budget.objects.filter(department__store=store).select_related("department")
        self.fields["vendor"].queryset = Vendor.objects.filter(store=store).order_by("name")
        self.fields["expected_date"].initial = timezone.localdate
        self.fields["description"].required = True

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data is None:
            return cleaned_data
        department = cleaned_data.get("department")
        budget = cleaned_data.get("budget")
        amount = cleaned_data.get("amount")

        if amount is not None and amount <= 0:
            self.add_error("amount", "Enter an amount greater than zero.")
        if budget and not department:
            self.add_error("department", "Select the department responsible for this budget.")
        if budget and department and budget.department_id != department.pk:
            self.add_error("budget", "Choose a budget that belongs to the selected department.")
        if cleaned_data.get("category") == Expense.Category.INVENTORY and cleaned_data.get("is_capitalized"):
            self.add_error("is_capitalized", "Inventory stock purchases are recorded through the inventory workflow, not as assets.")
        return cleaned_data

    def clean_expected_date(self):
        expected_date = self.cleaned_data["expected_date"]
        if expected_date < timezone.localdate():
            raise forms.ValidationError("Choose today or a future date for a planned purchase.")
        return expected_date


class SpendRequestReviewForm(forms.Form):
    action = forms.ChoiceField(choices=[("approve", "Approve"), ("reject", "Decline")], widget=forms.HiddenInput)
    review_note = forms.CharField(
        required=False,
        label="Decision note",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data and cleaned_data.get("action") == "reject" and not cleaned_data.get("review_note", "").strip():
            self.add_error("review_note", "Add a short reason when declining a request.")
        return cleaned_data


class SpendFulfillmentForm(forms.Form):
    amount = forms.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
        label="Actual amount spent",
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "0.01", "step": "0.01"}),
    )
    expense_date = forms.DateField(
        label="Purchase date",
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )


...


class CapitalProjectForm(forms.ModelForm):
    class Meta:
        model = CapitalProject
        fields = ["department", "budget", "title", "description", "estimated_cost"]
        widgets = {
            "estimated_cost": forms.NumberInput(attrs={"class": "form-control"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "budget": forms.Select(attrs={"class": "form-select"}),
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }
        help_texts = {"department": "Department initiating the capital project.", "budget": "Select a Capital budget to fund this project.", "title": "A clear, concise name for this project.", "description": "Detailed scope of the project.", "estimated_cost": "Total projected cost. This amount will be reserved upon approval."}


...


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ["name", "code"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "code": forms.TextInput(attrs={"class": "form-control"}),
        }
        help_texts = {"name": "Full name of the department.", "code": "A unique short code (e.g., OPS, IT, MKT)."}

    def __init__(self, *args, store=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.store = store or (self.instance.store if self.instance.pk else None)

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if self.store and Department.objects.filter(store=self.store, name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A department with this name already exists in your store.")
        return name

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        if self.store and Department.objects.filter(store=self.store, code__iexact=code).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This department code already exists in your store.")
        return code


...


class BudgetForm(forms.ModelForm):
    class Meta:
        model = Budget
        fields = ["department", "fiscal_year", "budget_type", "allocated_amount"]
        widgets = {
            "department": forms.Select(attrs={"class": "form-select"}),
            "fiscal_year": forms.NumberInput(attrs={"class": "form-control"}),
            "budget_type": forms.Select(attrs={"class": "form-select"}),
            "allocated_amount": forms.NumberInput(attrs={"class": "form-control"}),
        }
        help_texts = {"department": "The department this budget applies to.", "fiscal_year": "Enter the 4-digit fiscal year (e.g., 2026).", "budget_type": "Capital is for long-term assets; Operational is for day-to-day expenses.", "allocated_amount": "Total funds allocated for this budget."}

    def __init__(self, *args, store=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.store = store or (self.instance.department.store if self.instance.pk else None)
        if self.store:
            cast("forms.ModelChoiceField[Department]", self.fields["department"]).queryset = Department.objects.filter(store=self.store)

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data:
            return cleaned_data
        department = cleaned_data.get("department")
        fiscal_year = cleaned_data.get("fiscal_year")
        budget_type = cleaned_data.get("budget_type")
        if department and fiscal_year and budget_type:
            duplicate = Budget.objects.filter(
                department=department,
                fiscal_year=fiscal_year,
                budget_type=budget_type,
            ).exclude(pk=self.instance.pk)
            if duplicate.exists():
                self.add_error("budget_type", "A budget with this department, year, and type already exists.")
        return cleaned_data


...


class VendorForm(forms.ModelForm):
    class Meta:
        model = Vendor
        fields = ["name", "contact_info"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "contact_info": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }
        help_texts = {"name": "The name of the vendor or supplier.", "contact_info": "Include email, phone number, and address if available."}

    def __init__(self, *args, store=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.store = store or (self.instance.store if self.instance.pk else None)

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if self.store and Vendor.objects.filter(store=self.store, name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A vendor with this name already exists in your store.")
        return name


class AssetForm(forms.ModelForm):
    class Meta:
        model = Asset
        fields = ["name", "purchase_date", "initial_value", "useful_life_years", "salvage_value"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "purchase_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "initial_value": forms.NumberInput(attrs={"class": "form-control"}),
            "useful_life_years": forms.NumberInput(attrs={"class": "form-control"}),
            "salvage_value": forms.NumberInput(attrs={"class": "form-control"}),
        }
        help_texts = {"name": "Name of the asset.", "purchase_date": "Must be today or in the future.", "initial_value": "The cost of acquiring the asset.", "useful_life_years": "Expected lifespan in years for depreciation (optional).", "salvage_value": "Expected value at the end of its useful life (optional)."}

    def clean_purchase_date(self):
        date = self.cleaned_data.get("purchase_date")
        if date and date < datetime.date.today():
            raise forms.ValidationError("Purchase date cannot be in the past.")
        return date
