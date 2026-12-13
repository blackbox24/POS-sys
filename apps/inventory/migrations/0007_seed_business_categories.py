from django.db import migrations

CATEGORY_NAMES = [
    "Agriculture & Farming",
    "Arts & Crafts",
    "Automotive",
    "Baby & Childcare",
    "Books",
    "Building & Construction",
    "Cleaning & Janitorial",
    "Clothing",
    "Computers & IT",
    "Digital Products & Software",
    "Education & Training",
    "Electronics",
    "Energy & Utilities",
    "Events & Entertainment",
    "Food Service & Catering",
    "Furniture",
    "Garden & Outdoor",
    "Gifts & Seasonal",
    "Groceries",
    "Hardware & Tools",
    "Health & Beauty",
    "Health & Medical",
    "Home & Kitchen",
    "Hospitality & Travel",
    "Industrial & Manufacturing",
    "Jewelry & Accessories",
    "Logistics & Shipping",
    "Medical Equipment",
    "Other",
    "Packaging & Labels",
    "Pet Supplies",
    "Pharmaceuticals",
    "Professional Services",
    "Raw Materials",
    "Safety & Protective Equipment",
    "Services",
    "Stationery",
    "Telecommunications",
    "Toys & Games",
    "Vehicle Parts & Accessories",
    "Wholesale & Distribution",
]


def create_business_categories(apps, schema_editor):
    category_model = apps.get_model("inventory", "Category")
    for name in CATEGORY_NAMES:
        category_model.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0006_purchase_budget"),
    ]

    operations = [
        migrations.RunPython(create_business_categories, migrations.RunPython.noop),
    ]
