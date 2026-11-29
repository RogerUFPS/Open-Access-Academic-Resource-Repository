import csv
from copy import copy
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.db.models import Count, Max as django_max, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.data_source import AxDataSource, StrData, StrRef, StrVal
from openpyxl.styles import Alignment, Font, PatternFill
from pypdf import PdfReader, PdfWriter
from drf_spectacular.utils import (
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing
from reportlab.platypus import (
    Paragraph,
    PageBreak,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

from apps.agent.models import ChatTurn, QueryTopic
from apps.agent.services import PENDING
from apps.journal import models as journal_models
from apps.platforms.models import Platform
from apps.platforms import services as platform_services


def _next_month(month):
    if month.month == 12:
        return month.replace(year=month.year + 1, month=1)
    return month.replace(month=month.month + 1)


def _month_range(month):
    start = timezone.make_aware(datetime.combine(month, datetime.min.time()))
    next_month = _next_month(month)
    end = timezone.make_aware(datetime.combine(next_month, datetime.min.time()))
    return start, end


def _get_indicators_data():
    journals = journal_models.Journal.objects.filter(deleted_at__isnull=True)
    published = journals.filter(active=True, validated_at__isnull=False)
    published_platforms = Platform.objects.filter(
        deleted_at__isnull=True,
        status=Platform.Status.PUBLICADO,
        validated_at__isnull=False,
    )
    today = timezone.localdate()
    current_month = today.replace(day=1)
    month_start, month_end = _month_range(current_month)
    months = []
    month = current_month
    for _ in range(12):
        months.append(month)
        month = month.replace(
            year=month.year - 1 if month.month == 1 else month.year,
            month=12 if month.month == 1 else month.month - 1,
        )
    months.reverse()
    range_start, _ = _month_range(months[0])
    _, range_end = _month_range(months[-1])
    journals_per_month = {
        row["month"].strftime("%Y-%m"): row["count"]
        for row in (
            published
            .filter(
                validated_at__gte=range_start,
                validated_at__lt=range_end,
            )
            .annotate(month=TruncMonth("validated_at"))
            .values("month")
            .annotate(count=Count("id"))
        )
    }
    platforms_per_month = {
        row["month"].strftime("%Y-%m"): row["count"]
        for row in (
            published_platforms
            .filter(
                validated_at__gte=range_start,
                validated_at__lt=range_end,
            )
            .annotate(month=TruncMonth("validated_at"))
            .values("month")
            .annotate(count=Count("id"))
        )
    }
    monthly = [
        {
            "month": month.strftime("%Y-%m"),
            "count": journals_per_month.get(month.strftime("%Y-%m"), 0),
            "platform_count": platforms_per_month.get(
                month.strftime("%Y-%m"),
                0,
            ),
        }
        for month in months
    ]

    link_logs = platform_services.current_link_logs()
    total_links = link_logs.count()
    available_links = link_logs.filter(
        last_check__isnull=False,
        is_active=True,
    ).count()
    availability = (
        round(available_links * 100 / total_links, 2)
        if total_links
        else 0
    )

    areas = (
        journal_models.SharedJournalKnowledgeArea.objects
        .filter(
            deleted_at__isnull=True,
            knowledge_area__deleted_at__isnull=True,
            journal__deleted_at__isnull=True,
            journal__active=True,
            journal__validated_at__isnull=False,
        )
        .values("knowledge_area_id", "knowledge_area__name")
        .annotate(journals=Count("journal_id", distinct=True))
        .order_by("knowledge_area__name")
    )
    programs = (
        journal_models.SharedJournalAcademicProgram.objects
        .filter(
            deleted_at__isnull=True,
            academic_program__deleted_at__isnull=True,
            journal__deleted_at__isnull=True,
            journal__active=True,
            journal__validated_at__isnull=False,
        )
        .values("academic_program_id", "academic_program__name")
        .annotate(journals=Count("journal_id", distinct=True))
        .order_by("academic_program__name")
    )
    program_conversations = list(
        QueryTopic.objects.filter(kind="program")
        .values("catalog_id")
        .annotate(
            name=django_max("name"),
            queries=Count("turn", distinct=True),
            conversations=Count("turn__conversation", distinct=True),
        )
        .order_by("-conversations", "-queries", "catalog_id")[:20]
    )
    rank = 0
    last_count = None
    for row in program_conversations:
        if row["conversations"] != last_count:
            rank += 1
            last_count = row["conversations"]
        row["rank"] = rank
    frequent_queries = list(
        ChatTurn.objects.exclude(status__in=PENDING)
        .values("prompt_key")
        .annotate(
            prompt=django_max("prompt"),
            queries=Count("id"),
            conversations=Count("conversation", distinct=True),
        )
        .order_by("-queries", "prompt_key")[:10]
    )

    return {
        "published_journals": published.count(),
        "published_journals_this_month": published.filter(
            validated_at__gte=month_start,
            validated_at__lt=month_end,
        ).count(),
        "pending_journals": journals.filter(
            Q(active=False) | Q(validated_at__isnull=True),
        ).count(),
        "link_availability": {
            "percentage": availability,
            "available": available_links,
            "total": total_links,
        },
        "publications_by_month": monthly,
        "platforms_by_month": [
            {
                "month": item["month"],
                "count": item["platform_count"],
            }
            for item in monthly
        ],
        "journals_by_knowledge_area": [
            {
                "id": area["knowledge_area_id"],
                "name": area["knowledge_area__name"],
                "journals": area["journals"],
            }
            for area in areas
        ],
        "journals_by_academic_program": [
            {
                "id": program["academic_program_id"],
                "name": program["academic_program__name"],
                "journals": program["journals"],
            }
            for program in programs
        ],
        "conversations_by_program": program_conversations,
        "frequent_queries": frequent_queries,
    }


class IndicatorsView(APIView):
    @extend_schema(
        summary="Consultar indicadores administrativos",
        description=(
            "Devuelve en una sola respuesta los indicadores del panel: "
            "revistas y plataformas publicadas por mes, revistas por área y "
            "programa, ranking de conversaciones por programa y consultas "
            "frecuentes."
        ),
        responses=inline_serializer(
            name="IndicatorsResponse",
            fields={
                "published_journals": serializers.IntegerField(),
                "published_journals_this_month": serializers.IntegerField(),
                "pending_journals": serializers.IntegerField(),
                "link_availability": serializers.DictField(),
                "publications_by_month": serializers.ListField(),
                "platforms_by_month": serializers.ListField(),
                "journals_by_knowledge_area": serializers.ListField(),
                "journals_by_academic_program": serializers.ListField(),
                "conversations_by_program": serializers.ListField(),
                "frequent_queries": serializers.ListField(),
            },
        ),
        tags=["Indicadores"],
    )
    def get(self, _request):
        return Response(_get_indicators_data(), status=status.HTTP_200_OK)


class IndicatorsCsvExportView(APIView):
    @extend_schema(
        summary="Exportar indicadores administrativos a CSV",
        description=(
            "Ruta CSV anterior, conservada por compatibilidad. Para incluir "
            "las cuatro secciones y sus gráficos, use /export/excel/."
        ),
        responses={
            200: OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description="Archivo CSV con métricas administrativas.",
            ),
        },
        tags=["Indicadores"],
    )
    def get(self, _request):
        data = _get_indicators_data()
        response = HttpResponse(
            content_type="text/csv; charset=utf-8",
        )
        response["Content-Disposition"] = (
            'attachment; filename="indicadores.csv"'
        )
        response.write("\ufeff")
        writer = csv.writer(response)

        def write_row(*values):
            safe_values = []
            for value in values:
                if isinstance(value, str) and value.lstrip(
                    " \t\r\n"
                ).startswith(("=", "+", "-", "@")):
                    value = f"'{value}"
                safe_values.append(value)
            writer.writerow(safe_values)

        write_row("Indicadores administrativos")
        write_row("Generado", timezone.localtime().isoformat())
        write_row()
        write_row("Indicador", "Valor")
        write_row("Revistas publicadas", data["published_journals"])
        write_row(
            "Publicadas este mes",
            data["published_journals_this_month"],
        )
        write_row("Revistas pendientes", data["pending_journals"])
        link_availability = data["link_availability"]
        write_row(
            "Disponibilidad de enlaces (%)",
            link_availability["percentage"],
        )
        write_row("Enlaces disponibles", link_availability["available"])
        write_row("Enlaces vigentes", link_availability["total"])
        write_row()
        write_row("Publicaciones por mes")
        write_row("Mes", "Revistas")
        for item in data["publications_by_month"]:
            write_row(item["month"], item["count"])
        write_row()
        write_row("Revistas por área de conocimiento")
        write_row("Área de conocimiento", "Revistas")
        for area in data["journals_by_knowledge_area"]:
            write_row(area["name"], area["journals"])
        return response


def _safe_excel_value(value):
    if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(
        ("=", "+", "-", "@")
    ):
        return f"'{value}"
    return value


def _style_excel_sheet(sheet, print_area):
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "A4"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 1
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_options.horizontalCentered = True
    sheet.print_title_rows = "1:3"
    sheet.page_margins.left = 0.25
    sheet.page_margins.right = 0.25
    sheet.page_margins.top = 0.5
    sheet.page_margins.bottom = 0.5
    sheet.oddHeader.center.text = "Programa de Ingeniería de Sistemas - UFPS"
    sheet.oddFooter.left.text = "http://ingsistemas.ufps.edu.co"
    sheet.oddFooter.right.text = "Página &P de &N"
    sheet.print_area = print_area


def _write_excel_title(sheet, title, end_column):
    sheet.merge_cells(
        start_row=1,
        start_column=1,
        end_row=1,
        end_column=end_column,
    )
    cell = sheet.cell(1, 1, title)
    cell.font = Font(name="Arial", size=16, bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="7F1218")
    cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 32


def _write_excel_empty_state(sheet, cell_range, message):
    sheet.merge_cells(cell_range)
    fill = PatternFill("solid", fgColor="F4F5F8")
    for row in sheet[cell_range]:
        for cell in row:
            cell.fill = fill
    cell = sheet[cell_range.split(":")[0]]
    cell.value = message
    cell.font = Font(name="Arial", size=11, italic=True, color="595959")
    cell.alignment = Alignment(
        horizontal="center",
        vertical="center",
        wrap_text=True,
    )


def _write_excel_table(sheet, start_row, start_column, headers, rows):
    header_fill = PatternFill("solid", fgColor="7F1218")
    for column_offset, value in enumerate(headers):
        cell = sheet.cell(start_row, start_column + column_offset, value)
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for row_offset, values in enumerate(rows, start=1):
        for column_offset, value in enumerate(values):
            cell = sheet.cell(
                start_row + row_offset,
                start_column + column_offset,
                _safe_excel_value(value),
            )
            cell.font = Font(name="Arial", size=10)
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def _add_excel_chart(
    sheet,
    chart_type,
    title,
    start_cell,
    data_range,
    categories_range,
    *,
    width: float = 16,
    height: float = 10,
):
    chart = LineChart() if chart_type == "line" else BarChart()
    chart.title = title
    chart.title.overlay = False
    chart.height = height
    chart.width = width
    chart.y_axis.majorGridlines = None
    chart.x_axis.majorGridlines = None
    chart.y_axis.majorTickMark = "none"
    chart.x_axis.majorTickMark = "none"
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.x_axis.tickLblPos = "nextTo"
    chart.y_axis.tickLblPos = "high" if chart_type == "bar" else "nextTo"
    chart.varyColors = False
    chart.add_data(data_range, titles_from_data=True)
    categories_formula = str(categories_range)
    categories = [
        sheet.cell(row, categories_range.min_col).value
        for row in range(
            categories_range.min_row,
            categories_range.max_row + 1,
        )
    ]
    for series in chart.series:
        series.cat = AxDataSource(
            strRef=StrRef(
                f=categories_formula,
                strCache=StrData(
                    ptCount=len(categories),
                    pt=[
                        StrVal(idx=index, v=str(value))
                        for index, value in enumerate(categories)
                    ],
                ),
            )
        )
    if chart_type == "line":
        chart.legend.position = "b"
        chart.legend.overlay = False
        chart.x_axis.title = None
    else:
        chart.legend = None

    if chart_type in {"bar", "column"}:
        chart.type = "col" if chart_type == "column" else "bar"
        chart.gapWidth = 65
        chart.x_axis.majorTickMark = "out"
        chart.y_axis.majorTickMark = "out"
        if chart_type == "bar":
            chart.x_axis.scaling.orientation = "maxMin"
            chart.y_axis.scaling.orientation = "minMax"
            chart.x_axis.axPos = "l"
            chart.y_axis.axPos = "b"
            chart.x_axis.title = None
            chart.y_axis.title = None
        else:
            chart.y_axis.title = "Revistas"
            chart.x_axis.title = None
    else:
        chart.y_axis.title = "Publicaciones"

    palette = ["7F1218", "2D6A9F", "8A6D3B", "4F6F52"]
    for index, series in enumerate(chart.series):
        color = palette[index % len(palette)]
        if chart_type == "line":
            series.graphicalProperties.line.solidFill = color
            series.graphicalProperties.line.width = 25000
            series.marker.symbol = "circle"
            series.marker.size = 5
            series.marker.graphicalProperties.solidFill = color
            series.marker.graphicalProperties.line.solidFill = color
        else:
            series.graphicalProperties.solidFill = color
            series.graphicalProperties.line.solidFill = color
    sheet.add_chart(chart, start_cell)


class IndicatorsExcelExportView(APIView):
    @extend_schema(
        summary="Exportar indicadores administrativos a Excel",
        responses={
            200: OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description=(
                    "Libro Excel con cinco hojas y gráficos de indicadores."
                ),
            ),
        },
        tags=["Indicadores"],
    )
    def get(self, _request):
        data = _get_indicators_data()
        workbook = Workbook()

        monthly_sheet = workbook.active
        monthly_sheet.title = "Publicaciones mensuales"
        _write_excel_title(monthly_sheet, "Publicaciones por mes", 4)
        monthly_rows = [
            [item["month"], item["count"], item["platform_count"]]
            for item in data["publications_by_month"]
        ]
        _write_excel_table(
            monthly_sheet,
            3,
            1,
            ["Mes", "Revistas publicadas", "Plataformas publicadas"],
            monthly_rows,
        )
        monthly_sheet.column_dimensions["A"].width = 18
        monthly_sheet.column_dimensions["B"].width = 24
        monthly_sheet.column_dimensions["C"].width = 27
        _add_excel_chart(
            monthly_sheet,
            "line",
            "Revistas y plataformas publicadas",
            "E4",
            Reference(monthly_sheet, min_col=2, max_col=3, min_row=3, max_row=15),
            Reference(monthly_sheet, min_col=1, min_row=4, max_row=15),
            width=15,
            height=9,
        )
        _style_excel_sheet(monthly_sheet, "A1:M22")

        classification_sheet = workbook.create_sheet("Revistas por áreas")
        _write_excel_title(
            classification_sheet,
            "Revistas publicadas por área de conocimiento",
            4,
        )
        areas = sorted(
            data["journals_by_knowledge_area"],
            key=lambda item: (-item["journals"], item["name"]),
        )
        classification_sheet.column_dimensions["A"].width = 42
        classification_sheet.column_dimensions["B"].width = 14
        classification_sheet.column_dimensions["C"].width = 3
        if areas:
            area_rows = [
                [item["name"], item["journals"]]
                for item in areas
            ]
            _write_excel_table(
                classification_sheet,
                3,
                1,
                ["Área de conocimiento", "Revistas"],
                area_rows,
            )
            _add_excel_chart(
                classification_sheet,
                "column",
                "Revistas por área de conocimiento",
                "D4",
                Reference(
                    classification_sheet,
                    min_col=2,
                    min_row=3,
                    max_row=3 + len(areas),
                ),
                Reference(
                    classification_sheet,
                    min_col=1,
                    min_row=4,
                    max_row=3 + len(areas),
                ),
                width=16,
                height=11,
            )
        else:
            _write_excel_empty_state(
                classification_sheet,
                "A3:M5",
                "No hay revistas publicadas por área de conocimiento.",
            )
        _style_excel_sheet(
            classification_sheet,
            f"A1:M{max(26, 4 + len(areas))}",
        )

        programs = sorted(
            data["journals_by_academic_program"],
            key=lambda item: (-item["journals"], item["name"]),
        )
        program_sheet = workbook.create_sheet("Revistas por programas")
        _write_excel_title(
            program_sheet,
            "Revistas publicadas por programa académico",
            4,
        )
        program_sheet.column_dimensions["A"].width = 42
        program_sheet.column_dimensions["B"].width = 14
        program_sheet.column_dimensions["C"].width = 3
        if programs:
            program_rows = [
                [item["name"], item["journals"]]
                for item in programs
            ]
            _write_excel_table(
                program_sheet,
                3,
                1,
                ["Programa académico", "Revistas"],
                program_rows,
            )
            _add_excel_chart(
                program_sheet,
                "column",
                "Revistas por programa académico",
                "D4",
                Reference(
                    program_sheet,
                    min_col=2,
                    min_row=3,
                    max_row=3 + len(programs),
                ),
                Reference(
                    program_sheet,
                    min_col=1,
                    min_row=4,
                    max_row=3 + len(programs),
                ),
                width=16,
                height=11,
            )
        else:
            _write_excel_empty_state(
                program_sheet,
                "A3:M5",
                "No hay revistas publicadas por programa académico.",
            )
        _style_excel_sheet(
            program_sheet,
            f"A1:M{max(26, 4 + len(programs))}",
        )

        ranking_sheet = workbook.create_sheet("Conversaciones por programa")
        _write_excel_title(
            ranking_sheet,
            "Ranking de conversaciones por programa académico",
            4,
        )
        ranking = data["conversations_by_program"]
        ranking_rows = [
            [
                item["rank"],
                item["name"],
                item["conversations"],
                item["queries"],
            ]
            for item in ranking
        ]
        ranking_sheet.column_dimensions["A"].width = 12
        ranking_sheet.column_dimensions["B"].width = 32
        ranking_sheet.column_dimensions["C"].width = 18
        ranking_sheet.column_dimensions["D"].width = 14
        ranking_sheet.column_dimensions["E"].width = 3
        if ranking:
            _write_excel_table(
                ranking_sheet,
                3,
                1,
                ["Posición", "Programa académico", "Conversaciones", "Consultas"],
                ranking_rows,
            )
            _add_excel_chart(
                ranking_sheet,
                "bar",
                "Conversaciones por programa",
                "F4",
                Reference(
                    ranking_sheet,
                    min_col=3,
                    min_row=3,
                    max_row=3 + len(ranking),
                ),
                Reference(
                    ranking_sheet,
                    min_col=2,
                    min_row=4,
                    max_row=3 + len(ranking),
                ),
                width=13.5,
                height=12,
            )
        else:
            _write_excel_empty_state(
                ranking_sheet,
                "A3:M5",
                "No hay conversaciones clasificadas por programa.",
            )
        _style_excel_sheet(
            ranking_sheet,
            f"A1:M{max(30, 4 + len(ranking))}",
        )

        queries_sheet = workbook.create_sheet("Consultas frecuentes")
        _write_excel_title(
            queries_sheet,
            "Top 10 consultas más frecuentes",
            4,
        )
        frequent_queries = data["frequent_queries"]
        query_rows = [
            [
                item["prompt"],
                item["queries"],
                item["conversations"],
            ]
            for item in frequent_queries
        ]
        queries_sheet.column_dimensions["A"].width = 48
        queries_sheet.column_dimensions["B"].width = 14
        queries_sheet.column_dimensions["C"].width = 18
        queries_sheet.column_dimensions["D"].width = 3
        if frequent_queries:
            _write_excel_table(
                queries_sheet,
                3,
                1,
                ["Consulta", "Frecuencia", "Conversaciones"],
                query_rows,
            )
            _add_excel_chart(
                queries_sheet,
                "bar",
                "Frecuencia de consultas",
                "E4",
                Reference(
                    queries_sheet,
                    min_col=2,
                    min_row=3,
                    max_row=3 + len(frequent_queries),
                ),
                Reference(
                    queries_sheet,
                    min_col=1,
                    min_row=4,
                    max_row=3 + len(frequent_queries),
                ),
                width=14,
                height=12,
            )
        else:
            _write_excel_empty_state(
                queries_sheet,
                "A3:M5",
                "No hay consultas frecuentes disponibles.",
            )
        _style_excel_sheet(
            queries_sheet,
            f"A1:M{max(25, 4 + len(frequent_queries))}",
        )

        output = BytesIO()
        workbook.save(output)
        response = HttpResponse(
            output.getvalue(),
            content_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
        )
        response["Content-Disposition"] = (
            'attachment; filename="indicadores.xlsx"'
        )
        return response


