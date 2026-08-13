from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render

from utils.decorators import check_feature


@login_required
@check_feature("advanced_finance")
def finance_dashboard(request) -> HttpResponse:
    return render(request, "finance/dashboard.html", {"section": "finance"})
