from __future__ import annotations

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.translation import gettext_lazy as _


class Store(models.Model):
    name = models.CharField(max_length=100, null=False, unique=True)
    address = models.CharField(max_length=100, null=False)
    phone = models.CharField(max_length=13, null=False, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Store: {self.name}"


class CustomUserManager(BaseUserManager["CustomUser"]):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set")

        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


class CustomUser(AbstractUser):
    ROLES = (("admin", "ADMIN"), ("manager", "MANAGER"), ("cashier", "CASHIER"))

    username = None  # type: ignore[assignment]

    email = models.EmailField(
        _("email address"),
        unique=True,
        help_text=_("Required. Used for login."),
    )

    middle_name = models.CharField(
        _("middle name"),
        max_length=150,
        blank=True,
        null=True,
        help_text=_("Optional"),
    )

    store = models.ForeignKey(Store, on_delete=models.SET_NULL, null=True)

    role = models.CharField(max_length=7, choices=ROLES, default="admin")

    phone_number = models.CharField(max_length=20, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]  # noqa: RUF012

    objects = CustomUserManager()  # type: ignore[misc,assignment]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["-date_joined"]  # noqa: RUF012
        permissions = [
            ("reset_password_customuser", "Can reset user password"),
            ("toggle_activity_customuser", "Can toggle user activeness"),
        ]

    def __str__(self) -> str:
        return self.email

    def get_full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        full_name = " ".join(part for part in parts if part)
        return full_name.strip() or self.email

    @property
    def display_name(self) -> str:
        return self.get_full_name() or self.email


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    address = models.CharField(max_length=255, blank=True)
    country = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    zip_code = models.CharField(max_length=20, blank=True)
    dob = models.DateField(blank=True, null=True)

    def __str__(self):
        return f"{self.user.email} Profile"
