from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Lock
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from celery.exceptions import Retry
from django.conf import settings
from django.db import close_old_connections, connection
from django.db import IntegrityError, transaction
from django.db.utils import (
    InterfaceError,
    OperationalError as DatabaseOperationalError,
    ProgrammingError,
)
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from kombu.exceptions import OperationalError
from psycopg.errors import InvalidCursorName
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient, APITestCase

from apps.account.email import EmailDeliveryError
from apps.account.models import AccessPreset, User
from apps.core.testing import SuperadminEventsFlushMixin, satisfy_superadmin_mfa
from apps.journal.models import Journal, SharedJournalPlatform
from apps.platforms import filters, link_queue, link_runs, models, notifications, services, tasks
from apps.platforms.testing import DISPATCH


CHECK_PERMISSION = {"platforms": {"platforms": {"check_link": True}}}


class MonitorFixtures:
    def setUp(self):
        super().setUp()
        # Las semillas (harvesting/0010) cargan cientos de enlaces DOAJ; el
        # monitor se prueba solo con los enlaces que crea cada test.
        models.LinkCheckLog.all_objects.all().delete()
        self.user = User.objects.create_user(
            email="monitor@example.org", is_superadmin=True,
        )
        satisfy_superadmin_mfa(self.client)
        self.platform = models.Platform.objects.create(name="Monitor", created_by=self.user)

    def log(self, platform=None, *, count=0, checked=False, **kwargs):
        return models.LinkCheckLog.objects.create(
            platform=platform or self.platform,
            url=kwargs.pop("url", "https://8.8.8.8/public"),
            fail_count=count, last_check=timezone.now() if checked else None,
            created_by=self.user, **kwargs,
        )

    def another_platform(self, number):
        return models.Platform.objects.create(name=f"Monitor {number}", created_by=self.user)

    def new_run(self, mode="all", priority=link_queue.PRIORITY_AUTOMATIC, **scope):
        return models.LinkCheckRun.objects.create(
            mode=mode, priority=priority, requested_by=self.user, **scope,
        )

    def plan(self, run):
        """Ejecuta la planificación; devuelve los mensajes (prioridad, item) publicados."""
        published = []
        with patch(
            "apps.platforms.link_queue._publish",
            side_effect=lambda item_id, priority: published.append((priority, item_id)),
        ):
            with self.captureOnCommitCallbacks(execute=True):
                tasks.dispatch_link_checks.run(run.pk)
        return published

    def deliver(self, messages, *, skip_platforms=()):
        """Simula al worker: RabbitMQ entrega primero la prioridad más alta (FIFO en empate)."""
        for priority, item_id in sorted(messages, key=lambda message: -message[0]):
            item = models.LinkCheckQueueItem.objects.filter(pk=item_id).first()
            if item is not None and item.platform_id in skip_platforms:
                continue
            with self.captureOnCommitCallbacks(execute=True):
                tasks.check_queued_link.run(item_id, priority)

    def process(self, run, *, skip_platforms=()):
        self.deliver(self.plan(run), skip_platforms=skip_platforms)
        run.refresh_from_db()
        return run


class CurrentLinksTests(MonitorFixtures, TestCase):
    def test_new_unverified_url_replaces_checked_history(self):
        old = self.log(count=4, checked=True)
        new = self.log(url="https://8.8.8.8/new")
        self.assertEqual(list(services.current_link_logs()), [new])
        self.assertFalse(services.pending_link_retries().exists())
        self.assertNotEqual(services.latest_platform_link_log(self.platform), old)

    def test_general_and_journal_current_urls(self):
        public = self.log()
        journal = Journal.objects.create(issn="1234-5678", title="Monitor", created_by=self.user)
        relation = SharedJournalPlatform.objects.create(
            platform=self.platform, journal=journal, created_by=self.user,
        )
        self.log(journal_platform=relation, checked=True, count=5)
        current = self.log(journal_platform=relation, url="https://8.8.8.8/journal")
        self.assertSetEqual(set(services.current_link_logs()), {public, current})
        for target in (relation, journal, self.platform):
            with self.subTest(deleted=type(target).__name__):
                target.deleted_at = timezone.now()
                target.save(update_fields=["deleted_at"])
                self.assertFalse(services.current_link_logs().filter(pk=current.pk).exists())
                target.deleted_at = None
                target.save(update_fields=["deleted_at"])

    def test_retry_boundaries_and_unverified(self):
        eligible = set()
        for count in range(8):
            log = self.log(self.another_platform(count), count=count, checked=True)
            if 0 < count < services.LINK_FAILURE_THRESHOLD:
                eligible.add(log.pk)
        self.log(count=3, checked=False)
        self.assertSetEqual(set(services.pending_link_retries().values_list("pk", flat=True)), eligible)

    def test_confirmed_filter_only_current_live_contexts(self):
        self.log(count=7, checked=True)
        current = self.log(count=5, checked=True)
        available = self.log(self.another_platform(1), checked=True, is_active=True)
        unverified = self.log(self.another_platform(2))
        dead = self.log(self.another_platform(3), count=5, checked=True, deleted_at=timezone.now())
        result = filters.LinkCheckLogFilter(
            {"failure_confirmed": "true"}, queryset=models.LinkCheckLog.objects.all(),
        ).qs
        self.assertEqual(list(result), [current])
        complement = filters.LinkCheckLogFilter(
            {"failure_confirmed": "false"}, queryset=models.LinkCheckLog.objects.all(),
        ).qs
        self.assertSetEqual(set(complement), {available, unverified})
        self.assertNotIn(dead, result)


class CheckStateTests(MonitorFixtures, TestCase):
    @patch("apps.platforms.services._validate_safe_http_url")
    @patch("apps.platforms.services._perform_link_check", return_value=(503, False))
    def test_five_failures_recovery_and_new_incident(self, check, _safe):
        self.log()
        with patch("apps.platforms.notifications.email.send_email") as send:
            for count in range(1, 6):
                result = services.check_link_context(platform=self.platform, user=self.user)
                self.assertEqual(result.fail_count, count)
                self.assertFalse(result.is_active)
                self.assertEqual(services.confirmed_link_failures().exists(), count == 5)
                self.assertEqual(services.pending_link_retries().exists(), count < 5)
            result.failure_notified_at = timezone.now()
            result.save(update_fields=["failure_notified_at"])
            sixth = services.check_link_context(platform=self.platform, user=self.user)
            self.assertEqual(sixth.fail_count, 6)
            self.assertIsNotNone(sixth.failure_notified_at)
            check.return_value = (200, True)
            success = services.check_link_context(platform=self.platform, user=self.user)
            self.assertEqual(success.fail_count, 0)
            self.assertTrue(success.is_active)
            self.assertIsNone(success.failure_notified_at)
            self.assertFalse(services.confirmed_link_failures().exists())
            check.return_value = (500, False)
            for count in range(1, 6):
                next_incident = services.check_link_context(platform=self.platform, user=self.user)
                self.assertEqual(next_incident.fail_count, count)
                self.assertEqual(services.confirmed_link_failures().exists(), count == 5)
            self.assertEqual(next_incident.fail_count, 5)
            self.assertIsNone(next_incident.failure_notified_at)
            send.assert_not_called()

    @patch("apps.platforms.services._validate_safe_http_url")
    @patch("apps.platforms.services._perform_link_check")
    def test_success_interrupts_the_consecutive_failure_sequence(self, check, _safe):
        self.log()
        check.side_effect = [(503, False)] * 3 + [(200, True)] + [(503, False)] * 4
        for expected_count in (1, 2, 3, 0, 1, 2, 3, 4):
            with self.subTest(count=expected_count):
                result = services.check_link_context(platform=self.platform, user=self.user)
                self.assertEqual(result.fail_count, expected_count)
                self.assertEqual(result.is_active, expected_count == 0)
                self.assertFalse(services.confirmed_link_failures().exists())

    @patch("apps.platforms.services._validate_safe_http_url")
    @patch("apps.platforms.services._perform_link_check", return_value=(200, True))
    def test_recovery_from_one_or_four_failures(self, _check, _safe):
        for count in (1, 4):
            with self.subTest(count=count):
                self.log(count=count, checked=True)
                result = services.check_link_context(platform=self.platform, user=self.user)
                self.assertEqual(result.fail_count, 0)
                self.assertTrue(result.is_active)

    @patch("apps.platforms.services._validate_safe_http_url")
    @patch("apps.platforms.services._perform_link_check")
    def test_url_changed_during_http_is_not_overwritten(self, check, _safe):
        old = self.log()
        def change_url(url):
            self.log(url="https://8.8.8.8/replacement")
            return 500, False
        check.side_effect = change_url
        current = services.check_link_context(platform=self.platform, user=self.user, expected_log_id=old.pk)
        self.assertEqual(current.url, "https://8.8.8.8/replacement")
        self.assertIsNone(current.last_check)
        self.assertEqual(
            models.LinkCheckLog.objects.filter(platform=self.platform).count(),
            2,
        )



