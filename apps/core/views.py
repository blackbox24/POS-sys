from django.contrib.auth.decorators import login_required
from django.http.response import HttpResponse
from django.shortcuts import render

# Create your views here.


def index(request):
    template_name = "core/index.html"
    context = {"section": "index"}

    return render(request, template_name, context)


@login_required
def dashboard(request) -> HttpResponse:
    template_name = "core/dashboard.html"
    context = {"section": "dashboard"}

    return render(request, template_name, context)
