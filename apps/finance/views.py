import json
from decimal import Decimal
from typing import TYPE_CHECKING, Any, cast

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from utils.decorators import check_feature

from .forms import AssetForm, BudgetForm, CapitalProjectForm, DepartmentForm, ExpenseForm, VendorForm
from .models import Asset, Budget, CapitalProject, Department, Expense, Vendor

if TYPE_CHECKING:
    from django import forms


@login_required
@check_feature("advanced_finance")
def finance_dashboard(request) -> HttpResponse:
    store = request.user.store

    total_asset_value = Asset.objects.filter(store=store).aggregate(total=Sum("current_value"))["total"] or Decimal("0.00")
    pending_projects = CapitalProject.objects.filter(department__store=store, approval_status=CapitalProject.ApprovalStatus.PENDING)

    budgets = Budget.objects.filter(department__store=store).select_related("department")
    overspending_alerts = []
    budget_chart_data: dict[str, list[float | str]] = {"labels": [], "allocated": [], "used": []}

    for b in budgets:
        if b.allocated_amount > 0:
            usage_pct = (b.used_amount / b.allocated_amount) * Decimal("100.0")
            if usage_pct >= Decimal("90.0"):
                overspending_alerts.append({"department": b.department.name, "budget_type": b.budget_type, "allocated": b.allocated_amount, "used": b.used_amount, "percentage": round(usage_pct, 1)})

        budget_chart_data["labels"].append(f"{b.department.name} ({b.get_budget_type_display()})")
        budget_chart_data["allocated"].append(float(b.allocated_amount))
        budget_chart_data["used"].append(float(b.used_amount))

    expenses = Expense.objects.filter(store=store)
    now = timezone.now()
    current_month_expenses = expenses.filter(expense_date__year=now.year, expense_date__month=now.month).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    category_expenses = expenses.values("category").annotate(total=Sum("amount"))
    expense_chart_data: dict[str, list[Any]] = {"labels": [], "data": []}
    for ce in category_expenses:
        label = dict(Expense.Category.choices).get(ce["category"], ce["category"]).capitalize()
        expense_chart_data["labels"].append(label)
        expense_chart_data["data"].append(float(ce["total"]))

    context = {
        "section": "finance",
        "subsection": "finance_dash",
        "total_asset_value": total_asset_value,
        "current_month_expenses": current_month_expenses,
        "pending_projects": pending_projects,
        "budgets": budgets,
        "overspending_alerts": overspending_alerts,
        "budget_chart_data": json.dumps(budget_chart_data),
        "expense_chart_data": json.dumps(expense_chart_data),
    }

    return render(request, "finance/dashboard.html", context)


# ================== EXPENSES ==================


@login_required
@check_feature("advanced_finance")
@permission_required("finance.view_expense", raise_exception=True)
def expenses_list_view(request) -> HttpResponse:
    expenses = Expense.objects.filter(store=request.user.store).order_by("-expense_date")
    return render(request, "finance/expenses.html", {"section": "finance", "subsection": "expense", "expenses": expenses})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.add_expense", raise_exception=True)
