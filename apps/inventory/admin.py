from django.contrib import admin

from .models import Category, Product, Purchase, PurchaseItem


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name",)


class PurchaseItemInline(admin.TabularInline):
    model = PurchaseItem
    extra = 0
    readonly_fields = ("subtotal",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "store", "category", "sku", "stock_quantity", "current_selling_price")
    list_filter = ("store", "category")
    search_fields = ("name", "sku", "barcode")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ("pk", "store", "supplier_name", "total_cost", "created_at")
    list_filter = ("store",)
    search_fields = ("supplier_name",)
    inlines = [PurchaseItemInline]
    readonly_fields = ("created_at",)


@admin.register(PurchaseItem)
class PurchaseItemAdmin(admin.ModelAdmin):
    list_display = ("purchase", "product", "quantity", "cost_price", "subtotal")
    search_fields = ("product__name",)
