import logging
from datetime import date, datetime, time, timedelta

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import DatabaseError, connection
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.http.response import HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_GET
from redis.exceptions import RedisError

from apps.billings.models import TierConfig
from apps.inventory.models import Product
from apps.sales.models import Sale

# Create your views here.
logger = logging.getLogger(__name__)


@require_GET
def health_check(request) -> HttpResponse:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        cache.set("pos-sys-health-check", "ok", timeout=5)
        if cache.get("pos-sys-health-check") != "ok":
            raise RedisError("Health check cache round-trip failed")
    except (DatabaseError, RedisError) as error:
        logger.warning("Readiness check failed: %s", type(error).__name__)
        return HttpResponse("unavailable", status=503)

    return HttpResponse("ok")


def server_error(request) -> HttpResponse:
    page = render_to_string("500.html", {"request_path": request.path})
    return HttpResponse(page, status=500)


def index(request):
    tiers = TierConfig.objects.filter(is_active=True).order_by("sort_order")
    template_name = "core/index.html"
    context = {"section": "index", "tiers": tiers}

    return render(request, template_name, context)


@login_required
def dashboard(request) -> HttpResponse:
    store = request.user.store

    # Filtering logic
    period = request.GET.get("period", "month")
    start_date = request.GET.get("start")
    end_date = request.GET.get("end")
    date_filter_error = None
    end_exclusive = None

    now = timezone.now()
    if period == "today":
        start = now.replace(hour=0, minute=0, second=0)
        period_label = "Today"
    elif period == "week":
        start = now - timedelta(days=7)
        period_label = "Last 7 days"
    elif period == "custom":
        try:
            custom_start = date.fromisoformat(start_date or "")
            custom_end = date.fromisoformat(end_date or "")
            if custom_start > custom_end:
                raise ValueError
        except ValueError:
            date_filter_error = "Enter valid dates, with the start date on or before the end date."
            period = "month"
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            period_label = "This Month"
        else:
            current_timezone = timezone.get_current_timezone()
            start = timezone.make_aware(datetime.combine(custom_start, time.min), current_timezone)
            end_exclusive = timezone.make_aware(datetime.combine(custom_end + timedelta(days=1), time.min), current_timezone)
            period_label = f"{start_date} to {end_date}"
    else:  # Month
        start = now.replace(day=1, hour=0, minute=0, second=0)
        period_label = "This Month"

    sales_qs = Sale.objects.filter(store=store, created_at__gte=start)
    if end_exclusive is not None:
        sales_qs = sales_qs.filter(created_at__lt=end_exclusive)

    # KPIs
    total_sales_data = sales_qs.aggregate(total=Sum("total_amount"), count=Count("id"))
    total_sales = total_sales_data["total"] or 0
    total_tx = total_sales_data["count"] or 0
    avg_order = total_sales / total_tx if total_tx > 0 else 0
    total_low_stocks = Product.objects.filter(store=store, stock_quantity__lte=F("reorder_level")).count()

    # P&L
    cogs = 0
    for sale in sales_qs.prefetch_related("items__product"):
        for item in sale.items.all():  # pyright: ignore[reportAttributeAccessIssue]
            cogs += item.quantity * item.product.current_cost_price  # type: ignore

    gross_profit = total_sales - cogs

    # Chart Data (Transactions per day)
    chart_data = sales_qs.annotate(date=TruncDate("created_at")).values("date").annotate(count=Count("id")).order_by("date")
    labels = [item["date"].strftime("%Y-%m-%d") for item in chart_data]
    data = [item["count"] for item in chart_data]

    template_name = "core/dashboard.html"
    context = {
        "section": "dashboard",
        "subsection": "shop",
        "kpi_data": [
            {"title": "Total Sales", "value": f"GHS {total_sales:,.2f}", "badge_class": "bg-label-primary", "icon": "bxs-badge-dollar", "icon_bg": "bg-label-success"},
            {"title": "Total Transactions", "value": total_tx, "badge_class": "bg-label-warning", "icon": "bx-cart", "icon_bg": "bg-label-warning"},
            {"title": "Average Order", "value": f"GHS {avg_order:,.2f}", "badge_class": "bg-label-info", "icon": "bx-trending-up", "icon_bg": "bg-label-info"},
            {"title": "Low Stock Items", "value": total_low_stocks, "badge_class": "bg-label-danger", "icon": "bx-trending-down", "icon_bg": "bg-label-danger", "link": "inventory:list_low_stock"},
        ],
        "period_label": period_label,
        "current_period": period,
        "custom_start": start_date,
        "custom_end": end_date,
        "date_filter_error": date_filter_error,
        "recent_transactions": sales_qs.order_by("-created_at")[:5],
        "total_revenue": f"{total_sales:,.2f}",
        "total_cogs": f"{cogs:,.2f}",
        "gross_profit": f"{gross_profit:,.2f}",
        "has_chart_data": bool(data),
        "chart_labels": labels,
        "chart_data": data,
    }
    return render(request, template_name, context)


@login_required
def settings_view(request) -> HttpResponse:
    template_name = "core/settings.html"
    context = {"section": "settings"}
    return render(request, template_name, context)


def privacy_policy(request) -> HttpResponse:
    return render(request, "core/legal/privacy_policy.html", {"section": "legal"})


def terms_of_service(request) -> HttpResponse:
    return render(request, "core/legal/terms_of_service.html", {"section": "legal"})
