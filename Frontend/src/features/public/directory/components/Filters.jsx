"use client";

import { Dialog } from "radix-ui";
import { SlidersHorizontal, X } from "lucide-react";
import { directoryFilters } from "@/features/public/directory/directoryState";

function activeFilterCount(values) {
  return Object.values(values).filter((value) => value !== undefined && value !== null && value !== "").length;
}

function FilterFields({ type, options, values, onChange, disabled }) {
  return (
    <div className="grid gap-4">
      {directoryFilters[type].map((field) => {
        const fieldOptions = field.options ?? options[field.source] ?? [];

        return (
          <label className="grid gap-1.5 text-sm font-semibold text-[#1f1a1a]" key={field.key}>
            {field.label}
            <select
              className="min-h-11 w-full rounded-md border border-[#e2dcd7] bg-white px-3 text-sm font-normal text-[#1f1a1a] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c] disabled:cursor-not-allowed disabled:opacity-60"
              disabled={disabled}
              onChange={(event) => onChange(field.key, event.target.value)}
              value={values[field.key] ?? ""}
            >
              <option value="">Todos</option>
              {fieldOptions.map((option) => (
                <option key={option.id ?? option.value} value={option.id ?? option.value}>
                  {option.label ?? option.name}
                </option>
              ))}
            </select>
          </label>
        );
      })}
    </div>
  );
}

function FilterContent({ type, options, values, onChange, onClear, optionsLoading, optionsError, onRetry }) {
  return (
    <>
      {optionsLoading && <p className="text-sm text-[#5c5252]">Cargando opciones de filtros…</p>}
      {optionsError && (
        <div className="rounded-md border border-[#e3b9b8] bg-[#fff7f6] p-3 text-sm text-[#7f1218]" role="alert">
          <p>No se pudieron cargar las opciones de filtros: {optionsError}</p>
          <button
            className="mt-2 min-h-10 rounded-md underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
            onClick={onRetry}
            type="button"
          >
            Reintentar
          </button>
        </div>
      )}
      <FilterFields
        disabled={optionsLoading || Boolean(optionsError)}
        onChange={onChange}
        options={options}
        type={type}
        values={values}
      />
      {activeFilterCount(values) > 0 && (
        <button
          className="min-h-10 justify-self-start text-sm font-semibold text-[#7f1218] underline underline-offset-2 hover:text-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
          onClick={onClear}
          type="button"
        >
          Limpiar filtros
        </button>
      )}
    </>
  );
}

export default function Filters({
  variant = "both",
  type,
  options,
  values,
  onChange,
  onClear,
  optionsLoading = false,
  optionsError = "",
  onRetry,
}) {
  const count = activeFilterCount(values);

  return (
    <>
      {(variant === "both" || variant === "desktop") && (
        <aside className="sticky top-6 hidden self-start rounded-md border border-[#e2dcd7] bg-white p-5 lg:block">
          <div className="mb-5 flex items-center justify-between gap-3">
            <h2 className="text-lg font-bold text-[#1f1a1a]">Filtros</h2>
            {count > 0 && (
              <button
                className="text-sm font-semibold text-[#7f1218] underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                onClick={onClear}
                type="button"
              >
                Limpiar
              </button>
            )}
          </div>
          <FilterContent
            onChange={onChange}
            onClear={onClear}
            onRetry={onRetry}
            options={options}
            optionsError={optionsError}
            optionsLoading={optionsLoading}
            type={type}
            values={values}
          />
        </aside>
      )}

      {(variant === "both" || variant === "mobile") && (
        <div className="lg:hidden">
        <Dialog.Root>
          <Dialog.Trigger asChild>
            <button
              className="inline-flex min-h-11 items-center gap-2 rounded-md border border-[#e2dcd7] bg-white px-4 text-sm font-semibold text-[#1f1a1a] hover:border-[#c9a45c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
              type="button"
            >
              <SlidersHorizontal aria-hidden="true" className="h-4 w-4" />
              Filtros
              {count > 0 && (
                <span className="grid h-6 min-w-6 place-items-center rounded-full bg-[#f4e9e9] px-1 text-sm font-bold text-[#7f1218]">
                  {count}
                </span>
              )}
            </button>
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/45 data-[state=open]:animate-in data-[state=closed]:animate-out" />
            <Dialog.Content className="fixed inset-y-0 right-0 z-50 flex w-[min(90vw,380px)] flex-col gap-5 overflow-y-auto bg-[#faf7f4] p-5 shadow-xl focus:outline-none data-[state=open]:animate-in data-[state=closed]:animate-out">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <Dialog.Title className="text-xl font-bold text-[#1f1a1a]">Filtros</Dialog.Title>
                  <Dialog.Description className="mt-1 text-sm text-[#5c5252]">
                    Refina los recursos del directorio.
                  </Dialog.Description>
                </div>
                <Dialog.Close asChild>
                  <button
                    aria-label="Cerrar filtros"
                    className="grid h-11 w-11 shrink-0 place-items-center rounded-md border border-[#e2dcd7] bg-white text-[#1f1a1a] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                    type="button"
                  >
                    <X aria-hidden="true" className="h-5 w-5" />
                  </button>
                </Dialog.Close>
              </div>
              <FilterContent
                onChange={onChange}
                onClear={onClear}
                onRetry={onRetry}
                options={options}
                optionsError={optionsError}
                optionsLoading={optionsLoading}
                type={type}
                values={values}
              />
              <Dialog.Close asChild>
                <button
                  className="mt-auto min-h-11 rounded-md bg-[#a3141c] px-4 text-sm font-semibold text-white hover:bg-[#8a1018] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                  type="button"
                >
                  Ver resultados
                </button>
              </Dialog.Close>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
        </div>
      )}
    </>
  );
}
