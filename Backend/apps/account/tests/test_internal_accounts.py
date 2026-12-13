import importlib
import time
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIClient, APIRequestFactory

from apps.account.internal_accounts import INTERNAL_USER_CODES, SCHEDULER_USER_CODE
from apps.account.models import User
from apps.account.scheduler_authentication import (
    HarvestSchedulerTokenAuthentication,
    SchedulerTokenAuthentication,
)


class InternalAccountTests(TestCase):
    def setUp(self):
        cache.clear()
        self.scheduler = User.objects.get(code=SCHEDULER_USER_CODE)
        self.admin = User.objects.create_superuser(email="internal-admin@example.org")
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        session = self.client.session
        session["superadmin_mfa_satisfied"] = True
        session["password_verified_at"] = int(time.time())
        session["mfa_verified_at"] = int(time.time())
        session.save()

    def test_migration_seeds_only_required_permissions_and_is_repeatable(self):
        self.assertFalse(self.scheduler.has_usable_password())
        self.assertFalse(self.scheduler.is_superadmin)
        self.assertTrue(self.scheduler.is_active)
        self.assertEqual(self.scheduler.permissions, {
            "platforms": {"platforms": {"check_link": True}},
            "harvesting": {"schedules": {"run_due": True}},
        })
        migration = importlib.import_module(
            "apps.account.migrations.0006_seed_scheduler_account"
        )
        migration.seed_scheduler_account(
            apps, SimpleNamespace(connection=connection),
        )
        self.assertEqual(User.all_objects.filter(code=SCHEDULER_USER_CODE).count(), 1)
        self.assertEqual(User.objects.get(code=SCHEDULER_USER_CODE).pk, self.scheduler.pk)

    def test_internal_accounts_are_hidden_and_cannot_be_managed_even_by_superadmin(self):
        response = self.client.get("/api/accounts/users/")
        self.assertEqual(response.status_code, 200)
        internal_users = User.all_objects.filter(code__in=INTERNAL_USER_CODES)
        internal_ids = set(internal_users.values_list("pk", flat=True))
        self.assertFalse(internal_ids.intersection(row["id"] for row in response.data))
        for user in internal_users:
            url = f"/api/accounts/users/{user.pk}/"
            for method, suffix, data in (
                ("get", "", None),
                ("patch", "", {"full_name": "Changed", "is_active": False}),
                ("delete", "", None),
                ("post", "restore/", None),
                ("put", "permissions/", {"permissions": {}}),
                ("put", "presets/", {"preset_ids": []}),
            ):
                with self.subTest(code=user.code, method=method, suffix=suffix):
                    result = getattr(self.client, method)(url + suffix, data, format="json")
                    self.assertEqual(result.status_code, 404)
            user.refresh_from_db()
            self.assertTrue(user.is_active)
            self.assertIsNone(user.deleted_at)

    def test_archived_internal_accounts_are_hidden(self):
        User.all_objects.filter(code__in=INTERNAL_USER_CODES).update(
            deleted_at=self.admin.created_at,
        )
        response = self.client.get("/api/accounts/users/archived/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    @override_settings(FRONTEND_LOGIN_URL="https://example.org/admin/login")
    @patch("apps.account.views.send_email")
    def test_internal_accounts_cannot_recover_passwords_or_log_in(self, send_email):
        self.client.force_authenticate(None)
        for user in User.objects.filter(code__in=INTERNAL_USER_CODES):
            # Even a password set outside the API must not enable interactive access.
            user.set_password("Internal-test-password-927")
            user.save(update_fields=["password"])
            response = self.client.post("/api/accounts/auth/login/", {
                "email": user.email, "password": "Internal-test-password-927",
            }, format="json")
            self.assertEqual(response.status_code, 401)
            response = self.client.post("/api/accounts/password/forgot/", {
                "email": user.email,
            }, format="json")
            self.assertEqual(response.status_code, 200)
            user.refresh_from_db()
            self.assertTrue(user.check_password("Internal-test-password-927"))
        send_email.assert_not_called()

    def test_internal_accounts_cannot_use_existing_sessions(self):
        client = APIClient()
        client.force_login(self.scheduler)
        response = client.get("/api/accounts/auth/me/")
        self.assertEqual(response.status_code, 401)

    @override_settings(SCHEDULER_API_TOKEN="scheduler-test-secret")
    def test_scheduler_authentication_uses_seeded_account_and_fails_closed(self):
        request = APIRequestFactory().post(
            "/", HTTP_AUTHORIZATION="Bearer scheduler-test-secret",
        )
        for authentication in (SchedulerTokenAuthentication(), HarvestSchedulerTokenAuthentication()):
            user, credential = authentication.authenticate(request)
            self.assertEqual(user.pk, self.scheduler.pk)
            self.assertEqual(credential, "scheduler")
        for changes in (
            {"is_active": False},
            {"deleted_at": self.admin.created_at},
            {"is_superadmin": True},
            {"permissions": {}},
        ):
            with self.subTest(changes=changes):
                # Avoid the one-active-superadmin constraint for this case.
                User.objects.filter(pk=self.admin.pk).update(is_superadmin=False)
                User.all_objects.filter(pk=self.scheduler.pk).update(**changes)
                with self.assertRaises(AuthenticationFailed):
                    SchedulerTokenAuthentication().authenticate(request)
                User.all_objects.filter(pk=self.scheduler.pk).update(
                    is_active=True, deleted_at=None, is_superadmin=False,
                    permissions=self.scheduler.permissions,
                )
        self.scheduler.delete()
        with self.assertRaises(AuthenticationFailed):
            SchedulerTokenAuthentication().authenticate(request)
