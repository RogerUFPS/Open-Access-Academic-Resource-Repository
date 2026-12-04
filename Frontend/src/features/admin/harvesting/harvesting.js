import { notifySessionExpired, shouldSkipSessionExpiredAlert } from "@/shared/utils/sessionExpiration";

export const MAX_HARVEST_LIMIT = 2147483647;
export const IMMEDIATE_HARVEST_ENABLED = false;
export const HARVEST_JOURNALS_PAGE_SIZE = 10;
export const SCHEDULE_HARVESTS_PAGE_SIZE = 10;
export const LINK_ALERTS_PAGE_SIZE = 20;

const FIELD_NAMES = {
  platforms: "Plataformas",
  frequency: "Frecuencia",
  start_date: "Fecha inicial",
  max_quantity: "Límite de revistas",
  stop_after_minutes: "Límite de tiempo",
  delete_explanation: "Motivo de desactivación",
  url: "URL",
  non_field_errors: "Validación",
  platform: "Plataforma",
  title: "Título",
  issn: "ISSN",
  reason: "Motivo",
  code: "Código",
  status: "Estado",
  status_code: "Código de estado",
  record: "Registro",
  records: "Registros",
  selection_filters: "Filtros",
  country: "País",
  publisher: "Editorial",
  language: "Idioma",
  subject: "Tema",
};

// Harvest workers can return plain text, objects or serialized JSON in error_message.
export function formatHarvestError(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") {
    const message = value.trim();
    try {
      return formatHarvestError(JSON.parse(message));
    } catch {
      return message;
    }
  }
  if (Array.isArray(value)) {
    return value.map(formatHarvestError).filter(Boolean).join("\n");
  }
  if (typeof value === "object") {
    return Object.entries(value).flatMap(([field, detail]) => {
      const message = formatHarvestError(detail);
      if (!message) return [];
      if (["detail", "message", "error", "errors", "error_message"].includes(field)) return [message];
      const label = FIELD_NAMES[field] || field.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]+/g, " ");
      const heading = label.charAt(0).toUpperCase() + label.slice(1);
      return message.split("\n").map((line) => `${heading}: ${line}`);
    }).join("\n");
  }
  return String(value);
}

export class ApiError extends Error {
  constructor(message, status, payload) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

// Listas de texto como antes ("a b"); los objetos anidados (p. ej. selection_filters) con su campo.
function describeFieldError(value) {
  if (Array.isArray(value) && value.every((item) => typeof item === "string")) return value.join(" ");
  if (value && typeof value === "object") return formatHarvestError(value).replace(/\n/g, " · ");
  return String(value);
}

function errorMessage(payload, status) {
  if (payload?.detail) return String(payload.detail);
  if (payload && typeof payload === "object") {
    const messages = Object.entries(payload).map(([field, value]) =>
      `${FIELD_NAMES[field] || field}: ${describeFieldError(value)}`,
    );
    if (messages.length) return messages.join(" · ");
  }
  return `La API respondió con un error (${status}). Intenta nuevamente.`;
}

async function request(path, { method = "GET", body, signal, timeoutMs = 30000, expectJson = true } = {}, mutateAction) {
  // Session cookies belong to Next.js. Reads use its proxy; mutations use the
  // Server Action that forwards the session and obtains the backend CSRF token.
  if (method !== "GET") {
    const { status, data } = await mutateAction(path, method, body);
    if (status < 200 || status >= 300) {
      const message = errorMessage(data, status);
      if (status === 401 && !shouldSkipSessionExpiredAlert(path)) {
        notifySessionExpired(message, { endpoint: path, status });
      }
      throw new ApiError(message, status, data);
    }
    if (!expectJson) return;
    if (data === null) throw new Error("La API devolvió una respuesta que no se pudo leer.");
    return data;
  }
  const timeoutSignal = timeoutMs === null ? null : AbortSignal.timeout(timeoutMs);
  const signals = [signal, timeoutSignal].filter(Boolean);
  try {
    const response = await fetch(path, {
      method,
      headers: body === undefined ? { Accept: "application/json" } : {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      signal: signals.length ? AbortSignal.any(signals) : undefined,
      credentials: "include",
      cache: "no-store",
    });
    if (response.ok && !expectJson) return;
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      const message = errorMessage(payload, response.status);
      if (response.status === 401 && !shouldSkipSessionExpiredAlert(path)) {
        notifySessionExpired(message, { endpoint: path, status: response.status });
      }
      throw new ApiError(message, response.status, payload);
    }
    if (payload === null) throw new Error("La API devolvió una respuesta que no se pudo leer.");
    return payload;
  } catch (error) {
    if (signal?.aborted) throw error;
    if (timeoutSignal?.aborted) throw new Error("La API tardó demasiado en responder. Actualiza la vista antes de repetir una acción para comprobar si se guardó.");
    if (error instanceof TypeError) throw new Error("No se pudo conectar con la API. Revisa tu conexión e intenta nuevamente.");
    throw error;
  }
}

function withQuery(path, query = {}) {
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  });
  const search = params.toString();
  return search ? `${path}?${search}` : path;
}

