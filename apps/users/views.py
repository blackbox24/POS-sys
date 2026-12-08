import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Q
from django.http import HttpRequest
from django.http.response import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.views.decorators.http import require_POST
from django_smart_ratelimit import ratelimit

from apps.billings.models import Subscription
from utils.decorators import check_subscription

from .forms import ProfileForm, StoreForm, UserForm
from .models import CustomUser as User
from .models import Profile
from .utils import _sync_user_group, send_password_reset_email, send_welcome_email

logger = logging.getLogger(__name__)


@login_required
@permission_required("users.change_store", raise_exception=True)
def edit_store_view(request) -> HttpResponse:
    store = request.user.store
    if request.method == "POST":
        form = StoreForm(request.POST, instance=store)
        if form.is_valid():
            form.save()
            messages.success(request, "Store details updated.")
            return redirect("core:settings")
    else:
        form = StoreForm(instance=store)

    return render(request, "users/edit_store.html", {"form": form})


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    template_name = "account/profile.html"
    user = request.user

    # Always get or create a profile – never None
    profile, _ = Profile.objects.get_or_create(user=user)  # type: ignore

    if request.method == "POST":
        form = ProfileForm(request.POST, instance=user, profile=profile)

        if form.is_valid():
            try:
                # pass user object to save method
                form.save(user=user, commit=True)
                messages.success(request, "Hooray! Your profile has been updated.")
            except Exception as e:
                logger.exception(f"Error saving profile: {e}")
                messages.error(request, "Something went wrong. Please try again.")
            return redirect(reverse("users:profile_view"))
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ProfileForm(instance=user, profile=profile)

    context = {
        "section": "profile",
        "form": form,
        "profile_obj": profile,  # optional: to display current photo
    }
    return render(request, template_name, context)


@login_required
@permission_required("users.view_customuser", raise_exception=True)
def index(request) -> HttpResponse:
    users = User.objects.filter(store=request.user.store).exclude(pk=request.user.pk)
    summary = users.aggregate(
        total=Count("pk"),
        active=Count("pk", filter=Q(is_active=True)),
        inactive=Count("pk", filter=Q(is_active=False)),
    )
    template_name = "users/index.html"
    context = {
        "section": "users",
        "users": users,
        "member_count": summary["total"],
        "active_member_count": summary["active"],
        "inactive_member_count": summary["inactive"],
    }
    return render(request, template_name, context)


@login_required
@permission_required("users.view_customuser", raise_exception=True)
def user_detail_view(request, pk: int) -> HttpResponse:
    user_obj = get_object_or_404(User, pk=pk, store=request.user.store)
    template_name = "users/user_detail.html"
    context = {
        "section": "users",
        "user_obj": user_obj,
        "is_self": user_obj.pk == request.user.pk,
    }
    return render(request, template_name, context)


@login_required
@permission_required("users.add_customuser", raise_exception=True)
@check_subscription
def add_user_view(request) -> HttpResponse:
    # Quantitative Check: Limit number of users
    subscription = Subscription.objects.filter(store=request.user.store, status="active", current_period_end__gte=timezone.now()).first()

    limit = subscription.effective_tier.features.get("users", 1) if subscription else 1
    if limit != "unlimited" and request.user.store.customuser_set.count() >= limit:
        messages.error(request, f"Your {subscription.effective_tier.display_name if subscription else 'current'} plan limits you to {limit} users. Please upgrade.")
        return redirect("users:index")

    if request.method == "POST":
        form = UserForm(request.POST)
        if form.is_valid():
            user, password = form.save(commit=False)
            user.store = request.user.store
            user.save()
            _sync_user_group(user)

            # Send welcome email with generated password
            send_welcome_email(user, password)

            messages.success(request, f"User {user.email} has been successfully created and an email has been sent.")
            return redirect("users:index")
        else:
            messages.error(request, "Failed to create user. Please correct the errors in the form.")
    else:
        form = UserForm()

    template_name = "users/add_user.html"
    context = {
        "section": "users",
        "form": form,
        "is_editing": False,
        "page_title": "Add team member",
        "page_description": "Create a staff account and choose the level of access it needs.",
        "submit_label": "Create team member",
    }
    return render(request, template_name, context)


@login_required
@permission_required("users.change_customuser", raise_exception=True)
@check_subscription
def edit_user_view(request, pk: int) -> HttpResponse:
    user = get_object_or_404(User, pk=pk, store=request.user.store)

    if request.method == "POST":
        form = UserForm(request.POST, instance=user)
        if form.is_valid():
            user, _ = form.save()
            _sync_user_group(user)
            messages.success(request, f"User {user.email} updated successfully.")
            return redirect("users:detail_user", pk=user.pk)
        else:
            messages.error(request, "Failed to update user. Please check the form fields.")
    else:
        form = UserForm(instance=user)

    template_name = "users/edit_user.html"
    context = {
        "section": "users",
        "form": form,
        "user_obj": user,
        "is_editing": True,
        "page_title": "Edit team member",
        "page_description": "Update this team member's contact details and access role.",
        "submit_label": "Save changes",
    }
    return render(request, template_name, context)


@login_required
@permission_required("users.delete_customuser", raise_exception=True)
@check_subscription
def delete_user_view(request, pk: int) -> HttpResponse:
    user = get_object_or_404(User, pk=pk, store=request.user.store)

    if request.method == "POST":
        user.delete()
        messages.success(request, "User deleted successfully.")
        return redirect("users:index")

    template_name = "users/delete_user.html"
    context = {"section": "users", "user_obj": user}
    return render(request, template_name, context)


@login_required
@permission_required("users.reset_password_customuser", raise_exception=True)
@ratelimit(key="user", rate="5/m", block=True)
@require_POST
def reset_user_password_view(request, pk: int) -> HttpResponse:
    user = get_object_or_404(User, pk=pk, store=request.user.store)
    new_password = get_random_string(12)
    user.set_password(new_password)
    user.save()

    send_password_reset_email(user, new_password)

    messages.success(request, f"Password for {user.email} has been reset and emailed.")
    if request.POST.get("return_to_detail") == "1":
        return redirect("users:detail_user", pk=user.pk)
    return redirect("users:index")


@login_required
@permission_required("users.toggle_activity_customuser", raise_exception=True)
@require_POST
def toggle_user_activity_view(request, pk: int) -> HttpResponse:
    user = get_object_or_404(User, pk=pk, store=request.user.store)
    user.is_active = not user.is_active
    user.save()

    status = "activated" if user.is_active else "deactivated"
    messages.success(request, f"User {user.email} has been {status}.")
    if request.POST.get("return_to_detail") == "1":
        return redirect("users:detail_user", pk=user.pk)
    return redirect("users:index")
