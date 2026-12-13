import csv
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, TypedDict, cast

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.sales.models import Sale
from apps.users.models import Store
from utils.decorators import check_feature

from .forms import (
    AssetForm,
    BudgetForm,
    CapitalProjectForm,
    DepartmentForm,
    ExpenseFilterForm,
    ExpenseForm,
    FinancePolicyForm,
    FinanceSetupBudgetFormSet,
    FinanceSetupDepartmentFormSet,
    FinanceSetupVendorFormSet,
    SpendFulfillmentForm,
    SpendRequestForm,
    SpendRequestReviewForm,
    VendorForm,
)
from .models import Asset, Budget, CapitalProject, Department, Expense, FinancePolicy, SpendRequest, Vendor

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

    pending_requests_query = SpendRequest.objects.filter(store=store, status=SpendRequest.Status.PENDING)
    if request.user.role not in {"admin", "manager"} and not request.user.is_superuser:
        pending_requests_query = pending_requests_query.filter(requested_by=request.user)
    pending_request_summary = pending_requests_query.aggregate(count=Count("pk"), total=Sum("amount"))
    finance_policy = FinancePolicy.objects.filter(store=store).first()
    has_finance_departments = Department.objects.filter(store=store).exists()
    has_finance_budgets = Budget.objects.filter(department__store=store).exists()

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
        "pending_request_count": pending_request_summary["count"],
        "pending_request_total": pending_request_summary["total"] or Decimal("0.00"),
        "can_review_spend_requests": request.user.is_superuser or request.user.role in {"admin", "manager"},
        "finance_policy": finance_policy,
        "finance_policy_needs_setup": finance_policy is None,
        "can_manage_finance_policy": request.user.is_superuser or request.user.role == "admin",
        "finance_setup_complete": finance_policy is not None and has_finance_departments and has_finance_budgets,
        "has_finance_departments": has_finance_departments,
        "has_finance_budgets": has_finance_budgets,
        "activity": activity[:8],
        "overspending_alerts": overspending_alerts,
        "budget_chart_data": budget_chart_data,
        "expense_chart_data": expense_chart_data,
        "has_budget_chart_data": bool(budget_chart_data["labels"]),
        "has_expense_chart_data": bool(expense_chart_data["labels"]),
    }

    return render(request, "finance/dashboard.html", context)


# ================== EXPENSES ==================


def _expense_approval_reasons(*, amount, budget, is_capitalized, policy):
    reasons = []
    if policy is None:
        reasons.append("Set a direct-spend limit before recording routine expenses.")
    elif amount > policy.expense_approval_limit:
        reasons.append("The amount is above the direct-spend limit.")
    if budget is None:
        reasons.append("No budget is assigned.")
    elif amount > budget.remaining_amount:
        reasons.append("The amount is above the budget balance.")
    if is_capitalized:
        reasons.append("Asset purchases need approval.")
    return reasons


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
    store = request.user.store
    can_create_asset = request.user.has_perm("finance.add_asset")
    _configure_expense_form(form, store, can_create_asset)
    finance_policy = FinancePolicy.objects.filter(store=store).first()

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            budget = form.cleaned_data["budget"]
            if budget:
                budget = get_object_or_404(Budget.objects.select_for_update(), pk=budget.pk, department__store=store)
            finance_policy = FinancePolicy.objects.select_for_update().filter(store=store).first()
            approval_reasons = _expense_approval_reasons(
                amount=form.cleaned_data["amount"],
                budget=budget,
                is_capitalized=form.cleaned_data["is_capitalized"],
                policy=finance_policy,
            )
            if approval_reasons:
                form.add_error(None, "This purchase needs approval before you buy it. Submit a spending request instead.")
            else:
                expense = form.save(commit=False)
                expense.store = store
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
            "finance_policy_needs_setup": finance_policy is None,
            "can_manage_finance_policy": request.user.is_superuser or request.user.role == "admin",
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
    if expense.spend_request_id:
        for field_name in ("amount", "category", "description", "vendor", "department", "budget", "is_capitalized"):
            form.fields[field_name].disabled = True
            form.fields[field_name].help_text = "This approved purchase detail cannot be changed after recording."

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
            "linked_spend_request": expense.spend_request_id is not None,
        },
    )


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_expense", raise_exception=True)
@require_POST
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk, store=request.user.store)
    if expense.spend_request_id and expense.spend_request.category == Expense.Category.INVENTORY:
        messages.error(request, "This expense is tied to received inventory. Correct stock and purchasing records before removing it.")
        return redirect("finance:expenses")
    expense.delete()
    messages.success(request, "Expense deleted.")
    return redirect("finance:expenses")


