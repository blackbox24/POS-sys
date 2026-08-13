from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("departments/", views.manage_departments_view, name="departments"),
    path("budgets/", views.manage_budgets_view, name="budgets"),
    path("vendors/", views.manage_vendors_view, name="vendors"),
    path("dashboard/", views.finance_dashboard, name="dashboard"),
    path("expenses/", views.expenses_list_view, name="expenses"),
    path("expenses/add/", views.add_expense_view, name="add_expense"),
    path("projects/", views.projects_list_view, name="projects"),
    path("projects/add/", views.add_project_view, name="add_project"),
]