class MonitorAPITests(MonitorFixtures, APITestCase):
    """Los endpoints solo encolan (202): ninguna petición hace HTTP ni envía correo."""

    def setUp(self):
        super().setUp()
        # API tests use token/permission authentication, not the superadmin MFA
        # session flow tested by the account app.
        self.user.is_superadmin = False
        self.user.permissions = {
            "platforms": {
                "platforms": {"view": True, "check_link": True},
                "link-check-logs": {"view": True},
            },
        }
        self.user.save(update_fields=["is_superadmin", "permissions"])

    @patch(DISPATCH)
    @patch("apps.platforms.services._perform_link_check")
    def test_global_triggers_from_the_panel_use_bulk_priority(self, check, enqueue):
        enqueue.return_value.id = "task-123"
        self.client.force_authenticate(self.user)
        for endpoint, mode in (
            ("check-links-async", "all"),
            ("check-failed-links", "failed"),
            ("check-confirmed-links", "confirmed"),
        ):
            with self.subTest(endpoint=endpoint):
                response = self.client.post(f"/api/platforms/{endpoint}/", {}, format="json")
                self.assertEqual(response.status_code, 202)
                self.assertEqual(response.data["mode"], mode)
                self.assertEqual(response.data["priority"], link_queue.PRIORITY_BULK)
                self.assertEqual(response.data["task_id"], "task-123")
                enqueue.assert_called_with(
                    args=(response.data["run_id"],), priority=link_queue.PRIORITY_BULK,
                )
                run = models.LinkCheckRun.objects.get(pk=response.data["run_id"])
                self.assertEqual(run.requested_by, self.user)
                self.assertEqual(run.priority, link_queue.PRIORITY_BULK)
        check.assert_not_called()

    @patch(DISPATCH)
    @patch("apps.platforms.services._perform_link_check")
    def test_scoped_triggers_store_scope_and_priority(self, check, enqueue):
        enqueue.return_value.id = "scoped-task"
        current = self.log(checked=True, is_active=True)
        self.client.force_authenticate(self.user)
        cases = (
            (f"/api/platforms/{self.platform.pk}/check-links/", {}, "platform", link_queue.PRIORITY_BULK),
            ("/api/platforms/link-check-logs/check/", {"ids": [current.pk]}, "links", link_queue.PRIORITY_SPECIFIC),
        )
        for path, body, mode, priority in cases:
            with self.subTest(path=path):
                response = self.client.post(path, body, format="json")
                self.assertEqual(response.status_code, 202)
                self.assertEqual(response.data["mode"], mode)
                self.assertEqual(response.data["priority"], priority)
                enqueue.assert_called_with(args=(response.data["run_id"],), priority=priority)
        platform_run, links_run = models.LinkCheckRun.objects.order_by("pk")
        self.assertEqual(platform_run.platform, self.platform)
        self.assertEqual(links_run.link_ids, [current.pk])
        check.assert_not_called()

    @patch(DISPATCH)
    @patch("apps.platforms.services._perform_link_check")
    def test_platform_bulk_requires_the_last_general_check_to_be_available(self, check, enqueue):
        enqueue.return_value.id = "platform-task"
        self.client.force_authenticate(self.user)
        path = f"/api/platforms/{self.platform.pk}/check-links/"
        cases = (
            ("sin URL", None),
            ("sin verificar", {}),
            ("no disponible", {"checked": True, "is_active": False, "count": 2}),
        )
        for label, state in cases:
            with self.subTest(state=label):
                if state is not None:
                    self.log(**state)
                response = self.client.post(path, {}, format="json")
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.data["code"], "platform_link_not_available")
        # Bloquear no encola ni vuelve a verificar: decide el último chequeo.
        self.assertFalse(models.LinkCheckRun.objects.exists())
        enqueue.assert_not_called()
        check.assert_not_called()

        self.log(checked=True, is_active=True)
        self.assertEqual(self.client.post(path, {}, format="json").status_code, 202)
        check.assert_not_called()

    @patch(DISPATCH)
    def test_selection_validates_ids(self, enqueue):
        self.client.force_authenticate(self.user)
        for body in ({}, {"ids": []}, {"ids": ["x"]}, {"ids": [0]}, {"ids": list(range(1, 502))}):
            with self.subTest(body=body):
                response = self.client.post("/api/platforms/link-check-logs/check/", body, format="json")
                self.assertEqual(response.status_code, 400)
        enqueue.assert_not_called()

    @patch(DISPATCH)
    def test_anonymous_and_missing_permission_cannot_enqueue(self, enqueue):
        for endpoint in ("check-links-async", "check-failed-links", "check-confirmed-links"):
            self.client.force_authenticate(None)
            response = self.client.post(f"/api/platforms/{endpoint}/")
            self.assertIn(response.status_code, (401, 403))
            denied = User.objects.create_user(email=f"{endpoint}@example.org")
            self.client.force_authenticate(denied)
            self.assertEqual(self.client.post(f"/api/platforms/{endpoint}/").status_code, 403)
        enqueue.assert_not_called()

    @patch(DISPATCH)
    def test_manual_actions_require_check_link_not_other_permissions(self, enqueue):
        enqueue.return_value.id = "permitted"
        current = self.log(checked=True, is_active=True)
        self.user.permissions = {
            "platforms": {
                "platforms": {"create": True, "view": True},
                "link-check-logs": {"view": True},
            },
        }
        self.user.save()
        self.client.force_authenticate(self.user)
        requests = (
            (f"/api/platforms/{self.platform.pk}/check-links/", {}),
            ("/api/platforms/check-confirmed-links/", {}),
            ("/api/platforms/link-check-logs/check/", {"ids": [current.pk]}),
        )
        for path, body in requests:
            self.assertEqual(self.client.post(path, body, format="json").status_code, 403)
        enqueue.assert_not_called()
        self.user.permissions["platforms"]["platforms"]["check_link"] = True
        self.user.save()
        for path, body in requests:
            self.assertEqual(self.client.post(path, body, format="json").status_code, 202)

    @patch(DISPATCH)
    def test_scheduler_token_authenticates_only_with_check_link_permission(self, enqueue):
        service_user = User.objects.get(code=-1)
        enqueue.return_value.id = "scheduler-task"
        self.client.force_authenticate(None)

        with override_settings(
            SCHEDULER_API_TOKEN="test-scheduler-secret",
        ):
            for endpoint, mode in (
                ("check-links-async", "all"),
                ("check-failed-links", "failed"),
            ):
                response = self.client.post(
                    f"/api/platforms/{endpoint}/",
                    HTTP_AUTHORIZATION="Bearer test-scheduler-secret",
                    HTTP_IDEMPOTENCY_KEY=f"scheduler:{mode}",
                )
                self.assertEqual(response.status_code, 202)
                self.assertEqual(response.data["mode"], mode)
                # Beat comparte la prioridad automática con la cosecha.
                self.assertEqual(response.data["priority"], link_queue.PRIORITY_AUTOMATIC)
                self.assertEqual(
                    models.LinkCheckRun.objects.get(pk=response.data["run_id"]).requested_by,
                    service_user,
                )

        self.assertEqual(enqueue.call_count, 2)
        enqueue.assert_called_with(args=(response.data["run_id"],), priority=link_queue.PRIORITY_AUTOMATIC)

    @patch(DISPATCH)
    def test_scheduler_token_does_not_bypass_missing_permission_or_bad_credentials(self, enqueue):
        service_user = User.objects.get(code=-1)
        service_user.permissions = {}
        service_user.save(update_fields=["permissions"])
        self.client.force_authenticate(None)
        with override_settings(
            SCHEDULER_API_TOKEN="test-scheduler-secret",
        ):
            denied = self.client.post(
                "/api/platforms/check-links-async/",
                HTTP_AUTHORIZATION="Bearer test-scheduler-secret",
            )
            unauthenticated = self.client.post("/api/platforms/check-failed-links/")
            invalid_token = self.client.post(
                "/api/platforms/check-failed-links/",
                HTTP_AUTHORIZATION="Bearer wrong-secret",
            )
        self.assertEqual(denied.status_code, 401)
        self.assertIn(unauthenticated.status_code, (401, 403))
        self.assertEqual(invalid_token.status_code, 401)
        enqueue.assert_not_called()

    @patch(DISPATCH)
    def test_manual_request_raises_the_priority_of_the_active_scheduler_run(self, enqueue):
        run = self.new_run("all", planned=True, dispatch_task_id="beat-task")
        enqueue.return_value.id = "replanned-task"
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/platforms/check-links-async/")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["run_id"], run.pk)
        self.assertEqual(response.data["priority"], link_queue.PRIORITY_BULK)
        self.assertEqual(response.data["task_id"], "replanned-task")
        run.refresh_from_db()
        self.assertEqual(run.priority, link_queue.PRIORITY_BULK)
        self.assertFalse(run.planned)  # el worker la vuelve a planificar
        enqueue.assert_called_once_with(args=(run.pk,), priority=link_queue.PRIORITY_BULK)
        # Pedirla de nuevo con igual prioridad no la republica.
        again = self.client.post("/api/platforms/check-links-async/")
        self.assertEqual(again.data["task_id"], "replanned-task")
        enqueue.assert_called_once()

    @patch(DISPATCH)
    def test_idempotent_retry_reuses_run_without_dispatching_twice(self, enqueue):
        enqueue.return_value.id = "same-task"
        self.client.force_authenticate(self.user)
        headers = {"HTTP_IDEMPOTENCY_KEY": "same-request-key"}
        first = self.client.post("/api/platforms/check-links-async/", **headers)
        second = self.client.post("/api/platforms/check-links-async/", **headers)
        self.assertEqual(first.status_code, 202)
        self.assertEqual(second.status_code, 202)
        self.assertEqual(first.data["run_id"], second.data["run_id"])
        self.assertEqual(first.data["task_id"], second.data["task_id"])
        self.assertEqual(
            models.LinkCheckRequest.objects.filter(
                requested_by=self.user,
                idempotency_key="same-request-key",
            ).count(),
            1,
        )
        enqueue.assert_called_once_with(args=(first.data["run_id"],), priority=link_queue.PRIORITY_BULK)

    @patch(DISPATCH)
    def test_idempotency_key_replays_a_scoped_request(self, enqueue):
        enqueue.return_value.id = "selection-task"
        current = self.log()
        self.client.force_authenticate(self.user)
        headers = {"HTTP_IDEMPOTENCY_KEY": "selection-key"}
        path = "/api/platforms/link-check-logs/check/"
        first = self.client.post(path, {"ids": [current.pk]}, format="json", **headers)
        second = self.client.post(path, {"ids": [current.pk]}, format="json", **headers)
        self.assertEqual(first.data["run_id"], second.data["run_id"])
        self.assertEqual(models.LinkCheckRun.objects.filter(mode="links").count(), 1)
        enqueue.assert_called_once()
        # Sin key, cada selección es una ronda propia (no son globales).
        self.client.post(path, {"ids": [current.pk]}, format="json")
        self.assertEqual(models.LinkCheckRun.objects.filter(mode="links").count(), 2)

    @patch(DISPATCH)
    def test_every_key_coalesced_into_an_active_run_remains_replayable(self, enqueue):
        enqueue.return_value.id = "shared-task"
        self.client.force_authenticate(self.user)
        first = self.client.post(
            "/api/platforms/check-links-async/",
            HTTP_IDEMPOTENCY_KEY="first-key",
        )
        joined = self.client.post(
            "/api/platforms/check-links-async/",
            HTTP_IDEMPOTENCY_KEY="joined-key",
        )
        self.assertEqual(joined.data["run_id"], first.data["run_id"])
        models.LinkCheckRun.objects.filter(pk=first.data["run_id"]).update(
            finished_at=timezone.now(),
        )

        replay = self.client.post(
            "/api/platforms/check-links-async/",
            HTTP_IDEMPOTENCY_KEY="joined-key",
        )

        self.assertEqual(replay.status_code, 202)
        self.assertEqual(replay.data, joined.data)
        self.assertEqual(models.LinkCheckRun.objects.count(), 1)
        enqueue.assert_called_once()

    @patch(DISPATCH)
    def test_active_run_reused_after_concurrent_unique_constraint_winner(self, enqueue):
        existing = self.new_run(
            "all", priority=link_queue.PRIORITY_BULK, dispatch_task_id="already-dispatched-task",
        )
        self.client.force_authenticate(self.user)
        with (
            patch("apps.platforms.link_runs._existing_run", side_effect=[None, existing]),
            patch(
                "apps.platforms.link_runs.models.LinkCheckRun.objects.create",
                side_effect=IntegrityError("unique_active_global_link_check_run"),
            ),
        ):
            response = self.client.post("/api/platforms/check-links-async/")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["run_id"], existing.pk)
        self.assertEqual(response.data["task_id"], "already-dispatched-task")
        enqueue.assert_not_called()

    def test_only_global_modes_have_a_single_active_run(self):
        for mode in models.LinkCheckRun.GLOBAL_MODES:
            self.new_run(mode)
            with self.subTest(mode=mode), self.assertRaises(IntegrityError):
                with transaction.atomic():
                    self.new_run(mode)
        for mode in ("platform", "journal", "links"):
            self.new_run(mode)
            self.new_run(mode)  # varias solicitudes manuales pueden convivir

    @patch(DISPATCH, side_effect=OperationalError("broker down"))
    def test_broker_failure_is_not_reported_as_accepted(self, _enqueue):
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/platforms/check-links-async/")
        self.assertEqual(response.status_code, 503)

    @patch(DISPATCH)
    def test_failed_dispatch_is_retried_on_the_same_active_run(self, enqueue):
        self.client.force_authenticate(self.user)
        for mode, endpoint in (("all", "check-links-async"), ("failed", "check-failed-links")):
            with self.subTest(mode=mode):
                enqueue.reset_mock()
                enqueue.side_effect = OperationalError("broker down")
                headers = {"HTTP_IDEMPOTENCY_KEY": f"recover:{mode}"}
                first = self.client.post(f"/api/platforms/{endpoint}/", **headers)
                self.assertEqual(first.status_code, 503)
                run = models.LinkCheckRun.objects.get(pk=first.data["run_id"])
                self.assertFalse(run.dispatch_task_id)
                self.assertIsNone(run.finished_at)

                enqueue.side_effect = None
                enqueue.return_value.id = f"recovered-{mode}"
                second = self.client.post(f"/api/platforms/{endpoint}/", **headers)
                third = self.client.post(f"/api/platforms/{endpoint}/", **headers)
                self.assertEqual(second.status_code, 202)
                self.assertEqual(third.status_code, 202)
                self.assertEqual(second.data["run_id"], run.pk)
                self.assertEqual(third.data["task_id"], f"recovered-{mode}")
                run.refresh_from_db()
                self.assertEqual(run.dispatch_task_id, f"recovered-{mode}")
                self.assertEqual(models.LinkCheckRun.objects.filter(mode=mode).count(), 1)
                self.assertEqual(enqueue.call_count, 2)  # Fallo y republicación; no en el tercer request.

    @patch(DISPATCH)
    def test_undispatched_active_run_is_reused_without_an_idempotency_header(self, enqueue):
        run = self.new_run("all")
        enqueue.return_value.id = "recovered-without-key"
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/platforms/check-links-async/")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["run_id"], run.pk)
        self.assertEqual(response.data["task_id"], "recovered-without-key")
        enqueue.assert_called_once_with(args=(run.pk,), priority=link_queue.PRIORITY_BULK)

    @patch(DISPATCH)
    def test_success_is_not_reported_without_a_dispatch_task_id(self, enqueue):
        enqueue.return_value.id = None
        self.client.force_authenticate(self.user)
        response = self.client.post("/api/platforms/check-links-async/")
        self.assertEqual(response.status_code, 503)
        run = models.LinkCheckRun.objects.get(pk=response.data["run_id"])
        self.assertFalse(run.dispatch_task_id)

    @patch(DISPATCH)
    def test_idempotency_key_cannot_be_reused_for_another_mode(self, enqueue):
        run = self.new_run("all", dispatch_task_id="already-dispatched")
        models.LinkCheckRequest.objects.create(
            mode="all",
            requested_by=self.user,
            idempotency_key="one-operation",
            run=run,
        )
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/platforms/check-failed-links/", HTTP_IDEMPOTENCY_KEY="one-operation",
        )
        self.assertEqual(response.status_code, 409)
        enqueue.assert_not_called()

    @patch(DISPATCH)
    def test_too_long_idempotency_key_is_rejected(self, enqueue):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/platforms/check-links-async/", HTTP_IDEMPOTENCY_KEY="k" * 256,
        )
        self.assertEqual(response.status_code, 400)
        enqueue.assert_not_called()

    @patch(DISPATCH)
    def test_session_trigger_requires_csrf(self, enqueue):
        self.user.set_password("Monitor-password-91826")
        self.user.save()
        client = APIClient(enforce_csrf_checks=True)
        token = client.get("/api/accounts/auth/csrf/").cookies["csrftoken"].value
        response = client.post("/api/accounts/auth/login/", {
            "email": self.user.email, "password": "Monitor-password-91826",
        }, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(client.post("/api/platforms/check-links-async/").status_code, 403)
        enqueue.assert_not_called()


class MonitorQueryContractTests(MonitorFixtures, APITestCase):
    """Contrato HTTP del monitor, independiente del envío de correo."""

    endpoint = "/api/platforms/link-check-logs/"

    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.user)
        self.journal = Journal.objects.create(
            issn="2026-1105", title="Contrato del monitor", created_by=self.user,
        )
        self.relation = SharedJournalPlatform.objects.create(
            platform=self.platform, journal=self.journal, created_by=self.user,
        )

    def query_rows(self, **query):
        response = self.client.get(self.endpoint, {"page_size": 100, **query})
        self.assertEqual(response.status_code, 200)
        rows = response.data["results"]
        for row in rows:
            # El filtro clasifica el conjunto; no agrega atributos al serializer.
            self.assertNotIn("failure_confirmed", row)
        return rows

    def query_ids(self, **query):
        return {row["id"] for row in self.query_rows(**query)}

    def requested_run(self, response):
        self.assertEqual(response.status_code, 202)
        return models.LinkCheckRun.objects.get(pk=response.data["run_id"])

    def test_registered_url_is_unverified_and_not_confirmed(self):
        log = services.register_link_url(
            platform=self.platform, url="https://8.8.8.8/new", user=self.user,
        )
        rows = self.query_rows(current="true")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], log.pk)
        self.assertIsNone(rows[0]["last_check"])
        self.assertFalse(rows[0]["is_active"])
        self.assertEqual(rows[0]["fail_count"], 0)
        self.assertEqual(rows[0]["verification_status"], "unverified")
        self.assertEqual(self.query_ids(current="true", failure_confirmed="true"), set())

    def test_recommended_query_combinations_for_platform_and_journal_links(self):
        expected = {"current": set(), "unavailable": set(), "confirmed": set(), "pending": set()}
        states = [(0, False, False), (0, True, True)]
        states.extend((count, True, False) for count in range(1, 7))
        for kind in ("platform", "journal"):
            for index, (count, checked, active) in enumerate(states):
                platform = self.another_platform(f"{kind}-{index}")
                relation = None
                if kind == "journal":
                    relation = SharedJournalPlatform.objects.create(
                        platform=platform, journal=self.journal, created_by=self.user,
                    )
                log = self.log(
                    platform, count=count, checked=checked, is_active=active,
                    journal_platform=relation,
                )
                expected["current"].add(log.pk)
                if checked and not active:
                    expected["unavailable"].add(log.pk)
                    expected["confirmed" if count >= 5 else "pending"].add(log.pk)

        cases = (
            ({"current": "true"}, "current"),
            ({"current": "true", "verification_status": "unavailable"}, "unavailable"),
            ({"current": "true", "failure_confirmed": "true"}, "confirmed"),
            ({"current": "true", "verification_status": "unavailable", "failure_confirmed": "false"}, "pending"),
        )
        for query, category in cases:
            with self.subTest(query=query):
                self.assertSetEqual(self.query_ids(**query), expected[category])
        # false por sí solo incluye también disponibles y sin verificar.
        self.assertSetEqual(
            self.query_ids(failure_confirmed="false"),
            expected["current"] - expected["confirmed"],
        )
        self.assertSetEqual(self.query_ids(current="false"), set())

    def test_replaced_urls_are_history_for_both_link_contexts(self):
        history = set()
        current = set()
        for relation in (None, self.relation):
            with self.subTest(journal_platform=getattr(relation, "pk", None)):
                old = self.log(count=5, checked=True, journal_platform=relation)
                new = services.register_link_url(
                    platform=self.platform, journal_platform=relation,
                    url="https://8.8.8.8/replaced", user=self.user,
                )
                history.add(old.pk)
                current.add(new.pk)
                response = self.query_rows(
                    current="true", journal_platform__isnull="true" if relation is None else "false",
                )
                self.assertEqual(len(response), 1)
                self.assertEqual(response[0]["journal_platform"], getattr(relation, "pk", None))
                self.assertEqual(response[0]["verification_status"], "unverified")
        self.assertSetEqual(self.query_ids(), history | current)
        self.assertSetEqual(self.query_ids(current="false"), history)
        self.assertSetEqual(self.query_ids(current="true"), current)
        self.assertSetEqual(self.query_ids(current="true", failure_confirmed="true"), set())

    @patch("apps.platforms.tasks.notify_link_failures.delay")
    @patch(DISPATCH)
    @patch("apps.platforms.services._validate_safe_http_url")
    @patch("apps.platforms.services._perform_link_check", return_value=(503, False))
    def test_manual_and_automatic_results_are_queryable_before_email_and_after_recovery(
        self, http, _safe, dispatch, notify,
    ):
        dispatch.return_value.id = "queued"
        self.log()
        self.log(count=4, checked=True, journal_platform=self.relation)
        for count in range(1, 5):
            response = self.client.post(f"/api/platforms/{self.platform.pk}/check-link/", {}, format="json")
            run = self.requested_run(response)
            # Encolado, todavía sin comprobar.
            self.assertEqual(services.latest_platform_link_log(self.platform).fail_count, count - 1)
            self.process(run)
            self.assertEqual(services.latest_platform_link_log(self.platform).fail_count, count)
            self.assertEqual(self.query_ids(current="true", failure_confirmed="true"), set())

        automatic = self.process(self.new_run("failed"))
        self.assertIsNotNone(automatic.finished_at)
        self.assertEqual(automatic.results.count(), 2)
        confirmed = self.query_rows(current="true", failure_confirmed="true")
        self.assertEqual(len(confirmed), 2)
        self.assertSetEqual({row["journal_platform"] for row in confirmed}, {None, self.relation.pk})
        for row in confirmed:
            self.assertEqual(row["fail_count"], 5)
            self.assertFalse(row["is_active"])
            self.assertIsNotNone(row["last_check"])
            self.assertEqual(row["http_status_code"], 503)
            self.assertEqual(row["verification_status"], "unavailable")
            self.assertIsNone(row["failure_notified_at"])
            self.assertEqual(row["check_run"], automatic.pk)  # la ronda que lo produjo

        historical_confirmed = {row["id"] for row in confirmed}

        def recheck_current():
            # La plataforma completa exige URL disponible: se reverifican los
            # enlaces vigentes exactos (selección manual).
            ids = sorted(self.query_ids(current="true"))
            self.process(self.requested_run(
                self.client.post("/api/platforms/link-check-logs/check/", {"ids": ids}, format="json"),
            ))

        http.return_value = (200, True)
        recheck_current()
        self.assertEqual(self.query_ids(current="true", failure_confirmed="true"), set())
        recovered = self.query_rows(current="true")
        self.assertEqual(len(recovered), 2)
        for row in recovered:
            self.assertTrue(row["is_active"])
            self.assertEqual(row["fail_count"], 0)
            self.assertEqual(row["verification_status"], "available")
        self.assertTrue(historical_confirmed.issubset(self.query_ids()))
        self.assertTrue(historical_confirmed.isdisjoint(self.query_ids(current="true")))

        http.return_value = (503, False)
        recheck_current()
        for row in self.query_rows(current="true"):
            self.assertEqual(row["fail_count"], 1)
        self.assertEqual(self.query_ids(current="true", failure_confirmed="true"), set())

    @patch("apps.platforms.notifications.email.send_email", side_effect=EmailDeliveryError("failed"))
    def test_confirmed_query_is_independent_of_recipients_delivery_and_round_state(self, send):
        pending = self.log(count=5, checked=True)
        notified = self.log(
            self.another_platform("notified"), count=5, checked=True,
            failure_notified_at=timezone.now(),
        )
        run = self.new_run("all", planned=True)
        unfinished = self.log(count=5, checked=True, journal_platform=self.relation, check_run=run)
        expected = {pending.pk, notified.pk, unfinished.pk}
        with patch("apps.platforms.notifications.failure_recipients", return_value=[]):
            self.assertEqual(notifications.notify_confirmed_failures(), 0)
            self.assertSetEqual(self.query_ids(current="true", failure_confirmed="true"), expected)
        send.assert_not_called()
        with self.assertRaises(EmailDeliveryError):
            notifications.notify_confirmed_failures()
        self.assertSetEqual(self.query_ids(current="true", failure_confirmed="true"), expected)
        pending.refresh_from_db()
        self.assertIsNone(pending.failure_notified_at)


