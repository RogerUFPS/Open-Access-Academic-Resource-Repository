"use client";

import { useCallback, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { queryKeys } from "@/shared/query/queryKeys";
import AdminTable from "@/shared/components/AdminTable";
import Button from "@/shared/components/Button";
import FormField from "@/shared/components/FormField";
import MetricCard from "@/shared/components/MetricCard";
import Notice from "@/shared/components/Notice";
import { formatDate, getHarvests, getHarvestSourceCount, getUpcomingSchedules } from "@/features/admin/harvesting/harvesting";
import HarvestExecutions from "./HarvestExecutions";
import { useFilterOptions } from "@/features/admin/harvesting/queries";
import { ScheduleFiltersEditor, ScheduleFiltersSummary } from "./ScheduleFilters";
import { useHarvestingApi } from "./HarvestingProvider";
import { clampPage, sanitizePageValue } from "@/shared/utils/pagination";
import HelpTip from "@/shared/components/HelpTip";

const FREQUENCIES = { once: "Única", daily: "Diaria", weekly: "Semanal", monthly: "Mensual" };
const SCHEDULE_PAGE_SIZE = 10;

const scheduleColumns = [
  { key: "platforms", label: "FUENTES", help: "Bases de datos de las que se importan revistas.", width: "18%", render: (row) => row.platform_names?.join(", ") || row.platforms.map((id) => `Plataforma ${id}`).join(", ") },
  { key: "frequency", label: "FRECUENCIA", help: "Cada cuánto se repite la cosecha.", width: "11%", render: (row) => FREQUENCIES[row.frequency] || row.frequency },
  { key: "start_date", label: "FECHA INICIAL", help: "Próxima o primera fecha de ejecución (hora de Bogotá).", width: "16%", muted: true, render: (row) => formatDate(row.start_date) },
  { key: "limits", label: "LÍMITES POR FUENTE", help: "Máximo de revistas o minutos por ejecución; se detiene con el primero.", width: "17%", render: (row) => [
    row.max_quantity == null ? null : `${row.max_quantity} revistas`,
    row.stop_after_minutes == null ? null : `${row.stop_after_minutes} minutos`,
  ].filter(Boolean).join(" · ") },
];

// Datos en caché: al volver a la pestaña se muestra lo último visto y se
// revalida en segundo plano. El sondeo se pausa con la pestaña oculta.
function useHarvestData(queryKey, loadData, refetchInterval = false) {
  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) => loadData(signal),
    refetchInterval: typeof refetchInterval === "function"
      ? (current) => refetchInterval(current.state.data)
      : refetchInterval,
  });
  // Solo hay aviso de carga cuando no existe nada en caché para esta clave.
  const loading = query.isPending || (query.isError && query.isFetching);
  const error = query.isError && !query.isFetching ? query.error?.message || "Error al cargar los datos." : "";
  const { refetch } = query;
  const refresh = useCallback(() => { refetch(); }, [refetch]);
  return { data: query.data, loading, error, refresh };
}

