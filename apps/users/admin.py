from typing import Any

from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm
from django.core.mail import EmailMultiAlternatives
from django.utils.crypto import get_random_string
from django.http import HttpRequest
from django.template.loader import render_to_string
from django.utils.translation import gettext_lazy as _

from apps.billings.models import Subscription
from apps.users.views import _sync_user_group

from .models import CustomUser, Profile, Store


class CustomUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ("email",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Make password fields not required so we can auto-generate them
        for field in self.fields:
            if field.startswith("password"):
                self.fields[field].required = False
                self.fields[field].widget = forms.HiddenInput()

    def save(self, commit=True):
        user = super().save(commit=False)
        # Generate and set password here, BEFORE it's saved
        password = get_random_string(length=8)
        user.set_password(password)
        # Store it on the object temporarily to access it in save_model
        user._temp_password = password
        
        if commit:
            user.save()
        return user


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


@admin.register(CustomUser)
class CustomUserAdmin(BaseUserAdmin):
    add_form = CustomUserCreationForm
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
                    "is_active",
                    "is_staff",
                ),
            },
        ),
    )

    def save_model(self, request: HttpRequest, obj: CustomUser, form: Any, change: bool):
        # Save the object first to ensure it's in the DB
        super().save_model(request, obj, form, change)
        
        # Sync groups based on role - NOW IT HAS AN ID
        _sync_user_group(obj)
        
        if not change and hasattr(obj, "_temp_password"):
            password = obj._temp_password
            
            # Context for the welcome template
            context = {
                "site_name": "POS System",
                "username": obj.display_name,
                "email": obj.email,
                "temporary_password": password,
                "login_url": request.build_absolute_uri(settings.LOGIN_URL),
                "support_email": settings.DEFAULT_FROM_EMAIL,
            }
            
            # Render HTML and Text content
            html_content = render_to_string("account/welcome_user.html", context)
            text_content = render_to_string("account/welcome_user.txt", context)
            
            # Send HTML email
            subject = "Welcome to POS System - Your Account Credentials"
            email = EmailMultiAlternatives(
                subject,
                text_content,
                settings.DEFAULT_FROM_EMAIL,
                [obj.email]
            )
            email.attach_alternative(html_content, "text/html")
            email.send()

    def get_form(self, request: HttpRequest, obj: Any | None = None, change: bool = False, **kwargs: Any):
        form = super().get_form(request, obj=obj, change=change, **kwargs)
        if "username" in form.base_fields:
            form.base_fields["username"].required = False
        return form
