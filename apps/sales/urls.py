from django.urls import path

from . import views

app_name = "sales"


urlpatterns = [
    path("", views.sale_list_view, name="list"),
    path("export/", views.export_sales_view, name="export"),
    path("add/", views.add_sale_view, name="add"),
    path("<int:pk>/", views.sale_detail_view, name="detail"),
    path("customers/", views.customer_list_view, name="customers"),
    path("customer/<int:pk>/", views.customer_detail_view, name="customer_detail"),
    path("settle/<int:pk>/", views.settle_credit_view, name="settle_credit"),
    path("<int:sale_id>/invoice/pdf/<str:template_type>/", views.generate_invoice_pdf, name="invoice_pdf"),
    path("<int:sale_id>/invoice/email/", views.send_invoice_email, name="invoice_email"),
]
