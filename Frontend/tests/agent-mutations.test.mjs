import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

// Ejecuta las Server Actions con sesión autenticada, sin iniciar Next.js.
const nextHeaders = `
  export async function cookies() {
    return { get: () => ({ value: "test-cookie" }), set() {}, delete() {} };
  }
  export async function headers() { return new Headers(); }
`;
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === "next/headers") {
      return { url: `data:text/javascript,${encodeURIComponent(nextHeaders)}`, shortCircuit: true };
    }
    if (specifier.startsWith("@/")) {
      return nextResolve(new URL(`../src/${specifier.slice(2)}.js`, import.meta.url).href, context);
    }
    return nextResolve(specifier, context);
  },
});

const { mutateAccount, mutateAgent } = await import("../src/shared/actions/backendMutations.js");

test.beforeEach((t) => {
  const previous = process.env.BACKEND_INTERNAL_URL;
  process.env.BACKEND_INTERNAL_URL = "http://backend:8000";
  t.after(() => {
    if (previous === undefined) delete process.env.BACKEND_INTERNAL_URL;
    else process.env.BACKEND_INTERNAL_URL = previous;
  });
});

test("missing API configuration sends neither credentials nor requests", async (t) => {
  const previous = process.env.NEXT_PUBLIC_API_URL;
  delete process.env.BACKEND_INTERNAL_URL;
  delete process.env.NEXT_PUBLIC_API_URL;
  t.after(() => {
    if (previous !== undefined) process.env.NEXT_PUBLIC_API_URL = previous;
  });
  const fetch = t.mock.method(globalThis, "fetch", () => {
    assert.fail("No debe conectarse a una API sin URL configurada");
  });
  const response = await mutateAccount("auth/login/", "POST", { email: "example@example.org" });
  assert.equal(response.status, 503);
  assert.match(response.data.detail, /BACKEND_INTERNAL_URL/);
  assert.equal(fetch.mock.callCount(), 0);
});

test("cancel allows CPU model restoration beyond 90 seconds; switch keeps its request timeout", async (t) => {
  const requests = [];
  const timeouts = [];
  t.mock.method(AbortSignal, "timeout", (ms) => {
    timeouts.push(ms);
    return new AbortController().signal;
  });
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, options });
    return Response.json({ active_model: "qwen", phase: "ready" });
  });

  const cancelled = await mutateAgent("/api/agent/models/cancel/", "POST");
  assert.equal(cancelled.status, 200);
  assert.deepEqual(timeouts, [60000]); // CSRF conserva su plazo independiente.
  assert.equal(requests[1].options.signal, undefined);
  assert.equal(requests[1].options.body, undefined);
  assert.equal(requests[1].options.method, "POST");

  await mutateAgent("/api/agent/models/switch/", "POST", { model: "llama" });
  assert.deepEqual(timeouts, [60000, 60000, 90000]);
  assert.ok(requests[3].options.signal instanceof AbortSignal);
  assert.equal(requests[3].options.body, JSON.stringify({ model: "llama" }));
});

test("an interrupted restoration is not resubmitted and asks to check operation status", async (t) => {
  let mutations = 0;
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url.endsWith("/csrf/")) return Response.json({});
    mutations += 1;
    throw new TypeError("Connection closed");
  });
  const result = await mutateAgent("/api/agent/models/cancel/", "POST");
  assert.equal(result.status, 502);
  assert.equal(mutations, 1);
  assert.match(result.data.detail, /Comprueba el estado/);
});
