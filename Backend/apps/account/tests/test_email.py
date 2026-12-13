from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

import resend

from apps.account.email import EmailDeliveryError, login_link_html, send_email


class ResendEmailTests(SimpleTestCase):
    @override_settings(
        FRONTEND_LOGIN_URL="https://example.org/admin/login",
    )
    def test_credentials_email_login_link_uses_frontend_url(self):
        self.assertEqual(
            login_link_html(),
            (
                '<p><a href="https://example.org/admin/login">'
                "Iniciar sesión</a></p>"
                "<p>https://example.org/admin/login</p>"
            ),
        )

    @override_settings(FRONTEND_LOGIN_URL='https://example.org/login?x="unsafe"')
    def test_credentials_email_escapes_login_url_for_html(self):
        self.assertIn('x=&quot;unsafe&quot;', login_link_html())

    def test_login_link_requires_an_absolute_http_url(self):
        for url in ("", "/admin/login", "ftp://example.org/admin/login"):
            with self.subTest(url=url), override_settings(FRONTEND_LOGIN_URL=url):
                with self.assertRaisesRegex(EmailDeliveryError, "FRONTEND_LOGIN_URL"):
                    login_link_html()

    @override_settings(
        RESEND_API_KEY="re_test_key",
        DEFAULT_FROM_EMAIL="Biblioteca <noreply@example.org>",
    )
    @patch("apps.account.email.resend.Emails.send")
    def test_sends_html_using_resend_sdk(self, send):
        send.return_value = {"id": "email_123"}

        response = send_email(
            "reader@example.org",
            "Invitación",
            "<p>Bienvenida</p>",
        )

        self.assertEqual(response, {"id": "email_123"})
        send.assert_called_once_with({
            "from": "Biblioteca <noreply@example.org>",
            "to": ["reader@example.org"],
            "subject": "Invitación",
            "html": "<p>Bienvenida</p>",
        })
        self.assertEqual(resend.api_key, "re_test_key")

    @override_settings(RESEND_API_KEY="")
    def test_reports_missing_api_key(self):
        with self.assertRaises(EmailDeliveryError):
            send_email("reader@example.org", "Asunto", "<p>Contenido</p>")

    @override_settings(RESEND_API_KEY="test", DEFAULT_FROM_EMAIL="noreply@example.org")
    @patch("apps.account.email.resend.Emails.send")
    def test_broadcast_recipients_are_only_in_bcc(self, send):
        recipients = ["first@example.org", "second@example.org"]
        send_email("noreply@example.org", "Alerta", "<p>Resumen</p>", bcc=recipients)
        message = send.call_args.args[0]
        self.assertEqual(message["to"], ["noreply@example.org"])
        self.assertEqual(message["bcc"], recipients)

    @override_settings(RESEND_API_KEY="re_test_key")
    @patch(
        "apps.account.email.resend.Emails.send",
        side_effect=resend.exceptions.ResendError(
            500,
            "internal_server_error",
            "provider error",
            "Check the Resend configuration.",
        ),
    )
    def test_wraps_resend_api_errors(self, _send):
        with self.assertRaisesRegex(EmailDeliveryError, "provider error"):
            send_email("reader@example.org", "Asunto", "<p>Contenido</p>")
