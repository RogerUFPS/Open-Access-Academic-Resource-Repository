"use client";

import { useDeferredValue, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAccountsApi } from "@/shared/components/AccountsProvider";
import AccountFeedback from "@/shared/components/AccountFeedback";
import AdminTable from "@/shared/components/AdminTable";
import Badge from "@/shared/components/Badge";
import Button from "@/shared/components/Button";
import Notice from "@/shared/components/Notice";
import { mutateAgent } from "@/shared/actions/backendMutations";
import { queryKeys } from "@/shared/query/queryKeys";
import { createAgentMutations, formatBogotaDateTime, hasAgentPermission } from "../agentAdminService";
import { DEPENDENCY_KINDS, getRagDetail, getRagPage, RAG_STAGES, RAG_STATES, reviewBody, textValue } from "../ragAdminService";
import RagExampleEditor from "./RagExampleEditor";

const input = "rounded-lg border border-[#CCD4E0] bg-white px-3 py-2 text-sm";
const box = "space-y-4 rounded-xl border border-[#DCE0E5] bg-white p-5";
const states = { draft: "info", approved: "success", suspended: "warning", retired: "error" };
const actions = { approve: "Aprobar esta versión", confirm: "Confirmar vigencia y aprobar otra versión", suspend: "Suspender el ejemplo", retire: "Retirar el ejemplo" };

function Pages({ data, page, setPage, label }) {
  return <nav aria-label={label} className="flex flex-wrap items-center gap-3 text-sm">
    <Button variant="quiet" size="small" disabled={page <= 1} onClick={() => setPage(page - 1)}>Anterior</Button>
    <span>Página {data?.page ?? page} de {data?.totalPages ?? 1}</span>
    <Button variant="quiet" size="small" disabled={!data || page >= data.totalPages} onClick={() => setPage(page + 1)}>Siguiente</Button>
  </nav>;
}

function ReviewForm({ example, revision, pending, onReview }) {
  const current = revision.id === (example.active_revision_id ?? example.latest_revision_id);
  const choices = [
    ...(revision.review_status === "pending" && revision.number > (example.revisions.find((r) => r.id === example.active_revision_id)?.number ?? 0) ? ["approve"] : []),
    ...(current && example.status !== "retired" ? ["confirm", "suspend", "retire"] : []),
  ];
  const [action, setAction] = useState(choices[0] ?? "");
  const [reason, setReason] = useState("");
  if (!choices.length) return null;
  return <form onSubmit={(event) => { event.preventDefault(); onReview(action, reviewBody(example, revision, reason)); }} className="space-y-3 border-t border-[#DCE0E5] pt-4">
    <h3 className="font-semibold">Decisión de revisión</h3>
    <label className="block text-sm">Acción<select className={`${input} block w-full`} disabled={pending} value={action} onChange={(e) => setAction(e.target.value)}>
      {choices.map((key) => <option key={key} value={key}>{actions[key]}</option>)}
    </select></label>
    <label className="block text-sm">Motivo {action === "approve" ? "(opcional)" : "(obligatorio)"}
      <textarea className={`${input} block w-full`} required={action !== "approve"} maxLength={2000} rows={2}
        disabled={pending} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
    {action === "confirm" && <p className="text-sm text-[#68707C]">Confirma que el contenido revisado sigue siendo correcto. Se conservará la versión anterior y se volverán a comprobar sus dependencias.</p>}
    <Button type="submit" disabled={pending || (action === "approve" && revision.validation_errors.length > 0)}>{pending ? "Registrando…" : "Registrar decisión"}</Button>
  </form>;
}

