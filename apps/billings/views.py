from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.db.models import Count, Q
from django.http.response import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import Payment, Subscription, TierConfig


@login_required
@permission_required("billings.view_payment", raise_exception=True)
def payment_history_view(request) -> HttpResponse:
    payments = Payment.objects.filter(store=request.user.store).order_by("-created_at")
    payment_stats = payments.aggregate(
        total=Count("pk"),
        successful=Count("pk", filter=Q(status="success")),
        needs_attention=Count("pk", filter=Q(status__in=("pending", "manual_review"))),
    )
    template_name = "billings/payment_history.html"
    context = {
        "section": "billing",
        "subsection": "payment",
        "payments": payments,
        "payment_stats": payment_stats,
    }

    return render(request, template_name, context)


@login_required
@permission_required("billings.view_subscription", raise_exception=True)
def subscription_view(request) -> HttpResponse:
    subscription = Subscription.objects.filter(store=request.user.store).first()
    pending_payment = None
    if subscription is None or subscription.status == "pending_payment":
        pending_payments = Payment.objects.filter(
            store=request.user.store,
            status__in=("pending", "manual_review"),
        )
        if subscription:
            pending_payments = pending_payments.filter(tier=subscription.tier)
        pending_payment = pending_payments.first()

    tiers = TierConfig.objects.filter(is_active=True)
    template_name = "billings/subscription.html"
    context = {
        "section": "billing",
        "subsection": "subscription",
        "subscription": subscription,
        "pending_payment": pending_payment,
        "tiers": tiers,
    }

    return render(request, template_name, context)


@transaction.atomic
def _create_pending_subscription_payment(store, tier, subscription=None):
    payment = Payment.objects.create(
        store=store,
        tier=tier,
        amount=tier.price_monthly,
        method="manual",
        status="pending",
        currency=tier.currency,
    )
    if subscription is None:
        Subscription.objects.create(store=store, tier=tier, status="pending_payment")
    else:
        subscription.tier = tier
        subscription.status = "pending_payment"
        subscription.current_period_start = None
        subscription.current_period_end = None
        subscription.scheduled_tier = None
        subscription.save(
            update_fields=[
                "tier",
                "status",
                "current_period_start",
                "current_period_end",
                "scheduled_tier",
                "updated_at",
            ]
        )
    return payment


@login_required
@permission_required("billings.change_subscription", raise_exception=True)
def switch_tier_view(request, tier_id):
    if request.method != "POST":
        return redirect("billings:subscription")

    store = request.user.store
    if store is None:
        messages.error(request, "You must belong to a store to manage a subscription.")
        return redirect("billings:subscription")

    new_tier = get_object_or_404(TierConfig, pk=tier_id, is_active=True)
    subscription = store.subscription.first()

    if subscription and subscription.status == "pending_payment":
        pending_payment = Payment.objects.filter(
            store=store,
            tier=subscription.tier,
            status__in=("pending", "manual_review"),
        ).first()
        if pending_payment:
            if new_tier != subscription.tier:
                messages.info(request, "Complete or resolve the pending payment before selecting another plan.")
                return redirect("billings:subscription")
            return redirect("core:payment_instructions", payment_id=pending_payment.pk)

    if subscription is None:
        payment = _create_pending_subscription_payment(store, new_tier)
        messages.info(request, "Complete payment to activate your selected plan.")
        return redirect("core:payment_instructions", payment_id=payment.pk)
    allowed, reason = subscription.can_switch_to(new_tier)
    if not allowed:
        messages.error(request, reason)
        return redirect("billings:subscription")

    if subscription.is_active:
        subscription.scheduled_tier = new_tier
        subscription.save()
        messages.info(request, "Switch scheduled for end of period. Features will update then.")
        return redirect("billings:subscription")

    payment = _create_pending_subscription_payment(store, new_tier, subscription)
    messages.info(request, "Complete payment to activate your selected plan.")
    return redirect("core:payment_instructions", payment_id=payment.pk)
