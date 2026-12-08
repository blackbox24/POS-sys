import csv
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, TypedDict, cast

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.sales.models import Sale
from utils.decorators import check_feature

from .forms import AssetForm, BudgetForm, CapitalProjectForm, DepartmentForm, ExpenseFilterForm, ExpenseForm, VendorForm
from .models import Asset, Budget, CapitalProject, Department, Expense, Vendor

if TYPE_CHECKING:
    from django import forms


class BudgetDashboardRow(TypedDict):
    budget: Budget
    committed_amount: Decimal
    usage_pct: Decimal
    progress: float
    is_over: bool
    is_unbudgeted: bool
    usage_label: str
    over_amount: Decimal


class ActivityEntry(TypedDict):
    recorded_at: datetime
    date: date
    type: str
    title: str
    detail: str
    amount: Decimal
    status: str


@login_required
@check_feature("advanced_finance")
def finance_dashboard(request) -> HttpResponse:
    store = request.user.store
    today = timezone.localdate()
    period = request.GET.get("period", "month")
    if period not in {"month", "quarter", "year"}:
        period = "month"

    if period == "quarter":
        period_start = date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)
        period_label = "Quarter to date"
    elif period == "year":
        period_start = date(today.year, 1, 1)
        period_label = "Year to date"
    else:
        period_start = date(today.year, today.month, 1)
        period_label = "Month to date"

    sales = Sale.objects.filter(store=store, created_at__date__range=(period_start, today))
    sales_summary = sales.aggregate(
        total=Sum("total_amount"),
        collected=Sum("paid_amount"),
        count=Count("pk"),
    )
    open_receivables = Sale.objects.filter(store=store).aggregate(total=Sum("balance_due"))["total"] or Decimal("0.00")

    expenses = Expense.objects.filter(store=store, expense_date__range=(period_start, today))
    expense_summary = expenses.aggregate(total=Sum("amount"), count=Count("pk"))

    budgets = list(Budget.objects.filter(department__store=store, fiscal_year=today.year).select_related("department").order_by("department__name", "budget_type"))
    overspending_alerts = []
    budget_rows: list[BudgetDashboardRow] = []
    budget_chart_data: dict[str, list[float | str]] = {"labels": [], "allocated": [], "committed": []}

    for budget in budgets:
        committed_amount = budget.used_amount + budget.reserved_amount
        is_unbudgeted = budget.allocated_amount == 0 and committed_amount > 0
        usage_pct = (committed_amount / budget.allocated_amount) * Decimal("100.0") if budget.allocated_amount > 0 else Decimal("0.0")
        progress = min(max(usage_pct, Decimal("0.0")), Decimal("100.0")) if budget.allocated_amount > 0 else Decimal("100.0") if is_unbudgeted else Decimal("0.0")

        if is_unbudgeted or (budget.allocated_amount > 0 and usage_pct >= Decimal("90.0")):
            overspending_alerts.append(
                {
                    "department": budget.department.name,
                    "budget_type": budget.get_budget_type_display(),
                    "allocated": budget.allocated_amount,
                    "used": budget.used_amount,
                    "reserved": budget.reserved_amount,
                    "committed": committed_amount,
                    "percentage": round(usage_pct, 1),
                    "is_over": usage_pct > Decimal("100.0"),
                    "at_limit": usage_pct == Decimal("100.0"),
                    "is_unbudgeted": is_unbudgeted,
                    "over_amount": max(committed_amount - budget.allocated_amount, Decimal("0.00")),
                }
            )

        budget_rows.append(
            {
                "budget": budget,
                "committed_amount": committed_amount,
                "usage_pct": round(usage_pct, 1),
                "progress": float(progress),
                "is_over": committed_amount > budget.allocated_amount,
                "is_unbudgeted": is_unbudgeted,
                "usage_label": "Unbudgeted commitments" if is_unbudgeted else f"{round(usage_pct, 1)}% committed" if budget.allocated_amount > 0 else "No allocation",
                "over_amount": max(committed_amount - budget.allocated_amount, Decimal("0.00")),
            }
        )
        budget_chart_data["labels"].append(f"{budget.department.name} ({budget.get_budget_type_display()})")
        budget_chart_data["allocated"].append(float(budget.allocated_amount))
        budget_chart_data["committed"].append(float(committed_amount))

    category_expenses = expenses.values("category").annotate(total=Sum("amount"))
    expense_chart_data: dict[str, list[float | str]] = {"labels": [], "data": []}
    for ce in category_expenses:
        label = dict(Expense.Category.choices).get(ce["category"], ce["category"])
        expense_chart_data["labels"].append(label)
        expense_chart_data["data"].append(float(ce["total"]))

    pending_projects_query = CapitalProject.objects.filter(department__store=store, approval_status=CapitalProject.ApprovalStatus.PENDING)
    pending_projects = list(pending_projects_query.select_related("department").order_by("-created_at")[:5])
    pending_project_summary = pending_projects_query.aggregate(count=Count("pk"), total=Sum("estimated_cost"))

    activity: list[ActivityEntry] = []
    for sale in sales.select_related("customer").order_by("-created_at")[:8]:
        customer_name = sale.customer.name if sale.customer else "Walk-in customer"
        payment_method = dict(Sale.PAYMENT_METHOD_CHOICES).get(sale.payment_method, sale.payment_method)
        activity.append(
            {
                "recorded_at": sale.created_at,
                "date": timezone.localtime(sale.created_at).date(),
                "type": "Sale",
                "title": f"Sale #{sale.pk}",
                "detail": f"{customer_name} | {payment_method}",
                "amount": sale.total_amount,
                "status": dict(Sale.STATUS_CHOICES).get(sale.status, sale.status),
            }
        )

    for expense in expenses.select_related("vendor", "department").order_by("-created_at")[:8]:
        details = [expense.get_category_display()]
        if expense.vendor:
            details.append(expense.vendor.name)
        elif expense.department:
            details.append(expense.department.name)
        activity.append(
            {
                "recorded_at": expense.created_at,
                "date": expense.expense_date,
                "type": "Expense",
                "title": expense.description or expense.get_category_display(),
                "detail": " | ".join(details),
                "amount": expense.amount,
                "status": "Capitalized" if expense.is_capitalized else "Recorded",
            }
        )
    activity.sort(key=lambda item: item["recorded_at"], reverse=True)

    total_asset_value = Asset.objects.filter(store=store).aggregate(total=Sum("current_value"))["total"] or Decimal("0.00")
    total_budget_remaining = sum((row["budget"].remaining_amount for row in budget_rows), Decimal("0.00"))

    context = {
        "section": "finance",
        "subsection": "finance_dash",
        "period": period,
        "period_label": period_label,
        "period_start": period_start,
        "period_end": today,
        "sales_total": sales_summary["total"] or Decimal("0.00"),
        "sales_collected": sales_summary["collected"] or Decimal("0.00"),
        "sales_count": sales_summary["count"],
        "open_receivables": open_receivables,
        "expense_total": expense_summary["total"] or Decimal("0.00"),
        "expense_count": expense_summary["count"],
        "total_asset_value": total_asset_value,
        "total_budget_remaining": total_budget_remaining,
        "fiscal_year": today.year,
        "budget_rows": budget_rows,
        "pending_projects": pending_projects,
        "pending_project_count": pending_project_summary["count"],
        "pending_project_total": pending_project_summary["total"] or Decimal("0.00"),
        "activity": activity[:8],
        "overspending_alerts": overspending_alerts,
        "budget_chart_data": budget_chart_data,
        "expense_chart_data": expense_chart_data,
        "has_budget_chart_data": bool(budget_chart_data["labels"]),
        "has_expense_chart_data": bool(expense_chart_data["labels"]),
    }

    return render(request, "finance/dashboard.html", context)


