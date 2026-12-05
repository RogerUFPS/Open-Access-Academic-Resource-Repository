import importlib
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from apps.journal.models import Journal
from apps.platforms.models import LinkCheckLog, Platform


class DeliveryPublicationUpgradeTests(TestCase):
    def publish(self):
        migration = importlib.import_module("apps.platforms.migrations.0018_publish_delivery_catalog")
        migration.publish(apps, SimpleNamespace(connection=connection))

    def test_upgrade_preserves_custom_image_deletions_and_previous_unpublication(self):
        journals = list(Journal.objects.filter(active=True)[:3])
        image, deleted, unpublished = journals
        Journal.objects.filter(pk=image.pk).update(
            url_image="https://custom.example.org/logo.png", url_image_thumbnail="https://custom.example.org/thumb.webp",
            active=False, validated_at=None, validated_by=None)
        Journal.objects.filter(pk=deleted.pk).update(deleted_at=timezone.now())
        Journal.objects.filter(pk=unpublished.pk).update(active=False)
        self.publish()
        image.refresh_from_db()
        deleted.refresh_from_db()
        unpublished.refresh_from_db()
        self.assertTrue(image.active)
        self.assertEqual(image.url_image, "https://custom.example.org/logo.png")
        self.assertEqual(image.url_image_thumbnail, "https://custom.example.org/thumb.webp")
        self.assertIsNotNone(deleted.deleted_at)
        self.assertFalse(unpublished.active)

    def test_upgrade_never_invents_link_checks_or_reactivates_obsolete_platform(self):
        before = list(LinkCheckLog.objects.order_by("pk").values("pk", "last_check", "is_active"))
        Platform.objects.filter(name="doaj").update(status="obsoleto")
        self.publish()
        self.assertEqual(Platform.objects.get(name="doaj").status, "obsoleto")
        self.assertEqual(before, list(LinkCheckLog.objects.order_by("pk").values("pk", "last_check", "is_active")))
