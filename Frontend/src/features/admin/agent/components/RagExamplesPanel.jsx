"use client";

import { useDeferredValue, useMemo, useState } from "react";
import { Tabs } from "radix-ui";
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
import { getRagDetail, getRagPage, RAG_STAGES, RAG_STATES, reviewBody, textValue } from "../ragAdminService";
import RagExampleEditor from "./RagExampleEditor";
import { RagDependencies, RagDialog, RagField, RagHelp } from "./RagUi";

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
  return <form onSubmit={(event) => { event.preventDefault(); onReview(action, reviewBody(example, revision, reason)); }} className="space-y-4">
    <div className="flex items-center gap-2"><h3 className="font-semibold">Decisión de revisión</h3><RagHelp topic="review" label="Decisión de revisión" /></div>
    <p className="text-sm text-slate-500">Revise el contenido y sus dependencias antes de registrar una decisión sobre esta versión.</p>
    <RagField label="Acción" topic="review">{(id) => <select id={id} className={`${input} block w-full`} disabled={pending} value={action} onChange={(e) => setAction(e.target.value)}>
      {choices.map((key) => <option key={key} value={key}>{actions[key]}</option>)}
    </select>}</RagField>
    <RagField label={`Motivo ${action === "approve" ? "(opcional)" : "(obligatorio)"}`} topic="reason">{(id) =>
      <textarea id={id} className={`${input} block w-full`} required={action !== "approve"} maxLength={2000} rows={3}
        disabled={pending} value={reason} onChange={(e) => setReason(e.target.value)} />}</RagField>
    {action === "confirm" && <p className="text-sm text-[#68707C]">Confirma que el contenido revisado sigue siendo correcto. Se conservará la versión anterior y se volverán a comprobar sus dependencias.</p>}
    <Button type="submit" disabled={pending || (action === "approve" && revision.validation_errors.length > 0)}>{pending ? "Registrando…" : "Registrar decisión"}</Button>
  </form>;
}

function ExampleHistory({ id, onClose }) {
  const [page, setPage] = useState(1);
  const history = useQuery({ queryKey: queryKeys.agent.ragHistory(id, page),
    queryFn: ({ signal }) => getRagPage(`${id}/history/`, { page }, signal) });
  const events = { proposed: "Propuesta", approved: "Aprobación", seeded: "Borrador inicial", confirmed: "Confirmación", suspended: "Suspensión", retired: "Retirada" };
  return <RagDialog title="Historial de revisión" description="Las decisiones y sus motivos, desde la propuesta inicial." narrow onClose={onClose}>
    <div className="space-y-5">
      <div className="flex items-center gap-2 text-sm text-slate-600">Trazabilidad del ejemplo<RagHelp topic="history" label="Historial de revisión" /></div>
      {history.isPending ? <p role="status">Cargando historial…</p> : history.isError ? <AccountFeedback error={history.error} retry={history.refetch} />
        : <><ol className="space-y-3">{history.data.results.map((event) => <li key={event.id} className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-sm font-semibold text-slate-900">{events[event.action]}</p>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">Versión {event.revision_number}</span></div>
          <p className="mt-2 break-words text-sm text-slate-600">{event.actor}</p>
          <time className="text-xs text-slate-500">{formatBogotaDateTime(event.created_at)}</time>
          {event.reason && <p className="mt-3 whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-sm text-slate-700">{event.reason}</p>}
        </li>)}</ol><Pages label="Paginación del historial" data={history.data} page={page} setPage={setPage} /></>}
    </div>
  </RagDialog>;
}