@login_required
@check_feature("advanced_finance")
@permission_required("finance.add_expense", raise_exception=True)
def request_spending_view(request) -> HttpResponse:
    form = SpendRequestForm(request.POST if request.method == "POST" else None, store=request.user.store)
    if request.method == "POST" and form.is_valid():
        spend_request = form.save(commit=False)
        spend_request.store = request.user.store
        spend_request.requested_by = request.user
        spend_request.save()
        messages.success(request, "Spending request submitted. Wait for approval before making the purchase.")
        return redirect("finance:spend_requests")

    return render(
        request,
        "finance/spend_request_form.html",
        {
            "section": "finance",
            "subsection": "spend_requests",
            "form": form,
        },
    )


@login_required
@check_feature("advanced_finance")
def spend_requests_view(request) -> HttpResponse:
    user = request.user
    can_review = user.is_superuser or user.role in {"admin", "manager"}
    if not (can_review or user.has_perm("finance.view_expense") or user.has_perm("finance.add_expense")):
        raise PermissionDenied

    requests = SpendRequest.objects.filter(store=user.store).select_related(
        "department", "budget__department", "vendor", "requested_by", "reviewed_by"
    )
    if not can_review:
        requests = requests.filter(requested_by=user)

    context = {
        "section": "finance",
        "subsection": "spend_requests",
        "spend_requests": requests,
        "can_review": can_review,
        "can_manage_finance_policy": user.is_superuser or user.role == "admin",
        "can_record_expense": user.has_perm("finance.add_expense"),
        "can_record_inventory_purchase": user.has_perm("inventory.add_purchase"),
        "can_record_asset_purchase": user.has_perm("finance.add_asset"),
        "pending_request_count": requests.filter(status=SpendRequest.Status.PENDING).count(),
    }
    return render(request, "finance/spend_requests.html", context)


@login_required
@check_feature("advanced_finance")
@require_POST
def review_spend_request_view(request, pk) -> HttpResponse:
    if not (request.user.is_superuser or request.user.role in {"admin", "manager"}):
        raise PermissionDenied

    form = SpendRequestReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Add a reason when declining a spending request.")
        return redirect("finance:spend_requests")

    with transaction.atomic():
        spend_request = get_object_or_404(
            SpendRequest.objects.select_for_update(),
            pk=pk,
            store=request.user.store,
        )
        if spend_request.status != SpendRequest.Status.PENDING:
            messages.error(request, "This request has already been reviewed.")
        elif spend_request.requested_by_id == request.user.pk:
            messages.error(request, "You cannot review your own spending request.")
        else:
            budget = (
                get_object_or_404(
                    Budget.objects.select_for_update(),
                    pk=spend_request.budget_id,
                    department__store=request.user.store,
                )
                if spend_request.budget_id
                else None
            )

            review_note = form.cleaned_data["review_note"].strip()
            is_budget_exception = (
                budget is None
                or spend_request.amount > budget.remaining_amount
                or spend_request.is_capitalized
            )
            if form.cleaned_data["action"] == "approve" and is_budget_exception and not review_note:
                messages.error(request, "Add a decision note when approving an unbudgeted, over-budget, or asset purchase.")
            else:
                spend_request.status = (
                    SpendRequest.Status.APPROVED
                    if form.cleaned_data["action"] == "approve"
                    else SpendRequest.Status.REJECTED
                )
                spend_request.reviewed_by = request.user
                spend_request.reviewed_at = timezone.now()
                spend_request.review_note = review_note
                spend_request.save()
                if spend_request.status == SpendRequest.Status.APPROVED:
                    messages.success(request, "Request approved. The budget is reserved until the purchase is recorded.")
                else:
                    messages.success(request, "Request declined.")

    return redirect("finance:spend_requests")


