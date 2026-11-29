from django.urls import path

from .views import (
    IndicatorsCsvExportView,
    IndicatorsExcelExportView,
    IndicatorsPdfExportView,
    IndicatorsView,
)


urlpatterns = [
    path(
        "export/csv/",
        IndicatorsCsvExportView.as_view(),
        name="indicators-export-csv",
    ),
    path(
        "export/pdf/",
        IndicatorsPdfExportView.as_view(),
        name="indicators-export-pdf",
    ),
    path(
        "export/excel/",
        IndicatorsExcelExportView.as_view(),
        name="indicators-export-excel",
    ),
    path("", IndicatorsView.as_view(), name="indicators"),
]
