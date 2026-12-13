from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    # Dashboard
    path("dashboard/", views.finance_dashboard, name="dashboard"),
    path("setup/", views.finance_setup_wizard_view, name="setup_wizard"),
    # Departments
    path("departments/", views.manage_departments_view, name="departments"),
    path("departments/<int:pk>/edit/", views.department_edit, name="department_edit"),
    path("departments/<int:pk>/delete/", views.department_delete, name="department_delete"),
    # Budgets
    path("budgets/", views.manage_budgets_view, name="budgets"),
    path("budgets/<int:pk>/edit/", views.budget_edit, name="budget_edit"),
    path("budgets/<int:pk>/delete/", views.budget_delete, name="budget_delete"),
    # Vendors
    path("vendors/", views.manage_vendors_view, name="vendors"),
    path("vendors/<int:pk>/edit/", views.vendor_edit, name="vendor_edit"),
    path("vendors/<int:pk>/delete/", views.vendor_delete, name="vendor_delete"),
    # Expenses
    path("expenses/", views.expenses_list_view, name="expenses"),
    path("expenses/export/", views.export_expenses_view, name="export_expenses"),
    path("expenses/add/", views.add_expense_view, name="add_expense"),
    path("expenses/<int:pk>/edit/", views.expense_edit, name="expense_edit"),
    path("expenses/<int:pk>/delete/", views.expense_delete, name="expense_delete"),
    # Spending requests
    path("requests/", views.spend_requests_view, name="spend_requests"),
    path("requests/add/", views.request_spending_view, name="request_spending"),
    path("requests/<int:pk>/review/", views.review_spend_request_view, name="review_spend_request"),
    path("requests/<int:pk>/record/", views.record_approved_spend_view, name="record_approved_spend"),
    # Finance policy
    path("policy/", views.finance_policy_view, name="policy"),
    # Capital Projects
    path("projects/", views.projects_list_view, name="projects"),
    path("projects/add/", views.add_project_view, name="add_project"),
    path("projects/<int:pk>/edit/", views.project_edit, name="project_edit"),
    path("projects/<int:pk>/delete/", views.project_delete, name="project_delete"),
    path("projects/<int:pk>/status/<str:action>/", views.approve_reject_project, name="approve_reject_project"),
    path("projects/<int:pk>/create_asset/", views.create_asset_from_project, name="create_asset_from_project"),
    # Assets
    path("assets/", views.assets_list_view, name="assets"),
    path("assets/add/", views.add_asset_view, name="add_asset"),
    path("assets/<int:pk>/edit/", views.asset_edit, name="asset_edit"),
    path("assets/<int:pk>/delete/", views.asset_delete, name="asset_delete"),
]
