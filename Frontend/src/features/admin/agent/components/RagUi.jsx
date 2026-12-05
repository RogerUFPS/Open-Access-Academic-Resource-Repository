"use client";

import { useId, useRef, useState } from "react";
import { Dialog } from "radix-ui";
import Button from "@/shared/components/Button";
import HelpTip from "@/shared/components/HelpTip";
import { DEPENDENCY_KINDS } from "../ragAdminService";

export const RAG_HELP = {
  examples: "Son ejemplos de cómo debería responder el agente: sirven como guía de comportamiento cuando están aprobados, vigentes, indexados y resultan pertinentes para la consulta. No añaden conocimientos ni relaciones al catálogo.",
  state: "Indica si el ejemplo es borrador, está aprobado, necesita revisión o fue retirado. La aprobación humana autoriza su uso; además necesita un índice vectorial actualizado y dependencias válidas para participar en la recuperación.",
  indexing: "La indexación prepara una representación del ejemplo para buscar consultas similares. Se calcula después de aprobarlo. Si está pendiente, esa versión todavía no se utiliza; estar indexado no garantiza que se seleccione para toda consulta.",
  versions: "Cada corrección crea una versión y conserva las anteriores para poder comparar decisiones. La versión vigente es la última aprobada; una propuesta nueva no la reemplaza automáticamente.",
  stage: "Identifica en qué momento de la conversación sirve el ejemplo: aclarar lo que busca el usuario, recomendar una búsqueda o reconocer que no se puede recomendar con fundamento.",
  scope: "Una guía general enseña a responder sin depender de una revista o plataforma. Un ejemplo del catálogo se vincula a registros concretos para que deba revisarse si cambian.",
  language: "Es el idioma en el que está escrito el ejemplo. Permite distinguir las guías destinadas a conversaciones en diferentes idiomas.",
  message: "Representa lo que diría un usuario. Es el punto de partida del ejemplo y permite entender qué necesidad debería reconocer el agente.",
  context: "Recoge lo que ya se sabía en la conversación antes del mensaje. Sirve para interpretar seguimientos sin repetir preguntas ni perder restricciones. Puede dejarse vacío si el mensaje se entiende por sí solo.",
  response: "Es una respuesta de referencia revisable por administradores. Muestra qué debería comunicar el agente ante ese mensaje y contexto; no es una respuesta automática publicada al usuario.",
  guidance: "Explica por qué esa respuesta es adecuada y qué límites debe respetar el agente. Ayuda a trasladar el comportamiento a consultas similares sin copiar literalmente la respuesta.",
  dependencies: "Son los registros y relaciones del catálogo de los que depende este ejemplo. Si cambian datos relevantes, se suspende el ejemplo afectado para revisión humana. Su existencia no demuestra por sí sola que cualquier tema esté cubierto.",
  history: "Conserva quién propuso o revisó cada versión, cuándo y por qué. Permite entender cómo llegó el ejemplo a su estado actual sin sobrescribir decisiones anteriores.",
  review: "La revisión humana decide si esta versión puede servir de guía. Aprobar la activa; suspender la deja pendiente; retirar la aparta del uso. Confirmar conserva el contenido en otra versión y comprueba nuevamente sus dependencias.",
  reason: "Documenta por qué se tomó la decisión para que otra persona pueda comprenderla después. Es obligatorio al confirmar, suspender o retirar y se conserva en el historial.",
};

export function RagHelp({ topic, label }) {
  return <HelpTip text={RAG_HELP[topic]} label={`Ayuda: ${label}`} />;
}

export function RagField({ label, topic, children }) {
  const id = useId();
  return <div className="min-w-0 space-y-2">
    <div className="flex items-center gap-2"><label htmlFor={id} className="text-sm font-medium text-slate-700">{label}</label>
      {topic && <RagHelp topic={topic} label={label} />}</div>
    {children(id)}
  </div>;
}

