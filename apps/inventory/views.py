from typing import TYPE_CHECKING, cast

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.http.response import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.finance.models import Budget, Expense, FinancePolicy, SpendRequest
from apps.inventory.forms import ProductForm, PurchaseForm, PurchaseItemFormSet
from apps.inventory.models import Product, Purchase, PurchaseItem
from utils.decorators import check_subscription

if TYPE_CHECKING:
    from django import forms


@login_required
@permission_required("inventory.view_product", raise_exception=True)
def inventory_list_view(request) -> HttpResponse:
    products = Product.objects.filter(store=request.user.store)
    product_counts = products.aggregate(
        total=Count("pk"),
        low_stock=Count("pk", filter=Q(stock_quantity__lte=F("reorder_level"))),
        out_of_stock=Count("pk", filter=Q(stock_quantity=0)),
    )
    template_name = "inventory/list.html"
    context = {
        "section": "inventory",
        "subsection": "product",
        "products": products,
        "total_product_count": product_counts["total"],
        "low_stock_count": product_counts["low_stock"],
        "out_of_stock_count": product_counts["out_of_stock"],
    }
    return render(request, template_name, context)


@login_required
@permission_required("inventory.add_product", raise_exception=True)
@check_subscription
def add_product_view(request) -> HttpResponse:
    from apps.billings.models import Subscription

    # Quantitative Check: Limit number of products
    subscription = Subscription.objects.filter(store=request.user.store, status="active", current_period_end__gte=timezone.now()).first()
    max_products = subscription.effective_tier.features.get("max_products", 1000) if subscription else 1000

    if max_products != "unlimited" and request.user.store.products.count() >= max_products:
        messages.error(request, f"Your {subscription.effective_tier.display_name if subscription else 'current'} plan is limited to {max_products} products. Please upgrade to add more.")
        return redirect("inventory:list")

    if request.method == "POST":
        form = ProductForm(request.POST)
        if form.is_valid():
            product = form.save(commit=False)
            product.store = request.user.store
            product.save()
            messages.success(request, f"Product {product.name} added successfully.")
            return redirect("inventory:list")
        else:
            messages.error(request, "Failed to add product. Please correct the errors.")
    else:
        form = ProductForm()

    template_name = "inventory/add_edit.html"
    context = {"section": "inventory", "subsection": "product", "form": form, "title": "Add Product"}
    return render(request, template_name, context)


@login_required
@permission_required("inventory.change_product", raise_exception=True)
@check_subscription
def edit_product_view(request, pk: int) -> HttpResponse:
    product = get_object_or_404(Product, pk=pk, store=request.user.store)

    if request.method == "POST":
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, f"Product {product.name} updated successfully.")
            return redirect("inventory:list")
        else:
            messages.error(request, "Failed to update product. Please check the form fields.")
    else:
        form = ProductForm(instance=product)

    template_name = "inventory/add_edit.html"
    context = {"section": "inventory", "subsection": "product", "form": form, "title": "Edit Product"}
    return render(request, template_name, context)


