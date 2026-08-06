from django.shortcuts import render
from django.http.response import HttpResponse
from .models import CustomUser as User
from django.contrib.auth.decorators import login_required

@login_required
def index(request) -> HttpResponse:
    users = User.objects.filter(store=request.user.store); #.exclude(email=request.user.email)
    template_name = "users/index.html"
    context = {
        "section": "users",
        "users": users
    }

    return render(request, template_name, context)
