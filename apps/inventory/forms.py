from django import forms

from .models import Product, Purchase, PurchaseItem


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "category", "sku", "barcode", "current_selling_price", "reorder_level"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Enter product name"}),
            "category": forms.Select(attrs={"class": "form-select"}),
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


class PurchaseForm(forms.ModelForm):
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
        else:
            self.fields["budget"].required = True



PurchaseItemFormSet = forms.inlineformset_factory(  # type: ignore
    Purchase,
    PurchaseItem,
    fields=["product", "quantity", "cost_price"],
    extra=1,
    can_delete=False,
    widgets={
        "product": forms.Select(attrs={"class": "form-select"}),
        "quantity": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Enter quantity"}),
        "cost_price": forms.NumberInput(attrs={"class": "form-control", "placeholder": "0.00"}),
    },
    labels={
        "product": "Product",
        "quantity": "Quantity",
        "cost_price": "Cost Price",
    },
    help_texts={
        "product": "Select the item being purchased.",
        "quantity": "The number of units purchased.",
        "cost_price": "Enter the cost price per unit",
    },
)
