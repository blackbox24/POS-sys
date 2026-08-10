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
                "price_yearly": 290.00,
                "sort_order": 1,
                "description": "Perfect for small businesses just getting started.",
                "features": {
                    "registers": 1,
                    "analytics": "basic",
                    "support": "email",
                    "max_products": 1000,
                },
            },
            {
                "tier_name": "professional",
                "display_name": "Professional",
                "price_monthly": 79.00,
                "price_yearly": 790.00,
                "sort_order": 2,
                "description": "For growing businesses that need more power.",
                "features": {
                    "registers": 3,
                    "analytics": "advanced",
                    "support": "priority",
                    "max_products": "unlimited",
                    "inventory_management": True,
                    "excel_export": True,
                },
            },
            {
                "tier_name": "enterprise",
                "display_name": "Enterprise",
                "price_monthly": 0.00,  # Custom
                "price_yearly": None,
                "sort_order": 3,
                "description": "For large-scale operations with specific needs.",
                "features": {
                    "registers": "unlimited",
                    "analytics": "custom",
                    "support": "dedicated",
                    "max_products": "unlimited",
                    "multi_location": True,
                    "custom_integrations": True,
                },
            },
        ]

        for tier_data in tiers:
            tier, created = TierConfig.objects.get_or_create(
                tier_name=tier_data["tier_name"],
                defaults={
                    "display_name": tier_data["display_name"],
                    "price_monthly": tier_data["price_monthly"],
                    "price_yearly": tier_data["price_yearly"],
                    "sort_order": tier_data["sort_order"],
                    "description": tier_data["description"],
                    "features": tier_data["features"],
                },
            )
            if created:
                self.stdout.write(self.style.SUCCESS(f"Created tier: {tier.display_name}"))
            else:
                self.stdout.write(self.style.WARNING(f"Tier already exists: {tier.display_name}"))
