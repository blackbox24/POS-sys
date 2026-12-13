from typing import cast

from django import forms

from apps.finance.models import SpendRequest

from .models import Category, Product, Purchase, PurchaseItem


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "category", "sku", "barcode", "current_selling_price", "reorder_level"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Enter product name"}),
            "category": forms.Select(attrs={"class": "form-select product-category-select"}),
            "sku": forms.TextInput(attrs={"class": "form-control", "readonly": "readonly", "placeholder": "Auto-generated"}),
            "barcode": forms.TextInput(attrs={"class": "form-control", "placeholder": "Scan or enter barcode"}),
            "current_selling_price": forms.NumberInput(attrs={"class": "form-control", "placeholder": "0.00"}),
            "reorder_level": forms.NumberInput(attrs={"class": "form-control", "placeholder": "e.g., 10"}),
        }
        labels = {
            "name": "Product Name",
            "category": "Category",
            "sku": "SKU",
            "barcode": "Barcode",
            "current_selling_price": "Selling Price",
            "reorder_level": "Reorder Level",
        }
        help_texts = {
            "name": "The display name of the product.",
            "sku": "Auto-generated upon saving.",
            "barcode": "Optional: Scan or enter product barcode.",
            "current_selling_price": "The price at which the product is sold.",
            "reorder_level": "Threshold quantity to trigger restocking alert.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cast("forms.ModelChoiceField[Category]", self.fields["category"]).queryset = Category.objects.order_by("name")


class PurchaseForm(forms.ModelForm):
    spend_request = forms.ModelChoiceField(
        queryset=SpendRequest.objects.none(),
        required=False,
        label="Approved spending request",
        widget=forms.Select(attrs={"class": "form-select"}),
        help_text="Select an approved inventory request when this purchase needs approval.",
    )

    class Meta:
        model = Purchase
        fields = ["supplier_name", "budget"]
        widgets = {
            "supplier_name": forms.TextInput(attrs={"class": "form-control"}),
            "budget": forms.Select(attrs={"class": "form-select"}),
        }
        labels = {
            "supplier_name": "Supplier Name",
            "budget": "Funding Budget",
        }
        help_texts = {
            "supplier_name": "Enter the name of the supplier providing these goods.",
            "budget": "Select the budget to fund this purchase.",
        }

    def __init__(self, *args, **kwargs):
        has_advanced_finance = kwargs.pop("has_advanced_finance", False)
        super().__init__(*args, **kwargs)
        if not has_advanced_finance:
            self.fields["budget"].required = False
            self.fields["budget"].widget = forms.HiddenInput()
            del self.fields["spend_request"]
        else:
            self.fields["budget"].required = False


class PurchaseItemForm(forms.ModelForm):
    class Meta:
        model = PurchaseItem
        fields = ["product", "quantity", "cost_price"]
        widgets = {
            "product": forms.Select(attrs={"class": "form-select purchase-product-select"}),
            "quantity": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Enter quantity", "min": 1}),
            "cost_price": forms.NumberInput(attrs={"class": "form-control", "placeholder": "0.00", "min": 0, "step": "0.01"}),
        }
        labels = {
            "product": "Product",
            "quantity": "Quantity received",
            "cost_price": "Unit cost",
        }
        help_texts = {
            "product": "Choose a product from your inventory.",
            "quantity": "Number of units added to stock.",
            "cost_price": "Purchase cost per unit, in GHS.",
        }

    def __init__(self, *args, **kwargs):
        store = kwargs.pop("store", None)
        super().__init__(*args, **kwargs)
        product_queryset = Product.objects.none() if store is None else Product.objects.filter(store=store)
        cast("forms.ModelChoiceField[Product]", self.fields["product"]).queryset = product_queryset.order_by("name")

    def clean_quantity(self):
        quantity = self.cleaned_data["quantity"]
        if quantity < 1:
            raise forms.ValidationError("Enter at least one unit.")
        return quantity

    def clean_cost_price(self):
        cost_price = self.cleaned_data["cost_price"]
        if cost_price < 0:
            raise forms.ValidationError("Unit cost cannot be negative.")
        return cost_price


PurchaseItemFormSet = forms.inlineformset_factory(
    Purchase,
    PurchaseItem,
    form=PurchaseItemForm,
    extra=0,
    can_delete=True,
    min_num=1,
    validate_min=True,
)
