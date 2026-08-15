import datetime

from django import forms

from .models import Asset, Budget, CapitalProject, Department, Expense, Vendor


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["department", "budget", "vendor", "amount", "expense_date", "category", "description", "is_capitalized"]
        widgets = {
            "expense_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "amount": forms.NumberInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "budget": forms.Select(attrs={"class": "form-select"}),
            "vendor": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "is_capitalized": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        help_texts = {"department": "The department responsible for this expense.", "budget": "Which budget this expense should be deducted from.", "vendor": "The vendor associated with this expense (optional).", "amount": "Total cost of the expense.", "expense_date": "The date the expense occurred.", "category": "The classification of the expense.", "description": "A brief explanation of the expense.", "is_capitalized": "Check this to convert this expense into a long-term Asset."}

    def clean(self):
        cleaned_data = super().clean()
        budget = cleaned_data.get("budget")
        amount = cleaned_data.get("amount")

        if budget and amount:
            if amount > budget.remaining_amount:
                raise forms.ValidationError(
                    f"Insufficient funds in {budget.department.name} {budget.get_budget_type_display()} budget. "
                    f"Remaining: GH₵ {budget.remaining_amount}"
                )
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
        if date < datetime.date.today():
            raise forms.ValidationError("Purchase date cannot be in the past.")
        return date
