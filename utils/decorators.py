from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect
from django.utils import timezone

from apps.billings.models import Subscription


def check_subscription(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect("account_login")

        # Check if the user has an active subscription associated with their store
        subscription = Subscription.objects.filter(store=user.store, status="active", current_period_end__gte=timezone.now()).exists()

        if not subscription:
            messages.error(request, "Your store does not have an active subscription to perform this action.")
            return redirect("billings:subscription")

        return view_func(request, *args, **kwargs)

    return _wrapped_view


def check_feature(feature_name: str):
    """
    Checks if the store's active subscription tier has a specific feature enabled.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect("account_login")

            # 1. Get active subscription
            subscription = Subscription.objects.filter(
                store=user.store, 
                status="active", 
                current_period_end__gte=timezone.now()
            ).first()

            # 2. Check if subscription exists
            if not subscription:
                messages.error(request, "Your store does not have an active subscription.")
                return redirect("billings:subscription")

            # 3. Check feature gate
            features = subscription.tier.features
            if not features.get(feature_name, False):
                messages.error(request, f"Your current plan does not support this feature.")
                return redirect("billings:subscription")

            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator
