from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.account.models import User
from apps.core.testing import satisfy_superadmin_mfa
from apps.journal.models import Journal, SharedJournalPlatform
from apps.platforms.models import LinkCheckLog, Platform
from apps.platforms.services import current_link_logs, register_link_url
from apps.platforms.testing import accept_link_check_requests, run_link_check_round


class PlatformStructuralLinksTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.get(code=0)
        cls.user.is_superadmin = True
        cls.user.save(update_fields=["is_superadmin"])

    def setUp(self):
        self.client.force_authenticate(user=self.user)
        satisfy_superadmin_mfa(self.client)

    def test_platform_draft_creation_without_public_url_does_not_create_link_log(self):
        response = self.client.post(
            "/api/platforms/", {"name": "Sin URL"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        platform = Platform.objects.get(pk=response.data["id"])
        self.assertEqual(platform.status, Platform.Status.BORRADOR)
        self.assertIsNone(response.data["public_url"])
        self.assertFalse(LinkCheckLog.objects.filter(platform=platform).exists())

    def test_platform_creation_registers_public_url(self):
        response = self.client.post(
            "/api/platforms/",
            {"name": "Con URL", "public_url": "https://8.8.8.8/platform"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        log = LinkCheckLog.objects.get(
            platform_id=response.data["id"],
            journal_platform__isnull=True,
            url="https://8.8.8.8/platform",
        )
        self.assertFalse(log.is_active)
        self.assertIsNone(log.last_check)

    @patch("apps.platforms.services._perform_link_check", return_value=(200, True))
    @patch("apps.platforms.services._validate_safe_http_url")
    def test_check_links_checks_general_and_contextual_urls(self, _safe, _check):
        platform = Platform.objects.create(name="Masivo", created_by=self.user)
        journal = Journal.objects.create(
            issn="9595-9595", title="Journal masivo", created_by=self.user
        )
        link = SharedJournalPlatform.objects.create(
            journal=journal, platform=platform, created_by=self.user
        )
        general = register_link_url(
            platform=platform, url="https://8.8.8.8/platform", user=self.user
        )
        # Verificar la plataforma completa exige su URL general disponible.
        LinkCheckLog.objects.filter(pk=general.pk).update(
            last_check=timezone.now(), is_active=True,
        )
        register_link_url(
            platform=platform, journal_platform=link,
            url="https://8.8.8.8/journal", user=self.user,
        )

        with accept_link_check_requests():
            response = self.client.post(
                f"/api/platforms/{platform.pk}/check-links/", {}, format="json"
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["mode"], "platform")
        run_link_check_round(response.data["run_id"])
        # Vigente de cada contexto (general + revista), producido por esta ronda.
        current = current_link_logs().filter(platform=platform)
        self.assertEqual(current.count(), 2)
        self.assertTrue(all(log.is_active for log in current))
        self.assertTrue(all(log.check_run_id == response.data["run_id"] for log in current))
