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
        help_texts = {
            "amount": "Total cost of the expense.",
            "is_capitalized": "Check this to convert this expense into a long-term Asset.",
            "budget": "Which budget this expense should be deducted from.",
            "expense_date": "The date the expense occurred."
        }

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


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
        help_texts = {
            "title": "A clear, concise name for this project.",
            "estimated_cost": "Total projected cost. This amount will be reserved upon approval.",
            "budget": "Select a Capital budget to fund this project."
        }

    def clean_estimated_cost(self):
        cost = self.cleaned_data.get("estimated_cost")
        if cost <= 0:
            raise forms.ValidationError("Estimated cost must be greater than zero.")
        return cost


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ["name", "code"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "code": forms.TextInput(attrs={"class": "form-control"}),
        }
        help_texts = {
            "code": "A unique short code (e.g., OPS, IT, MKT)."
        }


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
        help_texts = {
            "fiscal_year": "Enter the 4-digit fiscal year (e.g., 2026).",
            "allocated_amount": "Total funds allocated for this budget.",
            "budget_type": "Capital is for long-term assets; Operational is for day-to-day expenses."
        }
        
    def clean_fiscal_year(self):
        year = self.cleaned_data.get("fiscal_year")
        if year < 2000 or year > 2100:
            raise forms.ValidationError("Please enter a valid 4-digit fiscal year.")
        return year
        
    def clean_allocated_amount(self):
        amount = self.cleaned_data.get("allocated_amount")
        if amount <= 0:
            raise forms.ValidationError("Allocated amount must be greater than zero.")
        return amount


class VendorForm(forms.ModelForm):
    class Meta:
        model = Vendor
        fields = ["name", "contact_info"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "contact_info": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }
        help_texts = {
            "contact_info": "Include email, phone number, and address if available."
        }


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
        help_texts = {
            "name": "Name of the asset.",
            "purchase_date": "Must be today or in the future.",
            "initial_value": "The cost of acquiring the asset.",
            "useful_life_years": "Expected lifespan in years for depreciation (optional).",
            "salvage_value": "Expected value at the end of its useful life (optional)."
        }
        
    def clean_purchase_date(self):
        date = self.cleaned_data.get("purchase_date")
        if date < datetime.date.today():
            raise forms.ValidationError("Purchase date cannot be in the past.")
        return date
