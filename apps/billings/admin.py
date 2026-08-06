from datetime import timedelta

from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from .models import Payment, Subscription, TierConfig


@admin.register(TierConfig)
class TierConfigAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "tier_name",
        "price_monthly",
        "price_yearly",
        "currency",
        "max_file_size_mb",
        "max_datasets",
        "is_active",
        "sort_order",
    )
    list_editable = ("is_active", "sort_order")
    list_filter = ("is_active", "currency")
    search_fields = ("tier_name", "display_name")
    ordering = ("sort_order",)

    fieldsets = (
        (None, {"fields": ("tier_name", "display_name", "description", "is_active", "sort_order")}),
        ("Pricing", {"fields": ("currency", "price_monthly", "price_yearly")}),
        ("Limits", {"fields": ("max_file_size_mb", "max_datasets", "max_storage_mb")}),
        ("Features", {"fields": ("features",)}),
        ("Timestamps", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user_email",
        "tier",
        "amount_display",
        "method",
        "status_badge",
        "created_at",
        "paid_at",
    )
    list_filter = ("status", "method", "currency", "created_at")
    search_fields = ("user__email", "paystack_reference", "admin_note")
    readonly_fields = ("created_at", "paid_at", "paystack_reference")
    autocomplete_fields = ("tier",)
    actions = ("approve_manual_payments", "reject_manual_payments")

    fieldsets = (
        (None, {"fields": ("user", "tier", "amount", "currency", "method", "status")}),
        ("Paystack", {"fields": ("paystack_reference",), "classes": ("collapse",)}),
        ("Manual Payment", {"fields": ("proof_of_payment", "admin_note")}),
        ("Timestamps", {"fields": ("created_at", "paid_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="User")
    def user_email(self, obj: Payment) -> str:
        return obj.user.email

    @admin.display(description="Amount")
    def amount_display(self, obj: Payment) -> str:
        return f"{obj.currency} {obj.amount}"

    @admin.display(description="Status")
    def status_badge(self, obj: Payment) -> str:
        colors = {
            "pending": "#f0ad4e",
            "success": "#5cb85c",
            "failed": "#d9534f",
            "manual_review": "#5bc0de",
        }
        color = colors.get(obj.status, "#777")
        return format_html(
            '<span style="background-color:{}; color:white; padding:3px 8px; border-radius:10px; font-size:12px;">{}</span>',
            color,
            obj.status,
        )

    @admin.action(description="Approve selected manual payments")
    def approve_manual_payments(self, request, queryset):
        count = 0
        for payment in queryset.filter(status="manual_review"):
            payment.mark_as_success()

            Subscription.objects.update_or_create(
                user=payment.user,
                defaults={
                    "tier": payment.tier,
                    "status": "active",
                    "current_period_start": timezone.now(),
                    "current_period_end": timezone.now() + timedelta(days=30),
                    "activated_by_payment": payment,
                },
            )
            # Keep user.tier in sync
            payment.user.tier = payment.tier.tier_name
            payment.user.save(update_fields=["tier"])
            count += 1

        self.message_user(
            request,
            f"Successfully approved {count} payment(s).",
            messages.SUCCESS,
        )

    @admin.action(description="Reject selected manual payments")
    def reject_manual_payments(self, request, queryset):
        updated = queryset.filter(status="manual_review").update(status="failed")
        self.message_user(
            request,
            f"Rejected {updated} payment(s).",
            messages.WARNING,
        )


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "tier",
        "status",
        "current_period_start",
        "current_period_end",
        "is_active_display",
        "updated_at",
    )
    list_filter = ("status", "tier")
    search_fields = ("user__email",)
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("tier", "activated_by_payment")

    @admin.display(description="Currently Active", boolean=True)
    def is_active_display(self, obj: Subscription) -> bool:
        return obj.is_active