def _pdf_table(rows, styles, column_widths):
    header_style = copy(styles["BodyText"])
    header_style.fontName = "Helvetica-Bold"
    header_style.textColor = colors.white
    cells = [
        [
            Paragraph(
                escape(str(value)),
                header_style if row_index == 0 else styles["BodyText"],
            )
            for value in row
        ]
        for row_index, row in enumerate(rows)
    ]
    table = Table(cells, colWidths=column_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7f1218")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#DCE0E5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor("#F4F5F8"),
        ]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def _pdf_empty_state(message, styles):
    message_style = copy(styles["BodyText"])
    message_style.fontName = "Helvetica-Bold"
    message_style.textColor = colors.HexColor("#7F1218")
    cell = Paragraph(escape(message), message_style)
    state = Table([[cell]], colWidths=[490])
    state.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F5F8")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#D5A5A8")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return state


def _pdf_line_chart(monthly):
    drawing = Drawing(500, 220)
    chart = LinePlot()
    chart.x = 45
    chart.y = 48
    chart.width = 410
    chart.height = 135
    chart.data = [
        [
            (index, item["count"])
            for index, item in enumerate(monthly)
        ],
        [
            (index, item["platform_count"])
            for index, item in enumerate(monthly)
        ],
    ]
    chart.lines[0].strokeColor = colors.HexColor("#7F1218")
    chart.lines[1].strokeColor = colors.HexColor("#2D6A9F")
    chart.lines[0].strokeWidth = 2
    chart.lines[1].strokeWidth = 2
    chart.xValueAxis.valueMin = 0
    chart.xValueAxis.valueMax = max(1, len(monthly) - 1)
    chart.xValueAxis.valueSteps = list(range(len(monthly)))
    chart.xValueAxis.labelTextFormat = lambda value: (
        f"{monthly[min(max(round(value), 0), len(monthly) - 1)]['month'][5:]}/"
        f"{monthly[min(max(round(value), 0), len(monthly) - 1)]['month'][2:4]}"
    )
    chart.xValueAxis.labels.fontSize = 7
    chart.xValueAxis.labels.angle = 40
    chart.yValueAxis.valueMin = 0
    chart.yValueAxis.valueMax = max(
        1,
        max(
            max(item["count"] for item in monthly),
            max(item["platform_count"] for item in monthly),
        ),
    )
    chart.yValueAxis.labels.fontSize = 7
    drawing.add(chart)
    legend = Legend()
    legend.x = 105
    legend.y = 202
    legend.colorNamePairs = [
        (colors.HexColor("#7F1218"), "Revistas"),
        (colors.HexColor("#2D6A9F"), "Plataformas"),
    ]
    legend.fontSize = 8
    drawing.add(legend)
    return drawing


