# management/commands/setup_initial_data.py
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.billings.models import Payment, Subscription, TierConfig
from apps.inventory.models import Category
from apps.users.models import Store

User = get_user_model()

# Fixed typos and proper codenames
STORES = [
    {"name": "store_1", "address": "Kasoa", "phone": "+233209117002"},
    {"name": "store_2", "address": "Kasoa", "phone": "+233209117001"},
]
CATEGORIES = [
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

GROUP_PERMISSIONS = {
    "customuser": {
        "view": ["admin", "manager"],
        "add": [
            "admin",
        ],
        "change": ["admin"],
        "reset_password": ["admin"],
        "toggle_activity": ["admin"],
    },
    "customer": {
        "view": ["admin", "manager"],
        "add": [
            "admin",
        ],
        "change": ["admin"],
    },
    "store": {
        "view": ["admin", "manager"],
        "add": ["admin"],
        "change": ["admin", "manager"],
    },
    "subscription": {
        "view": ["cashier", "manager", "admin"],
        "change": [
            "admin",
        ],
    },
    "payment": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
    },
    "sale": {
        "view": ["manager", "cashier", "admin"],
        "add": ["manager", "admin", "cashier"],
        "export": ["admin", "manager"],
        "change": ["admin", "cashier", "manager"],
    },
    "saleitem": {
        "view": ["manager", "cashier", "admin"],
        "add": ["manager", "admin", "cashier"],
    },
    "product": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
        "change": ["manager", "admin"],
    },
    "purchase": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
    },
    "purchaseitem": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
    },
    "department": {
        "view": ["manager", "admin"],
        "add": ["admin"],
        "change": ["admin"],
    },
    "budget": {
        "view": ["manager", "admin"],
        "add": ["admin"],
        "change": ["admin"],
    },
    "vendor": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
        "change": ["manager", "admin"],
    },
    "capitalproject": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
        "change": ["manager", "admin"],
        "approve": ["admin"],
        "deny": ["admin"],
    },
    "asset": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
        "change": ["manager", "admin"],
    },
    "expense": {
        "view": ["manager", "admin"],
        "add": ["manager", "admin"],
        "change": ["manager", "admin"],
    },
}


