from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse

from apps.billings.models import Subscription, TierConfig
from apps.users.models import Store

User = get_user_model()


class UserManagementTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 Street", phone="1234567890")
        self.admin = User.objects.create_user(email="admin@test.com", password="password", store=self.store, first_name="Admin", last_name="User")

        # Create subscription
        self.tier = TierConfig.objects.create(tier_name="basic", display_name="Basic")
        Subscription.objects.create(store=self.store, tier=self.tier, status="active", current_period_start="2026-01-01", current_period_end="2026-12-31")

        # Add permissions
        add_perm = Permission.objects.get(codename="add_customuser")
        change_perm = Permission.objects.get(codename="change_customuser")
        view_perm = Permission.objects.get(codename="view_customuser")
        self.admin.user_permissions.add(add_perm, change_perm, view_perm)

        self.client = Client()
        # Force login to bypass AxesBackend issue in tests
        self.client.force_login(self.admin)

    def test_add_user_valid(self):
        url = reverse("users:add_user")
        data = {"first_name": "New", "last_name": "User", "email": "new@test.com", "phone_number": "1111111111", "role": "cashier", "is_active": True, "password": "password123"}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(email="new@test.com").exists())

    def test_add_user_invalid(self):
        url = reverse("users:add_user")
        # Missing required fields
        data = {"email": "invalid"}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertIn("form", response.context)
        self.assertTrue(response.context["form"].errors)

    def test_edit_user_valid(self):
        user_to_edit = User.objects.create_user(email="edit@test.com", password="password", store=self.store, first_name="Old", last_name="Name")
        url = reverse("users:edit_user", kwargs={"pk": user_to_edit.pk})
        data = {"first_name": "New", "last_name": "Name", "email": "edit@test.com", "role": "manager", "is_active": True}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302)
        user_to_edit.refresh_from_db()
        self.assertEqual(user_to_edit.first_name, "New")

    def test_edit_user_invalid_data(self):
        user_to_edit = User.objects.create_user(email="edit2@test.com", password="password", store=self.store)
        url = reverse("users:edit_user", kwargs={"pk": user_to_edit.pk})
        # Invalid email
        data = {"first_name": "New", "last_name": "Name", "email": "invalid-email", "role": "manager", "is_active": True}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
