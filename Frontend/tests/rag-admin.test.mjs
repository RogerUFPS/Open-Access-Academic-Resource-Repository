import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === "next/headers") return {
      url: `data:text/javascript,${encodeURIComponent('export async function cookies(){return {get:()=>({value:"fixture-cookie"}),set(){}}} export async function headers(){return new Headers()}')}`,
      shortCircuit: true,
    };
    if (specifier.startsWith("@/")) return nextResolve(new URL(`../src/${specifier.slice(2)}.js`, import.meta.url).href, context);
    return nextResolve(specifier, context);
  },
});

const { proposalBody, ragForm, reviewBody } = await import("../src/features/admin/agent/ragAdminService.js");
const { mutateAgent } = await import("../src/shared/actions/backendMutations.js");
const { createAgentMutations, hasAgentPermission } = await import("../src/features/admin/agent/agentAdminService.js");
const id = "8dfb1453-b962-4025-b380-96df38eb08be";

test("editing preserves structured context and response when their text is unchanged", () => {
  const revision = { stage: "clarification", scope: "catalog", language: "es", user_message: "Modelos para Sistemas",
    guidance: "Pedir el propósito", context: { programa: "Sistemas", restricciones: ["sin datos personales"] },
    expected_response: { pregunta: "¿Para qué aplicación?", tipo: "aclaracion" },
    dependencies: [{ kind: "program", object_id: 7, source_hash: "private-hash", label: "Sistemas" }] };
  const form = ragForm(revision);
  const payload = proposalBody({ ...form, guidance: "Conservar el propósito" }, revision, 12);
  assert.deepEqual(payload.context, revision.context);
  assert.deepEqual(payload.expected_response, revision.expected_response);
  assert.deepEqual(payload.dependencies, [{ kind: "program", object_id: 7 }]);
  assert.equal(payload.expected_latest_revision, 12);
  assert.deepEqual(proposalBody({ ...form, scope: "general" }, revision, 12).dependencies, []);
});

test("missing references retain their source key and edited responses become text guidance", () => {
  const form = { ...ragForm(), scope: "catalog", responseText: "Nueva respuesta", contextText: "Contexto",
    dependencies: [{ kind: "journal", object_id: null, source_key: "journal:missing" }] };
  const payload = proposalBody(form);
  assert.deepEqual(payload.expected_response, { mensaje: "Nueva respuesta" });
  assert.deepEqual(payload.context, { descripcion: "Contexto" });
  assert.equal(payload.dependencies[0].source_key, "journal:missing");
});

test("review submits the exact example state shown to the reviewer", () => {
  assert.deepEqual(reviewBody({ latest_revision_id: 20, active_revision_id: 10, status: "suspended" }, { id: 10 }, " Revisado "), {
    revision_id: 10, expected_latest_revision: 20, expected_active_revision: 10, expected_status: "suspended", reason: "Revisado",
  });
  const proposer = { effective_permissions: { agent: { "rag-examples": { view: true, propose: true } } } };
  assert.equal(hasAgentPermission(proposer, "rag-examples", "approve"), false);
});

test("server actions allow only the declared RAG operations and carry CSRF", async (t) => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, options) => { requests.push({ url, options }); return Response.json({ id }); });
  for (const suffix of ["", `${id}/revisions/`, `${id}/approve/`, `${id}/confirm/`, `${id}/suspend/`, `${id}/retire/`]) {
    assert.equal((await mutateAgent(`/api/agent/rag-examples/${suffix}`, "POST", {})).status, 200);
  }
  assert.ok(requests[1].options.headers["X-CSRFToken"]);
  const count = requests.length;
  for (const [path, method] of [[`/api/agent/rag-examples/${id}/`, "PATCH"], [`/api/agent/rag-examples/${id}/delete/`, "POST"],
    ["/api/agent/rag-examples/not-a-uuid/approve/", "POST"]]) {
    assert.equal((await mutateAgent(path, method, {})).status, 400);
  }
  assert.equal(requests.length, count);
});

test("conflict is surfaced and never automatically retries a review", async () => {
  let calls = 0;
  const api = createAgentMutations(async () => { calls++; return { status: 409, data: { detail: "El ejemplo cambió. Actualice." } }; });
  await assert.rejects(api.reviewRagExample(id, "approve", {}), (error) => error.status === 409 && /Actualice/.test(error.message));
  assert.equal(calls, 1);
});