def _pdf_vertical_bar_chart(rows, title):
    if not rows:
        return Paragraph(f"{escape(title)}: sin datos disponibles.")
    drawing = Drawing(500, 220)
    chart = VerticalBarChart()
    chart.x = 50
    chart.y = 65
    chart.width = 425
    chart.height = 125
    chart.data = [[item["journals"] for item in rows]]
    chart.categoryAxis.categoryNames = [
        str(item["name"])[:32] for item in rows
    ]
    chart.categoryAxis.labels.fontSize = 6
    chart.categoryAxis.labels.angle = 35
    chart.categoryAxis.labels.boxAnchor = "ne"
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = max(
        1,
        max(item["journals"] for item in rows),
    )
    chart.bars[0].fillColor = colors.HexColor("#7F1218")
    chart.barWidth = max(5, min(18, 400 / len(rows) * 0.65))
    drawing.add(chart)
    return drawing


def _pdf_horizontal_bar_chart(rows, title, label_key, value_key):
    if not rows:
        return Paragraph(f"{escape(title)}: sin datos disponibles.")
    drawing = Drawing(500, max(170, 15 * len(rows) + 65))
    chart = HorizontalBarChart()
    chart.x = 175
    chart.y = 35
    chart.width = 295
    chart.height = max(115, 15 * len(rows))
    chart.data = [[item[value_key] for item in rows]]
    chart.categoryAxis.categoryNames = [
        str(item[label_key])[:45] for item in rows
    ]
    chart.categoryAxis.labels.fontSize = 6
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = max(1, max(item[value_key] for item in rows))
    chart.bars[0].fillColor = colors.HexColor("#7F1218")
    drawing.add(chart)
    return drawing