async function list(path, query = {}, signal) {
  const page = await request(withQuery(path, query), { signal });
  if (!Array.isArray(page.results)) throw new Error("La API no devolvió un listado válido.");
  return page;
}

async function listAll(path, query, signal) {
  const items = [];
  let pageNumber = 1;
  let page;
  do {
    page = await list(path, { ...query, page: pageNumber, page_size: 100 }, signal);
    items.push(...page.results);
    pageNumber += 1;
  } while (page.next && pageNumber <= page.total_pages);
  return items;
}

export function getPlatforms(signal) {
  return listAll("/api/platforms/", { ordering: "name" }, signal);
}

export async function getHarvestSourceCount(signal) {
  const page = await list("/api/platforms/", { is_harvestable: true, page: 1, page_size: 1 }, signal);
  return page.total_items;
}

export function getHarvests(page, signal) {
  return list("/api/harvesting/harvests/", { page, page_size: 10, ordering: "-created_at" }, signal);
}

export function getHarvest(id, signal) {
  return request(`/api/harvesting/harvests/${encodeURIComponent(id)}/`, { signal });
}

export function getHarvestJournals(id, page, signal) {
  return list(`/api/harvesting/harvests/${encodeURIComponent(id)}/journals/`, { page, page_size: HARVEST_JOURNALS_PAGE_SIZE }, signal);
}

/** Una página de ejecuciones de una programación (más recientes primero). */
export function getScheduleHarvests(scheduleId, page, signal) {
  return list("/api/harvesting/harvests/", {
    schedule: scheduleId, ordering: "-created_at", page, page_size: SCHEDULE_HARVESTS_PAGE_SIZE,
  }, signal);
}

export async function getUpcomingSchedules(signal) {
  const [schedules, events] = await Promise.all([
    listAll("/api/harvesting/schedules/", { ordering: "-created_at" }, signal),
    listAll("/api/harvesting/events/", { ordering: "-scheduled_for" }, signal),
  ]);
  const executedOnceSchedules = new Set(events.map((event) => event.schedule));
  return schedules.filter((schedule) => schedule.frequency !== "once" || !executedOnceSchedules.has(schedule.id));
}

/** Una página de verificaciones de enlaces con los filtros del monitor. */
export function getLinkAlertsPage(query = {}, { page = 1, pageSize = 10 } = {}, signal) {
  return list("/api/platforms/link-check-logs/", { ...query, page, page_size: pageSize }, signal);
}

/**
 * Caídas confirmadas entre las filas de una página. `failure_confirmed` es un
 * filtro (no un campo de la fila): para cada fila no disponible se consulta
 * ese filtro acotado a su contexto (plataforma o relación revista–plataforma),
 * que tiene una sola URL vigente.
 */
export async function getConfirmedIdsOnPage(rows, signal) {
  const candidates = rows.filter((row) => row.verification_status === "unavailable");
  const confirmed = await Promise.all(candidates.map(async (row) => {
    const platform = typeof row.platform === "object" ? row.platform?.id : row.platform;
    const relation = typeof row.journal_platform === "object" ? row.journal_platform?.id : row.journal_platform;
    const context = relation == null
      ? { platform, journal_platform__isnull: "true" }
      : { platform, journal_platform: relation };
    const page = await list("/api/platforms/link-check-logs/", {
      ...context, current: "true", failure_confirmed: "true", page: 1, page_size: 1,
    }, signal);
    return page.results.some((item) => item.id === row.id) ? row.id : null;
  }));
  return new Set(confirmed.filter((id) => id !== null));
}

/**
 * Enlaces (IDs) y plataformas de "todos los resultados filtrados" (menos las exclusiones).
 * Solo se ejecuta cuando el usuario selecciona todo: recorre las páginas del
 * filtro en el servidor porque la API no ofrece un resumen de selección.
 */
export async function getFilteredPlatformIds(query, excludedIds, signal) {
  const excluded = new Set(excludedIds.map(String));
  const platformIds = new Set();
  const linkIds = [];
  for (let pageNumber = 1; ; pageNumber += 1) {
    const page = await list("/api/platforms/link-check-logs/", { ...query, page: pageNumber, page_size: 100 }, signal);
    page.results.forEach((row) => {
      if (excluded.has(String(row.id))) return;
      linkIds.push(row.id);
      platformIds.add(String(typeof row.platform === "object" ? row.platform?.id : row.platform));
    });
    if (!page.next || page.results.length === 0) {
      return { count: linkIds.length, platformIds: [...platformIds], linkIds };
    }
  }
}

