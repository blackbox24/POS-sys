from django.db import models
from apps.users.models import Store

class Asset(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="assets")
    name = models.CharField(max_length=200)
    purchase_date = models.DateField()
    purchase_value = models.DecimalField(max_digits=12, decimal_places=2)
    current_value = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Expense(models.Model):
    EXPENSE_CATEGORIES = (('rent', 'Rent'), ('utility', 'Utility'), ('marketing', 'Marketing'), ('salary', 'Salary'), ('other', 'Other'))

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="expenses")
    category = models.CharField(max_length=20, choices=EXPENSE_CATEGORIES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField(auto_now_add=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return f"{self.category} - {self.amount}"

class CapitalTransaction(models.Model):
    TYPE_CHOICES = (('contribution', 'Owner Contribution'), ('withdrawal', 'Owner Withdrawal'), ('loan', 'Loan'))
    
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="capital_transactions")
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField(auto_now_add=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return f"{self.type} - {self.amount}"
