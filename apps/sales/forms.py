from typing import cast

from django import forms

from apps.inventory.models import Product

from .models import Sale, SaleItem


class SaleForm(forms.ModelForm):
    customer_name = forms.CharField(
        max_length=200,
        label="Customer full name",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Full name"}),
    )
    customer_email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "name@example.com"}))
    customer_phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Phone number"}))
    paid_amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        initial=0.00,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "0.00", "min": "0", "step": "0.01", "inputmode": "decimal"}),
    )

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


class ProductSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        product = getattr(value, "instance", None)
        if product is not None:
            option["attrs"]["data-price"] = str(product.current_selling_price)
            option["attrs"]["data-stock"] = str(product.stock_quantity)
        return option


class SaleItemForm(forms.ModelForm):
    class Meta:
        model = SaleItem
        fields = ["product", "quantity"]
        widgets = {
            "product": ProductSelect(attrs={"class": "form-select", "aria-required": "true"}),
            "quantity": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "1",
                    "min": "1",
                    "step": "1",
                    "inputmode": "numeric",
                    "aria-required": "true",
                }
            ),
        }

    def __init__(self, *args, store=None, **kwargs):
        super().__init__(*args, **kwargs)
        if store is not None:
            cast("forms.ModelChoiceField[Product]", self.fields["product"]).queryset = Product.objects.filter(store=store).order_by("name")


SaleItemFormSet = forms.inlineformset_factory(
    Sale,
    SaleItem,
    form=SaleItemForm,
    extra=0,
    min_num=1,
    can_delete=True,
    validate_min=True,
)
