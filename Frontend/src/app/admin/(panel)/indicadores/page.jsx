"use client";

import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  BookOpenCheck,
  CalendarDays,
  Clock3,
  FileSpreadsheet,
  FileText,
  Link2,
  Loader2,
  MessageSquareText,
  RefreshCw,
} from "lucide-react";
import Button from "@/shared/components/Button";
import Notice from "@/shared/components/Notice";
import { queryKeys } from "@/shared/query/queryKeys";
import {
  downloadIndicatorReport,
  formatPublicationMonth,
  getIndicators,
  getMonthlyPublicationSeries,
  sortJournalCategories,
} from "@/features/admin/indicators/indicatorsService";
import HelpTip from "@/shared/components/HelpTip";

const numberFormatter = new Intl.NumberFormat("es-CO");
const percentageFormatter = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 });
const monthFormatter = new Intl.DateTimeFormat("es-CO", { month: "short", timeZone: "UTC" });

const SUMMARY_CARDS = [
  { key: "published_journals", label: "Revistas publicadas", help: "Revistas activas y visibles en el portal.", icon: BookOpenCheck, accent: "bg-[#F8E9EC] text-[#7f1218]" },
  { key: "published_journals_this_month", label: "Publicadas este mes", help: "Revistas publicadas durante el mes en curso.", icon: CalendarDays, accent: "bg-[#EAF2FF] text-[#285A9F]" },
  { key: "pending_journals", label: "Revistas pendientes", help: "Revistas registradas que aún no se han publicado.", icon: Clock3, accent: "bg-[#FFF3DB] text-[#875B0A]" },
];

