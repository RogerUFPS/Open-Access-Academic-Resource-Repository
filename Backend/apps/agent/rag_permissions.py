from apps.account.permissions import ApplicationPermission


class RagExamplePermission(ApplicationPermission):
    """Permisos independientes de propuesta y decisión editorial."""

    @staticmethod
    def _operation(method, tail):
        if tail and tail[0] == "rag-examples":
            if method == "POST" and tail[-1] in {"approve", "confirm", "suspend", "retire"}:
                return "approve"
            if method in {"POST", "PUT", "PATCH"}:
                return "propose"
        return ApplicationPermission._operation(method, tail)