@login_required
@check_feature("advanced_finance")
@permission_required("finance.add_expense", raise_exception=True)
def record_approved_spend_view(request, pk) -> HttpResponse:
    spend_request = get_object_or_404(SpendRequest, pk=pk, store=request.user.store)
    if spend_request.status != SpendRequest.Status.APPROVED:
        messages.error(request, "Only approved requests can be recorded as expenses.")
        return redirect("finance:spend_requests")
    if spend_request.category == Expense.Category.INVENTORY:
        messages.info(request, "Record this purchase through Inventory so the received stock and expense stay in sync.")
        return redirect(f"{reverse('inventory:add_purchase')}?spend_request={spend_request.pk}")
    if spend_request.is_capitalized and not request.user.has_perm("finance.add_asset"):
        messages.error(request, "An asset-permitted finance user must record this purchase.")
        return redirect("finance:spend_requests")

    form = SpendFulfillmentForm(
        request.POST if request.method == "POST" else None,
        initial={"amount": spend_request.amount, "expense_date": spend_request.expected_date},
    )
    if request.method == "POST" and form.is_valid():
        if form.cleaned_data["amount"] > spend_request.amount:
            form.add_error("amount", "The actual amount cannot exceed the approved amount. Request approval for the difference first.")
        else:
            with transaction.atomic():
                spend_request = get_object_or_404(
                    SpendRequest.objects.select_for_update(),
                    pk=pk,
                    store=request.user.store,
                )
                if spend_request.status != SpendRequest.Status.APPROVED:
                    messages.error(request, "This request is no longer available to record.")
                    return redirect("finance:spend_requests")
                if spend_request.budget_id:
                    get_object_or_404(
                        Budget.objects.select_for_update(),
                        pk=spend_request.budget_id,
                        department__store=request.user.store,
                    )

                expense = Expense(
                    store=spend_request.store,
                    department=spend_request.department,
                    budget=spend_request.budget,
                    vendor=spend_request.vendor,
                    amount=form.cleaned_data["amount"],
                    expense_date=form.cleaned_data["expense_date"],
                    category=spend_request.category,
                    description=spend_request.description,
                    is_capitalized=spend_request.is_capitalized,
                    spend_request=spend_request,
                )
                expense.save()
                spend_request.status = SpendRequest.Status.COMPLETED
                spend_request.save()

            messages.success(request, "Purchase recorded as an expense.")
            if expense.is_capitalized and request.user.has_perm("finance.add_asset"):
                return redirect(reverse("finance:add_asset") + f"?expense_id={expense.pk}")
            return redirect("finance:spend_requests")

    return render(
        request,
        "finance/spend_fulfillment_form.html",
        {
            "section": "finance",
            "subsection": "spend_requests",
            "form": form,
            "spend_request": spend_request,
        },
    )


@login_required
@check_feature("advanced_finance")
def finance_policy_view(request) -> HttpResponse:
    if not (request.user.is_superuser or request.user.role == "admin"):
        raise PermissionDenied

    store = request.user.store
    policy = FinancePolicy.objects.filter(store=store).first() or FinancePolicy(store=store)
    form = FinancePolicyForm(request.POST if request.method == "POST" else None, instance=policy)
    if request.method == "POST" and form.is_valid():
        policy = form.save(commit=False)
        policy.store = store
        policy.updated_by = request.user
        policy.save()
        messages.success(request, "Spending approval limit saved.")
        return redirect("finance:policy")

    return render(
        request,
        "finance/approval_policy.html",
        {
            "section": "finance",
            "subsection": "finance_policy",
            "form": form,
        },
    )


