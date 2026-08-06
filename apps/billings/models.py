# apps/billing/models.py

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from utils.tier_enum import TIER


class TierConfig(models.Model):
    """
    Defines the available subscription plans and their limits/features.
    """

    tier_name = models.CharField(
        max_length=20,
        choices=TIER,
        unique=True,
        help_text="Internal code used for permissions (basic, developer, pro)",
    )
    display_name = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    currency = models.CharField(max_length=3, default="GHS")

    # Pricing
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Monthly price in GHS")
    price_yearly = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Yearly price in GHS (optional)",
    )

    # Limits
    max_file_size_mb = models.PositiveIntegerField(default=10, help_text="Maximum upload size in MB")
    max_datasets = models.PositiveIntegerField(default=3, help_text="Maximum number of datasets. 0 means unlimited")
    max_storage_mb = models.PositiveIntegerField(null=True, blank=True, help_text="Total storage limit in MB. Null means unlimited")

    features = models.JSONField(
        default=dict,
        blank=True,
        help_text="""
        Example:
        {
            "correlation": true,
            "pdf_export": true,
            "dask": true,
            "priority_support": false,
            "advanced_analytics": true
        }
        """,
    )

    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order"]
        verbose_name = "Tier / Plan"
        verbose_name_plural = "Tiers / Plans"

    def __str__(self):
        return self.display_name


class Payment(models.Model):
    """
    Records every payment attempt (Paystack, USSD, or Manual).
    """

    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("success", "Success"),
        ("failed", "Failed"),
        ("manual_review", "Manual Review"),
    )

    METHOD_CHOICES = (
        ("paystack", "Paystack"),
        ("ussd", "USSD"),
        ("manual", "Manual"),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payments")
    tier = models.ForeignKey(TierConfig, on_delete=models.PROTECT, related_name="payments")
    currency = models.CharField(max_length=3, default="GHS")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")

    # Paystack specific
    paystack_reference = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        unique=True,
    )

    # Manual payment
    proof_of_payment = models.FileField(
        upload_to="payment_proofs/%Y/%m/",
        blank=True,
        null=True,
        help_text="Screenshot or receipt uploaded by the user",
    )
    admin_note = models.TextField(blank=True, help_text="Internal note from admin during review")

    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Payment"
        verbose_name_plural = "Payments"
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self):
        return f"{self.user.email} | {self.tier.tier_name} | {self.status} | {self.amount}"

    def mark_as_success(self) -> None:
        """Helper to mark payment as successful"""
        self.status = "success"
        self.paid_at = timezone.now()
        self.save(update_fields=["status", "paid_at"])


class Subscription(models.Model):
    """
    Represents the user's currently active subscription.
    """

    STATUS_CHOICES = (
        ("active", "Active"),
        ("expired", "Expired"),
        ("canceled", "Canceled"),
        ("trialing", "Trialing"),
    )

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscription")
    tier = models.ForeignKey(TierConfig, on_delete=models.PROTECT, related_name="subscriptions")

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")

    current_period_start = models.DateTimeField()
    current_period_end = models.DateTimeField()

    # Optional: link to the payment that activated this subscription
    activated_by_payment = models.ForeignKey(
        Payment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activated_subscriptions",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Subscription"
        verbose_name_plural = "Subscriptions"

    def __str__(self):
        return f"{self.user.email} → {self.tier.display_name} ({self.status})"

    @property
    def is_active(self) -> bool:
        return self.status == "active" and self.current_period_end >= timezone.now()

    def activate(self, days: int = 30, payment: Payment | None = None):
        """Activate or extend the subscription"""
        now = timezone.now()
        self.status = "active"
        self.current_period_start = now
        self.current_period_end = now + timedelta(days=days)
        if payment:
            self.activated_by_payment = payment
            self.tier = payment.tier
        self.save()

        # Keep user.tier in sync
        self.user.tier = self.tier.tier_name
        self.user.save(update_fields=["tier"])
