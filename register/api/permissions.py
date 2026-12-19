"""Behörighet för läs-API:et."""

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework_api_key.permissions import HasAPIKey


class ApiNyckelEllerAdmin(BasePermission):
    """Släpp igenom läsanrop med giltig API-nyckel eller från inloggad administratör.

    Nyckeln skickas i huvudet ``Authorization: Api-Key <nyckel>``. Inloggade
    administratörer släpps igenom så att det bläddringsbara API:et går att använda.
    """

    def has_permission(self, request, view) -> bool:
        if request.method not in SAFE_METHODS:
            return False
        if request.user and request.user.is_authenticated and request.user.is_staff:
            return True
        return HasAPIKey().has_permission(request, view)
