from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("", views.sale_list_view, name="list"),
    path("add/", views.add_sale_view, name="add"),
    path("<int:pk>/", views.sale_detail_view, name="detail"),
]