class Command(BaseCommand):
    help = "Setup: Groups, Permissions, Superuser, Stores & Sample Data"

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--skip-users",
            action="store_true",
            help="Skip creating test users (useful in production)",
        )

    def handle(self, *args, **options):
        self.stdout.write("Starting initial setup...")

        with transaction.atomic():
            # 1. Create Groups
            groups = self.create_groups()

            # 2. Assign Model Permissions
            self.assign_model_permissions(groups)

            # 3. Create Global Categories
            self.create_categories()

            # 4. Create Superuser & Test Users (skip in prod if needed)
            if not options["skip_users"]:
                for store_data in STORES:
                    self.create_stores(store_data)
                self.create_users(groups)

            # 5. Give seeded stores a usable plan so POS/inventory are not gated
            self.create_subscriptions()

        self.stdout.write(self.style.SUCCESS("Initial setup completed successfully!"))

    def create_stores(self, store_data):
        store = Store.objects.filter(name=store_data["name"]).first()
        if not store:
            store = Store.objects.filter(phone=store_data["phone"]).first()

        if store:
            self.stdout.write(self.style.WARNING(f"Store '{store_data['name']}' (or store with phone '{store_data['phone']}') already exists as '{store.name}'."))
        else:
            store = Store.objects.create(name=store_data["name"], address=store_data["address"], phone=store_data["phone"])
            self.stdout.write(self.style.SUCCESS(f"Store '{store.name}' successfully created."))
        return store

    def create_categories(self):
        for cat_name in CATEGORIES:
            Category.objects.get_or_create(name=cat_name)
        self.stdout.write(self.style.SUCCESS("Global categories created."))

    def create_groups(self):
        group_names = ["admin", "cashier", "manager"]
        groups = {}
        for name in group_names:
            group, created = Group.objects.get_or_create(name=name)
            status = "created" if created else "already exists"
            self.stdout.write(f"Group '{name}' {status}")
            groups[name] = group
        return groups

    def assign_model_permissions(self, groups) -> None:
        for model_name, actions in GROUP_PERMISSIONS.items():
            app_label = self.get_app_label(model_name)
            for action, group_list in actions.items():
                codename = f"{action}_{model_name}"
                try:
                    perm = Permission.objects.get(codename=codename, content_type__app_label=app_label)
                    for group_name in group_list:
                        if group_name in groups:
                            groups[group_name].permissions.add(perm)
                            self.stdout.write(self.style.SUCCESS(f"OK {codename} -> {group_name}"))
                except Permission.DoesNotExist:
                    self.stdout.write(self.style.ERROR(f"Permission {app_label}.{codename} does not exist!"))

    def get_app_label(self, model_name):
        mapping = {
            "store": "users",
            "customuser": "users",
            "payment": "billings",
            "subscription": "billings",
            "product": "inventory",
            "purchase": "inventory",
            "purchaseitem": "inventory",
            "sale": "sales",
            "saleitem": "sales",
            "customer": "sales",
            "department": "finance",
            "budget": "finance",
            "vendor": "finance",
            "capitalproject": "finance",
            "asset": "finance",
            "expense": "finance",
        }
        return mapping.get(model_name, "users")

    def create_users(self, groups):
        users_data: list[dict] = [
            {
                "email": "hp@mail.com",
                "password": "admin123",
                "group": "admin",
                "staff": True,
                "super": True,
            },
            {"email": "nelsondecardikwame24th@gmail.com", "password": "admin123", "group": "admin", "store": "store_1"},
            {"email": "cashier@mail.com", "password": "cashier123", "group": "cashier", "store": "store_1"},
            {"email": "manager@mail.com", "password": "manager123", "group": "manager", "store": "store_1"},
            {"email": "admin2@mail.com", "password": "admin123", "group": "admin", "store": "store_2"},
        ]

        for data in users_data:
            store = Store.objects.get(name=data["store"]) if data.get("store") is not None else None
            role = data["group"] if data["group"] in {"admin", "manager", "cashier"} else "admin"
            existing = User.objects.filter(email=data["email"]).first()
            if existing:
                if existing.role != role:
                    existing.role = role
                    existing.save(update_fields=["role"])
                    self.stdout.write(self.style.SUCCESS(f"Synced role for {data['email']} -> {role}"))
                else:
                    self.stdout.write(self.style.WARNING(f"User {data['email']} exists"))
                continue
            user = User.objects.create_user(  # pyright: ignore[reportAttributeAccessIssue]
                email=data["email"],
                password=data["password"],
                is_staff=data.get("staff", False),
                is_superuser=data.get("super", False),
                store=store,
                role=role,
            )
            user.groups.add(groups[data["group"]])
            self.stdout.write(self.style.SUCCESS(f"Created {data['email']} -> {data['group']}"))

    def create_subscriptions(self) -> None:
        store_tiers = {"store_1": "enterprise", "store_2": "professional"}

        for store_name, tier_name in store_tiers.items():
            store = Store.objects.filter(name=store_name).first()
            if not store:
                continue

            tier = TierConfig.objects.filter(tier_name=tier_name).first()
            if not tier:
                self.stdout.write(self.style.ERROR(f"Tier '{tier_name}' is missing. Run: python manage.py seed_tier"))
                continue

            subscription = Subscription.objects.filter(store=store).first()
            if subscription is None:
                payment = Payment.objects.create(
                    store=store,
                    tier=tier,
                    amount=tier.price_monthly,
                    method="manual",
                    status="pending",
                    currency=tier.currency,
                )
                payment.mark_as_success()
                subscription = Subscription.objects.create(store=store, tier=tier, status="pending_payment")
                subscription.activate(payment=payment, days=30)
                self.stdout.write(self.style.SUCCESS(f"Activated {tier.display_name} for {store.name}"))
                continue

            if not subscription.is_active:
                payment = Payment.objects.create(
                    store=store,
                    tier=tier,
                    amount=tier.price_monthly,
                    method="manual",
                    status="pending",
                    currency=tier.currency,
                )
                payment.mark_as_success()
                subscription.activate(payment=payment, days=30)
                self.stdout.write(self.style.SUCCESS(f"Reactivated {tier.display_name} for {store.name}"))
            else:
                self.stdout.write(self.style.WARNING(f"{store.name} already has an active {subscription.tier.display_name} plan"))
