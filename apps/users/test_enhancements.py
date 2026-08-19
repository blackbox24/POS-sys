from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse

from apps.billings.models import Subscription, TierConfig
from apps.users.models import Store

User = get_user_model()


class UserEnhancementsTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 Street", phone="1234567890")
        self.admin = User.objects.create_user(email="admin@test.com", password="password", store=self.store, first_name="Admin", last_name="User")

        # Create subscription
        self.tier = TierConfig.objects.create(tier_name="basic", display_name="Basic", features={"users": 10})
        Subscription.objects.create(store=self.store, tier=self.tier, status="active", current_period_start="2026-01-01", current_period_end="2026-12-31")

        # Add permissions
        add_perm = Permission.objects.get(codename="add_customuser")
        change_perm = Permission.objects.get(codename="change_customuser")
        reset_perm = Permission.objects.get(codename="reset_password_customuser")
        toggle_perm = Permission.objects.get(codename="toggle_activity_customuser")
        self.admin.user_permissions.add(add_perm, change_perm, reset_perm, toggle_perm)

        self.client = Client()
        self.client.force_login(self.admin)

    @patch("apps.users.views.send_welcome_email")
    def test_add_user_generates_password_and_sends_email(self, mock_send_email):
        url = reverse("users:add_user")
        data = {"first_name": "New", "last_name": "User", "email": "new@test.com", "phone_number": "1111111111", "role": "cashier", "is_active": True}

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email="new@test.com")

        # Verify email was sent
        mock_send_email.assert_called_once()
        args, _ = mock_send_email.call_args
        self.assertEqual(args[0], user)
        self.assertIsNotNone(args[1])  # Password

    def test_edit_user_hides_password(self):
        user_to_edit = User.objects.create_user(email="edit@test.com", password="password", store=self.store)
        url = reverse("users:edit_user", kwargs={"pk": user_to_edit.pk})

        response = self.client.get(url)
        form = response.context["form"]
        from django import forms

        self.assertIsInstance(form.fields["password"].widget, forms.HiddenInput)

    @patch("apps.users.views.send_password_reset_email")
    def test_reset_password_success(self, mock_send_email):
        user_to_reset = User.objects.create_user(email="reset@test.com", password="oldpassword", store=self.store)
        url = reverse("users:reset_password", kwargs={"pk": user_to_reset.pk})

        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)

        user_to_reset.refresh_from_db()
        self.assertFalse(user_to_reset.check_password("oldpassword"))

        mock_send_email.assert_called_once()

    def test_toggle_activity_success(self):
        user_to_toggle = User.objects.create_user(email="toggle@test.com", password="password", store=self.store, is_active=True)
        url = reverse("users:toggle_activity", kwargs={"pk": user_to_toggle.pk})

        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        user_to_toggle.refresh_from_db()
        self.assertFalse(user_to_toggle.is_active)

        response = self.client.post(url)
        user_to_toggle.refresh_from_db()
        self.assertTrue(user_to_toggle.is_active)