function ExampleDetail({ id, canPropose, canApprove, onClose }) {
  const cache = useQueryClient();
  const api = useMemo(() => createAgentMutations(mutateAgent), []);
  const [revisionPage, setRevisionPage] = useState(1);
  const [selected, setSelected] = useState(null);
  const [editing, setEditing] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [tab, setTab] = useState("content");
  const [notice, setNotice] = useState("");
  const detail = useQuery({ queryKey: queryKeys.agent.ragDetail(id), queryFn: ({ signal }) => getRagDetail(id, signal) });
  const versions = useQuery({ queryKey: queryKeys.agent.ragRevisions(id, revisionPage),
    queryFn: ({ signal }) => getRagPage(`${id}/revisions/`, { page: revisionPage }, signal) });
  const mutation = useMutation({
    mutationFn: ({ type, body, action }) => type === "proposal" ? api.proposeRagRevision(id, body) : api.reviewRagExample(id, action, body),
    onSuccess: (result) => {
      cache.setQueryData(queryKeys.agent.ragDetail(id), result.data);
      cache.invalidateQueries({ queryKey: queryKeys.agent.rag });
      setEditing(false); setSelected(null); setRevisionPage(1); setTab("content");
      setNotice("La operación quedó registrada en el historial.");
    },
  });
  const example = detail.data;
  const revisionId = selected ?? (revisionPage === 1 ? example?.latest_revision_id : versions.data?.results[0]?.id);
  const revision = versions.data?.results.find((r) => r.id === revisionId) ?? example?.revisions.find((r) => r.id === revisionId);
  const active = example?.revisions.find((r) => r.id === example.active_revision_id);
  const content = [["Mensaje del usuario", revision?.user_message, "message"], ["Respuesta esperada", textValue(revision?.expected_response), "response"],
    ["Contexto previo", textValue(revision?.context), "context"], ["Guía de comportamiento", revision?.guidance, "guidance"]];
  return <RagDialog title={editing ? "Proponer una corrección" : "Revisar ejemplo"}
    description={editing ? "La corrección se guarda como otra versión pendiente de aprobación." : "Consulte el contenido, sus referencias y la decisión de revisión."}
    onClose={onClose} busy={mutation.isPending}>
    {detail.isPending ? <p role="status">Cargando ejemplo…</p> : detail.isError ? <AccountFeedback error={detail.error} retry={detail.refetch} /> :
      <section className="space-y-5" aria-label="Detalle del ejemplo">
        {!editing && <>
          <div className={box}>
            <div className="flex flex-wrap items-center justify-between gap-3"><div className="flex items-center gap-2">
              <Badge state={states[example.status]}>{RAG_STATES[example.status]}</Badge><RagHelp topic="state" label="Estado del ejemplo" /></div>
              <div className="flex flex-wrap gap-2"><Button size="small" variant="quiet" onClick={() => setShowHistory(true)}>Ver historial</Button>
                <Button size="small" variant="quiet" onClick={() => { cache.invalidateQueries({ queryKey: queryKeys.agent.rag }); mutation.reset(); }} disabled={mutation.isPending}>Actualizar detalle</Button></div></div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-xl bg-slate-50 p-3"><p className="flex items-center gap-2 text-xs text-slate-500">Versión vigente<RagHelp topic="versions" label="Versión vigente" /></p><p className="mt-1 text-sm font-semibold">{active ? `Versión ${active.number}` : "Sin aprobación"}</p></div>
              <div className="rounded-xl bg-slate-50 p-3"><p className="flex items-center gap-2 text-xs text-slate-500">Fase del diálogo<RagHelp topic="stage" label="Fase del diálogo" /></p><p className="mt-1 text-sm font-semibold">{RAG_STAGES[revision?.stage] ?? "Cargando…"}</p></div>
              <div className="rounded-xl bg-slate-50 p-3"><p className="flex items-center gap-2 text-xs text-slate-500">Alcance<RagHelp topic="scope" label="Alcance" /></p><p className="mt-1 text-sm font-semibold">{revision?.scope === "catalog" ? "Depende del catálogo" : "Guía general"}</p></div>
            </div>
            <p className="break-words text-xs text-slate-500">Creado por {example.created_by}.</p>
            {example.active_revision_id && <p className="flex items-center gap-2 text-xs text-slate-500">Índice de la versión vigente: {example.embedding_ready ? "preparado" : "pendiente"}<RagHelp topic="indexing" label="Índice vectorial" /></p>}
            {example.review_reason && <Notice variant="warning">{example.review_reason}</Notice>}
            {notice && <p role="status" className="text-sm text-green-800">{notice}</p>}
            {mutation.error && <AccountFeedback error={mutation.error} />}
          </div>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="min-w-0 flex-1 sm:max-w-sm"><RagField label="Versión consultada" topic="versions">{(fieldId) => <select id={fieldId} value={revisionId ?? ""}
              className={`${input} w-full`} disabled={mutation.isPending || versions.isPending}
              onChange={(e) => { setSelected(Number(e.target.value)); mutation.reset(); setNotice(""); }}>
              {(versions.data?.results ?? example.revisions).map((item) => <option key={item.id} value={item.id}>Versión {item.number}{item.id === example.active_revision_id ? " · vigente" : item.review_status === "pending" ? " · pendiente" : " · histórica"}</option>)}
            </select>}</RagField></div>
            {(versions.data?.totalPages ?? 1) > 1 && <Pages label="Paginación de versiones" data={versions.data} page={revisionPage} setPage={(page) => { setRevisionPage(page); setSelected(null); }} />}
          </div>
          {versions.isError && <AccountFeedback error={versions.error} retry={versions.refetch} />}
          {revision && <Tabs.Root value={tab} onValueChange={setTab} className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            <Tabs.List aria-label="Secciones del ejemplo" className="flex overflow-x-auto border-b border-slate-200 bg-slate-50 px-2">
              {[["content", "Contenido"], ["dependencies", `Dependencias (${revision.dependencies.length})`], ...(canApprove ? [["review", "Revisión"]] : [])].map(([value, label]) =>
                <Tabs.Trigger key={value} value={value} className="shrink-0 cursor-pointer border-b-2 border-transparent px-4 py-3 text-sm font-medium text-slate-500 outline-offset-[-3px] data-[state=active]:border-[#C8102E] data-[state=active]:text-[#A90D27]">{label}</Tabs.Trigger>)}
            </Tabs.List>
            <Tabs.Content value="content" className="space-y-5 p-4 sm:p-5">
              <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-base font-semibold">Versión {revision.number} · {RAG_STAGES[revision.stage]}</h3>
                <p className="mt-1 text-xs text-slate-500">{revision.language.toUpperCase()} · Propuesta por {revision.proposed_by} el {formatBogotaDateTime(revision.created_at)}.</p>
                {revision.approved_at && <p className="mt-1 text-xs text-green-800">Aprobada por {revision.approved_by} el {formatBogotaDateTime(revision.approved_at)}.</p>}</div>
                {canPropose && <Button variant="outline" size="small" disabled={mutation.isPending} onClick={() => { setEditing(true); mutation.reset(); }}>Proponer corrección</Button>}</div>
              <dl className="grid gap-4 md:grid-cols-2">{content.map(([label, value, topic], index) => <div key={topic} className={`min-w-0 rounded-xl border p-4 ${index === 1 ? "border-emerald-200 bg-emerald-50/40" : "border-slate-200 bg-slate-50/60"}`}>
                <dt className="flex items-center gap-2 text-sm font-semibold text-slate-700">{label}<RagHelp topic={topic} label={label} /></dt>
                <dd className="mt-3 max-h-64 overflow-y-auto whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-700">{value || "Sin contexto adicional."}</dd>
              </div>)}</dl>
            </Tabs.Content>
            <Tabs.Content value="dependencies" className="p-4 sm:p-5"><RagDependencies key={revision.id} rows={revision.dependencies} /></Tabs.Content>
            {canApprove && <Tabs.Content value="review" className="space-y-4 p-4 sm:p-5">
              {revision.validation_errors.length > 0 && <Notice variant="warning"><p className="text-sm font-semibold">Resuelva estas dependencias antes de aprobar:</p>
                <ul className="mt-2 max-h-48 list-disc space-y-1 overflow-y-auto pl-5 text-sm">{revision.validation_errors.map((error) => <li key={error}>{error}</li>)}</ul></Notice>}
              <ReviewForm key={`${revision.id}-${example.updated_at}`} example={example} revision={revision}
                pending={mutation.isPending} onReview={(action, body) => mutation.mutate({ type: "review", action, body })} />
              {revision.review_status === "approved" && revision.id !== example.active_revision_id && <p className="text-sm text-slate-500">Esta versión es histórica. Consulte la versión vigente para revisar el estado del ejemplo.</p>}
              {example.status === "retired" && <p className="text-sm text-slate-500">Este ejemplo está retirado. Para volver a utilizarlo, proponga una corrección y sométala a aprobación.</p>}
            </Tabs.Content>}
          </Tabs.Root>}
        </>}
        {editing && revision && <RagExampleEditor key={revision.id} example={example} revision={revision} pending={mutation.isPending}
          error={mutation.error} onCancel={() => { setEditing(false); mutation.reset(); }} onSave={(body) => mutation.mutate({ type: "proposal", body })} />}
        {showHistory && <ExampleHistory id={id} onClose={() => setShowHistory(false)} />}
      </section>}
  </RagDialog>;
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
      <div className="flex items-center gap-3"><h1 className="text-3xl font-bold">Ejemplos del agente</h1><RagHelp topic="examples" label="Ejemplos del agente" /></div>
      <p className="mt-2 max-w-3xl text-sm text-[#68707C]">Revise cómo debe responder el asistente. Los ejemplos orientan su comportamiento y no reemplazan las relaciones del catálogo.</p>
    </div>{canPropose && <Button disabled={creating || create.isPending} onClick={() => { setCreating(true); create.reset(); }}>Nuevo ejemplo</Button>}</header>
    {creating && <RagDialog title="Nuevo ejemplo" description="Defina una respuesta de referencia y los límites que debe respetar el agente." busy={create.isPending} onClose={() => { setCreating(false); create.reset(); }}>
      <RagExampleEditor pending={create.isPending} error={create.error} onSave={create.mutate} onCancel={() => { setCreating(false); create.reset(); }} />
    </RagDialog>}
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
            { key: "status", label: "Estado", help: "Distingue borradores, aprobados, pendientes de revisión y retirados para priorizar la revisión humana.", width: "20%", render: (row) => <Badge state={states[row.status]}>{RAG_STATES[row.status]}</Badge> },
            { key: "latest_revision_number", label: "Última versión", help: "Es la propuesta más reciente. Puede estar pendiente aunque una versión anterior siga aprobada y vigente.", width: "20%", render: (row) => `${row.latest_revision_number}${row.pending_review ? " · pendiente" : ""}` },
            { key: "actions", label: "Revisar", width: "18%", render: (row) => <Button size="small" variant="outline" onClick={() => setSelected(row.id)}>Ver ejemplo</Button> },
          ]} />}
          <Pages label="Paginación de ejemplos" data={list.data} page={page} setPage={setPage} /></>}
    </section>
    {selected && <ExampleDetail key={selected} id={selected} canPropose={canPropose} canApprove={canApprove} onClose={() => setSelected(null)} />}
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
