from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse
from django.shortcuts import redirect, render

from utils.decorators import check_feature

from .forms import BudgetForm, CapitalProjectForm, DepartmentForm, ExpenseForm, VendorForm
from .models import Budget, CapitalProject, Department, Expense, Vendor


@login_required
@check_feature("advanced_finance")
def finance_dashboard(request) -> HttpResponse:
    return render(request, "finance/dashboard.html", {"section": "dashboard", "subsection": "finance"})


@login_required
@permission_required("finance.view_expense", raise_exception=True)
def expenses_list_view(request) -> HttpResponse:
    expenses = Expense.objects.filter(store=request.user.store).order_by("-expense_date")
    return render(request, "finance/expenses.html", {"section": "finance", "subsection": "expense", "expenses": expenses})


@login_required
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
        form.fields["department"].queryset = Department.objects.filter(store=request.user.store)
        form.fields["budget"].queryset = Budget.objects.filter(department__store=request.user.store)
        form.fields["vendor"].queryset = Vendor.objects.filter(store=request.user.store)
    return render(request, "finance/expense_form.html", {"section": "finance", "subsection": "expense", "form": form, "title": "Add Expense"})


@login_required
@permission_required("finance.view_capitalproject", raise_exception=True)
def projects_list_view(request) -> HttpResponse:
    projects = CapitalProject.objects.filter(department__store=request.user.store).order_by("-created_at")
    return render(request, "finance/projects.html", {"section": "finance", "subsection": "project", "projects": projects})


@login_required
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
        form.fields["department"].queryset = Department.objects.filter(store=request.user.store)
        form.fields["budget"].queryset = Budget.objects.filter(department__store=request.user.store)
    return render(request, "finance/project_form.html", {"section": "finance", "subsection": "project", "form": form, "title": "New Capital Project"})


@login_required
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
@permission_required("finance.change_budget", raise_exception=True)
def manage_budgets_view(request) -> HttpResponse:
    budgets = Budget.objects.filter(department__store=request.user.store)
    if request.method == "POST":
        form = BudgetForm(request.POST)
        form.fields["department"].queryset = Department.objects.filter(store=request.user.store)
        if form.is_valid():
            form.save()
            return redirect("finance:budgets")
    else:
        form = BudgetForm()
        form.fields["department"].queryset = Department.objects.filter(store=request.user.store)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "budget", "budgets": budgets, "form": form, "title": "Budgets"})


@login_required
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