function ExampleDetail({ id, canPropose, canApprove }) {
  const cache = useQueryClient();
  const api = useMemo(() => createAgentMutations(mutateAgent), []);
  const [revisionPage, setRevisionPage] = useState(1);
  const [historyPage, setHistoryPage] = useState(1);
  const [selected, setSelected] = useState(null);
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState("");
  const detail = useQuery({ queryKey: queryKeys.agent.ragDetail(id), queryFn: ({ signal }) => getRagDetail(id, signal) });
  const versions = useQuery({ queryKey: queryKeys.agent.ragRevisions(id, revisionPage),
    queryFn: ({ signal }) => getRagPage(`${id}/revisions/`, { page: revisionPage }, signal) });
  const history = useQuery({ queryKey: queryKeys.agent.ragHistory(id, historyPage),
    queryFn: ({ signal }) => getRagPage(`${id}/history/`, { page: historyPage }, signal) });
  const mutation = useMutation({
    mutationFn: ({ type, body, action }) => type === "proposal" ? api.proposeRagRevision(id, body) : api.reviewRagExample(id, action, body),
    onSuccess: (result) => {
      cache.setQueryData(queryKeys.agent.ragDetail(id), result.data);
      cache.invalidateQueries({ queryKey: queryKeys.agent.rag });
      setEditing(false); setSelected(null); setRevisionPage(1); setHistoryPage(1);
      setNotice("La operación quedó registrada en el historial.");
    },
  });
  if (detail.isPending) return <p role="status" className={box}>Cargando ejemplo…</p>;
  if (detail.isError) return <AccountFeedback error={detail.error} retry={detail.refetch} />;
  const example = detail.data;
  const revisionId = selected ?? example.latest_revision_id;
  const revision = versions.data?.results.find((r) => r.id === revisionId) ?? example.revisions.find((r) => r.id === revisionId);
  return <section className="space-y-4" aria-label="Detalle del ejemplo">
    <div className={box}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold">Revisión del ejemplo</h2><Badge state={states[example.status]}>{RAG_STATES[example.status]}</Badge>
        <Button size="small" variant="quiet" onClick={() => { cache.invalidateQueries({ queryKey: queryKeys.agent.rag }); mutation.reset(); }} disabled={mutation.isPending}>Actualizar detalle</Button>
      </div>
      <p className="text-sm text-[#68707C]">Creado por {example.created_by}. Versión aprobada vigente: {example.revisions.find((r) => r.id === example.active_revision_id)?.number ?? "ninguna"}.</p>
      {example.review_reason && <Notice variant="warning">{example.review_reason}</Notice>}
      {notice && <p role="status" className="text-sm text-green-800">{notice}</p>}
      {mutation.error && !editing && <AccountFeedback error={mutation.error} />}
      <div className="flex flex-wrap gap-2" aria-label="Versiones del ejemplo">
        {(versions.data?.results ?? example.revisions).map((item) => <Button key={item.id} size="small"
          variant={revisionId === item.id ? "primary" : "outline"} disabled={mutation.isPending || editing}
          onClick={() => { setSelected(item.id); mutation.reset(); setNotice(""); }}>
          Versión {item.number}{item.id === example.active_revision_id ? " · vigente" : item.review_status === "pending" ? " · pendiente" : " · histórica"}
        </Button>)}
      </div>
      {versions.isError && <AccountFeedback error={versions.error} retry={versions.refetch} />}
      <Pages label="Paginación de versiones" data={versions.data} page={revisionPage} setPage={(page) => { setRevisionPage(page); setSelected(null); }} />
    </div>
    {revision && <article className={box}>
      <h3 className="text-lg font-semibold">Versión {revision.number} · {RAG_STAGES[revision.stage]}</h3>
      <p className="text-sm text-[#68707C]">{revision.scope === "general" ? "Guía general" : "Depende del catálogo"} · {revision.language.toUpperCase()} · Propuesta por {revision.proposed_by} el {formatBogotaDateTime(revision.created_at)}.</p>
      {revision.approved_at && <p className="text-sm">Aprobada por {revision.approved_by} el {formatBogotaDateTime(revision.approved_at)}.</p>}
      <dl className="space-y-4">{[["Mensaje del usuario", revision.user_message], ["Contexto previo", textValue(revision.context)],
        ["Respuesta esperada", textValue(revision.expected_response)], ["Guía de comportamiento", revision.guidance]].map(([label, value]) => <div key={label}>
        <dt className="text-sm font-semibold">{label}</dt><dd className="mt-1 whitespace-pre-wrap break-words text-sm">{value || "Sin contexto adicional."}</dd>
      </div>)}</dl>
      <h4 className="font-semibold">Dependencias</h4>
      {revision.dependencies.length ? <ul className="space-y-2 text-sm">{revision.dependencies.map((row) => <li key={row.id}>
        {DEPENDENCY_KINDS[row.kind]}: {row.label}{row.deleted && <span className="ml-2 text-red-800">No disponible</span>}
      </li>)}</ul> : <p className="text-sm">Sin dependencias editoriales.</p>}
      {revision.validation_errors.length > 0 && <Notice variant="warning"><p className="font-semibold">Debe resolverse antes de aprobar esta versión:</p>
        <ul className="list-disc pl-5 text-sm">{revision.validation_errors.map((error) => <li key={error}>{error}</li>)}</ul></Notice>}
      {canPropose && !editing && <Button variant="outline" disabled={mutation.isPending} onClick={() => { setEditing(true); mutation.reset(); }}>Proponer corrección</Button>}
      {canApprove && !editing && <ReviewForm key={`${revision.id}-${example.updated_at}`} example={example} revision={revision}
        pending={mutation.isPending} onReview={(action, body) => mutation.mutate({ type: "review", action, body })} />}
    </article>}
    {editing && revision && <RagExampleEditor key={revision.id} example={example} revision={revision} pending={mutation.isPending}
      error={mutation.error} onCancel={() => { setEditing(false); mutation.reset(); }} onSave={(body) => mutation.mutate({ type: "proposal", body })} />}
    <section className={box}><h3 className="font-semibold">Historial de revisión</h3>
      {history.isPending ? <p role="status">Cargando historial…</p> : history.isError ? <AccountFeedback error={history.error} retry={history.refetch} />
        : <><ol className="space-y-3 text-sm">{history.data.results.map((event) => <li key={event.id} className="border-l-2 border-[#DCE0E5] pl-3">
          <p className="font-semibold">{{ proposed: "Propuesta", approved: "Aprobación", seeded: "Borrador inicial", confirmed: "Confirmación", suspended: "Suspensión", retired: "Retirada" }[event.action]} · Versión {event.revision_number}</p>
          <p>{event.actor} · {formatBogotaDateTime(event.created_at)}</p>{event.reason && <p className="whitespace-pre-wrap">{event.reason}</p>}
        </li>)}</ol><Pages label="Paginación del historial" data={history.data} page={historyPage} setPage={setHistoryPage} /></>}
    </section>
  </section>;
}