/** Revistas vinculadas a una plataforma (incluye `platforms[].relation_id`). */
export function getPlatformJournals(platformId, signal) {
  return listAll("/api/journals/", { platform: platformId }, signal);
}

/** Filtros que admite cada proveedor (`openalex`, `doaj`) y de qué catálogo salen sus opciones. */
export function getFilterOptions(signal) {
  return request("/api/harvesting/schedules/filter-options/", { signal });
}

/**
 * Una página de opciones de un catálogo. `pageUrl` es el `next` de la página
 * anterior; se reduce a ruta + query para que pase por el proxy de Next.js.
 */
export function getCatalogOptionsPage(endpoint, { search = "", pageUrl } = {}, signal) {
  if (pageUrl) {
    const url = new URL(pageUrl, "http://local");
    return list(`${url.pathname}${url.search}`, {}, signal);
  }
  return list(endpoint, { search: search.trim(), ordering: "name", page_size: 25 }, signal);
}

export function getCatalogEntry(endpoint, id, signal) {
  return request(`${endpoint.replace(/\/?$/, "/")}${encodeURIComponent(id)}/`, { signal });
}

// Mismo criterio que el backend (_is_doaj_platform): lo que no es DOAJ se cosecha con OpenAlex.
export function getHarvestProvider(platform) {
  if (!platform) return null;
  const name = String(platform.name || "").toLowerCase();
  const baseUrl = String(platform.base_api_url || "").toLowerCase();
  let isDoajOai = false;
  try {
    isDoajOai = baseUrl.includes("doaj.org") && new URL(baseUrl).pathname.replace(/\/+$/, "").endsWith("/oai");
  } catch {
    isDoajOai = false;
  }
  return name.includes("doaj") || isDoajOai ? "doaj" : "openalex";
}

export const TEXT_FILTER_MAX_LENGTH = 120;

/**
 * Convierte la selección del formulario en `selection_filters`: IDs numéricos,
 * textos recortados y sin claves vacías ni ajenas al proveedor.
 */
export function buildSelectionFilters(values = {}, allowedFields) {
  const filters = {};
  Object.entries(values).forEach(([key, value]) => {
    if (allowedFields && !allowedFields.includes(key)) return;
    if (value === null || value === undefined || value === "") return;
    if (["country", "publisher", "language"].includes(key)) {
      const id = Number(value);
      if (!Number.isSafeInteger(id) || id <= 0) throw new Error(`${FIELD_NAMES[key]}: selecciona una opción válida del catálogo.`);
      filters[key] = id;
      return;
    }
    const text = String(value).trim();
    if (!text) return;
    if (text.length > TEXT_FILTER_MAX_LENGTH) throw new Error(`${FIELD_NAMES[key] || key}: máximo ${TEXT_FILTER_MAX_LENGTH} caracteres.`);
    filters[key] = text;
  });
  return filters;
}

export function getHarvestSources(platforms) {
  return platforms.filter((platform) => platform.is_harvestable === true);
}

// Toda verificación de enlaces es asíncrona: responde 202 { run_id, task_id, mode, priority }
// y el resultado aparece en /api/platforms/link-check-logs/ cuando el worker termina.
// Verificar una plataforma completa se hace desde su ficha (platformService.checkAllLinks).

// Encola la verificación global de enlaces vigentes (202: solo confirma el encolado).
function checkAllLinksAsync(mutateAction) {
  return request("/api/platforms/check-links-async/", { method: "POST" }, mutateAction);
}

// Encola reintentos de enlaces vigentes con 1–4 fallos consecutivos (202).
function checkFailedLinksAsync(mutateAction) {
  return request("/api/platforms/check-failed-links/", { method: "POST" }, mutateAction);
}

// Encola solo las caídas confirmadas vigentes (5+ fallos) para ver si se recuperaron (202).
function checkConfirmedLinksAsync(mutateAction) {
  return request("/api/platforms/check-confirmed-links/", { method: "POST" }, mutateAction);
}

// Encola exactamente los enlaces seleccionados (IDs de LinkCheckLog vigentes, prioridad 9).
function checkSelectedLinks(ids, mutateAction) {
  return request("/api/platforms/link-check-logs/check/", { method: "POST", body: { ids } }, mutateAction);
}

function createSchedule(payload, mutateAction) {
  return request("/api/harvesting/schedules/", { method: "POST", body: payload }, mutateAction);
}