export default function HarvestDashboard() {
  const queryClient = useQueryClient();
  const { deactivateSchedule, runDueSchedules } = useHarvestingApi();
  const [page, setPage] = useState(1);
  const [pageInput, setPageInput] = useState("1");
  const [schedulePage, setSchedulePage] = useState(1);
  const [schedulePageInput, setSchedulePageInput] = useState("1");
  const [executing, setExecuting] = useState(false);
  const [executionFeedback, setExecutionFeedback] = useState(null);
  const [selectedSchedule, setSelectedSchedule] = useState(null);
  const [explanation, setExplanation] = useState("");
  const [deactivating, setDeactivating] = useState(false);
  const [scheduleFeedback, setScheduleFeedback] = useState(null);
  const [editingSchedule, setEditingSchedule] = useState(null);
  const filterOptions = useFilterOptions();
  const requestPending = useRef(false);

  const harvests = useHarvestData(queryKeys.harvests.list(page), (signal) => getHarvests(page, signal), (data) => (
    executing || data?.results.some((row) => ["pending", "running", "pausing"].includes(row.state)) ? 5000 : 30000
  ));
  const upcomingSchedules = useHarvestData(queryKeys.harvests.schedules, getUpcomingSchedules, 30000);
  const sources = useHarvestData(queryKeys.harvests.sourceCount, getHarvestSourceCount);

  // Tras una acción se revalidan todas las páginas de ejecuciones en caché.
  const refreshHarvests = () => queryClient.invalidateQueries({ queryKey: queryKeys.harvests.lists });

  // Si la lista de programaciones se acorta, la página vuelve a la última válida.
  const scheduleCount = upcomingSchedules.data?.length || 0;
  const schedulePages = Math.max(1, Math.ceil(scheduleCount / SCHEDULE_PAGE_SIZE));
  if (upcomingSchedules.data && schedulePage > schedulePages) {
    setSchedulePage(schedulePages);
    setSchedulePageInput(String(schedulePages));
  }

  async function executeDue() {
    if (requestPending.current || harvests.loading || upcomingSchedules.loading) return;
    requestPending.current = true;
    setExecuting(true);
    setExecutionFeedback(null);
    try {
      await runDueSchedules();
      setExecutionFeedback({ variant: "neutral", message: "Solicitud de ejecución procesada. Consulta el estado actualizado en las ejecuciones." });
    } catch (error) {
      setExecutionFeedback({ variant: "error", message: error.message });
    } finally {
      requestPending.current = false;
      setExecuting(false);
      // The result may be uncertain after a timeout; always read the current state.
      setPage(1);
      setPageInput("1");
      refreshHarvests();
      upcomingSchedules.refresh();
    }
  }

  async function deactivate(event) {
    event.preventDefault();
    if (requestPending.current || upcomingSchedules.loading || !selectedSchedule || !explanation.trim()) return;
    requestPending.current = true;
    setDeactivating(true);
    setScheduleFeedback(null);
    try {
      await deactivateSchedule(selectedSchedule.id, explanation);
      setScheduleFeedback({ variant: "success", message: `Programación #${selectedSchedule.id} desactivada.` });
      setSelectedSchedule(null);
      setExplanation("");
    } catch (error) {
      setScheduleFeedback({ variant: "error", message: error.message });
    } finally {
      requestPending.current = false;
      setDeactivating(false);
      upcomingSchedules.refresh();
    }
  }

  const columns = [...scheduleColumns, {
    key: "filters", label: "FILTROS", help: "Criterios que deben cumplir las revistas importadas.", width: "20%", render: (row) => <ScheduleFiltersSummary filters={row.selection_filters} filterOptions={filterOptions.data} />,
  }, {
    key: "actions", label: "ACCIONES", help: "Filtros: edita los criterios. Desactivar: detiene futuras ejecuciones.", width: "18%", render: (row) => (
      <div className="flex flex-wrap gap-2">
      <Button variant="quiet" size="small" disabled={upcomingSchedules.loading || Boolean(upcomingSchedules.error) || executing || deactivating} aria-label={`Editar filtros de la programación #${row.id}`} onClick={() => {
        setEditingSchedule(row);
        setSelectedSchedule(null);
        setScheduleFeedback(null);
      }}>Filtros</Button>
      <Button variant="quiet" size="small" disabled={upcomingSchedules.loading || Boolean(upcomingSchedules.error) || executing || deactivating} aria-label={`Desactivar programación #${row.id}`} onClick={() => {
        setEditingSchedule(null);
        setSelectedSchedule(row);
        setExplanation("");
        setScheduleFeedback(null);
      }}>Desactivar</Button>
      </div>
    ),
  }];

  function changePage(nextPage, schedules = false) {
    if (schedules) {
      const safePage = clampPage(nextPage, schedulePages);
      setSchedulePage(safePage);
      setSchedulePageInput(String(safePage));
      return;
    }
    const safePage = clampPage(nextPage, Math.max(1, harvests.data?.total_pages ?? 1));
    setPage(safePage);
    setPageInput(String(safePage));
  }

  function submitPageNumber() {
    const result = sanitizePageValue(pageInput, Math.max(1, harvests.data?.total_pages ?? 1));
    if (!result.valid) {
      setPageInput(String(clampPage(page, Math.max(1, harvests.data?.total_pages ?? 1))));
      return;
    }
    const nextPage = result.page;
    if (nextPage !== page) setPage(nextPage);
    setPageInput(String(nextPage));
  }

  function submitSchedulePageNumber() {
    const result = sanitizePageValue(schedulePageInput, schedulePages);
    if (!result.valid) {
      setSchedulePageInput(String(clampPage(schedulePage, schedulePages)));
      return;
    }
    const nextPage = result.page;
    if (nextPage !== schedulePage) setSchedulePage(nextPage);
    setSchedulePageInput(String(nextPage));
  }

  const runs = harvests.data?.results || [];
  const schedules = upcomingSchedules.data?.slice((schedulePage - 1) * SCHEDULE_PAGE_SIZE, schedulePage * SCHEDULE_PAGE_SIZE) || [];
  const totals = runs.reduce((sum, row) => ({
    added: sum.added + row.records_added, updated: sum.updated + row.records_updated, failed: sum.failed + row.records_failed,
  }), { added: 0, updated: 0, failed: 0 });
  const showHarvests = Boolean(harvests.data);

  return (
    <div className="flex-1 bg-[#F7F8FA] font-sans text-sm leading-[22px] text-[#171A1F]">
      <div className="flex w-full flex-col gap-5">
        <div className="flex min-h-12 flex-col items-start justify-between gap-5 min-[901px]:flex-row min-[901px]:items-center">
          <h1 className="text-[26px] leading-[34px] font-bold tracking-[-0.3px] min-[541px]:text-[32px] min-[541px]:leading-10">Cosecha y actualización automática <HelpTip text="Importa y actualiza revistas automáticamente desde bases de datos externas." className="align-middle" /></h1>
          <span className="flex shrink-0 items-center gap-2"><Button href="/admin/revistas?estado=pendiente" variant="quiet" className="w-[220px] shrink-0">Ver revistas pendientes</Button><HelpTip text="Revistas cosechadas que aún esperan revisión y publicación." /></span>
        </div>
        <p className="text-sm leading-[22px] text-[#68707C] min-[541px]:text-base min-[541px]:leading-[26px]">Supervisa conectores, ejecuciones y registros modificados.</p>
        <div className="grid grid-cols-2 gap-3 min-[541px]:gap-4 min-[901px]:grid-cols-4">
          <MetricCard value={sources.data ?? "—"} label="Fuentes habilitadas para cosecha" help="Plataformas publicadas marcadas como cosechables." />
          <MetricCard value={showHarvests ? totals.added + totals.updated + totals.failed : "—"} label="Registros contabilizados" help="Total de revistas añadidas, actualizadas o fallidas en las ejecuciones de esta página." />
          <MetricCard value={showHarvests ? totals.updated : "—"} label="Actualizados" help="Revistas existentes cuyos datos se actualizaron." />
          <MetricCard value={showHarvests ? totals.failed : "—"} label="Registros fallidos" help="Revistas que no se pudieron importar por algún error." />
        </div>
        <p className="text-xs text-[#68707C]">Los indicadores de registros corresponden a las ejecuciones de esta página. Fechas en America/Bogota. Ejecuciones actualizadas cada 30 segundos; cada 5 segundos durante ejecuciones activas. Programaciones actualizadas cada 30 segundos.</p>
        {sources.error && <Notice variant="error" live>
          Fuentes habilitadas para cosecha: {sources.error}
          <Button variant="quiet" size="small" disabled={sources.loading} onClick={sources.refresh}>Reintentar fuentes</Button>
        </Notice>}
        <section className="flex min-h-[330px] flex-col gap-3.5 rounded-xl border border-[#DCE0E5] bg-white p-5" aria-labelledby="runs-title" aria-busy={harvests.loading}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="runs-title" className="text-[21px] leading-7 font-semibold min-[541px]:text-2xl min-[541px]:leading-8">Ejecuciones recientes <HelpTip text="Historial de cosechas ejecutadas y su resultado." className="ml-1" /></h2>
            <span className="flex items-center gap-2"><Button variant="quiet" size="small" disabled={harvests.loading} onClick={harvests.refresh}>Actualizar</Button><HelpTip text="Recarga la lista de ejecuciones." /></span>
          </div>
          {harvests.loading && <Notice live>Cargando ejecuciones…</Notice>}
          {harvests.error && <Notice variant="error" live>{harvests.error}</Notice>}
          {showHarvests && <HarvestExecutions rows={runs} onRefresh={refreshHarvests}busy={harvests.loading || Boolean(harvests.error)} />}
          {showHarvests && harvests.data.total_pages > 1 && <div className="flex flex-wrap items-center gap-3">
            <Button variant="quiet" size="small" disabled={harvests.loading || page <= 1} onClick={() => changePage(page - 1)}>Anterior</Button>
            <label className="flex items-center gap-2 text-sm text-[#68707C]">
              <span>Página</span>
              <input
                aria-label="Número de página actual"
                type="number"
                min={1}
                max={harvests.data.total_pages}
                value={pageInput}
                onChange={(event) => setPageInput(event.target.value)}
                onBlur={() => setPageInput(String(clampPage(page, Math.max(1, harvests.data?.total_pages ?? 1))))}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    submitPageNumber();
                  }
                }}
                className="w-14 rounded-md border border-[#DCE0E5] bg-white px-2 py-1 text-center text-sm font-semibold text-[#171A1F] outline-none focus:border-[#A90D27]"
              />
              <span>de {harvests.data.total_pages} · {harvests.data.total_items} ejecuciones</span>
            </label>
            <Button variant="quiet" size="small" disabled={harvests.loading || page >= harvests.data.total_pages} onClick={() => changePage(page + 1)}>Siguiente</Button>
          </div>}
          <div className="mt-auto flex items-center gap-2"><Button href="/admin/cosecha/nueva" className="w-[220px]">Nueva cosecha</Button><HelpTip text="Configura una nueva importación de revistas desde una base de datos." /></div>
        </section>
        <section className="flex flex-col gap-3.5 rounded-xl border border-[#DCE0E5] bg-white p-5" aria-labelledby="schedules-title" aria-busy={upcomingSchedules.loading}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="schedules-title" className="text-[21px] leading-7 font-semibold min-[541px]:text-2xl min-[541px]:leading-8">Programaciones <HelpTip text="Cosechas programadas pendientes o recurrentes." className="ml-1" /></h2>
            <span className="flex items-center gap-2"><Button size="small" disabled={harvests.loading || upcomingSchedules.loading || executing || deactivating} onClick={executeDue}>{executing ? "Ejecutando…" : "Ejecutar cosechas manualmente"}</Button><HelpTip text="Inicia ya todas las programaciones cuya fecha venció." /></span>
          </div>
          <p className="text-xs text-[#68707C]">Se muestran las programaciones únicas que todavía no se han lanzado y las recurrentes para sus próximas ejecuciones.</p>
          <p className="text-xs text-[#68707C]">Inicia ahora todas las programaciones activas cuya fecha ya venció, incluidas las de otras páginas. Las programaciones futuras conservan su fecha.</p>
          {executionFeedback && <Notice variant={executionFeedback.variant} live>{executionFeedback.message}</Notice>}
          {upcomingSchedules.loading && <Notice live>Cargando programaciones…</Notice>}
          {upcomingSchedules.error && <Notice variant="error" live>{upcomingSchedules.error}</Notice>}
          {scheduleFeedback && <Notice variant={scheduleFeedback.variant} live>{scheduleFeedback.message}</Notice>}
          {upcomingSchedules.data && (schedules.length ? <AdminTable caption="Programaciones de cosecha pendientes y recurrentes" columns={columns} rows={schedules} /> : <Notice>No hay programaciones pendientes de cosecha.</Notice>)}
          {editingSchedule && <ScheduleFiltersEditor key={editingSchedule.id} schedule={editingSchedule} onCancel={() => setEditingSchedule(null)} onSaved={(updated) => {
            setScheduleFeedback({ variant: "success", message: `Filtros de la programación #${updated?.id ?? editingSchedule.id} actualizados. Aplican a las próximas ejecuciones.` });
            setEditingSchedule(null);
            upcomingSchedules.refresh();
          }} />}
          {selectedSchedule && <form onSubmit={deactivate} className="flex flex-col gap-3 rounded-lg border border-[#DCE0E5] p-4" aria-busy={deactivating}>
            <p className="font-semibold">Desactivar programación #{selectedSchedule.id}</p>
            <p className="text-xs text-[#68707C]">{selectedSchedule.platform_names?.join(", ")}. Esta programación dejará de generar nuevas ejecuciones. El motivo permite archivarla si tiene registros asociados.</p>
            <FormField id="schedule-deactivation-reason" label="Motivo de desactivación" help="Queda registrado en la bitácora. Es obligatorio." required autoFocus disabled={deactivating} value={explanation} onChange={(event) => setExplanation(event.target.value)} />
            <div className="flex flex-wrap gap-3">
              <Button type="submit" size="small" disabled={deactivating || executing || upcomingSchedules.loading || !explanation.trim()}>{deactivating ? "Desactivando…" : "Confirmar desactivación"}</Button>
              <Button variant="quiet" size="small" disabled={deactivating} onClick={() => { setSelectedSchedule(null); setExplanation(""); }}>Cancelar</Button>
            </div>
          </form>}
          {upcomingSchedules.data && schedulePages > 1 && <div className="flex flex-wrap items-center gap-3">
            <Button variant="quiet" size="small" disabled={upcomingSchedules.loading || schedulePage <= 1} onClick={() => changePage(schedulePage - 1, true)}>Anterior</Button>
            <label className="flex items-center gap-2 text-sm text-[#68707C]">
              <span>Página</span>
              <input
                aria-label="Número de página de programaciones"
                type="number"
                min={1}
                max={schedulePages}
                value={schedulePageInput}
                onChange={(event) => setSchedulePageInput(event.target.value)}
                onBlur={() => setSchedulePageInput(String(clampPage(schedulePage, schedulePages)))}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    submitSchedulePageNumber();
                  }
                }}
                className="w-14 rounded-md border border-[#DCE0E5] bg-white px-2 py-1 text-center text-sm font-semibold text-[#171A1F] outline-none focus:border-[#A90D27]"
              />
              <span>de {schedulePages} · {scheduleCount} programaciones</span>
            </label>
            <Button variant="quiet" size="small" disabled={upcomingSchedules.loading || schedulePage >= schedulePages} onClick={() => changePage(schedulePage + 1, true)}>Siguiente</Button>
          </div>}
        </section>
      </div>
    </div>
  );
}
