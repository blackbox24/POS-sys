from typing import Any

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from apps.billings.models import Subscription

from .models import CustomUser, Profile, Store

# ... (rest of the file remains same, keeping the existing CustomUserAdmin)


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "address", "phone", "created_at")
    search_fields = ("name", "phone")
    list_filter = ("created_at",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "country", "state")
    search_fields = ("user__email", "country", "state")
    list_filter = ("country",)


class SubscriptionInline(admin.StackedInline):
    model = Subscription
    extra = 0
    can_delete = False
    show_change_link = True

    fields = (
        "tier",
        "status",
        "current_period_start",
        "current_period_end",
        "activated_by_payment",
        "created_at",
        "updated_at",
    )
    readonly_fields = (
        "tier",
        "status",
        "current_period_start",
        "current_period_end",
        "activated_by_payment",
        "created_at",
        "updated_at",
    )


@admin.register(CustomUser)
class CustomUserAdmin(BaseUserAdmin):
    ordering = ("-date_joined",)
    list_display = (
        "email",
        "display_name",
        "is_active",
        "role",
        "is_staff",
        "date_joined",
    )
    list_filter = (
        "is_active",
        "is_staff",
        "is_superuser",
        "date_joined",
    )
    search_fields = (
        "email",
        "first_name",
        "last_name",
        "middle_name",
        "phone_number",
    )
    readonly_fields = (
        "date_joined",
        "last_login",
        "created_at",
        "updated_at",
    )
    # inlines = [SubscriptionInline]
    raw_id_fields = [
        "store",
    ]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            _("Personal info"),
            {
                "fields": (
                    "first_name",
                    "middle_name",
                    "store",
                    "role",
                    "last_name",
                    "phone_number",
                )
            },
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "is_email_verified",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            _("Important dates"),
            {
                "fields": (
                    "last_login",
                    "date_joined",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "middle_name",
                    "phone_number",
                    "role",
                    "store",
                    "password1",
                    "password2",
                    "is_active",
                    "is_staff",
                ),
            },
        ),
    )

    def get_form(self, request: HttpRequest, obj: Any | None = None, change: bool = False, **kwargs: Any):
        form = super().get_form(request, obj=obj, change=change, **kwargs)
        if "username" in form.base_fields:
            form.base_fields["username"].required = False
        return form
