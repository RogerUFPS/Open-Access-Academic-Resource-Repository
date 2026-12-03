"""Clasificación del resultado de una comprobación de enlace, sin red.

Casos tomados del análisis real de enlaces DOAJ: cadena de certificados
incompleta (el navegador abre el sitio), certificado de otro dominio, vencido o
autofirmado (el navegador también falla), timeouts y errores de red.
"""

from unittest.mock import patch

import httpx
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.account.models import User
from apps.platforms import models, services

Reason = models.LinkCheckLog.CheckReason
URL = "https://revista.example.org/index.php/revista"


def ssl_error(detail):
    return httpx.ConnectError(f"[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: {detail}")


@patch("apps.platforms.services.time.sleep")
class PerformLinkCheckTests(SimpleTestCase):
    def check(self, *results):
        """Ejecuta la comprobación con las respuestas indicadas, en orden."""
        calls = []

        def request(url, *, verify=True):
            calls.append(verify)
            result = results[len(calls) - 1]
            if isinstance(result, Exception):
                raise result
            return result

        with patch("apps.platforms.services._request_status", side_effect=request):
            outcome = services._perform_link_check(URL)
        return outcome, calls

    def test_successful_and_error_responses(self, sleep):
        self.assertEqual(self.check(200)[0], (200, True, ""))
        self.assertEqual(self.check(403)[0], (403, True, ""))
        self.assertEqual(self.check(404)[0], (404, False, Reason.HTTP_ERROR))
        sleep.assert_not_called()

    def test_incomplete_chain_is_decided_by_the_status_code(self, sleep):
        outcome, calls = self.check(ssl_error("unable to get local issuer certificate"), 200)
        self.assertEqual(outcome, (200, True, Reason.INCOMPLETE_CERTIFICATE))
        self.assertEqual(calls, [True, False])

        # El servidor responde, pero la página no existe: sigue siendo un fallo.
        outcome, _ = self.check(ssl_error("unable to get local issuer certificate"), 404)
        self.assertEqual(outcome, (404, False, Reason.HTTP_ERROR))

    def test_certificates_rejected_by_browsers_remain_failures(self, sleep):
        cases = {
            "Hostname mismatch, certificate is not valid for 'www.revista.org'.": Reason.CERTIFICATE_HOSTNAME,
            "certificate has expired": Reason.CERTIFICATE_EXPIRED,
            "self-signed certificate": Reason.CERTIFICATE_SELF_SIGNED,
            "unsupported certificate purpose": Reason.CERTIFICATE_INVALID,
        }
        for detail, reason in cases.items():
            with self.subTest(detail=detail):
                outcome, calls = self.check(ssl_error(detail))
                self.assertEqual(outcome, (None, False, reason))
                # Nunca se repite sin validar el certificado.
                self.assertEqual(calls, [True])

    def test_network_failures_are_retried_once(self, sleep):
        cases = (
            (httpx.ConnectTimeout("timed out"), Reason.CONNECT_TIMEOUT),
            (httpx.ReadTimeout("timed out"), Reason.READ_TIMEOUT),
            (httpx.ConnectError("[Errno -2] Name or service not known"), Reason.DNS_ERROR),
            (httpx.ConnectError("[Errno 111] Connection refused"), Reason.CONNECTION_ERROR),
        )
        for error, reason in cases:
            with self.subTest(reason=reason):
                sleep.reset_mock()
                outcome, calls = self.check(error, error)
                self.assertEqual(outcome, (None, False, reason))
                self.assertEqual(len(calls), 2)
                sleep.assert_called_once_with(services.LINK_CHECK_RETRY_DELAY_SECONDS)

    def test_a_transient_failure_recovers_on_the_retry(self, sleep):
        outcome, calls = self.check(httpx.ConnectTimeout("timed out"), 200)
        self.assertEqual(outcome, (200, True, ""))
        self.assertEqual(len(calls), 2)

    def test_connect_and_response_timeouts_are_separate(self, sleep):
        with patch("apps.platforms.services.httpx.Client") as client:
            client.return_value.__enter__.return_value.stream.return_value.__enter__.return_value.status_code = 200
            services._request_status(URL)
        timeout = client.call_args.kwargs["timeout"]
        self.assertEqual(timeout.connect, services.LINK_CHECK_CONNECT_TIMEOUT_SECONDS)
        self.assertEqual(timeout.read, services.LINK_CHECK_RESPONSE_TIMEOUT_SECONDS)
        self.assertFalse(client.call_args.kwargs["follow_redirects"])


class CheckReasonPersistenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="motivo-enlace@test.local")
        cls.platform = models.Platform.objects.create(name="Motivo enlaces", created_by=cls.user)

    def setUp(self):
        models.LinkCheckLog.objects.create(platform=self.platform, url=URL, created_by=self.user)

    def check(self):
        return services.check_link_context(platform=self.platform, user=self.user)

    @patch("apps.platforms.services._validate_safe_http_url")
    @patch(
        "apps.platforms.services._perform_link_check",
        return_value=services.LinkCheckOutcome(None, False, Reason.CERTIFICATE_HOSTNAME),
    )
    def test_reason_is_stored_and_displayed(self, perform, validate):
        log = self.check()
        self.assertEqual(log.check_reason, Reason.CERTIFICATE_HOSTNAME)
        self.assertEqual(log.get_check_reason_display(), "Certificado no válido para este dominio")
        self.assertEqual(log.fail_count, 1)

    @patch("apps.platforms.services._validate_safe_http_url")
    @patch("apps.platforms.services._perform_link_check", return_value=(503, False))
    def test_legacy_results_without_reason_get_one(self, perform, validate):
        self.assertEqual(self.check().check_reason, Reason.HTTP_ERROR)

    @patch("apps.platforms.services._perform_link_check")
    @patch(
        "apps.platforms.services._validate_safe_http_url",
        side_effect=services.ValidationError({"url": "privada"}),
    )
    def test_blocked_destination_is_explained_without_a_request(self, validate, perform):
        log = self.check()
        self.assertEqual(log.check_reason, Reason.BLOCKED_DESTINATION)
        self.assertFalse(log.is_active)
        perform.assert_not_called()

    @patch("apps.platforms.services._validate_safe_http_url")
    @patch(
        "apps.platforms.services._perform_link_check",
        return_value=services.LinkCheckOutcome(200, True, Reason.INCOMPLETE_CERTIFICATE),
    )
    def test_incomplete_certificate_counts_as_available(self, perform, validate):
        log = self.check()
        self.assertTrue(log.is_active)
        self.assertEqual(log.fail_count, 0)
        self.assertEqual(services.link_verification_status(log), "available")
        self.assertIsNotNone(log.last_check)
        self.assertLessEqual(log.last_check, timezone.now())
