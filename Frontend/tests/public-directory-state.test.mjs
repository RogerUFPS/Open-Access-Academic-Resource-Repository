import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

process.env.NEXT_PUBLIC_API_URL ||= "http://localhost";

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier.startsWith("@/")) {
      return nextResolve(new URL(`../src/${specifier.slice(2)}.js`, import.meta.url).href, context);
    }
    return nextResolve(specifier, context);
  },
});

const {
  createDirectorySearchParams,
  defaultDirectoryOrdering,
  readDirectoryState,
} = await import("../src/features/public/directory/directoryState.js");
const { formatResourceName } = await import("../src/shared/utils/formatText.js");
const { getById: getJournalById } = await import("../src/shared/services/journalService.js");

test("directory URL state supports legacy type and q while validating filters and ordering", () => {
  const state = readDirectoryState(new URLSearchParams(
    "tipo=revistas&q=salud&page=3&ordering=-publication_date&language=2&license=5&requires_registration=true"
  ));

  assert.deepEqual(state, {
    type: "journal",
    query: "salud",
    page: 3,
    ordering: "-publication_date",
    filters: { language: "2" },
  });
});

test("directory URL generation preserves supported values and excludes incompatible filters", () => {
  const params = createDirectorySearchParams({
    type: "database",
    query: "  ingeniería ",
    page: 2,
    ordering: "-start_period",
    filters: { country: "5", has_apc: "true", requires_registration: "false" },
  });

  assert.equal(params.toString(), "tipo=bases&page=2&ordering=-start_period&q=ingenier%C3%ADa&country=5&requires_registration=false");
});

test("resource names use sentence case while preserving known acronyms and license marks", () => {
  assert.equal(formatResourceName("doaj"), "DOAJ");
  assert.equal(formatResourceName("cc by-nc-nd"), "CC BY-NC-ND");
  assert.equal(formatResourceName("universidade federal de ouro preto"), "Universidade federal de ouro preto");
  assert.equal(formatResourceName("AI Thermal Fluids"), "AI Thermal Fluids");
});

test("default ordering follows the public endpoint's default name/title ordering", () => {
  assert.equal(defaultDirectoryOrdering("database"), "name");
  assert.equal(defaultDirectoryOrdering("journal"), "title");
});

test("journal detail mapping preserves the licenses list for display", async (context) => {
  const originalFetch = globalThis.fetch;
  context.after(() => { globalThis.fetch = originalFetch; });
  globalThis.fetch = async () => new Response(JSON.stringify({
    id: 8,
    title: "Journal of Open Access",
    issn: "1234-5678",
    editorial_name: "universidad pública",
    licenses: [{ id: 2, name: "cc by" }],
    languages: [],
    countries: [],
    knowledge_areas: [],
    material_types: [],
    academic_programs: [],
    platforms: [],
  }), { status: 200, headers: { "content-type": "application/json" } });

  const journal = await getJournalById(8);

  assert.deepEqual(journal.licenses, [{ id: 2, name: "CC BY" }]);
  assert.equal(Object.hasOwn(journal, "license"), false);
});
