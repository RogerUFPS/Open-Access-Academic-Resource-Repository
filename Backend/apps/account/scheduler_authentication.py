import hmac

from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .internal_accounts import SCHEDULER_USER_CODE
from .models import User


class SchedulerTokenAuthentication(BaseAuthentication):
    """Authenticate scheduler calls as the reserved, least-privilege account."""

    keyword = b"bearer"
    required_permission = ("platforms", "platforms", "check_link")

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid scheduler authorization header.")

        configured_token = settings.SCHEDULER_API_TOKEN
        supplied_token = parts[1].decode("utf-8", errors="replace")
        if not configured_token or not hmac.compare_digest(supplied_token, configured_token):
            raise AuthenticationFailed("Invalid scheduler credentials.")

        try:
            user = User.objects.get(code=SCHEDULER_USER_CODE, is_active=True)
        except User.DoesNotExist:
            raise AuthenticationFailed("Scheduler service account is unavailable.")

        app, resource, operation = self.required_permission
        permission = (
            user.effective_permissions()
            .get(app, {})
            .get(resource, {})
            .get(operation, False)
        )
        if user.is_superadmin or not permission:
            raise AuthenticationFailed(
                f"Scheduler service account must have {operation} access."
            )
        return user, "scheduler"

    def authenticate_header(self, request):
        return "Bearer"


class HarvestSchedulerTokenAuthentication(SchedulerTokenAuthentication):
    required_permission = ("harvesting", "schedules", "run_due")
