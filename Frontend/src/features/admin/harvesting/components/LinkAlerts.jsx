"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import AdminTable from "@/shared/components/AdminTable";
import Badge from "@/shared/components/Badge";
import Button from "@/shared/components/Button";
import FormField from "@/shared/components/FormField";
import Notice from "@/shared/components/Notice";
import { useAccountsApi } from "@/shared/components/AccountsProvider";
import { formatDate, getConfirmedIdsOnPage, getFilteredPlatformIds, getLinkAlertsPage, LINK_ALERTS_PAGE_SIZE } from "@/features/admin/harvesting/harvesting";
import {
  EXTRA_PARAM_KEYS,
  LINK_VIEWS,
  VIEW_PARAM_KEYS,
  buildQueryString,
  canCheckLinks,
  emptySelection,
  httpStatusLabel,
  isEverythingSelected,
  isRowSelected,
  linkActionError,
  linkStatus,
  matchView,
  pickParams,
  relationIdOf,
  resolveLinkResources,
  selectAllFiltered,
  selectionCount,
  setRowsSelected,
  toggleRow,
} from "@/features/admin/harvesting/linkMonitoring";
import { isMissingPage, readPage } from "@/shared/utils/pagination";
import { useHarvestingApi } from "./HarvestingProvider";
import HelpTip from "@/shared/components/HelpTip";

const PAGE_SIZE = LINK_ALERTS_PAGE_SIZE;
const POLL_INTERVAL_MS = 2 * 60 * 1000;
const ASYNC_REFRESH_DELAY_MS = 30 * 1000;
// Máximo de IDs por solicitud de POST /api/platforms/link-check-logs/check/.
const SELECTION_CHUNK = 500;

const SCOPE_OPTIONS = [
  { value: "", label: "Todos los enlaces" },
  { value: "true", label: "Solo URLs generales de plataformas" },
  { value: "false", label: "Solo enlaces de revistas" },
];

function emptyMessage(view) {
  if (view?.key === "caidos") {
    return "No hay caídas confirmadas vigentes. Si llegaste desde un correo de alerta, es posible que el enlace se haya recuperado después de enviarse.";
  }
  return "No hay enlaces para los filtros seleccionados.";
}

function loadErrorMessage(error) {
  if (error?.status === 401) return "La sesión expiró. Inicia sesión nuevamente.";
  if (error?.status === 403) return "Tu cuenta no tiene el permiso platforms.link-check-logs.view para consultar los enlaces.";
  return error?.message || "No se pudieron cargar las verificaciones de enlaces.";
}

function AlertRow({ item, index, resource, confirmed, isHistory, selected, onToggle, busy, canCheck, onVerifyUrl }) {
  const status = linkStatus(item, confirmed);
  const isPlatformLink = relationIdOf(item) === null;
  const name = resource?.name || "Resolviendo recurso…";
  return (
    <tr className={selected ? "bg-[#DFECFF]" : index % 2 ? "bg-[#EEF0F3]" : ""}>
      <td className="h-[54px] px-3 py-[11px] align-middle">
        <div className="flex items-center gap-2">
          <span className="w-6 text-xs text-[#68707C]">{index + 1}</span>
          <input
            type="checkbox"
            aria-label={`Seleccionar ${name}`}
            checked={selected}
            onChange={() => onToggle(item)}
            className="h-4 w-4 accent-[#174C92]"
          />
        </div>
      </td>
      <td className="px-3 py-[11px] align-middle">
        {resource ? (
          <Link href={resource.href} className="break-words font-medium text-[#174C92] hover:underline">
            {resource.name}
          </Link>
        ) : (
          <span className="text-[#68707C]">{name}</span>
        )}
        <p className="mt-1 text-xs font-medium text-[#68707C]">{resource?.context || (isPlatformLink ? "Enlace general de la plataforma" : "Enlace de revista")}</p>
        <p className="mt-1 text-xs break-all text-[#68707C]">{item.url}</p>
      </td>
      <td className="px-3 py-[11px] align-middle">
        <Badge state={status.state}>{status.label}</Badge>
        <p className="mt-1 text-xs text-[#68707C]">
          {item.verification_status === "unverified" ? "Nunca comprobada" : httpStatusLabel(item)}
          {item.verification_status === "unavailable" && ` · ${item.fail_count} ${item.fail_count === 1 ? "fallo consecutivo" : "fallos consecutivos"}`}
        </p>
        {item.check_reason_display && (
          <p className="mt-1 text-xs font-medium text-[#3E4651]">Motivo: {item.check_reason_display}</p>
        )}
        {isHistory && <p className="mt-1 text-xs text-[#68707C]">URL sustituida (no vigente)</p>}
        {item.failure_notified_at && (
          <p className="mt-1 text-xs text-[#68707C]">Aviso por correo enviado el {formatDate(item.failure_notified_at)}</p>
        )}
      </td>
      <td className="px-3 py-[11px] align-middle text-[#68707C]">{item.last_check ? formatDate(item.last_check) : "Sin verificar"}</td>
      {canCheck && !isHistory && (
        <td className="px-3 py-[11px] align-middle">
          <Button variant="secondary" size="small" disabled={busy} aria-label={`Verificar este enlace de ${name}`} onClick={() => onVerifyUrl(item)}>
            Verificar
          </Button>
        </td>
      )}
    </tr>
  );
}

