from django.contrib.auth.decorators import login_required, permission_required
from django.http.response import HttpResponse
from django.shortcuts import render

from .models import Payment, Subscription, TierConfig


@login_required
@permission_required("billings.view_payment", raise_exception=True)
def payment_history_view(request) -> HttpResponse:
    payments = Payment.objects.filter(store=request.user.store).order_by("-created_at")
    template_name = "billings/payment_history.html"
    context = {"section": "billing", "subsection": "payment", "payments": payments}

    return render(request, template_name, context)


@login_required
@permission_required("billings.view_subscription", raise_exception=True)
def subscription_view(request) -> HttpResponse:
    subscription = Subscription.objects.filter(store=request.user.store).first()
    tiers = TierConfig.objects.filter(is_active=True)
    template_name = "billings/subscription.html"
    context = {"section": "billing", "subsection": "subscription", "subscription": subscription, "tiers": tiers}

    return render(request, template_name, context)
