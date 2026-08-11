from django.db import models

from apps.inventory.models import Product
from apps.users.models import CustomUser, Store


class Customer(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="customers")
    name = models.CharField(max_length=200)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Sale(models.Model):
    PAYMENT_METHOD_CHOICES = (
        ("cash", "Cash"),
        ("card", "Card"),
        ("mobile", "Mobile Money"),
        ("credit", "Credit"),
    )

    STATUS_CHOICES = (
        ("paid", "Paid"),
        ("partially_paid", "Partially Paid"),
        ("on_credit", "On Credit"),
    )

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="sales")
    cashier = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="sales")
    
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    balance_due = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="paid")
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        permissions = [
            ("export_sale", "Can export sale"),
        ]

    def __str__(self):
        return f"Sale {self.id} - {self.total_amount} ({self.status})"


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"