def _validate_finance_setup(store, department_formset, budget_formset, vendor_formset) -> bool:
    existing_departments = list(Department.objects.filter(store=store))
    department_names = {department.name.strip().casefold() for department in existing_departments}
    department_codes = {department.code.strip().casefold() for department in existing_departments}
    department_codes_by_key = {department.code.strip().casefold(): department for department in existing_departments}
    new_departments = []

    for form in department_formset.forms:
        if form.cleaned_data.get("DELETE") or not form.has_changed():
            continue
        name = form.cleaned_data["name"]
        code = form.cleaned_data["code"]
        if name.casefold() in department_names:
            form.add_error("name", "This department name already exists in your store.")
        if code.casefold() in department_codes:
            form.add_error("code", "This department code already exists in your store.")
        department_names.add(name.casefold())
        department_codes.add(code.casefold())
        department_codes_by_key.setdefault(code.casefold(), (name, code))
        new_departments.append((form, name, code))

    if not existing_departments and not new_departments:
        department_formset.forms[0].add_error("name", "Add at least one department to begin Finance setup.")

    existing_budgets = list(Budget.objects.filter(department__store=store).select_related("department"))
    budget_keys = {
        (budget.department.code.strip().casefold(), budget.fiscal_year, budget.budget_type)
        for budget in existing_budgets
    }
    new_budgets = []
    for form in budget_formset.forms:
        if form.cleaned_data.get("DELETE") or not form.has_changed():
            continue
        department_code = form.cleaned_data["department_code"].casefold()
        fiscal_year = form.cleaned_data["fiscal_year"]
        budget_type = form.cleaned_data["budget_type"]
        key = (department_code, fiscal_year, budget_type)
        if department_code not in department_codes_by_key:
            form.add_error("department_code", "Choose a department code from this store or one added in the previous step.")
        if key in budget_keys:
            form.add_error("budget_type", "A budget with this department, year, and type already exists in your store.")
        budget_keys.add(key)
        new_budgets.append((form, department_code, fiscal_year, budget_type, form.cleaned_data["allocated_amount"]))

    if not existing_budgets and not new_budgets:
        budget_formset.forms[0].add_error("department_code", "Add at least one budget to complete Finance setup.")

    vendor_names = {vendor.name.strip().casefold() for vendor in Vendor.objects.filter(store=store)}
    for form in vendor_formset.forms:
        if form.cleaned_data.get("DELETE") or not form.has_changed():
            continue
        name = form.cleaned_data["name"]
        if name.casefold() in vendor_names:
            form.add_error("name", "This vendor already exists in your store.")
        vendor_names.add(name.casefold())

    return not any(
        formset.non_form_errors() or any(form.errors for form in formset.forms)
        for formset in (department_formset, budget_formset, vendor_formset)
    )


