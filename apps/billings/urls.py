from django.urls import path

from . import views

app_name = "billings"

urlpatterns = [
    path("history/", views.payment_history_view, name="payment_history"),
    path("subscription/", views.subscription_view, name="subscription"),
    path("switch/<int:tier_id>/", views.switch_tier_view, name="switch_tier"),
]
