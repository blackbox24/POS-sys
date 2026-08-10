from django import template
from django.utils import timezone
from apps.billings.models import Subscription

register = template.Library()

@register.filter(name='has_feature')
def has_feature(user, feature_name):
    """
    Template filter to check if a user's store has a feature.
    Usage: {% if user|has_feature:'pdf_export' %}...{% endif %}
    """
    if not user.is_authenticated:
        return False
    
    return Subscription.objects.filter(
        store=user.store,
        status="active",
        current_period_end__gte=timezone.now(),
        tier__features__has_key=feature_name
    ).exists()
