from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.billings.models import Subscription, TierConfig
from apps.users.models import CustomUser, Profile, Store

User = get_user_model()


class UserManagementTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 Street", phone="1234567890")
        self.admin = User.objects.create_user(email="admin@test.com", password="password", store=self.store, first_name="Admin", last_name="User")

        # Create subscription with proper features
        self.tier = TierConfig.objects.create(
            tier_name="basic",
            display_name="Basic",
            features={"users": 5},  # Allow 5 users for testing
        )
        Subscription.objects.create(store=self.store, tier=self.tier, status="active", current_period_start=timezone.now(), current_period_end=timezone.now() + timedelta(days=365))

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
        self.assertRedirects(response, reverse("users:detail_user", kwargs={"pk": user_to_edit.pk}))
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

    def test_team_member_directory_shows_an_empty_state_and_store_scoped_summary(self):
        response = self.client.get(reverse("users:index"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["member_count"], 0)
        self.assertContains(response, "No team members yet")
        self.assertNotContains(response, 'id="teamTable"')

        active_user = User.objects.create_user(email="active@test.com", password="password", store=self.store, first_name="Active", last_name="Member")
        inactive_user = User.objects.create_user(email="inactive@test.com", password="password", store=self.store, first_name="Inactive", last_name="Member", is_active=False)
        other_store = Store.objects.create(name="Another Store", address="456 Street", phone="2222222222")
        User.objects.create_user(email="other@test.com", password="password", store=other_store, first_name="Other", last_name="Store")

        response = self.client.get(reverse("users:index"))

        self.assertEqual(response.context["member_count"], 2)
        self.assertEqual(response.context["active_member_count"], 1)
        self.assertEqual(response.context["inactive_member_count"], 1)
        self.assertContains(response, active_user.email)
        self.assertContains(response, inactive_user.email)
        self.assertNotContains(response, "other@test.com")

    def test_team_member_details_are_store_scoped_and_show_account_information(self):
        member = User.objects.create_user(
            email="member@test.com",
            password="password",
            store=self.store,
            first_name="Taylor",
            middle_name="M",
            last_name="Member",
            phone_number="1112223333",
            role="manager",
        )

        response = self.client.get(reverse("users:detail_user", kwargs={"pk": member.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Taylor M Member")
        self.assertContains(response, "member@test.com")
        self.assertContains(response, "Manager")
        self.assertContains(response, "1112223333")
        self.assertContains(response, "Edit details")

        other_store = Store.objects.create(name="Another Store", address="456 Street", phone="2222222222")
        other_member = User.objects.create_user(email="other@test.com", password="password", store=other_store)
        response = self.client.get(reverse("users:detail_user", kwargs={"pk": other_member.pk}))
        self.assertEqual(response.status_code, 404)

    def test_add_and_edit_pages_explain_fields_and_hide_existing_password(self):
        add_response = self.client.get(reverse("users:add_user"))
        self.assertEqual(add_response.status_code, 200)
        self.assertContains(add_response, "Personal details")
        self.assertContains(add_response, "Contact and access")
        self.assertContains(add_response, "Welcome email")
        self.assertContains(add_response, "Optional")
        self.assertContains(add_response, 'id="generated-password"')
        self.assertContains(add_response, 'id="copy-generated-password"')
        self.assertContains(add_response, 'id="id_password" name="password" type="hidden"')
        self.assertNotContains(add_response, 'type="password" name="password"')

        member = User.objects.create_user(email="edit@test.com", password="password", store=self.store)
        edit_response = self.client.get(reverse("users:edit_user", kwargs={"pk": member.pk}))
        self.assertEqual(edit_response.status_code, 200)
        self.assertContains(edit_response, "Update this team member")
        self.assertContains(edit_response, 'type="hidden" name="password"')
        self.assertNotContains(edit_response, 'type="password" name="password"')

    def test_toggle_from_member_details_returns_to_details(self):
        toggle_permission = Permission.objects.get(codename="toggle_activity_customuser")
        self.admin.user_permissions.add(toggle_permission)
        member = User.objects.create_user(email="member@test.com", password="password", store=self.store, is_active=True)

        response = self.client.post(
            reverse("users:toggle_activity", kwargs={"pk": member.pk}),
            {"return_to_detail": "1"},
        )

        self.assertRedirects(response, reverse("users:detail_user", kwargs={"pk": member.pk}))
        member.refresh_from_db()
        self.assertFalse(member.is_active)


class ProfileTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 St", phone="12345678901")
        self.user = CustomUser.objects.create(email="test@test.com", store=self.store, phone_number="12345678901")
        self.user.set_password("password")
        self.user.save()
        self.profile = Profile.objects.create(user=self.user)
        self.client = Client()
        self.client.force_login(self.user)

    def test_profile_view_get(self):
        response = self.client.get(reverse("users:profile_view"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "test@test.com")
        self.assertContains(response, "1234567890")
        self.assertContains(response, 'id="profile-overview"')
        self.assertContains(response, 'href="/users/profile/edit/#profile-details"')
        self.assertContains(response, 'href="/accounts/password/change/#security-details"')
        self.assertNotContains(response, 'name="first_name"')

    def test_password_change_page_targets_security_section(self):
        response = self.client.get(reverse("account_change_password"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="security-details"')
        self.assertContains(response, 'name="oldpassword"')
        self.assertContains(response, 'name="password1"')
        self.assertContains(response, 'name="password2"')
        self.assertContains(response, 'href="/users/profile/#profile-overview"')
        self.assertContains(response, 'aria-label="Show current password"')

    def test_edit_profile_page_targets_form_and_saves_details(self):
        response = self.client.get(reverse("users:edit_profile"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="profile-details"')
        self.assertContains(response, 'name="first_name"')
        self.assertContains(response, 'href="/users/profile/#profile-overview"')

        # Set initial values
        self.user.first_name = "Old"
        self.user.save()

        data = {"first_name": "New", "last_name": "Name", "email": "test@test.com", "phone_number": "0987654321", "address": "New Address", "country": "New Country", "state": "New State", "zip_code": "12345", "dob": "1990-01-01"}
        response = self.client.post(reverse("users:edit_profile"), data)
        self.assertRedirects(response, reverse("users:profile_view"))

        self.user.refresh_from_db()
        self.profile.refresh_from_db()

        self.assertEqual(self.user.first_name, "New")
        self.assertEqual(self.user.phone_number, "0987654321")
        self.assertEqual(self.profile.address, "New Address")


class StoreSettingsTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Test Store", address="123 Street", phone="12345678901")
        self.user = CustomUser.objects.create_user(email="store@test.com", password="password", store=self.store)
        self.user.user_permissions.add(Permission.objects.get(codename="change_store"))
        self.client.force_login(self.user)
        self.url = reverse("users:edit_store")

    def test_store_edit_screen_targets_form_and_saves_details(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="store-details"')
        self.assertContains(response, "Store information")
        self.assertContains(response, reverse("core:settings"))

        response = self.client.post(
            self.url,
            {"name": "Updated Store", "address": "456 New Street", "phone": "12345678902"},
        )

        self.assertRedirects(response, reverse("core:settings"))
        self.store.refresh_from_db()
        self.assertEqual(self.store.name, "Updated Store")
        self.assertEqual(self.store.address, "456 New Street")
