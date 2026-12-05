from django.db.models import Count, Q
from django.test import TestCase

from apps.catalog.models import AcademicProgram, Language
from apps.harvesting.models import Harvest, HarvestJournal
from apps.journal.models import Journal


class ProgramJournalSeedTests(TestCase):
    def test_every_program_has_two_hundred_complete_seeded_journals(self):
        coverage = dict(
            AcademicProgram.objects.annotate(
                journal_count=Count("journal_links", distinct=True)
            ).values_list("name", "journal_count")
        )
        self.assertEqual(len(coverage), 52)
        self.assertGreaterEqual(min(coverage.values()), 200)

        seeded_harvests = Harvest.objects.order_by("-pk")[:4]
        selected_ids = HarvestJournal.objects.filter(
            harvest__in=seeded_harvests
        ).values_list("journal_id", flat=True)
        selected = Journal.objects.filter(pk__in=selected_ids).annotate(
            language_count=Count("language_links", distinct=True),
            country_count=Count("country_links", distinct=True),
            material_count=Count("material_type_links", distinct=True),
            program_count=Count("academic_program_links", distinct=True),
            license_count=Count("license_links", distinct=True),
            platform_count=Count("platform_links", distinct=True),
            checked_url_count=Count(
                "platform_links__link_check_logs",
                filter=Q(platform_links__link_check_logs__last_check__isnull=False),
                distinct=True,
            ),
        )
        self.assertEqual(selected.count(), 997)
        self.assertEqual(selected.filter(active=True).count(), 905)
        self.assertEqual(selected.filter(active=False).count(), 92)
        self.assertFalse(selected.filter(active=True, validated_at=None).exists())
        self.assertFalse(selected.filter(url_image=None).exists())
        self.assertFalse(selected.filter(publication_date=None).exists())
        self.assertFalse(selected.filter(editorial=None).exists())
        self.assertFalse(selected.filter(language_count=0).exists())
        self.assertFalse(selected.filter(country_count=0).exists())
        self.assertFalse(selected.filter(material_count=0).exists())
        self.assertFalse(selected.filter(program_count=0).exists())
        self.assertFalse(selected.filter(license_count=0).exists())
        self.assertFalse(selected.filter(platform_count=0).exists())
        self.assertFalse(selected.filter(checked_url_count=0).exists())
        self.assertTrue(Language.objects.filter(abbreviation="sr").exists())

        self.assertEqual(
            sum(item.records_added for item in seeded_harvests),
            997,
        )
        self.assertEqual(
            HarvestJournal.objects.filter(harvest__in=seeded_harvests).count(),
            997,
        )
