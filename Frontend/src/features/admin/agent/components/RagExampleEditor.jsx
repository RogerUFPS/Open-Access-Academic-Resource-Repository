"use client";

import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Button from "@/shared/components/Button";
import AccountFeedback from "@/shared/components/AccountFeedback";
import { queryKeys } from "@/shared/query/queryKeys";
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
    <p className="text-sm text-[#68707C]">Seleccione las entidades o relaciones que fundamentan el ejemplo. Se incorporarán también sus extremos relacionados.</p>
    <div className="grid gap-3 md:grid-cols-2">
      <label className="text-sm">Tipo<select className={input} value={kind} onChange={(e) => { setKind(e.target.value); setPage(1); }}>
        {Object.entries(DEPENDENCY_KINDS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <label className="text-sm">Buscar en el catálogo<input type="search" className={input} value={search} maxLength={200}
        onChange={(e) => { setSearch(e.target.value); setPage(1); }} /></label>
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
    <ul className="space-y-2">{rows.map((row, index) => <li key={`${row.kind}-${row.object_id ?? row.source_key}`}
      className="flex items-center justify-between gap-3 text-sm">
      <span>{DEPENDENCY_KINDS[row.kind]}: {row.label || "Referencia no resuelta"}</span>
      <Button size="small" variant="quiet" onClick={() => onChange(rows.filter((_, i) => i !== index))}>Quitar</Button>
    </li>)}</ul>
  </fieldset>;
}

export default function RagExampleEditor({ example, revision, onSave, onCancel, pending, error }) {
  const [form, setForm] = useState(() => ragForm(revision));
  // Mantener la versión que el autor vio al abrir el editor, aunque la caché se actualice.
  const [expectedRevision] = useState(example?.latest_revision_id);
  const set = (field, value) => setForm((current) => ({ ...current, [field]: value }));
  return <form className="space-y-4 rounded-xl border border-[#DCE0E5] bg-white p-5" onSubmit={(event) => {
    event.preventDefault();
    onSave(proposalBody(form, revision, expectedRevision));
  }}>
    <h2 className="text-xl font-bold">{example ? "Proponer otra versión" : "Nuevo ejemplo"}</h2>
    <p className="text-sm text-[#68707C]">Guardar crea una propuesta pendiente. Una versión aprobada anterior continuará vigente mientras siga siendo válida.</p>
    <fieldset disabled={pending} className="space-y-4">
      <div className="grid gap-3 md:grid-cols-3">
        <label className="text-sm">Fase del diálogo<select className={input} value={form.stage} onChange={(e) => set("stage", e.target.value)}>
          {Object.entries(RAG_STAGES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label className="text-sm">Idioma<select className={input} value={form.language} onChange={(e) => set("language", e.target.value)}>
          <option value="es">Español</option><option value="en">Inglés</option><option value="pt">Portugués</option>
        </select></label>
        <label className="text-sm">Alcance<select className={input} value={form.scope} onChange={(e) => set("scope", e.target.value)}>
          <option value="general">Guía general</option><option value="catalog">Depende del catálogo</option>
        </select></label>
      </div>
      <label className="block text-sm">Mensaje del usuario<textarea required maxLength={8000} rows={3} className={input}
        value={form.user_message} onChange={(e) => set("user_message", e.target.value)} /></label>
      <label className="block text-sm">Contexto previo (opcional)<textarea rows={2} className={input}
        value={form.contextText} onChange={(e) => set("contextText", e.target.value)} /></label>
      <label className="block text-sm">Respuesta esperada<textarea required rows={4} maxLength={12000} className={input}
        value={form.responseText} onChange={(e) => set("responseText", e.target.value)} /></label>
      <label className="block text-sm">Guía de comportamiento<textarea required rows={3} maxLength={12000} className={input}
        value={form.guidance} onChange={(e) => set("guidance", e.target.value)} /></label>
      {form.scope === "catalog" ? <DependencyPicker rows={form.dependencies} disabled={pending}
        onChange={(value) => set("dependencies", value)} />
        : <p className="text-sm text-[#68707C]">Una guía general no se apoya en revistas, plataformas ni relaciones editoriales concretas.</p>}
    </fieldset>
    {error && <AccountFeedback error={error} />}
    <div className="flex gap-3"><Button type="submit" disabled={pending || (form.scope === "catalog" && !form.dependencies.length)}>
      {pending ? "Guardando…" : "Guardar propuesta"}</Button>
      <Button variant="quiet" disabled={pending} onClick={onCancel}>Cancelar edición</Button></div>
  </form>;
}
