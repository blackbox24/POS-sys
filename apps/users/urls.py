from django.urls import path

from . import views

app_name = "users"

urlpatterns = [
    path("", views.index, name="index"),
    path("profile/", views.profile_view, name="profile_view"),
    path("profile/edit/", views.edit_profile_view, name="edit_profile"),
    path("add/", views.add_user_view, name="add_user"),
    path("<int:pk>/", views.user_detail_view, name="detail_user"),
    path("edit/<int:pk>/", views.edit_user_view, name="edit_user"),
    path("delete/<int:pk>/", views.delete_user_view, name="delete_user"),
    path("reset-password/<int:pk>/", views.reset_user_password_view, name="reset_password"),
    path("toggle-activity/<int:pk>/", views.toggle_user_activity_view, name="toggle_activity"),
    path("store/edit/", views.edit_store_view, name="edit_store"),
]
