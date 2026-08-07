from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http.response import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from utils.decorators import check_subscription

from .forms import UserForm
from .models import CustomUser as User


@login_required
@permission_required("users.view_customuser", raise_exception=True)
def index(request) -> HttpResponse:
    users = User.objects.filter(store=request.user.store).exclude(email=request.user.email)
    template_name = "users/index.html"
    context = {"section": "users", "users": users}

    return render(request, template_name, context)


@login_required
@permission_required("users.add_customuser", raise_exception=True)
@check_subscription
def add_user_view(request) -> HttpResponse:
    if request.method == "POST":
        form = UserForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.store = request.user.store
            user.save()
            messages.success(request, "User created successfully!")
            return redirect("users:index")
        else:
            form.fields["password"].widget.attrs["disabled"] = True
    else:
        form = UserForm()
        # Disable password field for add_user_view
        form.fields["password"].widget.attrs["disabled"] = True

    template_name = "users/add_user.html"
    context = {"section": "users", "form": form}
    return render(request, template_name, context)


@login_required
@permission_required("users.change_customuser", raise_exception=True)
@check_subscription
def edit_user_view(request, pk: int) -> HttpResponse:
    user = get_object_or_404(User, pk=pk, store=request.user.store)

    if request.method == "POST":
        form = UserForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, "User updated successfully!")
            return redirect("users:index")
    else:
        form = UserForm(instance=user)

    template_name = "users/edit_user.html"
    context = {"section": "users", "form": form, "user_obj": user}
    return render(request, template_name, context)


@login_required
@permission_required("users.delete_customuser", raise_exception=True)
@check_subscription
def delete_user_view(request, pk: int) -> HttpResponse:
    user = get_object_or_404(User, pk=pk, store=request.user.store)

    if request.method == "POST":
        user.delete()
        messages.success(request, "User deleted successfully!")
        return redirect("users:index")

    template_name = "users/delete_user.html"
    context = {"section": "users", "user_obj": user}
    return render(request, template_name, context)