@login_required
@permission_required("inventory.add_purchase", raise_exception=True)
@check_subscription
def add_purchase_view(request) -> HttpResponse:
    # 1. Evaluate if the store's tier has advanced_finance feature
    from apps.billings.models import Subscription

    subscription = Subscription.objects.filter(store=request.user.store, status="active", current_period_end__gte=timezone.now()).first()
    has_advanced_finance = False
    if subscription:
        has_advanced_finance = subscription.effective_tier.features.get("advanced_finance", False)

    if request.method == "POST":
        form = PurchaseForm(request.POST, has_advanced_finance=has_advanced_finance)
        if has_advanced_finance:
            cast("forms.ModelChoiceField", form.fields["budget"]).queryset = Budget.objects.filter(department__store=request.user.store)
            cast("forms.ModelChoiceField", form.fields["spend_request"]).queryset = SpendRequest.objects.filter(
                store=request.user.store,
                status=SpendRequest.Status.APPROVED,
                category=Expense.Category.INVENTORY,
                is_capitalized=False,
            ).order_by("-created_at")
        formset = PurchaseItemFormSet(request.POST, form_kwargs={"store": request.user.store})
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                selected_request = form.cleaned_data.get("spend_request")
                spend_request = (
                    SpendRequest.objects.select_for_update()
                    .filter(
                        pk=selected_request.pk,
                        store=request.user.store,
                        status=SpendRequest.Status.APPROVED,
                        category=Expense.Category.INVENTORY,
                        is_capitalized=False,
                    )
                    .first()
                    if selected_request
                    else None
                )
                budget = form.cleaned_data.get("budget")
                if budget:
                    budget = get_object_or_404(
                        Budget.objects.select_for_update(),
                        pk=budget.pk,
                        department__store=request.user.store,
                    )

                total_cost = sum(
                    item_form.cleaned_data["quantity"] * item_form.cleaned_data["cost_price"]
                    for item_form in formset
                    if item_form.cleaned_data and not item_form.cleaned_data.get("DELETE")
                )
                finance_policy = FinancePolicy.objects.select_for_update().filter(store=request.user.store).first()
                approval_required = has_advanced_finance and (
                    finance_policy is None
                    or total_cost > finance_policy.expense_approval_limit
                    or budget is None
                    or total_cost > budget.remaining_amount
                )

                if selected_request and not spend_request:
                    form.add_error("spend_request", "This approved request is no longer available. Refresh and choose an active request.")
                elif spend_request and spend_request.budget_id != (budget.pk if budget else None):
                    form.add_error("spend_request", "Choose the same budget that was approved in the spending request.")
                elif spend_request and total_cost > spend_request.amount:
                    form.add_error("spend_request", "The purchase total cannot exceed the approved amount.")
                elif approval_required and not spend_request and not selected_request:
                    form.add_error(
                        None,
                        "This purchase needs approval before stock is received. Submit an inventory spending request first.",
                    )

                if not form.errors:
                    purchase = form.save(commit=False)
                    purchase.store = request.user.store
                    purchase.total_cost = 0
                    purchase.save()

                    for item_form in formset:
                        if item_form.cleaned_data and not item_form.cleaned_data.get("DELETE"):
                            item = item_form.save(commit=False)
                            item.purchase = purchase
                            item.subtotal = item.quantity * item.cost_price
                            item.save()

                            # Update product
                            product = item.product
                            product.stock_quantity += item.quantity
                            product.current_cost_price = item.cost_price  # Update last cost price
                            product.save()

                    purchase.total_cost = total_cost
                    purchase.save()

                    if has_advanced_finance:
                        Expense.objects.create(
                            store=request.user.store,
                            budget=budget,
                            amount=total_cost,
                            expense_date=timezone.now().date(),
                            category=Expense.Category.INVENTORY,
                            description=f"Purchase #{purchase.pk} - {purchase.supplier_name}",
                            spend_request=spend_request,
                        )
                        if spend_request:
                            spend_request.status = SpendRequest.Status.COMPLETED
                            spend_request.save()

                    messages.success(request, "Purchase recorded successfully.")
                    return redirect("inventory:list_purchases")
        else:
            messages.error(request, "Failed to record purchase. Please correct the errors.")
    else:
        form = PurchaseForm(has_advanced_finance=has_advanced_finance)
        if has_advanced_finance:
            cast("forms.ModelChoiceField", form.fields["budget"]).queryset = Budget.objects.filter(department__store=request.user.store)
            cast("forms.ModelChoiceField", form.fields["spend_request"]).queryset = SpendRequest.objects.filter(
                store=request.user.store,
                status=SpendRequest.Status.APPROVED,
                category=Expense.Category.INVENTORY,
                is_capitalized=False,
            ).order_by("-created_at")
            selected_request = form.fields["spend_request"].queryset.filter(pk=request.GET.get("spend_request")).first()
            if selected_request:
                form.initial["spend_request"] = selected_request.pk
                form.initial["budget"] = selected_request.budget_id
        formset = PurchaseItemFormSet(form_kwargs={"store": request.user.store})

    template_name = "inventory/add_purchase.html"
    context = {
        "section": "inventory",
        "subsection": "purchases",
        "form": form,
        "formset": formset,
        "has_products": Product.objects.filter(store=request.user.store).exists(),
        "has_advanced_finance": has_advanced_finance,
    }
    return render(request, template_name, context)
@login_required
@permission_required("inventory.view_purchase", raise_exception=True)
def purchase_list_view(request) -> HttpResponse:
    store_purchases = Purchase.objects.filter(store=request.user.store)
    purchases = store_purchases.annotate(item_count=Count("items", distinct=True)).order_by("-created_at")
    summary = store_purchases.aggregate(purchase_count=Count("pk"), total_purchase_value=Sum("total_cost"))
    template_name = "inventory/list_purchases.html"
    context = {
        "section": "inventory",
        "subsection": "purchases",
        "purchases": purchases,
        "purchase_count": summary["purchase_count"],
        "total_purchase_value": summary["total_purchase_value"] or 0,
    }
    return render(request, template_name, context)


@login_required
@permission_required("inventory.view_purchase", raise_exception=True)
def purchase_detail_view(request, pk: int) -> HttpResponse:
    purchase = get_object_or_404(Purchase, pk=pk, store=request.user.store)
    items = PurchaseItem.objects.filter(purchase=purchase).select_related("product")
    item_summary = items.aggregate(item_count=Count("pk"), total_units=Sum("quantity"))
    template_name = "inventory/purchase_detail.html"
    context = {
        "section": "inventory",
        "subsection": "purchases",
        "purchase": purchase,
        "items": items,
        "item_count": item_summary["item_count"],
        "total_units": item_summary["total_units"] or 0,
    }
    return render(request, template_name, context)


@login_required
@permission_required("inventory.view_product", raise_exception=True)
def low_stock_list_view(request) -> HttpResponse:
    store = request.user.store
    store_products = Product.objects.filter(store=store)
    products = store_products.filter(stock_quantity__lte=F("reorder_level")).order_by("stock_quantity")
    low_stock_count = products.count()
    out_of_stock_count = products.filter(stock_quantity=0).count()
    template_name = "inventory/list.html"
    context = {
        "section": "inventory",
        "subsection": "low_stock",
        "products": products,
        "is_low_stock": True,
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "total_product_count": store_products.count(),
    }
    return render(request, template_name, context)