function MetricTile({ value, label, help, icon: Icon, accent }) {
  return (
    <article className="flex min-h-[140px] items-start justify-between gap-4 rounded-xl border border-[#DCE0E5] bg-white p-5">
      <div className="flex min-w-0 flex-col gap-3">
        <p className="text-[32px] leading-10 font-bold tracking-[-0.3px] text-[#1F242E]">
          {!Number.isFinite(value) ? "—" : numberFormatter.format(value)}
        </p>
        <p className="text-sm leading-5 text-[#68707C]">{label}{help && <HelpTip text={help} className="ml-1.5" />}</p>
      </div>
      <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${accent}`}>
        <Icon className="h-5 w-5" aria-hidden="true" />
      </span>
    </article>
  );
}

function LoadingPanel() {
  return (
    <div role="status" aria-label="Cargando indicadores" className="space-y-5">
      <span className="sr-only">Cargando indicadores administrativos…</span>
      <div className="grid grid-cols-1 gap-4 min-[541px]:grid-cols-2 min-[1100px]:grid-cols-4">
        {Array.from({ length: 4 }, (_, index) => (
          <div key={index} className="h-[140px] animate-pulse rounded-xl border border-[#DCE0E5] bg-white p-5">
            <div className="h-9 w-24 rounded bg-[#EEF0F3]" />
            <div className="mt-5 h-4 w-36 rounded bg-[#EEF0F3]" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-5 min-[900px]:grid-cols-2">
        {Array.from({ length: 5 }, (_, index) => (
          <div key={index} className="h-[330px] animate-pulse rounded-xl border border-[#DCE0E5] bg-white p-5">
            <div className="h-6 w-48 rounded bg-[#EEF0F3]" />
            <div className="mt-8 h-56 rounded bg-[#F7F8FA]" />
          </div>
        ))}
      </div>
    </div>
  );
}

function errorMessage(error) {
  if (error?.status === 401) {
    return "Tu sesión no está autenticada. Inicia sesión nuevamente para consultar los indicadores.";
  }
  if (error?.status === 403) {
    return error.recentAuthRequired
      ? "Debes completar la verificación MFA o volver a autenticarte para consultar los indicadores."
      : "No tienes permiso para consultar los indicadores. Si tu cuenta requiere MFA, complétalo e inténtalo de nuevo.";
  }
  if (error instanceof TypeError || error?.name === "AbortError" || !error?.status) {
    return "No fue posible conectar con el servidor. Revisa tu conexión e inténtalo nuevamente.";
  }
  return "Ocurrió un error inesperado al cargar los indicadores. Inténtalo nuevamente.";
}

function ErrorPanel({ error, retry, loading }) {
  return (
    <section className="rounded-xl border border-[#F2BFC4] bg-white p-6" aria-labelledby="indicators-error-title">
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#A90D27]" aria-hidden="true" />
        <div className="flex-1">
          <h2 id="indicators-error-title" className="font-semibold text-[#1F242E]">
            No se pudieron cargar los indicadores
          </h2>
          <p role="alert" className="mt-1 text-sm leading-6 text-[#68707C]">{errorMessage(error)}</p>
          <Button className="mt-4" size="small" disabled={loading} onClick={retry}>
            <RefreshCw className="mr-2 h-4 w-4" aria-hidden="true" />
            {loading ? "Reintentando…" : "Reintentar"}
          </Button>
        </div>
      </div>
    </section>
  );
}

function LinkAvailability({ availability }) {
  const percentage = availability?.percentage;
  const available = availability?.available;
  const total = availability?.total;
  const hasPercentage = Number.isFinite(percentage);
  const hasCounts = Number.isFinite(available) && Number.isFinite(total);
  const progress = hasPercentage ? Math.min(100, Math.max(0, percentage)) : 0;

  return (
    <article className="flex min-h-[140px] flex-col justify-between gap-4 rounded-xl border border-[#DCE0E5] bg-white p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[32px] leading-10 font-bold tracking-[-0.3px] text-[#1F242E]">
            {!hasPercentage ? "—" : `${percentageFormatter.format(percentage)}%`}
          </p>
          <p className="mt-3 text-sm leading-5 text-[#68707C]">Disponibilidad de enlaces <HelpTip text="Porcentaje de enlaces que respondieron en su última verificación." className="ml-1" /></p>
        </div>
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#E7F5EE] text-[#17643A]">
          <Link2 className="h-5 w-5" aria-hidden="true" />
        </span>
      </div>
      <div>
        <div
          className="h-2 overflow-hidden rounded-full bg-[#EEF0F3]"
          role="progressbar"
          aria-label="Porcentaje de enlaces disponibles"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={hasPercentage ? progress : 0}
        >
          <div className="h-full rounded-full bg-[#218553] transition-[width]" style={{ width: `${progress}%` }} />
        </div>
        <p className="mt-2 text-xs text-[#68707C]">
          {!hasCounts
            ? "Enlaces vigentes no disponibles"
            : `${numberFormatter.format(available)} de ${numberFormatter.format(total)} enlaces vigentes disponibles`}
        </p>
      </div>
    </article>
  );
}

function PublicationsChart({ months }) {
  const orderedMonths = months;
  const chartWidth = 780;
  const chartHeight = 270;
  const left = 48;
  const right = 12;
  const top = 18;
  const bottom = 210;
  const maxCount = Math.max(0, ...orderedMonths.flatMap(({ publications, platforms }) => [publications, platforms]));
  const scaleMax = Math.max(1, maxCount);
  const plotWidth = chartWidth - left - right;
  const slotWidth = orderedMonths.length ? plotWidth / orderedMonths.length : plotWidth;
  const barWidth = Math.min(18, slotWidth * 0.32);
  const gridValues = [scaleMax, Math.ceil(scaleMax / 2), 0].filter((value, index, values) => values.indexOf(value) === index);

  return (
    <section className="min-w-0 rounded-xl border border-[#DCE0E5] bg-white p-4 min-[541px]:p-5" aria-labelledby="publications-title">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="publications-title" className="text-lg leading-7 font-semibold text-[#1F242E]">Publicaciones por mes <HelpTip text="Cantidad de revistas publicadas cada mes." className="ml-1" /></h2>
          <p className="mt-1 text-sm text-[#68707C]">Revistas y plataformas registradas en los últimos 12 meses</p>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs text-[#343A43]" aria-label="Leyenda">
          <span className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-sm bg-[#A90D27]" />Revistas publicadas</span>
          <span className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-sm bg-[#285A9F]" />Plataformas registradas</span>
        </div>
      </div>
      {orderedMonths.length === 0 ? (
        <p className="flex min-h-[230px] items-center justify-center text-sm text-[#68707C]">No hay datos mensuales para mostrar.</p>
      ) : (
        <div className="w-full overflow-x-auto">
          <svg
            viewBox={`0 0 ${chartWidth} ${chartHeight}`}
            className="h-auto min-h-[220px] w-full min-w-[560px]"
            role="img"
            aria-labelledby="publications-chart-title publications-chart-description"
          >
            <title id="publications-chart-title">Revistas y plataformas por mes</title>
            <desc id="publications-chart-description">
              Gráfica de columnas agrupadas con las cantidades de revistas publicadas y plataformas registradas por mes, en orden cronológico.
            </desc>
            {gridValues.map((value) => {
              const y = bottom - (value / scaleMax) * (bottom - top);
              return (
                <g key={value}>
                  <line x1={left} x2={chartWidth - right} y1={y} y2={y} stroke="#E8EAED" strokeDasharray={value === 0 ? undefined : "4 4"} />
                  <text x={left - 10} y={y + 4} textAnchor="end" fill="#68707C" fontSize="11">{numberFormatter.format(value)}</text>
                </g>
              );
            })}
            {orderedMonths.map(({ month, publications, platforms }, index) => {
              const center = left + slotWidth * index + slotWidth / 2;
              const publicationX = center - barWidth - 2;
              const platformX = center + 2;
              const publicationHeight = (publications / scaleMax) * (bottom - top);
              const platformHeight = (platforms / scaleMax) * (bottom - top);
              const label = formatPublicationMonth(month);
              const monthOnly = monthFormatter.format(new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)) - 1, 1)));
              const year = month.slice(0, 4);
              const previousYear = orderedMonths[index - 1]?.month.slice(0, 4);
              return (
                <g key={month}>
                  <title>{`${label}: ${numberFormatter.format(publications)} revistas; ${numberFormatter.format(platforms)} plataformas`}</title>
                  {publications > 0 && <rect x={publicationX} y={bottom - publicationHeight} width={barWidth} height={publicationHeight} rx="3" fill="#A90D27" />}
                  {platforms > 0 && <rect x={platformX} y={bottom - platformHeight} width={barWidth} height={platformHeight} rx="3" fill="#285A9F" />}
                  <text x={center} y={bottom + 24} textAnchor="middle" fill="#68707C" fontSize="11">{monthOnly.replace(".", "")}</text>
                  {(index === 0 || year !== previousYear) && (
                    <text x={center} y={bottom + 40} textAnchor="middle" fill="#68707C" fontSize="9">{year}</text>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </section>
  );
}

function categoryLabelLines(name) {
  const words = String(name ?? "Sin nombre").split(/\s+/);
  const lines = [];
  let current = "";
  words.forEach((word) => {
    const next = current ? `${current} ${word}` : word;
    if (next.length > 12 && current) {
      lines.push(current);
      current = word;
    } else {
      current = next;
    }
  });
  if (current) lines.push(current);
  if (lines.length > 2) return [lines[0], `${lines[1].slice(0, 10)}…`];
  return lines;
}

function JournalCategoryChart({ categories, title, id }) {
  const orderedCategories = sortJournalCategories(categories ?? []);
  const chartWidth = Math.max(640, orderedCategories.length * 86);
  const chartHeight = 300;
  const left = 42;
  const right = 12;
  const top = 20;
  const bottom = 220;
  const plotWidth = chartWidth - left - right;
  const slotWidth = orderedCategories.length ? plotWidth / orderedCategories.length : plotWidth;
  const barWidth = Math.min(38, slotWidth * 0.52);
  const maxCount = Math.max(0, ...orderedCategories.map(({ journals }) => (
    Number.isFinite(journals) && journals >= 0 ? journals : 0
  )));
  const scaleMax = Math.max(1, maxCount);
  const gridValues = [scaleMax, Math.ceil(scaleMax / 2), 0].filter((value, index, values) => values.indexOf(value) === index);

  return (
    <section className="min-w-0 rounded-xl border border-[#DCE0E5] bg-white p-4 min-[541px]:p-5" aria-labelledby={`${id}-title`}>
      <div className="mb-4">
        <h2 id={`${id}-title`} className="text-lg leading-7 font-semibold text-[#1F242E]">{title}</h2>
        <p className="mt-1 text-sm text-[#68707C]">Revistas publicadas, ordenadas de mayor a menor</p>
      </div>
      {orderedCategories.length === 0 ? (
        <p className="flex min-h-[280px] items-center justify-center text-sm text-[#68707C]">No hay datos para mostrar.</p>
      ) : (
        <div className="w-full overflow-x-auto">
          <svg
            width={chartWidth}
            height={chartHeight}
            viewBox={`0 0 ${chartWidth} ${chartHeight}`}
            role="img"
            aria-label={`${title}, gráfica de columnas`}
          >
            {gridValues.map((value) => {
              const y = bottom - (value / scaleMax) * (bottom - top);
              return (
                <g key={value}>
                  <line x1={left} x2={chartWidth - right} y1={y} y2={y} stroke="#E8EAED" strokeDasharray={value === 0 ? undefined : "4 4"} />
                  <text x={left - 8} y={y + 4} textAnchor="end" fill="#68707C" fontSize="11">{numberFormatter.format(value)}</text>
                </g>
              );
            })}
            {orderedCategories.map(({ id: categoryId, name, journals }, index) => {
              const count = Number.isFinite(journals) && journals >= 0 ? journals : 0;
              const center = left + slotWidth * index + slotWidth / 2;
              const height = (count / scaleMax) * (bottom - top);
              const lines = categoryLabelLines(name);
              return (
                <g key={categoryId ?? `${name}-${index}`}>
                  <title>{`${name ?? "Sin nombre"}: ${numberFormatter.format(count)} revistas`}</title>
                  {count > 0 && <rect x={center - barWidth / 2} y={bottom - height} width={barWidth} height={height} rx="4" fill="#A90D27" />}
                  <text x={center} y={Math.max(top + 12, bottom - height - 6)} textAnchor="middle" fill="#343A43" fontSize="10">{numberFormatter.format(count)}</text>
                  <text x={center} y={bottom + 22} textAnchor="middle" fill="#68707C" fontSize="10">
                    <title>{name ?? "Sin nombre"}</title>
                    {lines.map((line, lineIndex) => (
                      <tspan key={`${line}-${lineIndex}`} x={center} dy={lineIndex ? 13 : 0}>{line}</tspan>
                    ))}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </section>
  );
}

function ConversationsRanking({ programs }) {
  return (
    <section className="min-w-0 rounded-xl border border-[#DCE0E5] bg-white p-4 min-[541px]:p-5" aria-labelledby="conversations-title">
      <div className="mb-4">
        <h2 id="conversations-title" className="text-lg leading-7 font-semibold text-[#1F242E]">Conversaciones por programa académico <HelpTip text="Chats con el asistente IA agrupados por el programa del usuario." className="ml-1" /></h2>
        <p className="mt-1 text-sm text-[#68707C]">Ranking calculado por el servicio de indicadores</p>
      </div>
      {programs.length === 0 ? (
        <p className="flex min-h-[180px] items-center justify-center text-sm text-[#68707C]">No hay conversaciones por programa para mostrar.</p>
      ) : (
        <ol className="max-h-[360px] divide-y divide-[#EEF0F3] overflow-y-auto">
          {programs.map(({ rank, name, conversations }, index) => (
            <li key={`${rank}-${name}-${index}`} className="flex items-center gap-3 py-3 first:pt-1 last:pb-1">
              <span className="flex h-9 min-w-9 shrink-0 items-center justify-center rounded-full bg-[#F8E9EC] px-2 text-sm font-bold tabular-nums text-[#7f1218]">
                {rank == null ? "—" : numberFormatter.format(rank)}
              </span>
              <span className="min-w-0 flex-1 text-sm leading-5 text-[#343A43] [overflow-wrap:anywhere]">{name ?? "Programa sin nombre"}</span>
              <span className="shrink-0 text-right">
                <span className="block text-base font-semibold tabular-nums text-[#1F242E]">
                  {Number.isFinite(conversations) && conversations >= 0 ? numberFormatter.format(conversations) : "—"}
                </span>
                <span className="text-xs text-[#68707C]">conversaciones</span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function FrequentQueries({ queries }) {
  return (
    <section className="min-w-0 rounded-xl border border-[#DCE0E5] bg-white p-4 min-[541px]:p-5" aria-labelledby="frequent-queries-title">
      <div className="mb-4 flex items-start gap-3">
        <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EAF2FF] text-[#285A9F]">
          <MessageSquareText className="h-4 w-4" aria-hidden="true" />
        </span>
        <div>
          <h2 id="frequent-queries-title" className="text-lg leading-7 font-semibold text-[#1F242E]">Consultas frecuentes <HelpTip text="Temas más consultados al asistente IA." className="ml-1" /></h2>
          <p className="mt-1 text-sm text-[#68707C]">Las 10 consultas más realizadas</p>
        </div>
      </div>
      {queries.length === 0 ? (
        <p className="flex min-h-[180px] items-center justify-center text-sm text-[#68707C]">No hay consultas frecuentes para mostrar.</p>
      ) : (
        <ol className="max-h-[360px] divide-y divide-[#EEF0F3] overflow-y-auto">
          {queries.slice(0, 10).map(({ prompt, queries: queryCount, conversations }, index) => (
            <li key={`${prompt}-${index}`} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-3 py-3 first:pt-1 last:pb-1">
              <span className="pt-0.5 text-xs font-semibold tabular-nums text-[#68707C]">{String(index + 1).padStart(2, "0")}</span>
              <p className="min-w-0 text-sm leading-5 text-[#343A43] [overflow-wrap:anywhere]">{prompt ?? "Consulta sin texto"}</p>
              <span className="text-right">
                <span className="block text-base font-semibold tabular-nums text-[#1F242E]">
                  {Number.isFinite(queryCount) && queryCount >= 0 ? numberFormatter.format(queryCount) : "—"}
                </span>
                <span className="block text-xs text-[#68707C]">consultas</span>
                {Number.isFinite(conversations) && conversations >= 0 && (
                  <span className="mt-1 block text-xs text-[#68707C]">{numberFormatter.format(conversations)} conversaciones</span>
                )}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function exportErrorMessage(error) {
  if (error?.status === 401) return "Tu sesión expiró. Inicia sesión nuevamente para descargar el reporte.";
  if (error?.status === 403 && error.recentAuthRequired) return "Debes completar la verificación MFA o volver a autenticarte para descargar el reporte.";
  if (error?.status === 403) return "No tienes permiso para exportar indicadores. Verifica tu acceso e inténtalo de nuevo.";
  if (error instanceof TypeError || !error?.status) return "No fue posible conectar con el servidor para descargar el reporte.";
  return error?.message || "Ocurrió un error inesperado al descargar el reporte.";
}

export default function AdminIndicatorsPage() {
  const [downloading, setDownloading] = useState(null);
  const [downloadError, setDownloadError] = useState("");
  const downloadInProgress = useRef(false);
  const indicatorsQuery = useQuery({
    queryKey: queryKeys.indicators.overview,
    queryFn: ({ signal }) => getIndicators(signal),
  });
  const { data, error, isError, isFetching, isPending, refetch } = indicatorsQuery;
  const monthlySeries = getMonthlyPublicationSeries(
    data?.publications_by_month ?? [],
    data?.platforms_by_month ?? [],
  );

  async function handleDownload(format) {
    if (downloadInProgress.current) return;
    downloadInProgress.current = true;
    setDownloading(format);
    setDownloadError("");
    try {
      await downloadIndicatorReport(format);
    } catch (downloadFailure) {
      setDownloadError(exportErrorMessage(downloadFailure));
    } finally {
      downloadInProgress.current = false;
      setDownloading(null);
    }
  }

  if (isPending) return <LoadingPanel />;
  if (isError && !data) {
    return <ErrorPanel error={error} retry={refetch} loading={isFetching} />;
  }

  return (
    <div className="space-y-5 text-[#1F242E]" aria-busy={isFetching}>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-[26px] leading-[34px] font-bold tracking-[-0.3px] min-[541px]:text-[32px] min-[541px]:leading-10">
            Indicadores administrativos <HelpTip text="Estadísticas generales del directorio y del asistente IA." className="align-middle" />
          </h1>
          <p className="mt-2 text-sm leading-6 text-[#68707C] min-[541px]:text-base">
            Resumen de publicaciones, plataformas y actividad académica.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="small"
            disabled={Boolean(downloading)}
            onClick={() => handleDownload("pdf")}
            aria-busy={downloading === "pdf"}
          >
            {downloading === "pdf" ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : <FileText className="mr-2 h-4 w-4" aria-hidden="true" />}
            Descargar PDF
          </Button>
          <Button
            variant="outline"
            size="small"
            disabled={Boolean(downloading)}
            onClick={() => handleDownload("excel")}
            aria-busy={downloading === "excel"}
          >
            {downloading === "excel" ? <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" /> : <FileSpreadsheet className="mr-2 h-4 w-4" aria-hidden="true" />}
            Descargar Excel
          </Button>
          <Button variant="quiet" size="small" disabled={isFetching} onClick={() => refetch()}>
            <RefreshCw className={`mr-2 h-4 w-4 ${isFetching ? "animate-spin" : ""}`} aria-hidden="true" />
            Actualizar
          </Button>
          <HelpTip text="PDF y Excel descargan un informe con estos indicadores. Actualizar recarga los datos." />
        </div>
      </header>

      {downloadError && <Notice variant="error" live>{downloadError}</Notice>}

      {isError && data && (
        <Notice variant="error" live>
          No fue posible actualizar los indicadores. Se mantienen los últimos datos cargados. {errorMessage(error)}
        </Notice>
      )}

      <section aria-label="Resumen de indicadores" className="grid grid-cols-1 gap-4 min-[541px]:grid-cols-2 min-[1100px]:grid-cols-4">
        {SUMMARY_CARDS.map(({ key, label, help, icon, accent }) => (
          <MetricTile key={key} value={data?.[key]} label={label} help={help} icon={icon} accent={accent} />
        ))}
        <LinkAvailability availability={data?.link_availability} />
      </section>

      <div className="grid min-w-0 grid-cols-1 gap-5 min-[900px]:grid-cols-2">
        <PublicationsChart months={monthlySeries} />
        <JournalCategoryChart id="areas" title="Revistas por área de conocimiento" categories={data?.journals_by_knowledge_area ?? []} />
        <JournalCategoryChart id="programs" title="Revistas por programa académico" categories={data?.journals_by_academic_program ?? []} />
        <ConversationsRanking programs={data?.conversations_by_program ?? []} />
        <FrequentQueries queries={data?.frequent_queries ?? []} />
      </div>
      <p className="flex items-center gap-2 text-xs text-[#68707C]">
        <Activity className="h-4 w-4 shrink-0" aria-hidden="true" />
        Datos consultados desde los indicadores administrativos del directorio.
      </p>
    </div>
  );
}