function ExamplesWorkspace({ viewer }) {
  const cache = useQueryClient();
  const api = useMemo(() => createAgentMutations(mutateAgent), []);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState(null);
  const [creating, setCreating] = useState(false);
  const deferred = useDeferredValue(search);
  const canPropose = hasAgentPermission(viewer, "rag-examples", "propose");
  const canApprove = hasAgentPermission(viewer, "rag-examples", "approve");
  const list = useQuery({ queryKey: queryKeys.agent.ragList({ status, search: deferred, page }),
    queryFn: ({ signal }) => getRagPage("", { status, search: deferred, page }, signal) });
  const create = useMutation({ mutationFn: api.proposeRagExample, onSuccess: (result) => {
    cache.invalidateQueries({ queryKey: queryKeys.agent.rag }); setCreating(false); setSelected(result.data.id);
  } });
  return <div className="space-y-5">
    <header className="flex flex-wrap items-start justify-between gap-4"><div>
      <h1 className="text-3xl font-bold">Ejemplos del agente</h1>
      <p className="mt-2 max-w-3xl text-sm text-[#68707C]">Revise cómo debe responder el asistente. Los ejemplos orientan su comportamiento y no reemplazan las relaciones del catálogo.</p>
    </div>{canPropose && <Button disabled={creating || create.isPending} onClick={() => { setCreating(true); create.reset(); }}>Nuevo ejemplo</Button>}</header>
    {creating && <RagExampleEditor pending={create.isPending} error={create.error} onSave={create.mutate} onCancel={() => { setCreating(false); create.reset(); }} />}
    <section className={box}>
      <div className="flex flex-wrap items-end gap-3"><label className="text-sm">Estado<select className={`${input} ml-2`} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
        <option value="">Todos</option>{Object.entries(RAG_STATES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label><label className="text-sm">Buscar mensaje<input className={`${input} ml-2`} type="search" maxLength={200} value={search}
        onChange={(e) => { setSearch(e.target.value); setPage(1); }} /></label><Button variant="quiet" size="small" onClick={list.refetch}>Actualizar lista</Button></div>
      {list.isPending ? <p role="status">Cargando ejemplos…</p> : list.isError ? <AccountFeedback error={list.error}
        retry={list.error.status === 404 && page > 1 ? () => setPage(1) : list.refetch} />
        : <><p className="text-sm text-[#68707C]">{list.data.totalItems} ejemplos</p>
          {!list.data.results.length ? <p>No hay ejemplos que coincidan con los filtros.</p> : <AdminTable caption="Ejemplos supervisados del agente" rows={list.data.results} columns={[
            { key: "user_message", label: "Mensaje", width: "42%" },
            { key: "status", label: "Estado", width: "20%", render: (row) => <Badge state={states[row.status]}>{RAG_STATES[row.status]}</Badge> },
            { key: "latest_revision_number", label: "Última versión", width: "20%", render: (row) => `${row.latest_revision_number}${row.pending_review ? " · pendiente" : ""}` },
            { key: "actions", label: "Revisar", width: "18%", render: (row) => <Button size="small" variant="outline" onClick={() => setSelected(row.id)}>Ver ejemplo</Button> },
          ]} />}
          <Pages label="Paginación de ejemplos" data={list.data} page={page} setPage={setPage} /></>}
    </section>
    {selected && <ExampleDetail key={selected} id={selected} canPropose={canPropose} canApprove={canApprove} />}
  </div>;
}

export default function RagExamplesPanel() {
  const accounts = useAccountsApi();
  const viewer = useQuery({ queryKey: queryKeys.accounts.viewer, queryFn: ({ signal }) => accounts.me(signal) });
  if (viewer.isPending) return <p role="status">Verificando permisos…</p>;
  if (viewer.isError) return <AccountFeedback error={viewer.error} retry={viewer.refetch} />;
  if (!hasAgentPermission(viewer.data, "rag-examples", "view")) return <Notice variant="error">No tiene permiso para consultar los ejemplos del agente.</Notice>;
  return <ExamplesWorkspace viewer={viewer.data} />;
}
