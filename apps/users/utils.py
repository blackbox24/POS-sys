from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string


def send_welcome_email(user, password):
    subject = f"Welcome to {settings.SITE_NAME}"
    from_email = settings.DEFAULT_FROM_EMAIL
    to_email = [user.email]

    context = {
        "username": user.email,
        "email": user.email,
        "temporary_password": password,
        "login_url": settings.LOGIN_URL,
        "site_name": settings.SITE_NAME,
        "support_email": settings.DEFAULT_FROM_EMAIL,
    }

    html_content = render_to_string("account/welcome_user.html", context)
    text_content = render_to_string("account/welcome_user.txt", context)

    msg = EmailMultiAlternatives(subject, text_content, from_email, to_email)
    msg.attach_alternative(html_content, "text/html")
    msg.send()


def send_password_reset_email(user, new_password):
    subject = f"Your Password Reset - {settings.SITE_NAME}"
    from_email = settings.DEFAULT_FROM_EMAIL
    to_email = [user.email]

    context = {
        "username": user.email,
        "new_password": new_password,
        "login_url": settings.LOGIN_URL,
        "site_name": settings.SITE_NAME,
    }

    html_content = render_to_string("account/password_reset_email.html", context)
    text_content = render_to_string("account/password_reset_email.txt", context)

    msg = EmailMultiAlternatives(subject, text_content, from_email, to_email)
    msg.attach_alternative(html_content, "text/html")
    msg.send()
