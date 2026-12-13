from django.test import TestCase

from apps.catalog.models import (
    AcademicProgram,
    Language,
    SharedAcademicProgramKnowledgeArea,
)
from apps.platforms import models, services


class SeededHarvestPlatformTests(TestCase):
    def test_seeded_article_search_syntax_enables_phrases_without_wildcards(self):
        for name in ("DOAJ", "OpenAlex"):
            with self.subTest(platform=name):
                syntax = models.Platform.objects.get(name__iexact=name).valid_sintaxis
                self.assertTrue(syntax.parenthesis)
                self.assertEqual(set(syntax.booleans), {"AND", "OR", "NOT"})
                self.assertEqual(syntax.fields.get("phrase"), '"{}"')
                self.assertNotIn("truncation", syntax.fields)

    def test_doaj_and_openalex_are_published_with_delivery_image(self):
        expected = {
            "DOAJ": {
                "country": "DK",
                "institution": "DOAJ Foundation",
                "start_year": 2003,
            },
            "OpenAlex": {
                "country": "US",
                "institution": "OpenAlex",
                "start_year": 2022,
            },
        }
        language_count = Language.objects.count()
        program_count = AcademicProgram.objects.count()
        expected_area_ids = set(
            SharedAcademicProgramKnowledgeArea.objects.values_list(
                "knowledge_area_id", flat=True
            )
        )

        for name, metadata in expected.items():
            with self.subTest(platform=name):
                platform = models.Platform.objects.get(name__iexact=name)
                self.assertEqual(platform.status, models.Platform.Status.PUBLICADO)
                self.assertIsNotNone(platform.validated_at)
                self.assertEqual(platform.validated_by.code, 0)
                self.assertTrue(platform.url_image.endswith("/delivery/v1/temp.png"))
                self.assertEqual(platform.start_period.year, metadata["start_year"])
                self.assertTrue(platform.is_harvestable)
                self.assertIsNotNone(platform.valid_sintaxis_id)

                self.assertTrue(
                    models.SharedPlatformCountry.objects.filter(
                        platform=platform,
                        country__abbreviation=metadata["country"],
                        is_manual=True,
                    ).exists()
                )
                self.assertTrue(
                    models.SharedPlatformSupport.objects.filter(
                        platform=platform,
                        institution__name=metadata["institution"],
                        is_manual=True,
                    ).exists()
                )
                self.assertEqual(
                    models.SharedPlatformLanguage.objects.filter(
                        platform=platform,
                        is_manual=True,
                    ).count(),
                    language_count,
                )
                self.assertEqual(
                    models.SharedPlatformAcademicProgram.objects.filter(
                        platform=platform,
                        is_manual=True,
                    ).count(),
                    program_count,
                )
                self.assertEqual(
                    set(
                        models.SharedPlatformKnowledgeArea.objects.filter(
                            platform=platform,
                            is_derived=True,
                        ).values_list("knowledge_area_id", flat=True)
                    ),
                    expected_area_ids,
                )

                services.validate_platform_for_publication(platform, require_draft=False)