// El objeto reemplaza la selección completa; {} quita todos los filtros.
function updateScheduleFilters(id, selectionFilters, mutateAction) {
  return request(`/api/harvesting/schedules/${id}/`, {
    method: "PATCH",
    body: { selection_filters: selectionFilters },
  }, mutateAction);
}

function deactivateSchedule(id, explanation, mutateAction) {
  return request(`/api/harvesting/schedules/${id}/`, {
    method: "DELETE",
    body: { delete_explanation: explanation.trim() },
    expectJson: false,
  }, mutateAction);
}

export function buildImmediateScheduleUpdate(schedule) {
  if (!schedule?.created_at || !Number.isFinite(Date.parse(schedule.created_at))) {
    throw new Error("La API no devolvió una fecha de creación válida. Actualiza la programación antes de reintentar su inicio.");
  }
  // Use the backend's own timestamp so browser clock drift cannot postpone an immediate run.
  return { start_date: schedule.created_at };
}

function prepareImmediateSchedule(schedule, mutateAction) {
  return request(`/api/harvesting/schedules/${schedule.id}/`, {
    method: "PATCH",
    body: buildImmediateScheduleUpdate(schedule),
  }, mutateAction);
}

function runDueSchedules(mutateAction) {
  // Accept successful responses without a body; execution state comes from GET /harvests/.
  return request("/api/harvesting/schedules/run-due/", { method: "POST", expectJson: false }, mutateAction);
}

function pauseHarvest(id, mutateAction) {
  return request(`/api/harvesting/harvests/${id}/pause/`, { method: "POST" }, mutateAction);
}

function resumeHarvest(id, mutateAction) {
  return request(`/api/harvesting/harvests/${id}/resume/`, { method: "POST" }, mutateAction);
}

export function createHarvestingApi(mutateAction) {
  return {
    checkAllLinksAsync: () => checkAllLinksAsync(mutateAction),
    checkFailedLinksAsync: () => checkFailedLinksAsync(mutateAction),
    checkConfirmedLinksAsync: () => checkConfirmedLinksAsync(mutateAction),
    checkSelectedLinks: (ids) => checkSelectedLinks(ids, mutateAction),
    createSchedule: (payload) => createSchedule(payload, mutateAction),
    updateScheduleFilters: (id, filters) => updateScheduleFilters(id, filters, mutateAction),
    deactivateSchedule: (id, explanation) => deactivateSchedule(id, explanation, mutateAction),
    prepareImmediateSchedule: (schedule) => prepareImmediateSchedule(schedule, mutateAction),
    runDueSchedules: () => runDueSchedules(mutateAction),
    pauseHarvest: (id) => pauseHarvest(id, mutateAction),
    resumeHarvest: (id) => resumeHarvest(id, mutateAction),
  };
}

export function buildSchedule({ platformId, limit, minutes, mode, startDate, frequency, selectionFilters = {} }, now = new Date()) {
  const maxQuantity = limit === "" ? null : Number(limit);
  const stopAfterMinutes = minutes === "" ? null : Number(minutes);
  for (const value of [maxQuantity, stopAfterMinutes]) {
    if (value !== null && (!Number.isSafeInteger(value) || value <= 0)) {
      throw new Error("Los límites deben ser números enteros mayores que cero.");
    }
    if (value !== null && value > MAX_HARVEST_LIMIT) {
      throw new Error(`Los límites no pueden superar ${MAX_HARVEST_LIMIT} (máximo permitido por la API).`);
    }
  }
  if (maxQuantity === null && stopAfterMinutes === null) throw new Error("Indica al menos un límite: revistas o tiempo.");
  if (!Number.isSafeInteger(Number(platformId)) || Number(platformId) <= 0) throw new Error("Selecciona una plataforma de origen.");
  const start = mode === "now" ? now : new Date(`${startDate}:00-05:00`);
  if (!Number.isFinite(start.getTime())) throw new Error("Indica una fecha y hora inicial válidas.");
  if (mode !== "now" && start <= now) throw new Error("La fecha inicial debe ser posterior al momento actual (America/Bogota).");
  return {
    platforms: [Number(platformId)],
    frequency: mode === "now" ? "once" : frequency,
    start_date: start.toISOString(),
    max_quantity: maxQuantity,
    stop_after_minutes: stopAfterMinutes,
    selection_filters: selectionFilters,
  };
}

export function nextBogotaDate(now = new Date()) {
  const nextHour = new Date(now.getTime() + 60 * 60 * 1000);
  return new Date(nextHour.getTime() - 5 * 60 * 60 * 1000).toISOString().slice(0, 16);
}

export function formatDate(value) {
  if (!value) return "Sin iniciar";
  return new Intl.DateTimeFormat("es-CO", {
    timeZone: "America/Bogota", day: "2-digit", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  }).format(new Date(value));
}
