import csv
from datetime import timedelta
from io import BytesIO, StringIO
from pathlib import Path
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from rest_framework.test import APIClient

from apps.agent.models import ChatTurn, Conversation, QueryTopic
from apps.account.models import User
from apps.catalog.models import AcademicProgram, KnowledgeArea
from apps.core.testing import archive_seeded_journals_and_platforms
from apps.indicators.views import _pdf_line_chart, _pdf_table
from apps.journal.models import (
    Journal,
    SharedJournalAcademicProgram,
    SharedJournalKnowledgeArea,
)
from apps.platforms.models import Platform


class IndicatorsApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        archive_seeded_journals_and_platforms()
        cls.user = User.objects.create_user(
            email="indicators@example.org",
            password="test-password",
            permissions={
                "indicators": {
                    "indicators": {
                        "view": True,
                    },
                },
            },
        )
        cls.area = KnowledgeArea.objects.create(
            name="Ciencias de datos",
            created_by=cls.user,
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_returns_unified_indicators(self):
        now = timezone.now()
        published = Journal.objects.create(
            issn="1234-5678",
            title="Publicada",
            active=True,
            validated_at=now,
            created_by=self.user,
        )
        SharedJournalKnowledgeArea.objects.create(
            journal=published,
            knowledge_area=self.area,
            is_manual=True,
            created_by=self.user,
        )
        Journal.objects.create(
            issn="8765-4321",
            title="Pendiente",
            active=False,
            created_by=self.user,
        )

        response = self.client.get("/api/indicators/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["published_journals"], 1)
        self.assertEqual(response.data["published_journals_this_month"], 1)
        self.assertEqual(response.data["pending_journals"], 1)
        self.assertEqual(response.data["journals_by_knowledge_area"], [{
            "id": self.area.pk,
            "name": self.area.name,
            "journals": 1,
        }])
        self.assertEqual(len(response.data["publications_by_month"]), 12)

    def test_requires_indicator_permission(self):
        self.user.is_superadmin = False
        self.user.permissions = {}
        self.user.save(update_fields=["is_superadmin", "permissions"])

        for path in (
            "/api/indicators/",
            "/api/indicators/export/csv/",
            "/api/indicators/export/excel/",
            "/api/indicators/export/pdf/",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 403)

    def test_csv_export_contains_dashboard_metrics_and_monthly_data(self):
        published = Journal.objects.create(
            issn="1111-2222",
            title="Publicada en exportación",
            active=True,
            validated_at=timezone.now(),
            created_by=self.user,
        )
        area = KnowledgeArea.objects.create(
            name='=HYPERLINK("https://example.com")',
            created_by=self.user,
        )
        SharedJournalKnowledgeArea.objects.create(
            journal=published,
            knowledge_area=area,
            is_manual=True,
            created_by=self.user,
        )
        Journal.objects.create(
            issn="3333-4444",
            title="Pendiente en exportación",
            active=False,
            created_by=self.user,
        )

        response = self.client.get("/api/indicators/export/csv/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment;", response["Content-Disposition"])
        rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
        self.assertIn(["Revistas publicadas", "1"], rows)
        self.assertIn(["Revistas pendientes", "1"], rows)
        self.assertIn(["Mes", "Revistas"], rows)
        self.assertIn(["Área de conocimiento", "Revistas"], rows)
        self.assertIn(
            ['\'=hyperlink("https://example.com")', "1"],
            rows,
        )
        month_header = rows.index(["Mes", "Revistas"])
        self.assertEqual(len(rows[month_header + 1:month_header + 13]), 12)

    def test_dashboard_includes_platforms_programs_and_chat_analytics(self):
        now = timezone.now()
        journal = Journal.objects.create(
            issn="2222-3333",
            title="Revista para indicadores",
            active=True,
            validated_at=now,
            created_by=self.user,
        )
        platform = Platform.objects.create(
            name="Plataforma para indicadores",
            status=Platform.Status.PUBLICADO,
            validated_at=now,
            created_by=self.user,
        )
        program = AcademicProgram.objects.create(
            name="Ingeniería para indicadores",
            created_by=self.user,
        )
        SharedJournalAcademicProgram.objects.create(
            journal=journal,
            academic_program=program,
            created_by=self.user,
        )
        SharedJournalKnowledgeArea.objects.create(
            journal=journal,
            knowledge_area=self.area,
            is_manual=True,
            created_by=self.user,
        )
        conversation = Conversation.objects.create(
            access_digest="a" * 64,
        )
        turn = ChatTurn.objects.create(
            conversation=conversation,
            client_message_id=uuid4(),
            sequence=1,
            prompt="¿Cómo buscar artículos?",
            prompt_key="buscar-articulos",
            model_name="qwen",
            status="completed",
        )
        QueryTopic.objects.create(
            turn=turn,
            kind="program",
            catalog_id=program.pk,
            name=program.name,
        )

        response = self.client.get("/api/indicators/")

        self.assertEqual(response.status_code, 200)
        this_month = timezone.localdate().strftime("%Y-%m")
        monthly = next(
            row for row in response.data["publications_by_month"]
            if row["month"] == this_month
        )
        self.assertEqual(monthly["count"], 1)
        self.assertEqual(monthly["platform_count"], 1)
        platform_month = next(
            row for row in response.data["platforms_by_month"]
            if row["month"] == this_month
        )
        self.assertEqual(platform_month["count"], 1)
        self.assertEqual(
            response.data["journals_by_knowledge_area"],
            [{"id": self.area.pk, "name": self.area.name, "journals": 1}],
        )
        self.assertEqual(
            response.data["journals_by_academic_program"],
            [{"id": program.pk, "name": program.name, "journals": 1}],
        )
        self.assertEqual(
            response.data["conversations_by_program"],
            [{
                "catalog_id": program.pk,
                "name": program.name,
                "queries": 1,
                "conversations": 1,
                "rank": 1,
            }],
        )
        self.assertEqual(
            response.data["frequent_queries"][0]["prompt"],
            "¿Cómo buscar artículos?",
        )
        pdf_response = self.client.get("/api/indicators/export/pdf/")
        self.assertEqual(pdf_response.status_code, 200)
        self.assertTrue(pdf_response.content.startswith(b"%PDF-"))

    def test_excel_export_has_separate_indicator_sheets_and_charts(self):
        published = Journal.objects.create(
            issn="4444-5555",
            title="Revista Excel",
            active=True,
            validated_at=timezone.now(),
            created_by=self.user,
        )
        program = AcademicProgram.objects.create(
            name="Programa Excel",
            created_by=self.user,
        )
        SharedJournalAcademicProgram.objects.create(
            journal=published,
            academic_program=program,
            created_by=self.user,
        )
        SharedJournalKnowledgeArea.objects.create(
            journal=published,
            knowledge_area=self.area,
            is_manual=True,
            created_by=self.user,
        )
        conversation = Conversation.objects.create(
            access_digest="b" * 64,
        )
        turn = ChatTurn.objects.create(
            conversation=conversation,
            client_message_id=uuid4(),
            sequence=1,
            prompt="Consulta de prueba",
            prompt_key="consulta-prueba",
            model_name="qwen",
            status="completed",
        )
        QueryTopic.objects.create(
            turn=turn,
            kind="program",
            catalog_id=program.pk,
            name=program.name,
        )

        response = self.client.get("/api/indicators/export/excel/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        self.assertIn(".xlsx", response["Content-Disposition"])
        workbook = load_workbook(BytesIO(response.content))
        self.assertEqual(
            workbook.sheetnames,
            [
                "Publicaciones mensuales",
                "Revistas por áreas",
                "Revistas por programas",
                "Conversaciones por programa",
                "Consultas frecuentes",
            ],
        )
        self.assertTrue(all(
            "A1:D1" in {str(cell_range) for cell_range in sheet.merged_cells.ranges}
            for sheet in workbook.worksheets
        ))
        self.assertEqual(
            [
                chart.anchor._from.row + 1
                for sheet in workbook.worksheets
                for chart in sheet._charts
            ],
            [4, 4, 4, 4, 4],
        )
        self.assertEqual(len(workbook["Publicaciones mensuales"]._charts), 1)
        monthly_chart = workbook["Publicaciones mensuales"]._charts[0]
        self.assertIsNone(monthly_chart.x_axis.title)
        self.assertFalse(monthly_chart.legend.overlay)
        self.assertEqual(len(workbook["Revistas por áreas"]._charts), 1)
        self.assertEqual(
            workbook["Revistas por áreas"]._charts[0].type,
            "col",
        )
        self.assertEqual(len(workbook["Revistas por programas"]._charts), 1)
        self.assertEqual(
            workbook["Revistas por programas"]._charts[0].type,
            "col",
        )
        self.assertEqual(
            len(workbook["Conversaciones por programa"]._charts),
            1,
        )
        self.assertEqual(
            workbook["Conversaciones por programa"]._charts[0].type,
            "bar",
        )
        self.assertEqual(len(workbook["Consultas frecuentes"]._charts), 1)
        self.assertEqual(
            workbook["Conversaciones por programa"]["B4"].value,
            program.name,
        )
        ranking_chart = workbook["Conversaciones por programa"]._charts[0]
        self.assertFalse(ranking_chart.title.overlay)
        self.assertIsNone(ranking_chart.legend)
        self.assertIsNone(ranking_chart.x_axis.title)
        self.assertIsNone(ranking_chart.y_axis.title)
        self.assertEqual(ranking_chart.x_axis.scaling.orientation, "maxMin")
        self.assertEqual(ranking_chart.y_axis.scaling.orientation, "minMax")
        self.assertEqual(ranking_chart.x_axis.axPos, "l")
        self.assertEqual(ranking_chart.y_axis.axPos, "b")
        self.assertFalse(ranking_chart.x_axis.delete)
        self.assertFalse(ranking_chart.y_axis.delete)
        self.assertEqual(ranking_chart.x_axis.tickLblPos, "nextTo")
        self.assertEqual(ranking_chart.y_axis.tickLblPos, "high")
        self.assertEqual(ranking_chart.x_axis.majorTickMark, "out")
        self.assertEqual(ranking_chart.y_axis.majorTickMark, "out")
        self.assertTrue(all(
            sheet._charts[0].legend is None
            for sheet in workbook.worksheets[1:]
        ))
        self.assertTrue(all(
            chart_series.cat.strRef is not None
            and chart_series.cat.strRef.strCache is not None
            for sheet in workbook.worksheets
            for chart in sheet._charts
            for chart_series in chart.series
        ))
        self.assertTrue(all(
            chart.x_axis.majorGridlines is None
            and chart.y_axis.majorGridlines is None
            for sheet in workbook.worksheets
            for chart in sheet._charts
        ))

    def test_excel_export_shows_empty_states_without_empty_charts(self):
        response = self.client.get("/api/indicators/export/excel/")

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        self.assertEqual(
            [len(sheet._charts) for sheet in workbook.worksheets],
            [1, 0, 0, 0, 0],
        )
        self.assertEqual(
            workbook["Publicaciones mensuales"]._charts[0].anchor._from.row,
            3,
        )
        self.assertTrue(all(
            sheet.page_setup.fitToWidth == 1
            and sheet.page_setup.fitToHeight == 1
            for sheet in workbook.worksheets
        ))
        empty_states = {
            "Revistas por áreas": (
                "No hay revistas publicadas por área de conocimiento."
            ),
            "Revistas por programas": (
                "No hay revistas publicadas por programa académico."
            ),
            "Conversaciones por programa": (
                "No hay conversaciones clasificadas por programa."
            ),
            "Consultas frecuentes": (
                "No hay consultas frecuentes disponibles."
            ),
        }
        for sheet_name, message in empty_states.items():
            sheet = workbook[sheet_name]
            self.assertEqual(sheet["A3"].value, message)
            self.assertIsNone(sheet["B3"].value)

    def test_pdf_table_headers_use_bold_white_text(self):
        table = _pdf_table(
            [["Indicador"], ["Valor"]],
            getSampleStyleSheet(),
            [100],
        )
        header_style = table._cellvalues[0][0].style
        self.assertEqual(header_style.fontName, "Helvetica-Bold")
        self.assertEqual(header_style.textColor, colors.white)

    def test_pdf_monthly_chart_plots_every_month(self):
        monthly = [
            {"month": f"2026-{month:02}", "count": month, "platform_count": 13 - month}
            for month in range(1, 13)
        ]

        chart = _pdf_line_chart(monthly).contents[0]

        self.assertEqual(
            chart.data[0],
            [(month - 1, month) for month in range(1, 13)],
        )
        self.assertEqual(
            chart.data[1],
            [(month - 1, 13 - month) for month in range(1, 13)],
        )

    def test_pdf_export_returns_a_downloadable_pdf_report(self):
        response = self.client.get("/api/indicators/export/pdf/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF-"))
        from pypdf import PdfReader

        report = PdfReader(BytesIO(response.content))
        template_path = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "indicators_template.pdf"
        )
        template = PdfReader(str(template_path))
        self.assertGreaterEqual(len(report.pages), 5)
        self.assertEqual(
            report.pages[0].mediabox.width,
            template.pages[0].mediabox.width,
        )
        self.assertEqual(
            report.pages[0].mediabox.height,
            template.pages[0].mediabox.height,
        )
        report_text = "\n".join(
            page.extract_text() or ""
            for page in report.pages
        )
        self.assertIn(
            "No hay revistas publicadas por área de conocimiento.",
            report_text,
        )
        self.assertIn(
            "No hay revistas publicadas por programa académico.",
            report_text,
        )
        self.assertIn(
            "No hay conversaciones clasificadas por programa.",
            report_text,
        )
        self.assertIn(
            "No hay consultas frecuentes disponibles.",
            report_text,
        )
        self.assertNotIn("sin datos disponibles", report_text.lower())