def _pdf_template_path():
    return (
        Path(__file__).resolve().parent
        / "assets"
        / "indicators_template.pdf"
    )


def _apply_pdf_template(report_content):
    template_path = _pdf_template_path()
    template_reader = PdfReader(str(template_path))
    if not template_reader.pages:
        raise RuntimeError("La plantilla PDF institucional está vacía.")

    template_page = template_reader.pages[0]
    report_reader = PdfReader(BytesIO(report_content))
    writer = PdfWriter()
    for report_page in report_reader.pages:
        report_page.merge_page(copy(template_page), over=False)
        writer.add_page(report_page)

    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class IndicatorsPdfExportView(APIView):
    @extend_schema(
        summary="Exportar indicadores administrativos a PDF",
        responses={
            200: OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description=(
                    "Reporte PDF institucional con cuatro secciones y "
                    "gráficos de indicadores."
                ),
            ),
        },
        tags=["Indicadores"],
    )
    def get(self, _request):
        data = _get_indicators_data()
        output = BytesIO()
        styles = getSampleStyleSheet()
        styles["BodyText"].fontSize = 8
        styles["BodyText"].leading = 10
        styles["BodyText"].textColor = colors.HexColor("#252525")
        styles["Heading2"].textColor = colors.HexColor("#7F1218")
        styles["Heading2"].fontName = "Helvetica-Bold"
        styles["Heading2"].fontSize = 14
        styles["Heading2"].leading = 18
        styles["Heading2"].spaceAfter = 7
        styles["Heading3"].textColor = colors.HexColor("#333333")
        styles["Heading3"].fontName = "Helvetica-Bold"
        styles["Heading3"].fontSize = 10
        styles["Heading3"].leading = 13
        styles["Heading3"].spaceBefore = 4
        styles["Heading3"].spaceAfter = 4
        template_page = PdfReader(str(_pdf_template_path())).pages[0]
        page_size = (
            float(template_page.mediabox.width),
            float(template_page.mediabox.height),
        )
        document = SimpleDocTemplate(
            output,
            pagesize=page_size,
            leftMargin=42,
            rightMargin=42,
            topMargin=120,
            bottomMargin=52,
            title="Indicadores administrativos",
            author="Programa de Ingeniería de Sistemas - UFPS",
        )
        generated = timezone.localtime().strftime("%Y-%m-%d %H:%M %Z")
        monthly_rows = [["Mes", "Revistas", "Plataformas"]]
        monthly_rows.extend([
            [item["month"], item["count"], item["platform_count"]]
            for item in data["publications_by_month"]
        ])
        areas = sorted(
            data["journals_by_knowledge_area"],
            key=lambda item: (-item["journals"], item["name"]),
        )
        programs = sorted(
            data["journals_by_academic_program"],
            key=lambda item: (-item["journals"], item["name"]),
        )
        area_rows = [["Área de conocimiento", "Revistas"]]
        area_rows.extend([
            [item["name"], item["journals"]]
            for item in areas
        ])
        program_rows = [["Programa académico", "Revistas"]]
        program_rows.extend([
            [item["name"], item["journals"]]
            for item in programs
        ])
        ranking_rows = [
            ["Posición", "Programa académico", "Conversaciones", "Consultas"]
        ]
        ranking_rows.extend([
            [
                item["rank"],
                item["name"],
                item["conversations"],
                item["queries"],
            ]
            for item in data["conversations_by_program"]
        ])
        query_rows = [["Consulta frecuente", "Frecuencia", "Conversaciones"]]
        query_rows.extend([
            [item["prompt"], item["queries"], item["conversations"]]
            for item in data["frequent_queries"]
        ])
        story = [
            Paragraph(
                "1. Revistas y plataformas publicadas por mes",
                styles["Heading2"],
            ),
            Paragraph(f"Generado: {escape(generated)}", styles["BodyText"]),
            Paragraph(
                "Conteo mensual según la fecha de validación/publicación.",
                styles["BodyText"],
            ),
            _pdf_line_chart(data["publications_by_month"]),
            _pdf_table(monthly_rows, styles, [125, 170, 195]),
            PageBreak(),
            Paragraph(
                "2. Revistas publicadas por área y programa académico",
                styles["Heading2"],
            ),
            Paragraph(
                "Áreas de conocimiento",
                styles["Heading3"],
            ),
        ]
        if areas:
            story.extend([
                _pdf_vertical_bar_chart(areas[:10], "Revistas por área"),
                Paragraph(
                    "La gráfica muestra las 10 áreas con más revistas; la "
                    "tabla incluye todas las áreas.",
                    styles["BodyText"],
                ),
                _pdf_table(area_rows, styles, [380, 110]),
            ])
        else:
            story.append(_pdf_empty_state(
                "No hay revistas publicadas por área de conocimiento.",
                styles,
            ))

        story.extend([
            PageBreak(),
            Paragraph(
                "2. Revistas publicadas por programa académico",
                styles["Heading2"],
            ),
        ])
        if programs:
            story.extend([
                _pdf_vertical_bar_chart(
                    programs[:10],
                    "Revistas por programa",
                ),
                Paragraph(
                    "La gráfica muestra los 10 programas con más revistas; "
                    "la tabla incluye todos los programas.",
                    styles["BodyText"],
                ),
                _pdf_table(program_rows, styles, [380, 110]),
            ])
        else:
            story.append(_pdf_empty_state(
                "No hay revistas publicadas por programa académico.",
                styles,
            ))

        story.extend([
            PageBreak(),
            Paragraph(
                "3. Ranking de conversaciones por programa académico",
                styles["Heading2"],
            ),
        ])
        conversations = data["conversations_by_program"]
        if conversations:
            story.extend([
                Paragraph(
                    "Ordenado por cantidad de conversaciones; se muestran "
                    "también las consultas asociadas.",
                    styles["BodyText"],
                ),
                _pdf_horizontal_bar_chart(
                    conversations[:10],
                    "Conversaciones por programa",
                    "name",
                    "conversations",
                ),
                Paragraph(
                    "La gráfica muestra los 10 primeros puestos; la tabla "
                    "conserva el ranking completo.",
                    styles["BodyText"],
                ),
                _pdf_table(ranking_rows, styles, [45, 245, 100, 100]),
            ])
        else:
            story.append(_pdf_empty_state(
                "No hay conversaciones clasificadas por programa.",
                styles,
            ))

        story.extend([
            PageBreak(),
            Paragraph(
                "4. Top 10 consultas más frecuentes de los usuarios",
                styles["Heading2"],
            ),
        ])
        if data["frequent_queries"]:
            story.extend([
                Paragraph(
                    "Frecuencia agrupada por consulta normalizada.",
                    styles["BodyText"],
                ),
                _pdf_horizontal_bar_chart(
                    data["frequent_queries"],
                    "Consultas frecuentes",
                    "prompt",
                    "queries",
                ),
                _pdf_table(query_rows, styles, [300, 90, 100]),
            ])
        else:
            story.append(_pdf_empty_state(
                "No hay consultas frecuentes disponibles.",
                styles,
            ))

        document.build(story)

        response = HttpResponse(
            _apply_pdf_template(output.getvalue()),
            content_type="application/pdf",
        )
        response["Content-Disposition"] = (
            'attachment; filename="indicadores.pdf"'
        )
        return response
