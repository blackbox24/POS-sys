from django.db.models import F

from apps.inventory.models import Product


def low_stock_processor(request):
    if request.user.is_authenticated and hasattr(request.user, "store"):
        count = Product.objects.filter(store=request.user.store, stock_quantity__lte=F("reorder_level")).count()
        return {"low_stock_count": count}
    return {"low_stock_count": 0}


def subscription_tier_processor(request):
    """
    Injects the active subscription, effective tier, and feature flags
    of the authenticated user's store into the template context.
    """
    if request.user.is_authenticated and hasattr(request.user, "store") and request.user.store:
        from django.utils import timezone

        sub = request.user.store.subscription.filter(status="active", current_period_end__gte=timezone.now()).first()
        if sub:
            tier = sub.effective_tier
            return {
                "active_subscription": sub,
                "current_tier": tier,
                "tier_features": tier.features if tier else {},
            }
    return {
        "active_subscription": None,
        "current_tier": None,
        "tier_features": {},
    }
