from django.contrib import admin

from .models import Customer, Sale, SaleItem


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "store", "email", "phone", "created_at")
    list_filter = ("store",)
    search_fields = ("name", "email", "phone")


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    readonly_fields = ("subtotal",)


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ("pk", "store", "cashier", "customer", "total_amount", "created_at")
    list_filter = ("store", "payment_method")
    search_fields = ("customer__name",)
    inlines = [SaleItemInline]
    readonly_fields = ("created_at",)


@admin.register(SaleItem)
class SaleItemAdmin(admin.ModelAdmin):
    list_display = ("sale", "product", "quantity", "unit_price", "subtotal")
    search_fields = ("product__name",)
