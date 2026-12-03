from apps.account.permissions import ApplicationPermission

# Acciones POST que encolan verificaciones: todas exigen check_link.
LINK_CHECK_ACTIONS = {
    "check-links", "check-links-async", "check-failed-links",
    "check-confirmed-links", "check",
}


class LinkVerificationPermission(ApplicationPermission):
    """Asocia las acciones propias al permiso existente de verificación.

    ApplicationPermission conserva las comprobaciones de autenticación,
    cambio de contraseña y permisos efectivos, incluidos presets/superadmin.
    ``POST /api/platforms/link-check-logs/check/`` también se autoriza con
    platforms.platforms.check_link, no con el recurso de solo lectura.
    """

    @staticmethod
    def _resource(app, tail):
        if app == "platforms" and tail[:1] == ["link-check-logs"] and tail[-1:] == ["check"]:
            return "platforms"
        return ApplicationPermission._resource(app, tail)

    @staticmethod
    def _operation(method, tail):
        if method == "POST" and tail and tail[-1] in LINK_CHECK_ACTIONS:
            return "check_link"
        return ApplicationPermission._operation(method, tail)