def add_expense_view(request) -> HttpResponse:
    if request.method == "POST":
        form = ExpenseForm(request.POST)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.store = request.user.store
            expense.save()
            messages.success(request, "Expense added successfully.")
            return redirect("finance:expenses")
    else:
        form = ExpenseForm()
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
        cast("forms.ModelChoiceField", form.fields["budget"]).queryset = Budget.objects.filter(department__store=request.user.store)
        cast("forms.ModelChoiceField", form.fields["vendor"]).queryset = Vendor.objects.filter(store=request.user.store)
    return render(request, "finance/expense_form.html", {"section": "finance", "subsection": "expense", "form": form, "title": "Add Expense"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_expense", raise_exception=True)
def expense_edit(request, pk):
    expense = get_object_or_404(Expense, pk=pk, store=request.user.store)
    if request.method == "POST":
        form = ExpenseForm(request.POST, instance=expense)
        if form.is_valid():
            expense = form.save(commit=False)

            # Logic: If capitalized is removed, delete linked asset
            if not expense.is_capitalized and expense.asset:
                expense.asset.delete()
                expense.asset = None

            expense.save()

            # If capitalized is true but no asset exists, create one via redirect
            if expense.is_capitalized and not expense.asset:
                return redirect(reverse("finance:add_asset") + f"?expense_id={expense.id}")

            messages.success(request, "Expense updated successfully.")
            return redirect("finance:expenses")
    else:
        form = ExpenseForm(instance=expense)
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
        cast("forms.ModelChoiceField", form.fields["budget"]).queryset = Budget.objects.filter(department__store=request.user.store)
        cast("forms.ModelChoiceField", form.fields["vendor"]).queryset = Vendor.objects.filter(store=request.user.store)
    return render(request, "finance/expense_form.html", {"section": "finance", "subsection": "expense", "form": form, "title": "Edit Expense"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_expense", raise_exception=True)
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk, store=request.user.store)
    expense.delete()
    messages.success(request, "Expense deleted.")
    return redirect("finance:expenses")


# ================== PROJECTS ==================


@login_required
@check_feature("advanced_finance")
@permission_required("finance.view_capitalproject", raise_exception=True)
def projects_list_view(request) -> HttpResponse:
    projects = CapitalProject.objects.filter(department__store=request.user.store).order_by("-created_at")
    return render(request, "finance/projects.html", {"section": "finance", "subsection": "project", "projects": projects})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.add_capitalproject", raise_exception=True)
def add_project_view(request) -> HttpResponse:
    if request.method == "POST":
        form = CapitalProjectForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.requested_by = request.user
            project.save()
            messages.success(request, "Capital project requested successfully.")
            return redirect("finance:projects")
    else:
        form = CapitalProjectForm()
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
        cast("forms.ModelChoiceField", form.fields["budget"]).queryset = Budget.objects.filter(department__store=request.user.store)
    return render(request, "finance/project_form.html", {"section": "finance", "subsection": "project", "form": form, "title": "New Capital Project"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_capitalproject", raise_exception=True)
def project_edit(request, pk):
    project = get_object_or_404(CapitalProject, pk=pk, department__store=request.user.store)
    if request.method == "POST":
        form = CapitalProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, "Project updated.")
            return redirect("finance:projects")
    else:
        form = CapitalProjectForm(instance=project)
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
        cast("forms.ModelChoiceField", form.fields["budget"]).queryset = Budget.objects.filter(department__store=request.user.store)
    return render(request, "finance/project_form.html", {"section": "finance", "subsection": "project", "form": form, "title": "Edit Project"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_capitalproject", raise_exception=True)
def project_delete(request, pk):
    project = get_object_or_404(CapitalProject, pk=pk, department__store=request.user.store)
    project.delete()
    messages.success(request, "Project deleted.")
    return redirect("finance:projects")


@login_required
@check_feature("advanced_finance")
@permission_required("finance.approve_capitalproject", raise_exception=True)
def approve_reject_project(request, pk, action):
    project = get_object_or_404(CapitalProject, pk=pk, department__store=request.user.store)
    if action == "approve":
        project.approval_status = CapitalProject.ApprovalStatus.APPROVED
        project.approved_by = request.user
        messages.success(request, "Project approved. Funds have been reserved.")
    elif action == "reject":
        project.approval_status = CapitalProject.ApprovalStatus.REJECTED
        project.approved_by = request.user
        messages.error(request, "Project rejected.")
    project.save()
    return redirect("finance:projects")


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_capitalproject", raise_exception=True)
def create_asset_from_project(request, pk):
    project = get_object_or_404(CapitalProject, pk=pk, department__store=request.user.store)
    if project.approval_status != CapitalProject.ApprovalStatus.APPROVED:
        messages.error(request, "Only approved projects can be converted to assets.")
        return redirect("finance:projects")

    return redirect(reverse("finance:add_asset") + f"?project_id={project.id}")


# ================== ASSETS ==================


@login_required
@check_feature("advanced_finance")
@permission_required("finance.view_asset", raise_exception=True)
def assets_list_view(request) -> HttpResponse:
    assets = Asset.objects.filter(store=request.user.store).order_by("-purchase_date")
    return render(request, "finance/assets.html", {"section": "finance", "subsection": "asset", "assets": assets})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.add_asset", raise_exception=True)
def add_asset_view(request) -> HttpResponse:
    project_id = request.GET.get("project_id")
    expense_id = request.GET.get("expense_id")

    project = None
    expense = None

    if project_id:
        project = get_object_or_404(CapitalProject, pk=project_id, department__store=request.user.store)
    if expense_id:
        expense = get_object_or_404(Expense, pk=expense_id, store=request.user.store)

    if request.method == "POST":
        form = AssetForm(request.POST)
        if form.is_valid():
            asset = form.save(commit=False)
            asset.store = request.user.store
            if project:
                asset.project = project
            asset.current_value = asset.initial_value
            asset.save()

            if project:
                project.approval_status = CapitalProject.ApprovalStatus.COMPLETED
                project.save()

            if expense:
                expense.asset = asset
                expense.is_capitalized = True
                expense.save()

            messages.success(request, "Asset created successfully.")
            return redirect("finance:assets")
    else:
        initial = {}
        if project:
            initial = {"name": project.title, "initial_value": project.estimated_cost}
        elif expense:
            initial = {"name": expense.description or f"{expense.category} asset", "initial_value": expense.amount, "purchase_date": expense.expense_date}

        form = AssetForm(initial=initial)

    return render(request, "finance/asset_form.html", {"section": "finance", "subsection": "asset", "form": form, "title": "Add Asset"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_asset", raise_exception=True)
def asset_edit(request, pk):
    asset = get_object_or_404(Asset, pk=pk, store=request.user.store)
    if request.method == "POST":
        form = AssetForm(request.POST, instance=asset)
        if form.is_valid():
            form.save()
            messages.success(request, "Asset updated.")
            return redirect("finance:assets")
    else:
        form = AssetForm(instance=asset)
    return render(request, "finance/asset_form.html", {"section": "finance", "subsection": "asset", "form": form, "title": "Edit Asset"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_asset", raise_exception=True)
def asset_delete(request, pk):
    asset = get_object_or_404(Asset, pk=pk, store=request.user.store)
    asset.delete()
    messages.success(request, "Asset deleted.")
    return redirect("finance:assets")


# ================== SETTINGS ==================


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_department", raise_exception=True)
def manage_departments_view(request) -> HttpResponse:
    departments = Department.objects.filter(store=request.user.store)
    if request.method == "POST":
        form = DepartmentForm(request.POST)
        if form.is_valid():
            dept = form.save(commit=False)
            dept.store = request.user.store
            dept.save()
            return redirect("finance:departments")
    else:
        form = DepartmentForm()
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "department", "departments": departments, "form": form, "title": "Departments"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_department", raise_exception=True)
def department_edit(request, pk):
    dept = get_object_or_404(Department, pk=pk, store=request.user.store)
    if request.method == "POST":
        form = DepartmentForm(request.POST, instance=dept)
        if form.is_valid():
            form.save()
            return redirect("finance:departments")
    else:
        form = DepartmentForm(instance=dept)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "department", "departments": Department.objects.filter(store=request.user.store), "form": form, "title": "Departments", "edit_id": pk})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_department", raise_exception=True)
def department_delete(request, pk):
    dept = get_object_or_404(Department, pk=pk, store=request.user.store)
    dept.delete()
    return redirect("finance:departments")


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_budget", raise_exception=True)
def manage_budgets_view(request) -> HttpResponse:
    budgets = Budget.objects.filter(department__store=request.user.store)
    if request.method == "POST":
        form = BudgetForm(request.POST)
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
        if form.is_valid():
            form.save()
            return redirect("finance:budgets")
    else:
        form = BudgetForm()
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "budget", "budgets": budgets, "form": form, "title": "Budgets"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_budget", raise_exception=True)
def budget_edit(request, pk):
    budget = get_object_or_404(Budget, pk=pk, department__store=request.user.store)
    if request.method == "POST":
        form = BudgetForm(request.POST, instance=budget)
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
        if form.is_valid():
            form.save()
            return redirect("finance:budgets")
    else:
        form = BudgetForm(instance=budget)
        cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=request.user.store)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "budget", "budgets": Budget.objects.filter(department__store=request.user.store), "form": form, "title": "Budgets", "edit_id": pk})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_budget", raise_exception=True)
def budget_delete(request, pk):
    budget = get_object_or_404(Budget, pk=pk, department__store=request.user.store)
    budget.delete()
    return redirect("finance:budgets")


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_vendor", raise_exception=True)
def manage_vendors_view(request) -> HttpResponse:
    vendors = Vendor.objects.filter(store=request.user.store)
    if request.method == "POST":
        form = VendorForm(request.POST)
        if form.is_valid():
            vendor = form.save(commit=False)
            vendor.store = request.user.store
            vendor.save()
            return redirect("finance:vendors")
    else:
        form = VendorForm()
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "vendor", "vendors": vendors, "form": form, "title": "Vendors"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_vendor", raise_exception=True)
def vendor_edit(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk, store=request.user.store)
    if request.method == "POST":
        form = VendorForm(request.POST, instance=vendor)
        if form.is_valid():
            form.save()
            return redirect("finance:vendors")
    else:
        form = VendorForm(instance=vendor)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "vendor", "vendors": Vendor.objects.filter(store=request.user.store), "form": form, "title": "Vendors", "edit_id": pk})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_vendor", raise_exception=True)
def vendor_delete(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk, store=request.user.store)
    vendor.delete()
    return redirect("finance:vendors")
