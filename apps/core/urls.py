from django.urls import path

from . import views, wizard

app_name = "core"

urlpatterns = [
    path("", views.index, name="index"),
    path("health/", views.health_check, name="health"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("settings/", views.settings_view, name="settings"),
    path("register/", wizard.wizard_welcome, name="wizard_welcome"),
    path("register/store/", wizard.wizard_store, name="wizard_store"),
    path("register/user/", wizard.wizard_user, name="wizard_user"),
    path("register/plan/", wizard.wizard_plan, name="wizard_plan"),
    path("register/instructions/<int:payment_id>/", wizard.wizard_instructions, name="wizard_instructions"),
    path(
        "billing/payment/<int:payment_id>/instructions/",
        wizard.wizard_instructions,
        {"setup_flow": False},
        name="payment_instructions",
    ),
    path("privacy-policy/", views.privacy_policy, name="privacy_policy"),
    path("terms-of-service/", views.terms_of_service, name="terms_of_service"),
]
