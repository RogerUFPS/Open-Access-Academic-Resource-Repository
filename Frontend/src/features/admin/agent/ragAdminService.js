import { apiClient } from "@/shared/services/apiClient";
import { readPage } from "@/shared/utils/pagination";

export const RAG_STATES = { draft: "Borrador", approved: "Aprobado", suspended: "Pendiente de revisión", retired: "Retirado" };
export const RAG_STAGES = { clarification: "Aclaración", recommendation: "Recomendación", abstention: "Abstención" };
export const DEPENDENCY_KINDS = {
  program: "Programa académico", area: "Área de conocimiento", journal: "Revista", platform: "Plataforma",
  syntax: "Sintaxis de búsqueda", language: "Idioma", country: "País", material_type: "Tipo de material",
  editorial: "Editorial", institution: "Institución", program_area: "Relación programa / área",
  journal_program: "Relación revista / programa", journal_area: "Relación revista / área",
  journal_platform: "Relación revista / plataforma", journal_language: "Relación revista / idioma",
  journal_material_type: "Relación revista / material", platform_language: "Relación plataforma / idioma",
};

export async function getRagPage(path, params, signal) {
  return readPage(await apiClient.get(`/api/agent/rag-examples/${path}`, { page_size: 10, ...params },
    { signal, cache: "no-store" }), 10);
}

export function getRagDetail(id, signal) {
  return apiClient.get(`/api/agent/rag-examples/${encodeURIComponent(id)}/`, {}, { signal, cache: "no-store" });
}

export function textValue(value) {
  if (value == null) return "";
  if (typeof value !== "object") return String(value);
  return Object.values(value).map(textValue).filter(Boolean).join("\n");
}

export function ragForm(revision) {
  return {
    stage: revision?.stage ?? "clarification", scope: revision?.scope ?? "general", language: revision?.language ?? "es",
    user_message: revision?.user_message ?? "", contextText: textValue(revision?.context),
    responseText: textValue(revision?.expected_response), guidance: revision?.guidance ?? "",
    dependencies: revision?.dependencies ?? [],
  };
}

export function proposalBody(form, original, expectedRevision) {
  const context = form.contextText === textValue(original?.context) ? (original?.context ?? {})
    : form.contextText.trim() ? { descripcion: form.contextText.trim() } : {};
  const response = form.responseText === textValue(original?.expected_response) && original?.expected_response
    ? original.expected_response : { mensaje: form.responseText.trim() };
  return {
    stage: form.stage, scope: form.scope, language: form.language, user_message: form.user_message.trim(),
    guidance: form.guidance.trim(), context, expected_response: response,
    dependencies: form.scope === "general" ? [] : form.dependencies.map(({ kind, object_id, source_key }) => ({
      kind, object_id, ...(object_id == null ? { source_key } : {}),
    })),
    ...(expectedRevision ? { expected_latest_revision: expectedRevision } : {}),
  };
}

export function reviewBody(example, revision, reason) {
  return {
    revision_id: revision.id, expected_latest_revision: example.latest_revision_id,
    expected_active_revision: example.active_revision_id, expected_status: example.status, reason: reason.trim(),
  };
}
