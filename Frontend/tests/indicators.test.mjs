import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier.startsWith("@/")) {
      return nextResolve(new URL(`../src/${specifier.slice(2)}.js`, import.meta.url).href, context);
    }
    return nextResolve(specifier, context);
  },
});

if (!process.env.NEXT_PUBLIC_API_URL) {
  process.env.NEXT_PUBLIC_API_URL = "http://localhost";
}

const {
  downloadIndicatorReport,
  formatPublicationMonth,
  getIndicators,
  getMonthlyPublicationSeries,
  sortJournalCategories,
  sortPublicationMonths,
} = await import("../src/features/admin/indicators/indicatorsService.js");

test("indicators request uses the shared API client endpoint and includes the abort signal", async () => {
  const originalFetch = globalThis.fetch;
  const controller = new AbortController();
  let requestUrl;
  let requestOptions;
  const responseData = {
    published_journals: 0,
    published_journals_this_month: 0,
    pending_journals: 0,
    link_availability: { percentage: 0, available: 0, total: 0 },
    publications_by_month: [],
    journals_by_knowledge_area: [],
  };
  globalThis.fetch = async (url, options) => {
    requestUrl = url;
    requestOptions = options;
    return new Response(JSON.stringify(responseData), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };

  try {
    assert.deepEqual(await getIndicators(controller.signal), responseData);
    assert.match(requestUrl, /\/api\/indicators\/$/);
    assert.equal(requestOptions.method, "GET");
    assert.equal(requestOptions.credentials, "include");
    assert.equal(requestOptions.signal, controller.signal);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("indicator request errors preserve 401 and 403 status for the page", async (context) => {
  const originalFetch = globalThis.fetch;
  context.after(() => { globalThis.fetch = originalFetch; });

  for (const status of [401, 403]) {
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: "No autorizado." }), {
      status,
      headers: { "content-type": "application/json" },
    });
    await assert.rejects(getIndicators(), { status, message: "No autorizado." });
  }
});

test("monthly publications are sorted chronologically without mutating the response", () => {
  const responseMonths = [
    { month: "2026-03", count: 0 },
    { month: "2025-12", count: 2 },
    { month: "2026-01", count: 0 },
  ];

  assert.deepEqual(
    sortPublicationMonths(responseMonths).map(({ month }) => month),
    ["2025-12", "2026-01", "2026-03"],
  );
  assert.deepEqual(responseMonths.map(({ month }) => month), ["2026-03", "2025-12", "2026-01"]);
  assert.deepEqual(sortPublicationMonths([]), []);
});

test("monthly publication series align by month, fill missing series with zero and keep only the latest 12", () => {
  const publications = [
    { month: "2026-03", count: 4 },
    { month: "2025-03", count: 2 },
    { month: "2026-01", count: 3 },
  ];
  const platforms = [
    { month: "2026-02", count: 7 },
    { month: "2026-03", count: 1 },
  ];

  assert.deepEqual(getMonthlyPublicationSeries(publications, platforms), [
    { month: "2025-03", publications: 2, platforms: 0 },
    { month: "2026-01", publications: 3, platforms: 0 },
    { month: "2026-02", publications: 0, platforms: 7 },
    { month: "2026-03", publications: 4, platforms: 1 },
  ]);
  assert.equal(getMonthlyPublicationSeries(
    Array.from({ length: 14 }, (_, index) => ({ month: `2025-${String(index + 1).padStart(2, "0")}`, count: index })),
  ).length, 12);
  assert.deepEqual(getMonthlyPublicationSeries([], []), []);
});

test("journal categories are ordered by count and then alphabetically without mutating the response", () => {
  const categories = [
    { name: "Zeta", journals: 3 },
    { name: "Beta", journals: 5 },
    { name: "Alfa", journals: 5 },
  ];

  assert.deepEqual(sortJournalCategories(categories).map(({ name }) => name), ["Alfa", "Beta", "Zeta"]);
  assert.equal(categories[0].name, "Zeta");
});

test("monthly labels are readable while keeping invalid original values unchanged", () => {
  assert.match(formatPublicationMonth("2026-11"), /2026/);
  assert.equal(formatPublicationMonth("not-a-month"), "not-a-month");
});

test("PDF download requests a blob with credentials and uses the response filename", async (context) => {
  const originalFetch = globalThis.fetch;
  const originalDocument = globalThis.document;
  const originalWindow = globalThis.window;
  const originalCreateObjectURL = URL.createObjectURL;
  const originalRevokeObjectURL = URL.revokeObjectURL;
  context.after(() => {
    globalThis.fetch = originalFetch;
    globalThis.document = originalDocument;
    globalThis.window = originalWindow;
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
  });

  let requestUrl;
  let requestOptions;
  let clickedLink;
  let revokedUrl;
  const file = new Blob(["pdf contents"], { type: "application/pdf" });
  globalThis.fetch = async (url, options) => {
    requestUrl = url;
    requestOptions = options;
    return new Response(file, {
      status: 200,
      headers: { "content-disposition": "attachment; filename*=UTF-8''institutional%20report.pdf" },
    });
  };
  URL.createObjectURL = (blob) => {
    assert.equal(blob.size, file.size);
    return "blob:indicator-report";
  };
  URL.revokeObjectURL = (url) => { revokedUrl = url; };
  globalThis.document = {
    body: { appendChild: (link) => { clickedLink = link; } },
    createElement: () => ({
      style: {},
      click() {},
      remove() {},
    }),
  };
  const linkClick = globalThis.document.createElement;
  globalThis.document.createElement = () => {
    const link = linkClick();
    link.click = () => { clickedLink = link; };
    return link;
  };
  globalThis.window = { setTimeout: (callback) => callback() };

  await downloadIndicatorReport("pdf");

  assert.match(requestUrl, /\/api\/indicators\/export\/pdf\/$/);
  assert.equal(requestOptions.method, "GET");
  assert.equal(requestOptions.credentials, "include");
  assert.equal(requestOptions.cache, "no-store");
  assert.equal(clickedLink.download, "institutional report.pdf");
  assert.equal(clickedLink.href, "blob:indicator-report");
  assert.equal(revokedUrl, "blob:indicator-report");
});

test("Excel download uses its endpoint and fallback filename when the response has no filename", async (context) => {
  const originalFetch = globalThis.fetch;
  const originalDocument = globalThis.document;
  const originalWindow = globalThis.window;
  const originalCreateObjectURL = URL.createObjectURL;
  const originalRevokeObjectURL = URL.revokeObjectURL;
  context.after(() => {
    globalThis.fetch = originalFetch;
    globalThis.document = originalDocument;
    globalThis.window = originalWindow;
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
  });

  let requestUrl;
  let downloadedFilename;
  globalThis.fetch = async (url) => {
    requestUrl = url;
    return new Response(new Blob(["spreadsheet"]), { status: 200 });
  };
  URL.createObjectURL = () => "blob:excel-report";
  URL.revokeObjectURL = () => {};
  globalThis.document = {
    body: { appendChild: (link) => { downloadedFilename = link.download; } },
    createElement: () => ({ style: {}, click() {}, remove() {} }),
  };
  globalThis.window = { setTimeout: (callback) => callback() };

  await downloadIndicatorReport("excel");

  assert.match(requestUrl, /\/api\/indicators\/export\/excel\/$/);
  assert.equal(downloadedFilename, "indicadores.xlsx");
});

test("binary indicator downloads preserve authentication and permission errors", async (context) => {
  const originalFetch = globalThis.fetch;
  context.after(() => { globalThis.fetch = originalFetch; });

  for (const status of [401, 403]) {
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: "No autorizado." }), {
      status,
      headers: { "content-type": "application/json" },
    });
    await assert.rejects(downloadIndicatorReport("excel"), { status });
  }

  globalThis.fetch = async () => new Response(JSON.stringify({
    code: "recent_authentication_required",
    detail: "Vuelve a autenticarte.",
  }), {
    status: 403,
    headers: { "content-type": "application/json" },
  });
  await assert.rejects(downloadIndicatorReport("pdf"), {
    status: 403,
    recentAuthRequired: true,
  });
});
