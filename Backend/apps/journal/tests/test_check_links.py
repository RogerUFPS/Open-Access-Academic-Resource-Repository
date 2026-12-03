"""POST /api/journals/{id}/check-links/ y estado de verificación de las asociaciones.

El endpoint solo encola (202, prioridad 9); el resultado se lee en el detalle
de la revista cuando el worker termina.
"""

from unittest.mock import patch

from rest_framework.test import APITestCase

from apps.account.models import User
from apps.core.testing import satisfy_superadmin_mfa
from apps.journal import models
from apps.platforms import link_queue
from apps.platforms.models import LinkCheckLog, LinkCheckRun, Platform
from apps.platforms.testing import accept_link_check_requests, run_link_check_round

CHECK_PERMISSION = {"platforms": {"platforms": {"check_link": True}}}
DOWN_URLS = {"https://8.8.8.8/caida/revista"}


def fake_check(url):
    """Responde 500 para las URLs caídas y 200 para el resto, sin red."""
    return (500, False) if url in DOWN_URLS else (200, True)


@patch("apps.platforms.services._validate_safe_http_url")
@patch("apps.platforms.services._perform_link_check", side_effect=fake_check)
class JournalCheckLinksTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            email="verificar-revista@test.local",
            password="Contrasena-Fuerte-2026",
            full_name="Verificar revista",
            is_superadmin=True,
        )
        cls.journal = models.Journal.objects.create(
            issn="7070-0001", title="Revista a verificar", created_by=cls.admin,
        )
        cls.serving = cls.associate("sirve", "https://8.8.8.8/sirve/revista")
        cls.down = cls.associate("caida", "https://8.8.8.8/caida/revista")
        cls.draft = cls.associate(
            "borrador", "https://8.8.8.8/borrador/revista", status=Platform.Status.BORRADOR,
        )
        cls.without_url = cls.associate("sin-url", None)
        # Otra revista en la misma plataforma: su URL no entra en esta verificación.
        other = models.Journal.objects.create(issn="7070-0002", title="Otra", created_by=cls.admin)
        cls.other_relation = models.SharedJournalPlatform.objects.create(
            journal=other, platform=cls.serving.platform, created_by=cls.admin,
        )
        LinkCheckLog.objects.create(
            platform=cls.serving.platform, journal_platform=cls.other_relation,
            url="https://8.8.8.8/otra/revista", created_by=cls.admin,
        )

    @classmethod
    def associate(cls, name, journal_url, status=Platform.Status.PUBLICADO):
        platform = Platform.objects.create(name=f"Verificar {name}", status=status, created_by=cls.admin)
        LinkCheckLog.objects.create(
            platform=platform, url=f"https://8.8.8.8/{name}", created_by=cls.admin,
        )
        relation = models.SharedJournalPlatform.objects.create(
            journal=cls.journal, platform=platform, created_by=cls.admin,
        )
        if journal_url:
            LinkCheckLog.objects.create(
                platform=platform, journal_platform=relation, url=journal_url, created_by=cls.admin,
            )
        return relation

    def login(self, user):
        self.client.force_authenticate(user)
        satisfy_superadmin_mfa(self.client)

    def check_links(self, *, process=True):
        with accept_link_check_requests():
            response = self.client.post(f"/api/journals/{self.journal.pk}/check-links/")
        if process and response.status_code == 202:
            run_link_check_round(response.data["run_id"])
        return response

    def detail_items(self):
        response = self.client.get(f"/api/journals/{self.journal.pk}/")
        self.assertEqual(response.status_code, 200)
        return {item["relation_id"]: item for item in response.data["platforms"]}

    def test_request_is_queued_with_specific_priority_and_no_http(self, perform, _safe):
        self.login(self.admin)

        response = self.check_links(process=False)

        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data["mode"], "journal")
        self.assertEqual(response.data["priority"], link_queue.PRIORITY_SPECIFIC)
        run = LinkCheckRun.objects.get(pk=response.data["run_id"])
        self.assertEqual(run.journal, self.journal)
        perform.assert_not_called()

    def test_verifies_every_association_and_reports_which_ones_serve(self, perform, _safe):
        self.login(self.admin)

        self.check_links()

        items = self.detail_items()
        self.assertEqual(set(items), {
            self.serving.pk, self.down.pk, self.draft.pk, self.without_url.pk,
        })
        self.assertEqual(
            (items[self.serving.pk]["public_url_status"], items[self.serving.pk]["journal_url_status"]),
            ("available", "available"),
        )
        self.assertTrue(items[self.serving.pk]["is_serving"])
        self.assertEqual(items[self.down.pk]["journal_url_status"], "unavailable")
        self.assertFalse(items[self.down.pk]["is_serving"])
        # Ambas URLs sirven, pero la plataforma no está publicada.
        self.assertEqual(items[self.draft.pk]["journal_url_status"], "available")
        self.assertFalse(items[self.draft.pk]["is_serving"])
        # Sin URL de la revista no hay nada que verificar.
        self.assertIsNone(items[self.without_url.pk]["journal_url_status"])
        self.assertFalse(items[self.without_url.pk]["is_serving"])
        # La URL de otra revista de la misma plataforma no se verificó.
        other = LinkCheckLog.objects.get(journal_platform=self.other_relation)
        self.assertIsNone(other.last_check)

    def test_uses_the_shared_counter_and_history(self, perform, _safe):
        self.login(self.admin)

        first = self.check_links()
        self.check_links()

        current = LinkCheckLog.objects.filter(journal_platform=self.down).order_by("-created_at", "-pk").first()
        self.assertEqual(current.fail_count, 2)
        self.assertNotEqual(current.check_run_id, first.data["run_id"])  # cada ronda deja su procedencia
        # 4 URLs públicas + 3 URLs de revista por ejecución.
        self.assertEqual(perform.call_count, 14)

    def test_no_association_serves_after_removing_the_only_valid_one(self, perform, _safe):
        self.login(self.admin)
        self.serving.soft_delete(user=self.admin, explanation="Sin la única asociación válida")

        self.check_links()

        self.assertFalse(any(item["is_serving"] for item in self.detail_items().values()))

    def test_requires_link_verification_permission(self, perform, _safe):
        without = User.objects.create_user(email="sin-verificacion@test.local")
        verifier = User.objects.create_user(email="verificador@test.local", permissions=CHECK_PERMISSION)

        self.login(without)
        self.assertEqual(self.check_links(process=False).status_code, 403)

        self.login(verifier)
        self.assertEqual(self.check_links(process=False).status_code, 202)
