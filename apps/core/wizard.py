from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from apps.billings.models import ManualPaymentDetails, Payment, Subscription, TierConfig
from apps.users.models import CustomUser, Profile, Store
from apps.users.utils import _sync_user_group


def wizard_welcome(request):
    request.session["wizard_data"] = {}
    return render(request, "core/wizard/step1_welcome.html")


def wizard_store(request):
    if request.method == "POST":
        name = request.POST.get("name")
        address = request.POST.get("address")
        phone = request.POST.get("phone")

        if Store.objects.filter(name=name).exists():
            messages.error(request, "A store with this name already exists.")
            return render(request, "core/wizard/step2_store.html", {"data": request.POST})

        if len(phone) > 13:
            messages.error(request, "Phone number cannot exceed 13 characters.")
            return render(request, "core/wizard/step2_store.html", {"data": request.POST})

        if Store.objects.filter(phone=phone).exists():
            messages.error(request, "A store with this phone number already exists.")
            return render(request, "core/wizard/step2_store.html", {"data": request.POST})

        wizard_data = request.session.get("wizard_data", {})
        wizard_data["store"] = {"name": name, "address": address, "phone": phone}
        request.session["wizard_data"] = wizard_data
        return redirect("core:wizard_user")

    return render(request, "core/wizard/step2_store.html")


def wizard_user(request):
    if "store" not in request.session.get("wizard_data", {}):
        return redirect("core:wizard_store")

    if request.method == "POST":
        first_name = request.POST.get("first_name")
        last_name = request.POST.get("last_name")
        email = request.POST.get("email")
        password = request.POST.get("password")

        if CustomUser.objects.filter(email=email).exists():
            messages.error(request, "A user with this email already exists.")
            return render(request, "core/wizard/step3_user.html", {"data": request.POST})

        wizard_data = request.session["wizard_data"]
        wizard_data["user"] = {"first_name": first_name, "last_name": last_name, "email": email, "password": password}
        request.session["wizard_data"] = wizard_data
        return redirect("core:wizard_plan")

    return render(request, "core/wizard/step3_user.html")


def wizard_plan(request):
    if "user" not in request.session.get("wizard_data", {}):
        return redirect("core:wizard_user")

    tiers = TierConfig.objects.filter(is_active=True).order_by("sort_order")

    if request.method == "POST":
        tier_id = request.POST.get("tier_id")
        try:
            tier = TierConfig.objects.get(id=tier_id)
        except TierConfig.DoesNotExist:
            messages.error(request, "Invalid plan selected.")
            return render(request, "core/wizard/step4_plan.html", {"tiers": tiers})

        wizard_data = request.session["wizard_data"]

        # Create everything
        store_data = wizard_data["store"]
        user_data = wizard_data["user"]

        store = Store.objects.create(name=store_data["name"], address=store_data["address"], phone=store_data["phone"])

        user = CustomUser.objects.create_user(email=user_data["email"], password=user_data["password"], first_name=user_data["first_name"], last_name=user_data["last_name"], role="admin", store=store, phone_number=store_data["phone"])
        _sync_user_group(user)
        Profile.objects.create(user=user)

        # Create the pending payment and subscription; the paid period starts on confirmation.
        payment = Payment.objects.create(store=store, tier=tier, amount=tier.price_monthly, method="manual", status="pending", currency=tier.currency)
        Subscription.objects.create(store=store, tier=tier, status="pending_payment")

        # Clean session
        del request.session["wizard_data"]

        # Login user so they can upload proof
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")

        return redirect("core:wizard_instructions", payment_id=payment.id)

    return render(request, "core/wizard/step4_plan.html", {"tiers": tiers})


@login_required
def wizard_instructions(request, payment_id, setup_flow=True):
    payment = get_object_or_404(Payment, id=payment_id, store=request.user.store)

    if request.method == "POST" and "proof" in request.FILES:
        if payment.status != "pending":
            messages.error(request, "This payment is no longer awaiting proof of payment.")
            return redirect(request.path)

        payment.proof_of_payment = request.FILES["proof"]
        payment.status = "manual_review"
        payment.save(update_fields=["proof_of_payment", "status"])
        messages.success(request, "Proof of payment uploaded successfully. Our team will review it shortly.")
        return redirect("core:dashboard")

    return render(
        request,
        "core/wizard/step5_instructions.html",
        {
            "payment": payment,
            "manual_payment_details": ManualPaymentDetails.objects.first(),
            "setup_flow": setup_flow,
            "billing_payment_flow": not setup_flow,
        },
    )
