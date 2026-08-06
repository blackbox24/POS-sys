from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

User = get_user_model()


class EmailAuthBackend(ModelBackend):
    """
    Authenticate using email + password.
    Also enforces is_active.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        # allauth may pass email as "username" or "login"
        email = kwargs.get("email") or username

        if email is None or password is None:
            return None

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            # Run default password hasher to reduce timing attacks
            User().set_password(password)
            return None
        except User.MultipleObjectsReturned:
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user

        return None

    def user_can_authenticate(self, user):
        """
        Reject inactive users.
        You can also add subscription checks here if you want hard blocking.
        """
        is_active = getattr(user, "is_active", False)
        return is_active

    def get_user(self, user_id):
        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None

        return user if self.user_can_authenticate(user) else None
