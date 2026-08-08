from django.db.models import F

from apps.inventory.models import Product


def low_stock_processor(request):
    if request.user.is_authenticated and hasattr(request.user, "store"):
        count = Product.objects.filter(store=request.user.store, stock_quantity__lte=F("reorder_level")).count()
        return {"low_stock_count": count}
    return {"low_stock_count": 0}