# ================== EXPENSES ==================


def _configure_expense_form(form, store, can_create_asset: bool) -> None:
    cast("forms.ModelChoiceField", form.fields["department"]).queryset = Department.objects.filter(store=store)
    cast("forms.ModelChoiceField", form.fields["budget"]).queryset = Budget.objects.filter(department__store=store)
    cast("forms.ModelChoiceField", form.fields["vendor"]).queryset = Vendor.objects.filter(store=store)
    capitalization_field = form.fields["is_capitalized"]
    if not can_create_asset:
        capitalization_field.disabled = True
        capitalization_field.help_text = "You need asset-creation permission to change this accounting treatment."
    elif form.instance.pk and form.instance.asset_id:
        capitalization_field.help_text = "This entry is linked to an asset. Clearing this option will delete that asset record."


def _filtered_expenses(store, filter_form):
    expenses = Expense.objects.filter(store=store)
    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        if filters["date_from"]:
            expenses = expenses.filter(expense_date__gte=filters["date_from"])
        if filters["date_to"]:
            expenses = expenses.filter(expense_date__lte=filters["date_to"])
        if filters["category"]:
            expenses = expenses.filter(category=filters["category"])
        if filters["department"]:
            expenses = expenses.filter(department=filters["department"])
        if filters["capitalization"] == "expense":
            expenses = expenses.filter(is_capitalized=False)
        elif filters["capitalization"] == "asset":
            expenses = expenses.filter(is_capitalized=True)
    return expenses.select_related("vendor", "department", "budget__department", "asset").order_by("-expense_date", "-created_at")