class ManualNotificationTests(MonitorFixtures, APITestCase):
    """Manual y automático comparten cola, contador y resumen de correo."""

    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.user)
        self.log()
        self.publisher = self.start_patch("apps.platforms.tasks.notify_link_failures.delay")
        self.sender = self.start_patch(
            "apps.platforms.notifications.email.send_email", return_value={"id": "test-mail"},
        )
        self.http = self.start_patch("apps.platforms.services._perform_link_check", return_value=(503, False))
        self.start_patch("apps.platforms.services._validate_safe_http_url")
        self.start_patch(DISPATCH).return_value.id = "manual-task"

    def start_patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def latest(self):
        return services.latest_platform_link_log(self.platform)

    def confirmed_ids(self):
        response = self.client.get("/api/platforms/link-check-logs/", {
            "current": "true", "failure_confirmed": "true", "page_size": 100,
        })
        self.assertEqual(response.status_code, 200)
        for row in response.data["results"]:
            self.assertNotIn("failure_confirmed", row)
        return {row["id"] for row in response.data["results"]}

    def drain_notification(self):
        # Simular la ejecución posterior del worker sin publicar en RabbitMQ.
        return tasks.notify_link_failures.run()

    def requested_run(self, path, body=None):
        response = self.client.post(path, body or {}, format="json")
        self.assertEqual(response.status_code, 202)
        return models.LinkCheckRun.objects.get(pk=response.data["run_id"])

    def step(self, source, *, available=False, drain=True, finish_round=True):
        self.http.return_value = (200, True) if available else (503, False)
        skip = ()
        if source == "manual":
            run = self.requested_run(f"/api/platforms/{self.platform.pk}/check-link/")
            self.assertEqual(run.priority, link_queue.PRIORITY_SPECIFIC)
        else:
            current = self.latest()
            retry = services.pending_link_retries().filter(pk=current.pk).exists()
            if not finish_round:
                # Otro enlace de la ronda queda pendiente: la ronda no termina.
                other = self.another_platform("pendiente")
                self.log(other)
                skip = (other.pk,)
                retry = False
            run = self.new_run("failed" if retry else "all")
        self.last_run = self.process(run, skip_platforms=skip)
        result = self.latest()
        # Cada resultado queda asociado a la ronda que lo produjo.
        self.assertEqual(result.check_run_id, run.pk)
        if drain:
            self.drain_notification()
            result.refresh_from_db()
        return result

    def assert_failed_sequence(self, sources):
        for count, source in enumerate(sources, start=1):
            with self.subTest(source=source, count=count):
                result = self.step(source)
                self.assertEqual(result.fail_count, count)
                self.assertFalse(result.is_active)
                self.assertEqual(bool(self.confirmed_ids()), count >= 5)
                self.assertEqual(self.sender.call_count, int(count >= 5))
        return result

    def test_manual_request_answers_without_http_or_mail(self):
        self.log(count=4, checked=True)
        run = self.requested_run(f"/api/platforms/{self.platform.pk}/check-link/")
        self.http.assert_not_called()
        self.publisher.assert_not_called()
        self.assertEqual(self.latest().fail_count, 4)
        self.process(run)
        self.assertEqual(self.latest().fail_count, 5)
        self.publisher.assert_called_once_with()
        self.sender.assert_not_called()  # El correo lo envía después el worker.

    def test_fifth_manual_failure_notifies_once_and_later_failures_do_not_repeat_it(self):
        for count in range(1, 6):
            result = self.step("manual", drain=False)
            self.assertEqual(result.fail_count, count)
        self.sender.assert_not_called()
        self.assertEqual(self.confirmed_ids(), {result.pk})
        self.assertIsNone(result.failure_notified_at)
        self.drain_notification()
        self.sender.assert_called_once()
        self.assertIsNotNone(self.latest().failure_notified_at)
        for count in (6, 7, 8):
            result = self.step("manual")
            self.assertEqual(result.fail_count, count)
        self.sender.assert_called_once()

    def test_four_automatic_failures_then_manual_confirm_the_same_incident(self):
        result = self.assert_failed_sequence(["automatic"] * 4 + ["manual"])
        self.assertEqual(result.fail_count, 5)
        self.assertEqual(self.last_run.mode, "links")
        self.assertFalse(services.pending_link_retries().filter(pk=result.pk).exists())

    def test_four_manual_failures_then_automatic_preserve_count_and_actual_run(self):
        result = self.assert_failed_sequence(["manual"] * 4 + ["automatic"])
        self.assertEqual(result.fail_count, 5)
        self.assertEqual(self.last_run.mode, "failed")
        self.assertEqual(result.check_run_id, self.last_run.pk)

    def test_arbitrary_manual_and_automatic_failure_sequence_uses_one_counter(self):
        self.assert_failed_sequence(["manual", "automatic", "manual", "automatic", "manual"])

    def test_manual_success_interrupts_a_mixed_sequence(self):
        sequence = [
            ("automatic", False, 1), ("manual", False, 2), ("automatic", False, 3),
            ("manual", True, 0), ("automatic", False, 1), ("manual", False, 2),
        ]
        for source, available, count in sequence:
            result = self.step(source, available=available)
            self.assertEqual(result.fail_count, count)
            self.assertEqual(result.is_active, available)
            self.assertIsNone(result.failure_notified_at)
        self.assertEqual(self.confirmed_ids(), set())
        self.sender.assert_not_called()

    def test_manual_fifth_failure_does_not_wait_for_an_unfinished_automatic_round(self):
        for _ in range(3):
            self.step("automatic")
        fourth = self.step("automatic", drain=False, finish_round=False)
        automatic = self.last_run
        self.assertEqual(fourth.fail_count, 4)
        self.assertIsNone(automatic.finished_at)
        fifth = self.step("manual")
        self.assertEqual(fifth.fail_count, 5)
        self.assertNotEqual(fifth.check_run_id, automatic.pk)
        self.assertIsNotNone(fifth.failure_notified_at)
        self.sender.assert_called_once()

    def test_recovery_after_notification_allows_one_email_for_a_new_mixed_incident(self):
        self.assert_failed_sequence(["manual"] * 5)
        for source, count in (("automatic", 6), ("manual", 7)):
            result = self.step(source)
            self.assertEqual(result.fail_count, count)
            self.assertIsNotNone(result.failure_notified_at)
        self.sender.assert_called_once()
        recovered = self.step("automatic", available=True)
        self.assertTrue(recovered.is_active)
        self.assertEqual(recovered.fail_count, 0)
        self.assertIsNone(recovered.failure_notified_at)
        self.sender.assert_called_once()  # Sin correo de recuperación.
        for count, source in enumerate(["automatic", "manual", "automatic", "manual", "manual"], 1):
            result = self.step(source)
            self.assertEqual(result.fail_count, count)
            self.assertEqual(self.sender.call_count, 2 if count == 5 else 1)

    def test_mail_failure_keeps_state_visible_and_sixth_failure_can_request_delivery_again(self):
        for _ in range(5):
            self.step("manual", drain=False)
        fifth = self.latest()
        self.sender.side_effect = EmailDeliveryError("provider unavailable")
        with self.assertRaises(EmailDeliveryError):
            notifications.notify_confirmed_failures()
        self.assertEqual(self.confirmed_ids(), {fifth.pk})
        self.assertIsNone(self.latest().failure_notified_at)
        self.sender.side_effect = None
        sixth = self.step("manual")
        self.assertEqual(sixth.fail_count, 6)
        self.assertIsNotNone(sixth.failure_notified_at)
        self.assertEqual(self.sender.call_count, 2)  # Una entrega fallida y una aceptada.

    def test_notification_broker_failure_does_not_undo_the_check(self):
        self.publisher.side_effect = OperationalError("broker unavailable")
        for _ in range(5):
            result = self.step("manual", drain=False)
        self.assertEqual(result.fail_count, 5)
        self.assertIsNone(result.failure_notified_at)
        self.assertEqual(self.confirmed_ids(), {result.pk})
        self.assertFalse(models.LinkCheckQueueItem.objects.exists())
        self.sender.assert_not_called()
        self.publisher.side_effect = None
        sixth = self.step("manual")
        self.assertEqual(sixth.fail_count, 6)
        self.assertIsNotNone(sixth.failure_notified_at)
        self.sender.assert_called_once()

    def test_fifth_failure_cursor_error_retries_without_a_sixth_check_or_duplicate_email(self):
        for _ in range(5):
            self.step("manual", drain=False)
        fifth = self.latest()
        self.assertEqual(fifth.fail_count, 5)

        error = ProgrammingError("cursor does not exist")
        error.__cause__ = InvalidCursorName("cursor does not exist")
        with (
            patch("apps.platforms.notifications.failure_recipients", side_effect=error),
            patch.object(tasks.notify_link_failures, "retry", side_effect=Retry()) as retry,
        ):
            with self.assertRaises(Retry):
                self.drain_notification()
        retry.assert_called_once_with(exc=error, countdown=1)
        self.sender.assert_not_called()
        self.assertEqual(self.confirmed_ids(), {fifth.pk})
        self.assertIsNone(self.latest().failure_notified_at)

        # Simular la entrega de la tarea reintentada, sin otra comprobación HTTP.
        self.assertEqual(self.drain_notification(), 1)
        notified = self.latest()
        self.assertEqual(notified.pk, fifth.pk)
        self.assertEqual(notified.fail_count, 5)
        self.assertIsNotNone(notified.failure_notified_at)
        self.assertEqual(self.drain_notification(), 0)
        self.sender.assert_called_once()

    def test_platform_bulk_requests_one_summary_after_all_contexts_are_persisted(self):
        # La plataforma completa exige URL general disponible.
        self.log(checked=True, is_active=True)
        for issn in ("9090-9090", "9191-9191"):
            journal = Journal.objects.create(issn=issn, title=f"Resumen {issn}", created_by=self.user)
            relation = SharedJournalPlatform.objects.create(
                journal=journal, platform=self.platform, created_by=self.user,
            )
            self.log(count=4, checked=True, journal_platform=relation)
        observed = []
        self.publisher.side_effect = lambda: observed.append(services.confirmed_link_failures().count())
        run = self.requested_run(f"/api/platforms/{self.platform.pk}/check-links/")
        self.assertEqual(run.priority, link_queue.PRIORITY_BULK)
        self.process(run)
        self.assertEqual(run.results.count(), 3)
        self.assertEqual(observed, [2])
        self.publisher.assert_called_once_with()
        self.sender.assert_not_called()
        self.assertEqual(self.drain_notification(), 2)
        self.sender.assert_called_once()
        self.assertEqual(models.LinkCheckLog.objects.filter(failure_notified_at__isnull=False).count(), 2)

    def test_confirmed_failures_endpoint_rechecks_only_confirmed_links(self):
        down = self.log(self.another_platform("down"), count=5, checked=True)
        retrying = self.log(self.another_platform("retrying"), count=2, checked=True)
        self.http.return_value = (200, True)
        run = self.requested_run("/api/platforms/check-confirmed-links/")
        self.assertEqual((run.mode, run.priority), ("confirmed", link_queue.PRIORITY_BULK))
        self.process(run)
        self.assertEqual(self.http.call_count, 1)
        recovered = services.latest_platform_link_log(down.platform)
        self.assertEqual((recovered.fail_count, recovered.is_active), (0, True))
        self.assertEqual(services.latest_platform_link_log(retrying.platform).pk, retrying.pk)
        self.assertIsNone(self.latest().last_check)  # sin verificar: no estaba caído

    def test_selection_checks_exactly_the_current_selected_links(self):
        selected = self.latest()
        other = self.log(self.another_platform("other"), count=2, checked=True)
        replaced = self.log(self.another_platform("replaced"), count=1, checked=True)
        self.log(replaced.platform, url="https://8.8.8.8/replacement")
        run = self.requested_run(
            "/api/platforms/link-check-logs/check/", {"ids": [selected.pk, replaced.pk]},
        )
        self.assertEqual((run.mode, run.priority), ("links", link_queue.PRIORITY_SPECIFIC))
        self.process(run)
        self.assertEqual(self.http.call_count, 1)  # el historial sustituido se ignora
        self.assertEqual(self.latest().fail_count, 1)
        self.assertEqual(services.latest_platform_link_log(other.platform).pk, other.pk)


