import datetime
from typing import cast

from django import forms

from .models import Asset, Budget, CapitalProject, Department, Expense, Vendor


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

        if budget and department and budget.department_id != department.pk:
            self.add_error("budget", "Choose a budget that belongs to the selected department.")

        if budget and amount:
            available_amount = max(budget.remaining_amount, 0)
            if self.instance.pk and self.instance.budget_id == budget.pk:
                available_amount += self.instance.amount
            if amount > available_amount:
                self.add_error("budget", f"Insufficient funds in the selected budget. Remaining: GH₵ {available_amount:.2f}")
        return cleaned_data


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
