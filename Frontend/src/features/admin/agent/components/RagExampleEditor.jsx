"use client";

import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Button from "@/shared/components/Button";
import AccountFeedback from "@/shared/components/AccountFeedback";
import { queryKeys } from "@/shared/query/queryKeys";
import { RagDependencyCard, RagField, RagHelp } from "./RagUi";
import { DEPENDENCY_KINDS, getRagPage, proposalBody, ragForm, RAG_STAGES } from "../ragAdminService";

const input = "w-full rounded-lg border border-[#CCD4E0] bg-white px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-[#7f1218]";

function DependencyPicker({ rows, onChange, disabled }) {
  const [kind, setKind] = useState("journal_program");
  const [search, setSearch] = useState("");
  const deferred = useDeferredValue(search);
  const [page, setPage] = useState(1);
  const options = useQuery({
    queryKey: queryKeys.agent.ragOptions(kind, deferred, page),
    queryFn: ({ signal }) => getRagPage("dependency-options/", { kind, search: deferred, page }, signal),
  });
  return <fieldset className="space-y-3 rounded-lg border border-[#DCE0E5] p-4" disabled={disabled}>
    <legend className="px-1 font-semibold">Dependencias del catálogo</legend>
    <div className="flex items-center gap-2 text-sm text-slate-500">Vínculos que requieren revisión si el catálogo cambia<RagHelp topic="dependencies" label="Dependencias del catálogo" /></div>
    <p className="text-sm text-[#68707C]">Seleccione las entidades o relaciones que fundamentan el ejemplo. Se incorporarán también sus extremos relacionados.</p>
    <div className="grid gap-3 md:grid-cols-2">
      <RagField label="Tipo de dependencia" topic="dependencies">{(id) => <select id={id} className={input} value={kind} onChange={(e) => { setKind(e.target.value); setPage(1); }}>
        {Object.entries(DEPENDENCY_KINDS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>}</RagField>
      <RagField label="Buscar en el catálogo">{(id) => <input id={id} type="search" className={input} value={search} maxLength={200}
        onChange={(e) => { setSearch(e.target.value); setPage(1); }} />}</RagField>
    </div>
    {options.isError ? <AccountFeedback error={options.error} retry={options.refetch} /> : options.isPending
      ? <p role="status">Cargando opciones…</p>
      : <><ul className="max-h-52 space-y-2 overflow-y-auto">
        {options.data.results.map((row) => {
          const added = rows.some((item) => item.kind === row.kind && item.object_id === row.object_id);
          return <li key={row.object_id} className="flex items-center justify-between gap-2 rounded bg-[#F7F8FA] p-2 text-sm">
            <span className="break-words">{row.label}{row.publication_status && <span className="ml-2 text-xs text-[#68707C]">({row.publication_status})</span>}</span>
            <Button size="small" variant="outline" disabled={added || rows.length >= 100} onClick={() => onChange([...rows, row])}>{added ? "Añadido" : "Añadir"}</Button>
          </li>;
        })}
        {!options.data.results.length && <li className="text-sm">No hay coincidencias.</li>}
      </ul><div className="flex items-center gap-3 text-sm">
        <Button size="small" variant="quiet" disabled={page <= 1} onClick={() => setPage(page - 1)}>Opciones anteriores</Button>
        <span>Página {options.data.page} de {options.data.totalPages || 1}</span>
        <Button size="small" variant="quiet" disabled={page >= options.data.totalPages} onClick={() => setPage(page + 1)}>Más opciones</Button>
      </div></>}
    <p className="text-sm font-semibold">Seleccionadas ({rows.length})</p>
    <ul className="grid max-h-72 gap-2 overflow-y-auto sm:grid-cols-2">{rows.map((row, index) => <RagDependencyCard key={`${row.kind}-${row.object_id ?? row.source_key}`} row={row}>
      <Button size="small" variant="quiet" aria-label={`Quitar ${row.label || "referencia no resuelta"}`} onClick={() => onChange(rows.filter((_, i) => i !== index))}>Quitar</Button>
    </RagDependencyCard>)}</ul>
  </fieldset>;
}

export default function RagExampleEditor({ example, revision, onSave, onCancel, pending, error }) {
  const [form, setForm] = useState(() => ragForm(revision));
  // Mantener la versión que el autor vio al abrir el editor, aunque la caché se actualice.
  const [expectedRevision] = useState(example?.latest_revision_id);
  const set = (field, value) => setForm((current) => ({ ...current, [field]: value }));
  return <form className="space-y-6" onSubmit={(event) => {
    event.preventDefault();
    onSave(proposalBody(form, revision, expectedRevision));
  }}>
    <p className="rounded-xl border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900">Guardar crea una propuesta pendiente de revisión. {example ? "La versión aprobada anterior sigue vigente mientras sea válida." : "Su aprobación se realiza después de revisar el ejemplo."}</p>
    <fieldset disabled={pending} className="space-y-5">
      <legend className="mb-3 text-sm font-semibold text-slate-900">Cuándo sirve este ejemplo</legend>
      <div className="grid gap-4 rounded-xl border border-slate-200 bg-white p-4 md:grid-cols-3">
        <RagField label="Fase del diálogo" topic="stage">{(id) => <select id={id} className={input} value={form.stage} onChange={(e) => set("stage", e.target.value)}>
          {Object.entries(RAG_STAGES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>}</RagField>
        <RagField label="Idioma" topic="language">{(id) => <select id={id} className={input} value={form.language} onChange={(e) => set("language", e.target.value)}>
          <option value="es">Español</option><option value="en">Inglés</option><option value="pt">Portugués</option>
        </select>}</RagField>
        <RagField label="Alcance" topic="scope">{(id) => <select id={id} className={input} value={form.scope} onChange={(e) => set("scope", e.target.value)}>
          <option value="general">Guía general</option><option value="catalog">Depende del catálogo</option>
        </select>}</RagField>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4">
          <h3 className="text-sm font-semibold text-slate-900">La consulta</h3>
          <RagField label="Mensaje del usuario" topic="message">{(id) => <textarea id={id} required maxLength={8000} rows={4} className={input}
            placeholder="Escriba un mensaje representativo de un usuario." value={form.user_message} onChange={(e) => set("user_message", e.target.value)} />}</RagField>
          <RagField label="Contexto previo (opcional)" topic="context">{(id) => <textarea id={id} rows={3} className={input}
            placeholder="Información ya aclarada antes de este mensaje." value={form.contextText} onChange={(e) => set("contextText", e.target.value)} />}</RagField>
        </div>
        <div className="space-y-4 rounded-xl border border-emerald-200 bg-white p-4">
          <h3 className="text-sm font-semibold text-emerald-900">La respuesta de referencia</h3>
          <RagField label="Respuesta esperada" topic="response">{(id) => <textarea id={id} required rows={4} maxLength={12000} className={input}
            placeholder="¿Qué debería responder el agente en este caso?" value={form.responseText} onChange={(e) => set("responseText", e.target.value)} />}</RagField>
          <RagField label="Guía de comportamiento" topic="guidance">{(id) => <textarea id={id} required rows={3} maxLength={12000} className={input}
            placeholder="Explique qué debe conservar, preguntar o evitar." value={form.guidance} onChange={(e) => set("guidance", e.target.value)} />}</RagField>
        </div>
      </div>
      {form.scope === "catalog" ? <DependencyPicker rows={form.dependencies} disabled={pending}
        onChange={(value) => set("dependencies", value)} />
        : <div className="flex items-center gap-2 rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500">Esta guía general no necesita dependencias del catálogo.<RagHelp topic="scope" label="Guía general" /></div>}
    </fieldset>
    {error && <AccountFeedback error={error} />}
    <div className="flex flex-wrap justify-end gap-3 border-t border-slate-200 pt-4">
      <Button variant="quiet" disabled={pending} onClick={onCancel}>Cancelar edición</Button>
      <Button type="submit" disabled={pending || (form.scope === "catalog" && !form.dependencies.length)}>
        {pending ? "Guardando…" : "Guardar propuesta"}</Button></div>
  </form>;
}