export default function LinkAlerts() {
  const {
    checkAllLinksAsync, checkFailedLinksAsync,
    checkConfirmedLinksAsync, checkSelectedLinks,
  } = useHarvestingApi();
  const accountsApi = useAccountsApi();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const params = useMemo(() => Object.fromEntries(searchParams.entries()), [searchParams]);
  const viewParams = pickParams(params, VIEW_PARAM_KEYS);
  const extraParams = pickParams(params, EXTRA_PARAM_KEYS);
  const filterKey = JSON.stringify({ ...viewParams, ...extraParams });
  const view = matchView(params);
  const hasCurrent = params.current !== undefined;
  const isHistory = params.current === "false";

  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState(1);
  const requestKey = `${filterKey}#${page}#${revision}`;
  const [data, setData] = useState({ key: null, filterKey: null, rows: [], total: 0, totalPages: 1, confirmedIds: new Set(), confirmedCount: 0, error: null });
  const [resources, setResources] = useState(() => new Map());
  const resourceCache = useRef({ platforms: null, journals: new Map() });

  const [selection, setSelection] = useState(emptySelection);
  const [summary, setSummary] = useState({ key: null, count: 0, platformIds: [], linkIds: [], error: null });
  const [feedback, setFeedback] = useState(null);
  const [busy, setBusy] = useState(false);
  const [canCheck, setCanCheck] = useState(null); // null mientras se consultan los permisos
  const requestPending = useRef(false);

  // Si el filtro cambia desde fuera (enlaces, historial), se vuelve a la
  // primera página y se descarta la selección del filtro anterior.
  const [seenFilterKey, setSeenFilterKey] = useState(filterKey);
  if (seenFilterKey !== filterKey) {
    setSeenFilterKey(filterKey);
    setPage(1);
    setSelection(emptySelection());
  }

  // Omitir `current` no equivale a `current=false`: se fuerza la vista vigente.
  useEffect(() => {
    if (!hasCurrent) {
      router.replace(`${pathname}?${buildQueryString({ ...extraParams, current: "true" })}`);
    }
  }, [hasCurrent]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const controller = new AbortController();
    accountsApi
      .me(controller.signal)
      .then((user) => setCanCheck(canCheckLinks(user)))
      .catch(() => setCanCheck(false));
    return () => controller.abort();
  }, [accountsApi]);

  // Una página del servidor; filtros, orden y totales los resuelve el backend.
  useEffect(() => {
    if (!hasCurrent) return undefined;
    const controller = new AbortController();
    const filters = JSON.parse(filterKey);
    const allConfirmed = filters.failure_confirmed === "true";
    // `failure_confirmed` es un filtro, no un campo de la fila: para marcar
    // caídas confirmadas se consulta el mismo filtro acotado a la página.
    const needsConfirmed =
      !allConfirmed &&
      filters.current === "true" &&
      filters.failure_confirmed === undefined &&
      !["available", "unverified"].includes(filters.verification_status);
    const confirmedFilters = { ...filters, failure_confirmed: "true" };

    async function load() {
      const [pageResponse, confirmedTotal] = await Promise.all([
        getLinkAlertsPage(filters, { page, pageSize: PAGE_SIZE }, controller.signal),
        needsConfirmed ? getLinkAlertsPage(confirmedFilters, { pageSize: 1 }, controller.signal) : null,
      ]);
      const { results: rows, totalItems, totalPages } = readPage(pageResponse, PAGE_SIZE);
      let confirmedIds = new Set(allConfirmed ? rows.map((row) => row.id) : []);
      if (needsConfirmed && rows.length && confirmedTotal?.total_items) {
        confirmedIds = await getConfirmedIdsOnPage(rows, controller.signal);
      }
      return {
        rows,
        total: totalItems,
        totalPages,
        confirmedIds,
        confirmedCount: allConfirmed ? totalItems : confirmedTotal?.total_items ?? 0,
      };
    }

    load()
      .then(async (result) => {
        if (controller.signal.aborted) return;
        setData({ key: requestKey, filterKey, ...result, error: null });
        // Nombres de recursos solo para las filas de la página visible.
        const resolved = await resolveLinkResources(result.rows, controller.signal, resourceCache.current);
        if (!controller.signal.aborted) setResources(resolved);
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (isMissingPage(error, page)) {
          setPage(1);
          return;
        }
        setData((current) => ({ ...current, key: requestKey, filterKey, error }));
      });
    return () => controller.abort();
  }, [filterKey, requestKey, hasCurrent, page]);

  // "Todos los filtrados": las plataformas implicadas se calculan recorriendo
  // las páginas del filtro (la API no ofrece un resumen de selección).
  const excludedKey = selection.mode === "all" ? [...selection.excluded.keys()].join(",") : "";
  const summaryKey = `${filterKey}#${revision}#${excludedKey}`;
  const needsSummary = hasCurrent && selection.mode === "all";
  useEffect(() => {
    if (!needsSummary) return undefined;
    const controller = new AbortController();
    const excluded = excludedKey ? excludedKey.split(",") : [];
    getFilteredPlatformIds(JSON.parse(filterKey), excluded, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setSummary({ key: summaryKey, ...result, error: null });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setSummary({ key: summaryKey, count: 0, platformIds: [], linkIds: [], error });
      });
    return () => controller.abort();
  }, [summaryKey, needsSummary]); // eslint-disable-line react-hooks/exhaustive-deps

  const refresh = useCallback(() => setRevision((value) => value + 1), []);

  // Sondeo moderado: solo con la pestaña visible; al volver al primer plano se refresca.
  useEffect(() => {
    let timer = null;
    const start = () => {
      if (timer === null) timer = setInterval(refresh, POLL_INTERVAL_MS);
    };
    const stop = () => {
      clearInterval(timer);
      timer = null;
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") {
        refresh();
        start();
      } else {
        stop();
      }
    };
    if (document.visibilityState === "visible") start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [refresh]);

  // Al cambiar de filtro no se muestran datos de la vista anterior.
  const firstLoad = data.key === null || data.filterKey !== filterKey;
  const reloading = !firstLoad && data.key !== requestKey;
  const { rows, total, confirmedIds, confirmedCount, error } = data;

  const totalPages = Math.max(1, data.totalPages);
  const currentPage = Math.min(page, totalPages);
  const allPageSelected = rows.length > 0 && rows.every((row) => isRowSelected(selection, row));
  const allFilteredSelected = isEverythingSelected(selection, total);
  const summaryCurrent = summary.key === summaryKey;
  // En "todos los filtrados" el servidor confirma cuántas filas siguen coincidiendo.
  const selectedCount = selection.mode === "all" && summaryCurrent && !summary.error
    ? summary.count
    : selectionCount(selection, total);
  // Enlaces exactos seleccionados (IDs de LinkCheckLog vigentes).
  const selectedLinkIds = selection.mode === "all"
    ? (summaryCurrent && !summary.error ? summary.linkIds : [])
    : [...selection.items.keys()].map(Number);
  const selectionPending = selection.mode === "all" && needsSummary && !summaryCurrent;

  const navigate = (nextParams) => {
    setPage(1);
    setSelection(emptySelection());
    setFeedback(null);
    router.replace(`${pathname}?${buildQueryString(nextParams)}`);
  };

  function toggleSelection(row) {
    setSelection((current) => toggleRow(current, row));
  }

  function togglePageSelection(checked) {
    setSelection((current) => setRowsSelected(current, rows, checked));
  }

  async function runAction(action) {
    if (requestPending.current) return;
    requestPending.current = true;
    setBusy(true);
    setFeedback(null);
    try {
      await action();
    } finally {
      requestPending.current = false;
      setBusy(false);
    }
  }

  // Toda verificación es asíncrona (202): se informa el encolado y el listado
  // se refresca después; el resultado lo muestra el propio listado.
  const queued = (what, response) => {
    setFeedback({
      variant: "neutral",
      text: `Verificación iniciada: ${what}${response?.run_id ? ` (ronda #${response.run_id})` : ""}. Los resultados aparecerán en el listado en unos momentos.`,
    });
    setTimeout(refresh, ASYNC_REFRESH_DELAY_MS);
  };

  const verifyLinks = (ids) =>
    runAction(async () => {
      try {
        let last = null;
        for (let start = 0; start < ids.length; start += SELECTION_CHUNK) {
          last = await checkSelectedLinks(ids.slice(start, start + SELECTION_CHUNK));
        }
        queued(`${ids.length} ${ids.length === 1 ? "enlace" : "enlaces"}`, ids.length <= SELECTION_CHUNK ? last : null);
        setSelection(emptySelection());
      } catch (err) {
        setFeedback({ variant: "error", text: linkActionError(err) });
      }
    });

  const verifyUrl = (row) => verifyLinks([row.id]);

  const enqueueOptions = {
    all: {
      scope: "Se encolará la verificación de TODOS los enlaces vigentes del sistema.",
      call: () => checkAllLinksAsync(),
      what: "todos los enlaces vigentes",
    },
    failed: {
      scope: "Se encolarán reintentos de los enlaces vigentes con 1 a 4 fallos consecutivos (no confirmados).",
      call: () => checkFailedLinksAsync(),
      what: "enlaces con 1 a 4 fallos",
    },
    confirmed: {
      scope: "Se volverán a verificar los enlaces vigentes con caída confirmada (5 o más fallos) para comprobar si se recuperaron.",
      call: () => checkConfirmedLinksAsync(),
      what: "caídas confirmadas",
    },
  };

  const enqueue = (kind) => {
    const option = enqueueOptions[kind];
    if (!window.confirm(`${option.scope}\n\nLos resultados aparecerán en el listado a medida que se procesen. ¿Continuar?`)) return;
    runAction(async () => {
      try {
        queued(option.what, await option.call());
      } catch (err) {
        setFeedback({ variant: "error", text: linkActionError(err) });
      }
    });
  };

  const showActions = Boolean(canCheck) && !isHistory;
  const columns = [
    {
      key: "selection",
      label: (
        <div className="flex items-center gap-2">
          <span>Nº</span>
          <input
            type="checkbox"
            aria-label="Seleccionar todas las filas de esta página"
            checked={allPageSelected}
            onChange={(event) => togglePageSelection(event.target.checked)}
            className="h-4 w-4 accent-[#174C92]"
          />
        </div>
      ),
      width: "8%",
    },
    // El historial (URL sustituidas) no admite acciones: sin columna vacía.
    ...(showActions
      ? [
          { key: "resource", label: "RECURSO / CONTEXTO", width: "42%" },
          { key: "status", label: "ESTADO", help: "Resultado de la última verificación del enlace.", width: "26%" },
          { key: "last_check", label: "ÚLTIMO CHEQUEO", help: "Fecha de la última verificación (hora de Bogotá).", width: "14%" },
          { key: "action", label: "ACCIÓN", help: "Verificar encola la comprobación de ese enlace.", width: "10%" },
        ]
      : [
          { key: "resource", label: "RECURSO / CONTEXTO", width: "48%" },
          { key: "status", label: "ESTADO", help: "Resultado de la última verificación del enlace.", width: "28%" },
          { key: "last_check", label: "ÚLTIMO CHEQUEO", help: "Fecha de la última verificación (hora de Bogotá).", width: "16%" },
        ]),
  ];

  let overview = null;
  if (!firstLoad && !error) {
    if (view?.key === "caidos") {
      overview = total
        ? { variant: "error", text: `${total} ${total === 1 ? "caída confirmada vigente" : "caídas confirmadas vigentes"} (5 o más fallos consecutivos).` }
        : { variant: "success", text: "No hay caídas confirmadas vigentes." };
    } else {
      overview = {
        variant: confirmedCount ? "error" : "neutral",
        text: `${total} ${total === 1 ? "enlace" : "enlaces"}${confirmedCount ? ` · ${confirmedCount} con caída confirmada` : ""}.`,
      };
    }
  }

  return (
    <div className="flex-1 bg-[#F7F8FA] font-sans text-sm leading-[22px] text-[#171A1F]">
      <div className="flex w-full flex-col gap-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-[26px] leading-[34px] font-bold tracking-[-0.3px] min-[541px]:text-[32px] min-[541px]:leading-10">
            Disponibilidad de enlaces <HelpTip text="Monitorea si las URLs de plataformas y revistas siguen respondiendo." className="align-middle" />
          </h1>
          <div className="flex items-center gap-2">
            {reloading && <span className="text-xs text-[#68707C]" role="status">Actualizando…</span>}
            <Button variant="quiet" size="small" disabled={busy || reloading} onClick={() => {
              resourceCache.current = { platforms: null, journals: new Map() };
              refresh();
            }}>
              Actualizar
            </Button>
            <HelpTip text="Recarga el listado con las verificaciones más recientes." />
          </div>
        </div>

        {/* Vistas */}
        <nav aria-label="Filtrar enlaces por estado" className="flex flex-wrap gap-2">
          {LINK_VIEWS.map((option) => {
            const active = view?.key === option.key;
            return (
              <button
                key={option.key}
                type="button"
                aria-pressed={active}
                onClick={() => navigate({ ...extraParams, ...option.query })}
                className={`rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
                  active ? "border-[#7f1218] bg-[#7f1218] text-white" : "border-[#DCE0E5] bg-white text-[#171A1F] hover:bg-[#F2F5FA]"
                }`}
              >
                {option.label}
              </button>
            );
          })}
          <HelpTip text="Caído: 5 o más fallos seguidos. No disponible: falló la última verificación. Historial: eventos anteriores." className="self-center" />
          {!view && hasCurrent && (
            <span className="rounded-full border border-dashed border-[#DCE0E5] px-3 py-1 text-xs text-[#68707C]">Filtro personalizado</span>
          )}
        </nav>

        <div className="grid gap-3 sm:grid-cols-[320px_1fr] sm:items-end">
          <FormField
            compact
            id="link-scope"
            label="Tipo de enlace"
            help="Muestra URLs generales de plataformas, enlaces de revistas o ambos."
            value={extraParams.journal_platform__isnull || ""}
            onChange={(event) => {
              const next = { ...viewParams, ...extraParams };
              if (event.target.value) next.journal_platform__isnull = event.target.value;
              else delete next.journal_platform__isnull;
              navigate(next);
            }}
            options={SCOPE_OPTIONS}
          />
          {(extraParams.platform || extraParams.journal_platform) && (
            <div className="text-xs text-[#68707C]">
              Filtrado por {extraParams.platform ? `plataforma #${extraParams.platform}` : `relación #${extraParams.journal_platform}`}.{" "}
              <button
                type="button"
                className="font-semibold text-[#174C92] underline"
                onClick={() => {
                  const next = { ...viewParams, ...extraParams };
                  delete next.platform;
                  delete next.journal_platform;
                  navigate(next);
                }}
              >
                Quitar filtro
              </button>
            </div>
          )}
        </div>

        {firstLoad ? (
          <Notice live>Cargando verificaciones de enlaces…</Notice>
        ) : error ? (
          <Notice variant="error" live>{loadErrorMessage(error)}</Notice>
        ) : (
          overview && <Notice variant={overview.variant} live>{overview.text}</Notice>
        )}

        <div className="min-h-[300px] overflow-hidden rounded-xl border border-[#DCE0E5] bg-white" aria-busy={firstLoad || reloading || busy}>
          {!firstLoad && !error && (rows.length ? (
            <AdminTable
              caption="Disponibilidad de enlaces por contexto."
              variant="alerts"
              columns={columns}
              rows={rows}
              renderRow={(item, index) => (
                <AlertRow
                  key={item.id}
                  item={item}
                  index={(currentPage - 1) * PAGE_SIZE + index}
                  resource={resources.get(item.id)}
                  confirmed={confirmedIds.has(item.id)}
                  isHistory={isHistory}
                  selected={isRowSelected(selection, item)}
                  onToggle={toggleSelection}
                  busy={busy}
                  canCheck={Boolean(canCheck)}
                  onVerifyUrl={verifyUrl}
                />
              )}
            />
          ) : (
            <p className="p-5 text-[#68707C]">{emptyMessage(view)}</p>
          ))}
        </div>

        {!firstLoad && !error && totalPages > 1 && (
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="quiet" size="small" disabled={reloading || currentPage <= 1} onClick={() => setPage(currentPage - 1)}>Anterior</Button>
            <span className="text-sm text-[#68707C]">Página {currentPage} de {totalPages}</span>
            <Button variant="quiet" size="small" disabled={reloading || currentPage >= totalPages} onClick={() => setPage(currentPage + 1)}>Siguiente</Button>
          </div>
        )}

        {/* Selección */}
        {!firstLoad && !error && total > 0 && (
          <div className="flex flex-wrap items-center gap-3 text-xs text-[#68707C]">
            <span>{selectedCount} {selectedCount === 1 ? "seleccionado" : "seleccionados"} de {total}.</span>
            <button
              type="button"
              className="font-semibold text-[#174C92] underline"
              onClick={() => setSelection(allFilteredSelected ? emptySelection() : selectAllFiltered())}
            >
              {allFilteredSelected ? "Quitar selección" : `Seleccionar los ${total} resultados filtrados`}
            </button>
            {selectedCount > 0 && !allFilteredSelected && (
              <button type="button" className="font-semibold text-[#174C92] underline" onClick={() => setSelection(emptySelection())}>
                Quitar selección
              </button>
            )}
            {summary.error && summary.key === summaryKey && (
              <span className="text-[#A90D27]">No se pudo calcular la selección: {summary.error.message}</span>
            )}
          </div>
        )}

        {/* Acciones */}
        {canCheck ? (
          <section aria-labelledby="link-actions-title" className="flex flex-col gap-4 rounded-xl border border-[#DCE0E5] bg-white p-5">
            <h2 id="link-actions-title" className="text-base font-semibold">Acciones de verificación <HelpTip text="Lanza comprobaciones de enlaces de forma manual." className="ml-1" /></h2>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <div className="flex flex-col gap-2">
                <Button
                  disabled={busy || selectionPending || isHistory || !selectedLinkIds.length}
                  onClick={() => verifyLinks(selectedLinkIds)}
                >
                  {selectionPending ? "Calculando selección…" : `Verificar enlaces seleccionados (${selectedLinkIds.length})`}
                </Button>
                <p className="text-xs text-[#68707C]">
                  Verifica exactamente los enlaces marcados, antes que las rondas automáticas y la cosecha.
                </p>
              </div>
              <div className="flex flex-col gap-2">
                <Button variant="outline" disabled={busy} onClick={() => enqueue("confirmed")}>Reverificar caídas</Button>
                <p className="text-xs text-[#68707C]">Vuelve a verificar las caídas confirmadas (5 o más fallos) para ver si se recuperaron.</p>
              </div>
              <div className="flex flex-col gap-2">
                <Button variant="outline" disabled={busy} onClick={() => enqueue("failed")}>Reintentar enlaces fallidos</Button>
                <p className="text-xs text-[#68707C]">Encola reintentos de enlaces vigentes con 1 a 4 fallos (sin confirmar). Se ejecuta en segundo plano.</p>
              </div>
              <div className="flex flex-col gap-2">
                <Button variant="outline" disabled={busy} onClick={() => enqueue("all")}>Verificar todos</Button>
                <p className="text-xs text-[#68707C]">Encola la verificación de todos los enlaces vigentes del sistema. Se ejecuta en segundo plano.</p>
              </div>
            </div>
          </section>
        ) : canCheck === false ? (
          <p className="text-xs text-[#68707C]">Las acciones de verificación requieren el permiso platforms.platforms.check_link.</p>
        ) : null}

        {feedback && <Notice variant={feedback.variant} live>{feedback.text}</Notice>}
        <p className="text-xs leading-[18px] text-[#68707C]">
          Cada fila es el evento de verificación de un contexto (URL general de plataforma o relación revista–plataforma). El listado se actualiza cada 2 minutos mientras la pestaña está visible. Fechas en America/Bogota.
        </p>
      </div>
    </div>
  );
}