@login_required
@check_feature("advanced_finance")
def finance_setup_wizard_view(request) -> HttpResponse:
    user = request.user
    if not (user.is_superuser or user.role == "admin") or not user.store_id:
        raise PermissionDenied

    store = user.store
    policy = FinancePolicy.objects.filter(store=store).first() or FinancePolicy(store=store)
    policy_form = FinancePolicyForm(
        request.POST if request.method == "POST" else None,
        instance=policy,
        prefix="policy",
    )
    department_formset = FinanceSetupDepartmentFormSet(
        request.POST if request.method == "POST" else None,
        prefix="departments",
    )
    budget_formset = FinanceSetupBudgetFormSet(
        request.POST if request.method == "POST" else None,
        prefix="budgets",
    )
    vendor_formset = FinanceSetupVendorFormSet(
        request.POST if request.method == "POST" else None,
        prefix="vendors",
    )

    if request.method == "POST":
        is_valid = policy_form.is_valid()
        formset_validity = [formset.is_valid() for formset in (department_formset, budget_formset, vendor_formset)]
        is_valid = is_valid and all(formset_validity)
        saved = False
        saved_counts = (0, 0, 0)
        if is_valid:
            try:
                with transaction.atomic():
                    Store.objects.select_for_update().get(pk=store.pk)
                    if _validate_finance_setup(store, department_formset, budget_formset, vendor_formset):
                        departments_by_code = {
                            department.code.strip().casefold(): department
                            for department in Department.objects.filter(store=store)
                        }
                        department_count = 0
                        for form in department_formset.forms:
                            if form.cleaned_data.get("DELETE") or not form.has_changed():
                                continue
                            department = Department.objects.create(
                                store=store,
                                name=form.cleaned_data["name"],
                                code=form.cleaned_data["code"],
                            )
                            departments_by_code[department.code.casefold()] = department
                            department_count += 1

                        budget_count = 0
                        for form in budget_formset.forms:
                            if form.cleaned_data.get("DELETE") or not form.has_changed():
                                continue
                            department = departments_by_code[form.cleaned_data["department_code"].casefold()]
                            Budget.objects.create(
                                department=department,
                                fiscal_year=form.cleaned_data["fiscal_year"],
                                budget_type=form.cleaned_data["budget_type"],
                                allocated_amount=form.cleaned_data["allocated_amount"],
                            )
                            budget_count += 1

                        vendor_count = 0
                        for form in vendor_formset.forms:
                            if form.cleaned_data.get("DELETE") or not form.has_changed():
                                continue
                            Vendor.objects.create(
                                store=store,
                                name=form.cleaned_data["name"],
                                contact_info=form.cleaned_data["contact_info"],
                            )
                            vendor_count += 1

                        saved_policy = policy_form.save(commit=False)
                        saved_policy.store = store
                        saved_policy.updated_by = user
                        saved_policy.save()
                        saved_counts = (department_count, budget_count, vendor_count)
                        saved = True
            except IntegrityError:
                policy_form.add_error(None, "A matching record was added while you were setting up. Check for duplicates and try again.")

        if saved:
            department_count, budget_count, vendor_count = saved_counts
            messages.success(
                request,
                f"Finance setup saved: {department_count} departments, {budget_count} budgets, and {vendor_count} vendors added.",
            )
            return redirect("finance:dashboard")

    context = {
        "section": "finance",
        "subsection": "finance_setup",
        "has_setup_errors": request.method == "POST"
        and (
            bool(policy_form.errors)
            or any(
                formset.non_form_errors() or any(form.errors for form in formset.forms)
                for formset in (department_formset, budget_formset, vendor_formset)
            )
        ),
        "policy_form": policy_form,
        "department_formset": department_formset,
        "budget_formset": budget_formset,
        "vendor_formset": vendor_formset,
        "existing_departments": Department.objects.filter(store=store).order_by("name"),
        "existing_budgets": Budget.objects.filter(department__store=store).select_related("department").order_by("department__name", "-fiscal_year"),
        "existing_vendors": Vendor.objects.filter(store=store).order_by("name"),
    }
    return render(request, "finance/setup_wizard.html", context)


# ================== PROJECTS ==================