export function RagDialog({ title, description, children, onClose, busy = false, narrow = false }) {
  const previousFocus = useRef(null);
  return <Dialog.Root open onOpenChange={(open) => { if (!open && !busy) onClose(); }}>
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-[80] bg-slate-950/45 backdrop-blur-[2px]" />
      <Dialog.Content
        onOpenAutoFocus={() => { previousFocus.current = document.activeElement; }}
        onCloseAutoFocus={(event) => { event.preventDefault(); if (previousFocus.current?.isConnected) previousFocus.current.focus(); }}
        onEscapeKeyDown={(event) => { if (busy) event.preventDefault(); }}
        onInteractOutside={(event) => event.preventDefault()}
        className={`fixed left-1/2 top-1/2 z-[80] flex max-h-[92dvh] w-[calc(100%-1.5rem)] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-[#F7F8FA] shadow-2xl focus:outline-none ${narrow ? "max-w-2xl" : "max-w-5xl"}`}>
        <header className="flex shrink-0 items-start justify-between gap-4 border-b border-slate-200 bg-white px-5 py-4 sm:px-6">
          <div className="min-w-0"><Dialog.Title className="text-xl font-bold text-slate-900">{title}</Dialog.Title>
            <Dialog.Description className="mt-1 text-sm text-slate-500">{description}</Dialog.Description></div>
          <Dialog.Close asChild><Button variant="quiet" size="small" disabled={busy}>Cerrar</Button></Dialog.Close>
        </header>
        <div className="min-h-0 overflow-y-auto overscroll-contain p-4 sm:p-6">{children}</div>
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}

function dependencyColor(kind) {
  if (kind === "program_area" || kind.startsWith("journal_") || kind.startsWith("platform_")) return "border-violet-200 bg-violet-50 text-violet-900";
  if (kind === "program" || kind === "area") return "border-sky-200 bg-sky-50 text-sky-900";
  if (kind === "journal" || kind === "editorial") return "border-amber-200 bg-amber-50 text-amber-900";
  if (kind === "platform" || kind === "syntax") return "border-emerald-200 bg-emerald-50 text-emerald-900";
  return "border-slate-200 bg-slate-50 text-slate-700";
}

export function RagDependencyCard({ row, children }) {
  return <li className={`flex min-w-0 items-start justify-between gap-3 rounded-xl border p-3 ${dependencyColor(row.kind)}`}>
    <div className="min-w-0"><p className="text-[11px] font-semibold uppercase tracking-wide">{DEPENDENCY_KINDS[row.kind]}</p>
      <p className="mt-1 break-words text-sm leading-relaxed">{row.label || "Referencia no resuelta"}</p>
      {row.deleted && <p className="mt-2 text-xs font-semibold text-red-800">No disponible · requiere revisión</p>}</div>
    {children}
  </li>;
}

export function RagDependencies({ rows }) {
  const [search, setSearch] = useState("");
  const filtered = rows.filter((row) => `${DEPENDENCY_KINDS[row.kind]} ${row.label}`.toLocaleLowerCase().includes(search.toLocaleLowerCase()));
  const groups = Object.entries(DEPENDENCY_KINDS).map(([kind, label]) => ({ kind, label, items: filtered.filter((row) => row.kind === kind) })).filter((group) => group.items.length);
  return <div className="space-y-4">
    <div className="flex items-center gap-2"><h3 className="font-semibold">Dependencias del catálogo</h3><RagHelp topic="dependencies" label="Dependencias" /></div>
    {rows.length ? <>
      <p className="text-sm text-slate-500">{rows.length} referencias, agrupadas por tipo. Abra un grupo para consultar sus tarjetas.</p>
      <RagField label="Buscar dependencia">{(id) => <input id={id} type="search" value={search} onChange={(e) => setSearch(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Nombre o tipo de referencia" />}</RagField>
      {groups.map(({ kind, label, items }) => <details key={kind} open={search ? true : undefined} className="rounded-xl border border-slate-200 bg-white">
        <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-700">{label} <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs">{items.length}</span></summary>
        <ul className="grid gap-2 px-3 pb-3 sm:grid-cols-2">{items.map((row) => <RagDependencyCard key={row.id} row={row} />)}</ul>
      </details>)}
      {!groups.length && <p className="text-sm text-slate-500">No hay dependencias que coincidan.</p>}
    </> : <p className="rounded-xl border border-dashed border-slate-300 p-5 text-sm text-slate-500">Esta guía general no depende de registros editoriales concretos.</p>}
  </div>;
}
