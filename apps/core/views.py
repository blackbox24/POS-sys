
from django.contrib.auth.decorators import login_required
from django.http.response import HttpResponse
from django.shortcuts import render

# Create your views here.


def index(request):
    template_name = "core/index.html"
    context = {"section": "index"}

    return render(request, template_name, context)


@login_required
def dashboard(request) -> HttpResponse:
    period = request.GET.get("period", "month")
    start_date = request.GET.get("start")
    end_date = request.GET.get("end")

    # Simple logic to simulate data adjustment based on selection
    if period == "today":
        period_label = "Today"
        sales = "GHS 1,200.00"
    elif period == "week":
        period_label = "This Week"
        sales = "GHS 5,500.00"
    elif period == "custom" and start_date and end_date:
        period_label = f"{start_date} to {end_date}"
        sales = "GHS 8,000.00"
    else:
        period_label = "This Month"
        sales = "GHS 15,200.00"

    template_name = "core/dashboard.html"
    context = {
        "section": "dashboard",
        "kpi_data": [
            {"title": "Total Sales", "value": sales, "badge_class": "bg-label-primary", "icon": "bxs-badge-dollar", "icon_bg": "bg-label-success"},
            {"title": "Total Transactions", "value": "145", "badge_class": "bg-label-warning", "icon": "bx-cart", "icon_bg": "bg-label-warning"},
            {"title": "Average Order", "value": "GHS 104.83", "badge_class": "bg-label-info", "icon": "bx-trending-up", "icon_bg": "bg-label-info"},
            {"title": "Low Stock Items", "value": "12", "badge_class": "bg-label-danger", "icon": "bx-trending-down", "icon_bg": "bg-label-danger"},
        ],
        "period_label": period_label,
        "current_period": period,
        "custom_start": start_date,
        "custom_end": end_date,
        # Dummy transactions
        "recent_transactions": [
            {"created_at": "2026-08-06 10:00", "id": "TXN-1001", "amount": "150.00", "status": "Paid", "recorded_by": "John Doe"},
            {"created_at": "2026-08-06 09:30", "id": "TXN-1002", "amount": "200.00", "status": "Paid", "recorded_by": "Jane Smith"},
        ],
        # Dummy P&L
        "total_revenue": sales.replace("GHS ", ""),
        "total_cogs": "8,000.00",
        "gross_profit": "7,200.00",
    }
    return render(request, template_name, context)