@login_required
@check_feature("advanced_finance")
@permission_required("finance.view_capitalproject", raise_exception=True)
def projects_list_view(request) -> HttpResponse:
    projects = CapitalProject.objects.filter(department__store=request.user.store).select_related("department", "budget").order_by("-created_at")
    project_summary = projects.aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(approval_status=CapitalProject.ApprovalStatus.PENDING)),
        approved=Count("pk", filter=Q(approval_status=CapitalProject.ApprovalStatus.APPROVED)),
        completed=Count("pk", filter=Q(approval_status=CapitalProject.ApprovalStatus.COMPLETED)),
    )
    return render(
        request,
        "finance/projects.html",
        {"section": "finance", "subsection": "project", "projects": projects, "project_summary": project_summary},
    )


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
    assets = Asset.objects.filter(store=request.user.store).select_related("project").prefetch_related("source_expenses").order_by("-purchase_date")
    asset_summary = assets.aggregate(
        total=Count("pk"),
        initial_value=Sum("initial_value"),
        current_value=Sum("current_value"),
    )
    return render(
        request,
        "finance/assets.html",
        {"section": "finance", "subsection": "asset", "assets": assets, "asset_summary": asset_summary},
    )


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
        with transaction.atomic():
            Store.objects.select_for_update().get(pk=request.user.store_id)
            form = DepartmentForm(request.POST, store=request.user.store)
            if form.is_valid():
                dept = form.save(commit=False)
                dept.store = request.user.store
                dept.save()
                return redirect("finance:departments")
    else:
        form = DepartmentForm(store=request.user.store)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "department", "departments": departments, "form": form, "title": "Departments"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_department", raise_exception=True)
def department_edit(request, pk):
    dept = get_object_or_404(Department, pk=pk, store=request.user.store)
    if request.method == "POST":
        with transaction.atomic():
            Store.objects.select_for_update().get(pk=request.user.store_id)
            dept = get_object_or_404(Department.objects.select_for_update(), pk=pk, store=request.user.store)
            form = DepartmentForm(request.POST, instance=dept, store=request.user.store)
            if form.is_valid():
                form.save()
                return redirect("finance:departments")
    else:
        form = DepartmentForm(instance=dept, store=request.user.store)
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
        with transaction.atomic():
            Store.objects.select_for_update().get(pk=request.user.store_id)
            form = BudgetForm(request.POST, store=request.user.store)
            if form.is_valid():
                form.save()
                return redirect("finance:budgets")
    else:
        form = BudgetForm(store=request.user.store)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "budget", "budgets": budgets, "form": form, "title": "Budgets"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_budget", raise_exception=True)
def budget_edit(request, pk):
    budget = get_object_or_404(Budget, pk=pk, department__store=request.user.store)
    if request.method == "POST":
        with transaction.atomic():
            Store.objects.select_for_update().get(pk=request.user.store_id)
            budget = get_object_or_404(Budget.objects.select_for_update(), pk=pk, department__store=request.user.store)
            form = BudgetForm(request.POST, instance=budget, store=request.user.store)
            if form.is_valid():
                form.save()
                return redirect("finance:budgets")
    else:
        form = BudgetForm(instance=budget, store=request.user.store)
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
        with transaction.atomic():
            Store.objects.select_for_update().get(pk=request.user.store_id)
            form = VendorForm(request.POST, store=request.user.store)
            if form.is_valid():
                vendor = form.save(commit=False)
                vendor.store = request.user.store
                vendor.save()
                return redirect("finance:vendors")
    else:
        form = VendorForm(store=request.user.store)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "vendor", "vendors": vendors, "form": form, "title": "Vendors"})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.change_vendor", raise_exception=True)
def vendor_edit(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk, store=request.user.store)
    if request.method == "POST":
        with transaction.atomic():
            Store.objects.select_for_update().get(pk=request.user.store_id)
            vendor = get_object_or_404(Vendor.objects.select_for_update(), pk=pk, store=request.user.store)
            form = VendorForm(request.POST, instance=vendor, store=request.user.store)
            if form.is_valid():
                form.save()
                return redirect("finance:vendors")
    else:
        form = VendorForm(instance=vendor, store=request.user.store)
    return render(request, "finance/manage_finance.html", {"section": "finance", "subsection": "vendor", "vendors": Vendor.objects.filter(store=request.user.store), "form": form, "title": "Vendors", "edit_id": pk})


@login_required
@check_feature("advanced_finance")
@permission_required("finance.delete_vendor", raise_exception=True)
def vendor_delete(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk, store=request.user.store)
    vendor.delete()
    return redirect("finance:vendors")
