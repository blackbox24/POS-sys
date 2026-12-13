# apps/billing/models.py

from datetime import timedelta

from django.db import models
from django.utils import timezone

from apps.users.models import Store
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

    features = models.JSONField(
        default=dict,
        blank=True,
        help_text="""
        Example:
        {
            "correlation": true,
            "excel_export": true,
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


class ManualPaymentDetails(models.Model):
    method_name = models.CharField(
        max_length=60,
        help_text="Payment method shown to customers, such as Bank transfer or Mobile Money.",
    )
    provider_name = models.CharField(
        max_length=120,
        help_text="Bank or mobile money provider.",
    )
    recipient_name = models.CharField(max_length=150)
    recipient_account = models.CharField(
        max_length=80,
        help_text="Bank account number or mobile money number.",
    )
    instructions = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Manual payment details"
        verbose_name_plural = "Manual payment details"

    def __str__(self):
        return f"{self.method_name} - {self.provider_name}"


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

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="payments")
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
            models.Index(fields=["store", "status"]),
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self):
        return f"{self.store.name} | {self.tier.tier_name} | {self.status} | {self.amount}"

    def mark_as_success(self) -> None:
        """Mark the payment as successful without resetting its confirmation time."""
        if self.status == "success" and self.paid_at:
            return

        self.status = "success"
        self.paid_at = timezone.now()
        self.save(update_fields=["status", "paid_at"])


class Subscription(models.Model):
    """
    Represents the user's currently active subscription.
    """

    STATUS_CHOICES = (
        ("pending_payment", "Pending Payment"),
        ("active", "Active"),
        ("expired", "Expired"),
        ("canceled", "Canceled"),
        ("trialing", "Trialing"),
    )

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="subscription")
    tier = models.ForeignKey(TierConfig, on_delete=models.PROTECT, related_name="tiers")
    scheduled_tier = models.ForeignKey(TierConfig, on_delete=models.SET_NULL, null=True, blank=True, related_name="scheduled_subscriptions")

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending_payment")

    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)

    @property
    def effective_tier(self):
        """Returns the tier currently in effect based on the cycle."""
        if self.scheduled_tier and self.current_period_end and timezone.now() > self.current_period_end:
            return self.scheduled_tier
        return self.tier

    def can_switch_to(self, new_tier):
        """
        Returns (True, None) if switch is allowed,
        or (False, "Reason") if it would violate limits.
        """
        # Seat limit check
        current_users_count = self.store.customuser_set.count()
        new_user_limit = new_tier.features.get("users", 3)

        if current_users_count > new_user_limit:
            return False, f"Downgrade blocked: You have {current_users_count} users, but the new plan limits you to {new_user_limit}."

        return True, None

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
        return f"{self.store.name} → {self.tier.display_name} ({self.status})"

    @property
    def is_active(self) -> bool:
        return self.status == "active" and self.current_period_end is not None and self.current_period_end >= timezone.now()

    def activate(self, payment: Payment, days: int = 30) -> None:
        """Activate the subscription from a confirmed payment."""
        if payment.store_id != self.store_id:
            raise ValueError("The payment must belong to the subscription's store.")
        if payment.status != "success" or payment.paid_at is None:
            raise ValueError("A successful, confirmed payment is required to activate a subscription.")

        self.status = "active"
        self.current_period_start = payment.paid_at
        self.current_period_end = payment.paid_at + timedelta(days=days)
        self.scheduled_tier = None
        self.activated_by_payment = payment
        self.tier = payment.tier
        self.save(
            update_fields=[
                "status",
                "current_period_start",
                "current_period_end",
                "scheduled_tier",
                "activated_by_payment",
                "tier",
                "updated_at",
            ]
        )
