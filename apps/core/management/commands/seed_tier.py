from django.core.management.base import BaseCommand

from apps.billings.models import TierConfig


class Command(BaseCommand):
    help = "Seeds the database with subscription tiers"

    def handle(self, *args, **options):
        tiers = [
            {
                "tier_name": "basic",
                "display_name": "Starter",
                "price_monthly": 29.00,
                "price_yearly": 290.00,  # ~2 months free
                "sort_order": 1,
                "description": "Perfect for small businesses that need a simple POS and inventory system.",
                "features": {
                    # Core POS + Inventory
                    "registers": 1,
                    "max_products": 1000,
                    "inventory_management": True,
                    "sales": True,
                    "basic_reports": True,
                    # Locked
                    "analytics": "basic",
                    "excel_export": False,
                    "multi_location": False,
                    "advanced_finance": False,  # Departments, Budgets, CapEx, etc.
                    "support": "email",
                },
            },
            {
                "tier_name": "professional",
                "display_name": "Professional",
                "price_monthly": 79.00,
                "price_yearly": 790.00,
                "sort_order": 2,
                "description": "For growing businesses that need more power and better insights.",
                "features": {
                    # Everything from Starter +
                    "registers": 3,
                    "max_products": "unlimited",
                    "inventory_management": True,
                    "sales": True,
                    "basic_reports": True,
                    "analytics": "advanced",
                    "excel_export": True,
                    "multi_location": False,
                    "advanced_finance": False,  # Still locked
                    "support": "priority",
                },
            },
            {
                "tier_name": "enterprise",
                "display_name": "Enterprise",
                "price_monthly": 100.0,  # Custom pricing
                "price_yearly": 1000.0,
                "sort_order": 3,
                "description": "For multi-location businesses that need full financial control and custom needs.",
                "features": {
                    "registers": "unlimited",
                    "max_products": "unlimited",
                    "inventory_management": True,
                    "sales": True,
                    "basic_reports": True,
                    "analytics": "custom",
                    "excel_export": True,
                    "multi_location": True,
                    "advanced_finance": True,  # ← Unlocks Departments, Budgets, Capital Projects, Assets, Expenses
                    "custom_integrations": True,
                    "support": "dedicated",
                },
            },
        ]
        from typing import Any, cast

        for tier_data in tiers:
            tier, created = TierConfig.objects.get_or_create(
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
                    },
                ),
            )

            if created:
                self.stdout.write(self.style.SUCCESS(f"Created tier: {tier.display_name}"))
            else:
                self.stdout.write(self.style.WARNING(f"Tier already exists: {tier.display_name}"))
