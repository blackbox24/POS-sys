import decimal
import io

import pandas as pd
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone  # Import timezone utilities
from weasyprint import HTML  # type: ignore

from apps.inventory.models import Product
from apps.sales.forms import SaleForm, SaleItemFormSet
from apps.sales.models import Customer, Sale, SaleItem
from utils.decorators import check_feature, check_subscription


@login_required
@check_subscription
@check_feature("pdf_invoices")
@permission_required("sales.view_sale", raise_exception=True)
def generate_invoice_pdf(request, sale_id, template_type="a4"):
    sale = get_object_or_404(Sale, pk=sale_id, store=request.user.store)
    store = request.user.store

    template = "sales/invoice_a4.html" if template_type == "a4" else "sales/receipt_thermal.html"
    html_string = render_to_string(template, {"sale": sale, "store": store})

    pdf_file = HTML(string=html_string).write_pdf()

    response = HttpResponse(pdf_file, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="invoice_{sale.id}.pdf"'
    return response


@login_required
@check_subscription
@check_feature("pdf_invoices")
@permission_required("sales.view_sale", raise_exception=True)
def send_invoice_email(request, sale_id):
    sale = get_object_or_404(Sale, pk=sale_id, store=request.user.store)

    if not sale.customer or not sale.customer.email:
        messages.error(request, "Customer has no email address.")
        return redirect("sales:detail", pk=sale.id)

    store = request.user.store
    html_string = render_to_string("sales/invoice_a4.html", {"sale": sale, "store": store})
    pdf_file = HTML(string=html_string).write_pdf()

    email = EmailMessage(
        f"Invoice for Sale #{sale.id}",
        "Please find your invoice attached.",
        "noreply@yourdomain.com",
        [sale.customer.email],
    )
    email.attach(f"invoice_{sale.id}.pdf", pdf_file, "application/pdf")
    email.send()

    messages.success(request, "Invoice sent to customer.")
    return redirect("sales:detail", pk=sale.id)


@login_required
@permission_required("sales.view_customer", raise_exception=True)
def customer_detail_view(request, pk: int) -> HttpResponse:
    customer = get_object_or_404(Customer, pk=pk, store=request.user.store)
    sales = Sale.objects.filter(customer=customer, store=request.user.store).order_by("-created_at")

    # Calculate lifetime metrics
    stats = sales.aggregate(
        total_spent=Sum("total_amount"),
        total_orders=Count("id"),
        average_order=Avg("total_amount"),
        outstanding_balance=Sum("balance_due"),
    )
    total_spent = stats["total_spent"] or 0

    # Simple Loyalty Tier Logic
    tier = "Bronze"
    discount = "0%"
    if total_spent > 5000:
        tier = "Gold"
        discount = "10%"
    elif total_spent > 1000:
        tier = "Silver"
        discount = "5%"

    # Top items
    top_items = SaleItem.objects.filter(sale__customer=customer, sale__store=request.user.store).values("product__name").annotate(total_qty=Sum("quantity")).order_by("-total_qty")[:5]

    template_name = "sales/customer_detail.html"
    context = {
        "section": "sales",
        "subsection": "customers",
        "customer": customer,
        "sales": sales,
        "total_spent": total_spent,
        "total_orders": stats["total_orders"],
        "average_order": stats["average_order"] or 0,
        "outstanding_balance": stats["outstanding_balance"] or 0,
        "tier": tier,
        "discount": discount,
        "top_items": top_items,
    }
    return render(request, template_name, context)


@login_required
@permission_required("sales.view_sale", raise_exception=True)
def sale_list_view(request) -> HttpResponse:
    sales = Sale.objects.filter(store=request.user.store).order_by("-created_at")
    summary = sales.aggregate(
        transaction_count=Count("pk"),
        total_sales_value=Sum("total_amount"),
        outstanding_balance=Sum("balance_due"),
    )
    template_name = "sales/list.html"
    context = {
        "section": "sales",
        "subsection": "sale",
        "sales": sales,
        "transaction_count": summary["transaction_count"],
        "total_sales_value": summary["total_sales_value"] or decimal.Decimal("0.00"),
        "outstanding_balance": summary["outstanding_balance"] or decimal.Decimal("0.00"),
    }
    return render(request, template_name, context)


@login_required
@check_subscription
@check_feature("excel_export")
@permission_required("sales.export_sale", raise_exception=True)
def export_sales_view(request) -> HttpResponse:
    sales = Sale.objects.filter(store=request.user.store).order_by("-created_at")
    data = []
    for sale in sales:
        local_datetime = timezone.localtime(sale.created_at).replace(tzinfo=None)
        data.append(
            {
                "Date": local_datetime,
                "ID": sale.pk,
                "Customer": sale.customer.name if sale.customer else "Walk-in",
                "Total Amount": sale.total_amount,
                "Payment Method": sale.payment_method,
            }
        )
    df = pd.DataFrame(data)

    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    buffer.seek(0)

    response = HttpResponse(buffer.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="sales_data.xlsx"'
    return response


@login_required
@permission_required("sales.add_sale", raise_exception=True)
@check_subscription
def add_sale_view(request) -> HttpResponse:
    formset_kwargs = {"form_kwargs": {"store": request.user.store}}
    template_name = "sales/add.html"
    is_post = request.method == "POST"
    form = SaleForm(request.POST if is_post else None)
    formset = SaleItemFormSet(request.POST if is_post else None, **formset_kwargs)
    context = {
        "section": "sales",
        "subsection": "sale",
        "form": form,
        "formset": formset,
        "has_products": formset.empty_form.fields["product"].queryset.exists(),
    }

    if is_post:
        if form.is_valid() and formset.is_valid():
            items_to_sell = []
            requested_quantities = {}
            for item_form in formset:
                if item_form.cleaned_data and not item_form.cleaned_data.get("DELETE"):
                    product = item_form.cleaned_data["product"]
                    quantity = item_form.cleaned_data["quantity"]
                    items_to_sell.append((item_form, product.pk, quantity))
                    requested_quantities[product.pk] = requested_quantities.get(product.pk, 0) + quantity

            with transaction.atomic():
                products = (
                    Product.objects.select_for_update()
                    .filter(
                        store=request.user.store,
                        pk__in=requested_quantities,
                    )
                    .in_bulk()
                )
                stock_error = None
                for product_id, requested_quantity in requested_quantities.items():
                    product = products.get(product_id)
                    if product is None:
                        stock_error = "A selected product is no longer available. Refresh and choose another product."
                        break
                    if product.stock_quantity < requested_quantity:
                        stock_error = f"Insufficient stock for {product.name}. Available: {product.stock_quantity}."
                        break

                if stock_error:
                    formset.forms[0].add_error(None, stock_error)
                    messages.error(request, stock_error)
                    return render(request, template_name, context)

                sale = form.save(commit=False)
                sale.store = request.user.store
                sale.cashier = request.user

                if sale.payment_method == "credit":
                    subscription = request.user.store.subscription.filter(status="active", current_period_end__gte=timezone.now()).first()
                    if not subscription or not subscription.effective_tier.features.get("credit_sales", False):
                        error_message = "Credit sales require a Professional or Enterprise plan. Please upgrade."
                        form.add_error(None, error_message)
                        messages.error(request, error_message)
                        return render(request, template_name, context)

                customer = None
                name = form.cleaned_data.get("customer_name")
                if name:
                    email = form.cleaned_data.get("customer_email")
                    phone = form.cleaned_data.get("customer_phone", "")
                    customer, _ = Customer.objects.get_or_create(store=request.user.store, name=name, defaults={"email": email, "phone": phone})

                sale.customer = customer
                sale.total_amount = 0
                sale.save()

                total_amount = 0
                for item_form, product_id, quantity in items_to_sell:
                    product = products[product_id]
                    item = item_form.save(commit=False)
                    item.sale = sale
                    item.product = product
                    item.unit_price = product.current_selling_price
                    item.subtotal = quantity * item.unit_price
                    item.save()

                    total_amount += item.subtotal
                    product.stock_quantity -= quantity
                    product.save(update_fields=["stock_quantity"])

                sale.total_amount = total_amount
                sale.balance_due = max(0, total_amount - sale.paid_amount)
                if sale.balance_due == 0:
                    sale.status = "paid"
                else:
                    sale.status = "partially_paid"

                sale.save()
                messages.success(request, "Sale recorded successfully.")
                return redirect("sales:list")

        messages.error(request, "Failed to record sale. Please correct the errors.")

    return render(request, template_name, context)


@login_required
@permission_required("sales.view_sale", raise_exception=True)
def sale_detail_view(request, pk: int) -> HttpResponse:
    sale = get_object_or_404(Sale, pk=pk, store=request.user.store)
    template_name = "sales/detail.html"
    context = {"section": "sales", "subsection": "sale", "sale": sale}
    return render(request, template_name, context)


@login_required
@permission_required("sales.view_customer", raise_exception=True)
def customer_list_view(request) -> HttpResponse:
    store = request.user.store
    customers = (
        Customer.objects.filter(store=store)
        .annotate(
            total_spent=Sum("sales__total_amount", filter=Q(sales__store=store)),
            total_orders=Count("sales", filter=Q(sales__store=store), distinct=True),
        )
        .order_by("name")
    )
    summary = Customer.objects.filter(store=store).aggregate(
        customer_count=Count("pk", distinct=True),
        active_customer_count=Count("pk", filter=Q(sales__store=store), distinct=True),
        lifetime_sales_value=Sum("sales__total_amount", filter=Q(sales__store=store)),
    )
    template_name = "sales/customers.html"
    context = {
        "section": "sales",
        "subsection": "customers",
        "customers": customers,
        "customer_count": summary["customer_count"],
        "active_customer_count": summary["active_customer_count"],
        "lifetime_sales_value": summary["lifetime_sales_value"] or 0,
    }
    return render(request, template_name, context)


@login_required
@check_subscription
@check_feature("credit_sales")
@permission_required("sales.change_sale", raise_exception=True)
def settle_credit_view(request, pk: int) -> HttpResponse:
    sale = get_object_or_404(Sale, pk=pk, store=request.user.store)

    if request.method == "POST":
        amount = float(request.POST.get("amount", 0))
        if amount > 0 and amount <= sale.balance_due:
            sale.paid_amount += decimal.Decimal(str(amount))
            sale.balance_due -= decimal.Decimal(str(amount))
            if sale.balance_due == 0:
                sale.status = "paid"
            else:
                sale.status = "partially_paid"
            sale.save()
            messages.success(request, "Payment recorded.")
            return redirect("sales:detail", pk=sale.pk)
        else:
            messages.error(request, "Invalid amount.")

    return render(request, "sales/settle.html", {"sale": sale})