def _safe_csv_text(value) -> str:
    text = str(value or "")
    if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


@login_required
@check_feature("advanced_finance")
@permission_required("finance.view_expense", raise_exception=True)
def expenses_list_view(request) -> HttpResponse:
    filter_form = ExpenseFilterForm(request.GET, store=request.user.store)
    expenses = _filtered_expenses(request.user.store, filter_form)
    summary = expenses.aggregate(
        count=Count("pk"),
        total=Sum("amount"),
        capitalized=Sum("amount", filter=Q(is_capitalized=True)),
        non_capitalized=Sum("amount", filter=Q(is_capitalized=False)),
    )
    context = {
        "section": "finance",
        "subsection": "expense",
        "expenses": expenses,
        "filter_form": filter_form,
        "filter_active": bool(request.GET),
        "expense_count": summary["count"],
        "expense_total": summary["total"] or Decimal("0.00"),
        "capitalized_total": summary["capitalized"] or Decimal("0.00"),
        "non_capitalized_total": summary["non_capitalized"] or Decimal("0.00"),
    }
    return render(request, "finance/expenses.html", context)


@login_required
@check_feature("advanced_finance")
@permission_required("finance.view_expense", raise_exception=True)
def export_expenses_view(request) -> HttpResponse:
    filter_form = ExpenseFilterForm(request.GET, store=request.user.store)
    if not filter_form.is_valid():
        messages.error(request, "Correct the expense filters before exporting.")
        return redirect("finance:expenses")

    expenses = _filtered_expenses(request.user.store, filter_form)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="clario-expenses.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Reference", "Expense date", "Category", "Description", "Vendor", "Department", "Budget", "Amount (GHS)", "Accounting treatment", "Asset"])

    for expense in expenses:
        budget_label = ""
        if expense.budget:
            budget_label = f"{expense.budget.department.name} - {expense.budget.get_budget_type_display()} ({expense.budget.fiscal_year})"
        writer.writerow(
            [
                f"EXP-{expense.pk}",
                expense.expense_date.isoformat(),
                _safe_csv_text(expense.get_category_display()),
                _safe_csv_text(expense.description),
                _safe_csv_text(expense.vendor.name if expense.vendor else ""),
                _safe_csv_text(expense.department.name if expense.department else ""),
                _safe_csv_text(budget_label),
                f"{expense.amount:.2f}",
                "Capitalized" if expense.is_capitalized else "Not capitalized",
                _safe_csv_text(expense.asset.name if expense.asset else ""),
            ]
        )
    return response


@login_required
@check_feature("advanced_finance")
@permission_required("finance.add_expense", raise_exception=True)
def add_expense_view(request) -> HttpResponse:
    form = ExpenseForm(request.POST if request.method == "POST" else None)
    can_create_asset = request.user.has_perm("finance.add_asset")
    _configure_expense_form(form, request.user.store, can_create_asset)

    if request.method == "POST" and form.is_valid():
        expense = form.save(commit=False)
        expense.store = request.user.store
        expense.save()
        if expense.is_capitalized and not expense.asset:
            messages.success(request, "Expense recorded. Complete the asset details to finish capitalization.")
            return redirect(reverse("finance:add_asset") + f"?expense_id={expense.pk}")
        messages.success(request, "Expense recorded successfully.")
        return redirect("finance:expenses")
    return render(
        request,
        "finance/expense_form.html",
        {
            "section": "finance",
            "subsection": "expense",
            "form": form,
            "title": "Add expense",
            "is_edit": False,
            "can_create_asset": can_create_asset,
        },
    )


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_expense", raise_exception=True)
def expense_edit(request, pk):
    expense = get_object_or_404(Expense, pk=pk, store=request.user.store)
    form = ExpenseForm(request.POST if request.method == "POST" else None, instance=expense)
    can_create_asset = request.user.has_perm("finance.add_asset")
    _configure_expense_form(form, request.user.store, can_create_asset)

    if request.method == "POST" and form.is_valid():
        expense = form.save(commit=False)

        if not expense.is_capitalized and expense.asset:
            expense.asset.delete()
            expense.asset = None

        expense.save()

        if expense.is_capitalized and not expense.asset:
            messages.success(request, "Expense updated. Complete the asset details to finish capitalization.")
            return redirect(reverse("finance:add_asset") + f"?expense_id={expense.id}")

        messages.success(request, "Expense updated successfully.")
        return redirect("finance:expenses")
    return render(
        request,
        "finance/expense_form.html",
        {
            "section": "finance",
            "subsection": "expense",
            "form": form,
            "title": "Edit expense",
            "is_edit": True,
            "expense": expense,
            "can_create_asset": can_create_asset,
        },
    )


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_expense", raise_exception=True)
@require_POST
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