class LinkQueueTests(MonitorFixtures, TestCase):
    """Cola con prioridad: una fila por enlace pendiente, mensajes obsoletos descartados."""

    def setUp(self):
        super().setUp()
        self.notify = self.start_patch("apps.platforms.tasks.notify_link_failures.delay")
        self.http = self.start_patch("apps.platforms.services._perform_link_check", return_value=(503, False))
        self.start_patch("apps.platforms.services._validate_safe_http_url")

    def start_patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def items(self):
        return models.LinkCheckQueueItem.objects.order_by("pk")

    def test_planning_enqueues_each_context_once_and_can_repeat(self):
        for index in range(3):
            self.log(self.another_platform(index))
        run = self.new_run()
        messages = self.plan(run)
        self.assertEqual(len(messages), 3)
        self.assertEqual({priority for priority, _ in messages}, {link_queue.PRIORITY_AUTOMATIC})
        self.assertEqual(self.items().count(), 3)
        run.refresh_from_db()
        self.assertTrue(run.planned)
        self.assertIsNone(run.finished_at)
        self.assertEqual(self.plan(run), [])  # repetir no duplica filas ni mensajes
        self.assertEqual(self.items().count(), 3)
        self.http.assert_not_called()

    def test_scope_of_each_mode(self):
        retrying = self.log(count=2, checked=True)
        down = self.log(self.another_platform("down"), count=5, checked=True)
        unverified = self.log(self.another_platform("new"))
        replaced = self.log(self.another_platform("old"), count=1, checked=True)
        replacement = self.log(replaced.platform, url="https://8.8.8.8/replacement")
        journal = Journal.objects.create(issn="3030-3030", title="Alcance", created_by=self.user)
        relation = SharedJournalPlatform.objects.create(
            platform=down.platform, journal=journal, created_by=self.user,
        )
        self.log(down.platform, journal_platform=relation)
        public = lambda log: (log.platform_id, None)  # noqa: E731
        journal_context = (down.platform_id, relation.pk)
        cases = (
            ({"mode": "all"}, {
                public(retrying), public(down), public(unverified), public(replacement), journal_context,
            }),
            ({"mode": "failed"}, {public(retrying)}),
            ({"mode": "confirmed"}, {public(down)}),
            ({"mode": "platform", "platform": down.platform}, {public(down), journal_context}),
            ({"mode": "journal", "journal": journal}, {public(down), journal_context}),
            ({"mode": "links", "link_ids": [unverified.pk, replaced.pk]}, {public(unverified)}),
        )
        for scope, expected in cases:
            with self.subTest(mode=scope["mode"]):
                run = self.new_run(**scope)
                self.assertSetEqual(set(link_queue.run_contexts(run)), expected)
                run.finished_at = timezone.now()
                run.save(update_fields=["finished_at"])

    def test_higher_priority_republishes_and_the_stale_message_is_discarded(self):
        log = self.log()
        automatic = self.new_run()
        stale = self.plan(automatic)
        manual = self.new_run("links", link_queue.PRIORITY_SPECIFIC, link_ids=[log.pk])
        fresh = self.plan(manual)
        self.assertEqual([item for _, item in stale], [item for _, item in fresh])
        item = self.items().get()
        self.assertEqual((item.priority, item.run_id), (link_queue.PRIORITY_SPECIFIC, manual.pk))
        # La ronda automática cedió su único enlace: se cierra, no queda colgada.
        automatic.refresh_from_db()
        self.assertIsNotNone(automatic.finished_at)

        self.deliver(stale)  # el mensaje de prioridad 1 llega y se descarta
        self.http.assert_not_called()
        self.assertTrue(self.items().exists())
        self.deliver(fresh)
        self.http.assert_called_once()
        self.assertFalse(self.items().exists())
        manual.refresh_from_db()
        self.assertIsNotNone(manual.finished_at)
        self.assertEqual(services.latest_platform_link_log(self.platform).check_run_id, manual.pk)

    def test_equal_or_lower_priority_does_not_republish(self):
        log = self.log()
        manual = self.new_run("links", link_queue.PRIORITY_SPECIFIC, link_ids=[log.pk])
        self.plan(manual)
        same = self.new_run("links", link_queue.PRIORITY_SPECIFIC, link_ids=[log.pk])
        lower = self.new_run("all")
        self.assertEqual(self.plan(same), [])
        self.assertEqual(self.plan(lower), [])
        item = self.items().get()
        self.assertEqual((item.priority, item.run_id), (link_queue.PRIORITY_SPECIFIC, manual.pk))
        for run in (same, lower):
            run.refresh_from_db()
            self.assertIsNotNone(run.finished_at)  # no les quedó nada pendiente

    def test_live_claim_blocks_requeue_and_a_stale_claim_is_retaken(self):
        log = self.log()
        run = self.new_run()
        messages = self.plan(run)
        self.items().update(claimed_at=timezone.now())
        self.assertEqual(
            self.plan(self.new_run("links", link_queue.PRIORITY_SPECIFIC, link_ids=[log.pk])), [],
        )
        self.deliver(messages)  # otro worker lo tiene: se descarta
        self.http.assert_not_called()
        self.items().update(
            claimed_at=timezone.now() - link_queue.CLAIM_TIMEOUT - timedelta(minutes=1),
        )
        self.deliver(messages)  # reentrega tras caerse el worker
        self.http.assert_called_once()
        self.assertFalse(self.items().exists())
        run.refresh_from_db()
        self.assertIsNotNone(run.finished_at)

    def test_redelivered_message_does_not_check_twice(self):
        self.log(count=4, checked=True)
        messages = self.plan(self.new_run("failed"))
        self.deliver(messages)
        self.deliver(messages)
        self.http.assert_called_once()
        self.assertEqual(services.latest_platform_link_log(self.platform).fail_count, 5)
        self.notify.assert_called_once()

    def test_run_closes_after_its_last_link_and_requests_one_summary(self):
        for index in range(2):
            self.log(self.another_platform(index))
        run = self.new_run()
        messages = self.plan(run)
        self.deliver(messages[:1])
        run.refresh_from_db()
        self.assertIsNone(run.finished_at)
        self.notify.assert_not_called()
        self.deliver(messages[1:])
        run.refresh_from_db()
        self.assertIsNotNone(run.finished_at)
        self.notify.assert_called_once()
        self.assertEqual(run.results.count(), 2)

    def test_empty_run_closes_immediately(self):
        run = self.process(self.new_run("confirmed"))
        self.assertIsNotNone(run.finished_at)
        self.notify.assert_called_once()

    def test_unexpected_error_releases_the_link_for_celery_retry(self):
        self.log()
        run = self.new_run()
        messages = self.plan(run)
        with patch("apps.platforms.services.check_link_context", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.deliver(messages)
        item = self.items().get()
        self.assertIsNone(item.claimed_at)
        self.deliver(messages)  # el reintento de Celery
        self.assertFalse(self.items().exists())
        run.refresh_from_db()
        self.assertIsNotNone(run.finished_at)

    def test_context_that_is_no_longer_checkable_is_dropped(self):
        self.log()
        run = self.new_run()
        messages = self.plan(run)
        with patch(
            "apps.platforms.services.check_link_context",
            side_effect=ValidationError("La URL ya no es vigente."),
        ):
            self.deliver(messages)
        self.assertFalse(self.items().exists())
        run.refresh_from_db()
        self.assertIsNotNone(run.finished_at)

    def test_finished_run_is_not_planned_again(self):
        self.log()
        run = self.new_run(finished_at=timezone.now())
        self.assertEqual(self.plan(run), [])
        self.assertFalse(self.items().exists())

    def test_shared_queue_has_priorities_and_harvest_keeps_the_automatic_default(self):
        queues = {queue.name: queue for queue in settings.CELERY_TASK_QUEUES}
        self.assertEqual(settings.CELERY_TASK_DEFAULT_QUEUE, "harvesting")
        self.assertEqual(
            queues["harvesting"].queue_arguments, {"x-max-priority": link_queue.MAX_PRIORITY},
        )
        # La cosecha no indica prioridad: hereda la automática, igual que Beat.
        self.assertEqual(settings.CELERY_TASK_DEFAULT_PRIORITY, link_queue.PRIORITY_AUTOMATIC)
        self.assertLess(link_queue.PRIORITY_AUTOMATIC, link_queue.PRIORITY_BULK)
        self.assertLess(link_queue.PRIORITY_BULK, link_queue.PRIORITY_SPECIFIC)
        self.assertLessEqual(link_queue.PRIORITY_SPECIFIC, link_queue.MAX_PRIORITY)


@override_settings(LINK_FAILURE_FRONTEND_URL="https://repository.example/admin/alertas")
class NotificationTests(MonitorFixtures, TestCase):
    @patch("apps.platforms.notifications.RECIPIENT_QUERY_CHUNK_SIZE", 2)
    def test_recipients_span_multiple_pages_without_server_side_iteration(self):
        preset = AccessPreset.objects.create(
            name="Avisos paginados", permissions=CHECK_PERMISSION, created_by=self.user,
        )
        expected = {self.user.email}
        for index in range(5):
            user = User.objects.create_user(
                email=f"recipient-{index}@example.org",
                permissions=CHECK_PERMISSION if index % 2 == 0 else {},
            )
            if index % 2:
                user.presets.add(preset)
            expected.add(user.email)
        User.objects.create_user(email="no-access@example.org")
        User.objects.create_user(
            email="disabled@example.org", permissions=CHECK_PERMISSION, is_active=False,
        )
        with patch("django.db.models.query.QuerySet.iterator", side_effect=AssertionError("server cursor")):
            self.assertEqual(notifications.failure_recipients(), sorted(expected))

    @patch("apps.platforms.tasks.notify_confirmed_failures")
    def test_connection_errors_request_retry_with_bounded_backoff(self, notify):
        for error in (DatabaseOperationalError("connection lost"), InterfaceError("connection closed")):
            with self.subTest(error=type(error).__name__):
                notify.side_effect = error
                with patch.object(tasks.notify_link_failures, "retry", side_effect=Retry()) as retry:
                    tasks.notify_link_failures.push_request(retries=3)
                    try:
                        with self.assertRaises(Retry):
                            tasks.notify_link_failures.run()
                    finally:
                        tasks.notify_link_failures.pop_request()
                retry.assert_called_once_with(exc=error, countdown=8)

    @patch("apps.platforms.tasks.notify_confirmed_failures", side_effect=ProgrammingError("missing column"))
    def test_other_programming_errors_are_not_retried(self, _notify):
        with patch.object(tasks.notify_link_failures, "retry") as retry:
            with self.assertRaises(ProgrammingError):
                tasks.notify_link_failures.run()
        retry.assert_not_called()

    @patch("apps.platforms.notifications.email.send_email")
    def test_database_retry_limit_leaves_the_fifth_failure_pending(self, send):
        log = self.log(count=5, checked=True)
        error = DatabaseOperationalError("connection unavailable")
        with patch("apps.platforms.notifications.failure_recipients", side_effect=error):
            tasks.notify_link_failures.push_request(
                retries=tasks.TASK_RETRIES, called_directly=False, is_eager=True,
            )
            try:
                with self.assertRaises(DatabaseOperationalError):
                    tasks.notify_link_failures.run()
            finally:
                tasks.notify_link_failures.pop_request()
        send.assert_not_called()
        log.refresh_from_db()
        self.assertEqual(log.fail_count, 5)
        self.assertIsNone(log.failure_notified_at)

    @override_settings(
        LINK_FAILURE_FRONTEND_URL=(
            "https://portal.example.test/admin/alertas"
            "?source=email&current=false&failure_confirmed=false#listado"
        ),
    )
    def test_monitor_url_preserves_configured_location_and_overrides_state_filters(self):
        url = urlsplit(notifications.affected_links_url())
        self.assertEqual(url.scheme, "https")
        self.assertEqual(url.netloc, "portal.example.test")
        self.assertEqual(url.path, "/admin/alertas")
        self.assertEqual(url.fragment, "listado")
        self.assertEqual(parse_qs(url.query), {
            "source": ["email"], "current": ["true"], "failure_confirmed": ["true"],
        })

    def test_recipients_use_direct_and_preset_permissions_and_superadmin(self):
        direct = User.objects.create_user(email="direct@example.org", permissions=CHECK_PERMISSION)
        preset_user = User.objects.create_user(email="preset@example.org")
        preset = AccessPreset.objects.create(name="Enlaces", permissions=CHECK_PERMISSION, created_by=self.user)
        preset_user.presets.add(preset)
        User.objects.create_user(email="inactive@example.org", permissions=CHECK_PERMISSION, is_active=False)
        User.objects.create_user(email="denied@example.org")
        invalid = User.objects.create_user(email="invalid@example.org", permissions=CHECK_PERMISSION)
        User.objects.filter(pk=invalid.pk).update(email="")
        deleted = User.objects.create_user(email="deleted@example.org", permissions=CHECK_PERMISSION)
        deleted.deleted_at = timezone.now()
        deleted.save()
        self.assertSetEqual(set(notifications.failure_recipients()), {self.user.email, direct.email, preset_user.email})

    @patch("apps.platforms.notifications.email.send_email")
    def test_grouped_summary_exact_total_limit_and_all_marked(self, send):
        for index in range(13):
            self.log(self.another_platform(index), count=5, checked=True)
        self.assertEqual(notifications.notify_confirmed_failures(), 13)
        send.assert_called_once()
        html = send.call_args.args[2]
        self.assertIn("13 enlaces con fallos confirmados", html)
        self.assertEqual(html.count("<li>"), 10)
        self.assertIn("3 enlaces adicionales", html)
        self.assertIn("https://repository.example/admin/alertas?current=true&amp;failure_confirmed=true", html)
        self.assertEqual(send.call_args.kwargs["bcc"], [self.user.email])
        self.assertEqual(models.LinkCheckLog.objects.filter(failure_notified_at__isnull=False).count(), 13)
        self.assertEqual(notifications.notify_confirmed_failures(), 0)
        send.assert_called_once()

    @patch("apps.platforms.notifications.email.send_email")
    def test_small_summary_only_new_confirmed_failures_in_deterministic_order(self, send):
        confirmed = []
        for index in range(4):
            confirmed.append(self.log(self.another_platform(index), count=5, checked=True))
        for count in range(1, 5):
            self.log(self.another_platform(count + 10), count=count, checked=True)
        self.log(count=8, checked=True, failure_notified_at=timezone.now())
        self.assertEqual(notifications.notify_confirmed_failures(), 4)
        html = send.call_args.args[2]
        self.assertEqual(html.count("<li>"), 4)
        self.assertNotIn("adicionales", html)
        expected = sorted(confirmed, key=lambda log: (log.last_check, log.pk), reverse=True)
        positions = [html.index(escape_name.platform.name) for escape_name in expected]
        self.assertEqual(positions, sorted(positions))

    @patch("apps.platforms.notifications.email.send_email", side_effect=EmailDeliveryError("failed"))
    def test_delivery_error_does_not_mark(self, _send):
        log = self.log(count=5, checked=True)
        with self.assertRaises(EmailDeliveryError):
            notifications.notify_confirmed_failures()
        log.refresh_from_db()
        self.assertIsNone(log.failure_notified_at)

    @patch("apps.platforms.notifications.email.send_email")
    def test_overlapping_round_does_not_notify_partial_results(self, send):
        run = models.LinkCheckRun.objects.create(mode="all", requested_by=self.user, planned=True)
        log = self.log(count=5, checked=True, check_run=run)
        self.assertEqual(notifications.notify_confirmed_failures(), 0)
        send.assert_not_called()
        run.finished_at = timezone.now()
        run.save(update_fields=["finished_at"])
        self.assertEqual(notifications.notify_confirmed_failures(), 1)
        log.refresh_from_db()
        self.assertIsNotNone(log.failure_notified_at)

    @patch("apps.platforms.notifications.email.send_email")
    def test_no_recipients_or_no_failures_does_not_send(self, send):
        self.assertEqual(notifications.notify_confirmed_failures(), 0)
        log = self.log(count=5, checked=True)
        self.user.is_active = False
        self.user.save()
        self.assertEqual(notifications.notify_confirmed_failures(), 0)
        log.refresh_from_db()
        self.assertIsNone(log.failure_notified_at)
        send.assert_not_called()

    @override_settings(LINK_FAILURE_FRONTEND_URL="")
    @patch("apps.platforms.notifications.email.send_email")
    def test_missing_frontend_configuration_does_not_invent_url(self, send):
        self.log(count=5, checked=True)
        notifications.notify_confirmed_failures()
        html = send.call_args.args[2]
        self.assertNotIn("href=", html)
        self.assertIn("pendiente de configuración", html)



class MonitorConcurrencyTests(SuperadminEventsFlushMixin, MonitorFixtures, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.user.is_superadmin = False
        self.user.permissions = CHECK_PERMISSION
        self.user.save(update_fields=["is_superadmin", "permissions"])

    def in_thread(self, callback):
        close_old_connections()
        try:
            return callback()
        finally:
            connection.close()

    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_link_run_triggers_return_the_same_active_run(self):
        original_lookup = link_runs._existing_run
        models.LinkCheckRun.objects.filter(
            finished_at__isnull=True,
        ).update(finished_at=timezone.now())
        barrier = Barrier(2)
        invocation_lock = Lock()
        initial_reads = 0

        def synchronized_lookup(mode, user, idempotency_key):
            nonlocal initial_reads
            with invocation_lock:
                initial_reads += 1
                should_wait = initial_reads <= 2
            if should_wait:
                barrier.wait(timeout=10)
            return original_lookup(mode, user, idempotency_key)

        def post_trigger():
            def request():
                client = APIClient()
                client.force_authenticate(User.objects.get(pk=self.user.pk))
                return client.post("/api/platforms/check-links-async/")
            return self.in_thread(request)

        with (
            patch("apps.platforms.link_runs._existing_run", side_effect=synchronized_lookup),
            # Reemplazar el proxy de Celery: su tarea concreta puede resolverse
            # contra una app distinta en cada hilo.
            patch("apps.platforms.link_runs.dispatch_link_checks") as dispatch_task,
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            enqueue = dispatch_task.apply_async
            enqueue.return_value.id = "concurrent-task"
            responses = [future.result(timeout=30) for future in (
                pool.submit(post_trigger),
                pool.submit(post_trigger),
            )]

        self.assertEqual([response.status_code for response in responses], [202, 202])
        self.assertEqual(
            {response.data["run_id"] for response in responses},
            {models.LinkCheckRun.objects.get(mode="all").pk},
        )
        self.assertEqual(models.LinkCheckRun.objects.filter(mode="all").count(), 1)
        self.assertEqual({response.data["task_id"] for response in responses}, {"concurrent-task"})
        enqueue.assert_called_once()

    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_triggers_republish_the_same_undispatched_run_once(self):
        original_dispatch = link_runs.dispatch
        run = self.new_run("all", priority=link_queue.PRIORITY_BULK)
        barrier = Barrier(2)

        def synchronized_dispatch(run_id):
            barrier.wait(timeout=10)
            return original_dispatch(run_id)

        def request():
            client = APIClient()
            client.force_authenticate(User.objects.get(pk=self.user.pk))
            return client.post("/api/platforms/check-links-async/")

        with (
            patch("apps.platforms.link_runs.dispatch", side_effect=synchronized_dispatch),
            patch("apps.platforms.link_runs.dispatch_link_checks") as dispatch_task,
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            enqueue = dispatch_task.apply_async
            enqueue.return_value.id = "concurrently-recovered-task"
            futures = [pool.submit(self.in_thread, request) for _ in range(2)]
            responses = [future.result(timeout=30) for future in futures]
        self.assertEqual([response.status_code for response in responses], [202, 202])
        self.assertEqual({response.data["run_id"] for response in responses}, {run.pk})
        self.assertEqual({response.data["task_id"] for response in responses}, {"concurrently-recovered-task"})
        self.assertEqual(models.LinkCheckRun.objects.filter(mode="all").count(), 1)
        enqueue.assert_called_once_with(args=(run.pk,), priority=link_queue.PRIORITY_BULK)

    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_requests_leave_one_queue_row_per_link(self):
        log = self.log()
        runs = [
            self.new_run("links", link_queue.PRIORITY_SPECIFIC, link_ids=[log.pk]) for _ in range(2)
        ]
        barrier = Barrier(2)

        def enqueue(run):
            def work():
                barrier.wait(timeout=10)
                with transaction.atomic():
                    return link_queue.enqueue(run, [(log.platform_id, None)]).published
            return self.in_thread(work)

        with (
            patch("apps.platforms.link_queue._publish"),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            published = [future.result(timeout=30) for future in [pool.submit(enqueue, run) for run in runs]]
        self.assertEqual(sorted(published), [0, 1])
        self.assertEqual(models.LinkCheckQueueItem.objects.count(), 1)

    @skipUnlessDBFeature("has_select_for_update")
    @patch("apps.platforms.services._validate_safe_http_url")
    def test_concurrent_manual_checks_do_not_lose_increments_or_hold_http_transaction(self, _safe):
        self.log()
        barrier = Barrier(2)
        def http(url):
            self.assertFalse(connection.in_atomic_block)
            barrier.wait(timeout=10)
            return 503, False
        def check():
            return services.check_link_context(
                platform=models.Platform.objects.get(pk=self.platform.pk), user=self.user,
            ).fail_count
        with patch("apps.platforms.services._perform_link_check", side_effect=http):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(self.in_thread, check) for _ in range(2)]
                counts = [future.result(timeout=20) for future in futures]
        self.assertEqual(sorted(counts), [1, 2])
        self.assertEqual(services.latest_platform_link_log(self.platform).fail_count, 2)

    @skipUnlessDBFeature("has_select_for_update")
    @patch("apps.platforms.notifications.email.send_email")
    def test_concurrent_notifiers_send_once(self, send):
        self.log(count=5, checked=True)
        barrier = Barrier(2)
        def notify():
            barrier.wait(timeout=10)
            return notifications.notify_confirmed_failures()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.in_thread, notify) for _ in range(2)]
            counts = [future.result(timeout=20) for future in futures]
        self.assertEqual(sorted(counts), [0, 1])
        send.assert_called_once()
