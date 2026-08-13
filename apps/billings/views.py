from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http.response import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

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


@login_required
@permission_required("billings.change_subscription", raise_exception=True)
def switch_tier_view(request, tier_id):
    if request.method == "POST":
        new_tier = get_object_or_404(TierConfig, pk=tier_id, is_active=True)
        subscription = request.user.store.subscription.first()

        # 1. Validate downgrade limits
        allowed, reason = subscription.can_switch_to(new_tier)
        if not allowed:
            messages.error(request, reason)
            return redirect("billings:subscription")

        # 2. Check if period is over
        if timezone.now() > subscription.current_period_end:
            # Perform switch immediately
            subscription.tier = new_tier
            subscription.scheduled_tier = None
            subscription.save()
            messages.success(request, "Plan switched immediately.")
        else:
            # Schedule it
            subscription.scheduled_tier = new_tier
            subscription.save()
            messages.info(request, "Switch scheduled for end of period. Features will update then.")

    return redirect("billings:subscription")
