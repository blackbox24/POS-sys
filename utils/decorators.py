from functools import wraps
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.contrib import messages
from apps.billings.models import Subscription
from django.utils import timezone

def check_subscription(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect('account_login')
        
        # Check if the user has an active subscription associated with their store
        subscription = Subscription.objects.filter(
            store=user.store,
            status='active',
            current_period_end__gte=timezone.now()
        ).exists()
        
        if not subscription:
            messages.error(request, "Your store does not have an active subscription to perform this action.")
            return redirect('billings:subscription')
        
        return view_func(request, *args, **kwargs)
    return _wrapped_view
