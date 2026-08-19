from django import forms

from .models import Sale, SaleItem


class SaleForm(forms.ModelForm):
    customer_name = forms.CharField(max_length=200, required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Customer Name"}))
    customer_email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Customer Email"}))
    customer_phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Customer Phone"}))
    paid_amount = forms.DecimalField(max_digits=10, decimal_places=2, initial=0.00, widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "Amount Paid"}))

    class Meta:
        model = Sale
        fields = ["payment_method", "paid_amount"]
        widgets = {
            "payment_method": forms.Select(attrs={"class": "form-select"}),
        }
        labels = {
            "payment_method": "Payment Method",
        }
        help_texts = {
            "payment_method": "Choose the method of payment.",
        }


SaleItemFormSet = forms.inlineformset_factory(  # type: ignore
    Sale,
    SaleItem,
    fields=["product", "quantity"],
    extra=1,
    can_delete=True,
    widgets={
        "product": forms.Select(attrs={"class": "form-select"}),
        "quantity": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Enter quantity"}),
    },
    labels={
        "product": "Product",
        "quantity": "Quantity",
    },
    help_texts={
        "product": "Select the product being sold.",
        "quantity": "The quantity of the product to sell.",
    },
)
