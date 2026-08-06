from allauth.account.adapter import DefaultAccountAdapter
from django.http import HttpRequest


class NoSignupAccountAdapter(DefaultAccountAdapter):  # type: ignore[no-any-unimported]
    """
    Temporarily disable public signup.
    Keep allauth installed so we can re-enable later.
    """

    def is_open_for_signup(self, request: HttpRequest) -> bool:
        return False

    def respond_user_inactive(self, request, user):
        # optional customization
        return super().respond_user_inactive(request, user)
