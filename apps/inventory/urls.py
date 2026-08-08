from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    path("", views.inventory_list_view, name="list"),
    path("add/", views.add_product_view, name="add"),
    path("edit/<int:pk>/", views.edit_product_view, name="edit"),
    path("purchase/add/", views.add_purchase_view, name="add_purchase"),
    path("purchases/", views.purchase_list_view, name="list_purchases"),
    path("purchase/<int:pk>/", views.purchase_detail_view, name="purchase_detail"),
    path("low-stock/", views.low_stock_list_view, name="list_low_stock"),
]
