from typing import Any, cast

from django.core.management.base import BaseCommand

from apps.billings.models import TierConfig


class Command(BaseCommand):
    help = "Seeds the database with updated subscription tiers and realistic commercial pricing"

    def handle(self, *args, **options):
        tiers = [
            {
                "tier_name": "basic",
                "display_name": "Starter POS",
                "price_monthly": 400.00,
                "price_yearly": 4000.00,  # 2 months free discount
                "sort_order": 1,
                "description": "Essential POS and stock management built for single-till retail stores.",
                "features": {
                    "users": 1,
                    "registers": 1,
                    "max_products": 1000,
                    "inventory_management": True,
                    "sales": True,
                    "low_stock_alerts": True,
                    "basic_reports": True,
                    "analytics": "basic",
                    # Gated on Starter
                    "pdf_invoices": False,
                    "credit_sales": False,
                    "excel_export": False,
                    "advanced_finance": False,
                    "multi_location": False,
                    "support": "Email (48h)",
                },
            },
            {
                "tier_name": "professional",
                "display_name": "Professional",
                "price_monthly": 850.00,
                "price_yearly": 8500.00,
                "sort_order": 2,
                "description": "Powerful POS with multi-cashier seats, PDF invoicing, credit sales, and Excel exports.",
                "features": {
                    "users": 5,
                    "registers": 5,
                    "max_products": "unlimited",
                    "inventory_management": True,
                    "sales": True,
                    "low_stock_alerts": True,
                    "basic_reports": True,
                    "analytics": "advanced",
                    # Unlocked on Pro
                    "pdf_invoices": True,
                    "credit_sales": True,
                    "excel_export": True,
                    # Gated on Pro
                    "advanced_finance": False,
                    "multi_location": False,
                    "support": "Priority Email & Chat (24h)",
                },
            },
            {
                "tier_name": "enterprise",
                "display_name": "Enterprise",
                "price_monthly": 1800.00,
                "price_yearly": 18000.00,
                "sort_order": 3,
                "description": "Full commercial ERP suite with multi-department budgeting, CapEx workflows, and asset registers.",
                "features": {
                    "users": 9999,
                    "registers": "unlimited",
                    "max_products": "unlimited",
                    "inventory_management": True,
                    "sales": True,
                    "low_stock_alerts": True,
                    "basic_reports": True,
                    "analytics": "custom",
                    "pdf_invoices": True,
                    "credit_sales": True,
                    "excel_export": True,
                    "advanced_finance": True,
                    "multi_location": True,
                    "custom_integrations": True,
                    "support": "Dedicated 24/7 Phone & MoMo Support",
                },
            },
        ]

        for tier_data in tiers:
            tier, created = TierConfig.objects.update_or_create(
                tier_name=tier_data["tier_name"],
                defaults=cast(
                    "dict[str, Any]",
                    {
                        "display_name": tier_data["display_name"],
                        "price_monthly": tier_data["price_monthly"],
                        "price_yearly": tier_data["price_yearly"],
                        "sort_order": tier_data["sort_order"],
                        "description": tier_data["description"],
                        "features": tier_data["features"],
                        "is_active": True,
                    },
                ),
            )

            status = "Created" if created else "Updated"
            self.stdout.write(self.style.SUCCESS(f"{status} tier: {tier.display_name} (GHS {tier.price_monthly}/mo)"))
