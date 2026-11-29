import { apiClient } from "@/shared/services/apiClient";

const INDICATOR_REPORTS = {
  pdf: { endpoint: "/api/indicators/export/pdf/", filename: "indicadores.pdf" },
  excel: { endpoint: "/api/indicators/export/excel/", filename: "indicadores.xlsx" },
};

export function getIndicators(signal) {
  return apiClient.get("/api/indicators/", {}, { signal, cache: "no-store" });
}

export function sortPublicationMonths(months = []) {
  return [...months].sort((first, second) => String(first.month ?? "").localeCompare(String(second.month ?? "")));
}

export function sortJournalCategories(categories = []) {
  return [...categories].sort((first, second) => (
    validCount(second.journals) - validCount(first.journals)
    || String(first.name ?? "").localeCompare(String(second.name ?? ""), "es")
  ));
}

function validCount(value) {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : 0;
}

export function getMonthlyPublicationSeries(publications = [], platforms = [], limit = 12) {
  const publicationCounts = new Map(
    publications.map(({ month, count }) => [month, validCount(count)]),
  );
  const platformCounts = new Map(
    platforms.map(({ month, count }) => [month, validCount(count)]),
  );
  const months = [...new Set([...publicationCounts.keys(), ...platformCounts.keys()])]
    .filter((month) => typeof month === "string" && /^\d{4}-\d{2}$/.test(month))
    .sort()
    .slice(-limit);

  return months.map((month) => ({
    month,
    publications: publicationCounts.get(month) ?? 0,
    platforms: platformCounts.get(month) ?? 0,
  }));
}

export function formatPublicationMonth(month) {
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  if (!match) return month;

  const [, year, monthNumber] = match;
  const date = new Date(Date.UTC(Number(year), Number(monthNumber) - 1, 1));
  return new Intl.DateTimeFormat("es-CO", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

function filenameFromDisposition(contentDisposition, fallback) {
  if (!contentDisposition) return fallback;
  const encoded = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(contentDisposition)?.[1];
  const plain = /filename\s*=\s*(?:"([^"]+)"|([^;]+))/i.exec(contentDisposition);
  let value = plain?.[1] ?? plain?.[2]?.trim();
  if (encoded) {
    try {
      value = decodeURIComponent(encoded.trim().replace(/^"|"$/g, ""));
    } catch {
      value = plain?.[1] ?? plain?.[2]?.trim();
    }
  }
  return value ? value.replace(/^"|"$/g, "").split(/[\\/]/).pop() || fallback : fallback;
}

export async function downloadIndicatorReport(format) {
  const report = INDICATOR_REPORTS[format];
  if (!report) throw new Error("Formato de exportación no válido.");

  const { blob, contentDisposition } = await apiClient.getBlob(report.endpoint);
  if (!blob.size) throw new Error("El servidor devolvió un archivo vacío.");

  const filename = filenameFromDisposition(contentDisposition, report.filename);
  const link = document.createElement("a");
  const objectUrl = URL.createObjectURL(blob);
  link.href = objectUrl;
  link.download = filename;
  link.style.display = "none";
  try {
    document.body.appendChild(link);
    link.click();
  } finally {
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  }
}
