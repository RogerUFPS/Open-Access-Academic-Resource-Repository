"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ChevronLeft, ChevronRight, RotateCw, X } from "lucide-react";
import Filters from "@/features/public/directory/components/Filters";
import DatabaseGallery from "@/features/public/directory/components/DatabaseGallery";
import ResourceCard from "@/features/public/directory/components/ResourceCard";
import SearchBar from "@/features/public/directory/components/SearchBar";
import { getDirectoryCatalogs } from "@/features/public/directory/directoryCatalogService";
import {
  createDirectorySearchParams,
  defaultDirectoryOrdering,
  directoryFilters,
  directoryOrdering,
  readDirectoryState,
} from "@/features/public/directory/directoryState";
import { getPage as getDatabasesPage } from "@/shared/services/databaseService";
import { getPage as getJournalsPage } from "@/shared/services/journalService";
import { clampPage, isMissingPage, sanitizePageValue } from "@/shared/utils/pagination";

const pageSize = 10;
const emptyCatalogs = {
  knowledge_areas: [],
  languages: [],
  countries: [],
  material_types: [],
  academic_programs: [],
  platforms: [],
};
const emptyPagination = {
  current_page: 1,
  total_pages: 1,
  page_size: pageSize,
  total_items: 0,
  next: null,
  previous: null,
};

function getActiveChips(state, catalogs) {
  const chips = [];
  if (state.query) chips.push({ key: "q", label: `Búsqueda: ${state.query}` });

  for (const field of directoryFilters[state.type]) {
    const value = state.filters[field.key];
    if (!value) continue;

    const option = field.options?.find((item) => item.value === value)
      ?? catalogs[field.source]?.find((item) => String(item.id) === value);
    chips.push({
      key: field.key,
      label: `${field.label}: ${option?.label ?? option?.name ?? value}`,
    });
  }

  return chips;
}

function ResultSkeleton({ type }) {
  if (type === "database") {
    return (
      <ul
        aria-label="Cargando recursos"
        className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3"
        role="status"
      >
        {[1, 2, 3, 4, 5, 6].map((item) => (
          <li className="animate-pulse overflow-hidden rounded-md border border-[#e2dcd7] bg-white" key={item}>
            <div className="aspect-[4/3] w-full bg-[#efedeb]" />
            <div className="flex items-center justify-between gap-3 px-4 py-3.5">
              <div className="h-5 w-2/3 rounded bg-[#efedeb]" />
              <div className="h-11 w-11 shrink-0 rounded-full bg-[#efedeb]" />
            </div>
          </li>
        ))}
        <li className="sr-only">Cargando recursos…</li>
      </ul>
    );
  }

  return (
    <ul aria-label="Cargando recursos" className="mt-4 divide-y divide-[#e2dcd7]" role="status">
      {[1, 2, 3].map((item) => (
        <li className="grid animate-pulse grid-cols-[48px_minmax(0,1fr)] gap-4 py-5 sm:grid-cols-[56px_minmax(0,1fr)_160px]" key={item}>
          <div className="h-12 w-12 rounded-md bg-[#efedeb]" />
          <div className="space-y-3">
            <div className="h-5 w-2/3 rounded bg-[#efedeb]" />
            <div className="h-4 w-1/3 rounded bg-[#efedeb]" />
            <div className="h-4 w-full rounded bg-[#efedeb]" />
          </div>
          <div className="col-span-2 flex gap-2 sm:col-span-1 sm:flex-col">
            <div className="h-11 flex-1 rounded bg-[#efedeb]" />
            <div className="h-11 flex-1 rounded bg-[#efedeb]" />
          </div>
        </li>
      ))}
      <li className="sr-only">Cargando recursos…</li>
    </ul>
  );
}

export default function DirectoryExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchParamsString = searchParams.toString();
  const directoryState = useMemo(
    () => readDirectoryState(new URLSearchParams(searchParamsString)),
    [searchParamsString],
  );
  const { type, query, page, ordering, filters } = directoryState;
  const pageInputRef = useRef(null);
  const [retryCount, setRetryCount] = useState(0);
  const [catalogRetryCount, setCatalogRetryCount] = useState(0);
  const [catalogState, setCatalogState] = useState({
    key: -1,
    catalogs: emptyCatalogs,
    error: "",
  });
  const requestKey = JSON.stringify({ ...directoryState, retryCount });
  const [resultState, setResultState] = useState({
    key: "",
    resources: [],
    pagination: emptyPagination,
    error: "",
  });
  const resultIsCurrent = resultState.key === requestKey;
  const resources = resultIsCurrent ? resultState.resources : [];
  const pagination = resultIsCurrent ? resultState.pagination : emptyPagination;
  const loading = !resultIsCurrent;
  const error = resultIsCurrent ? resultState.error : "";
  const catalogsLoading = catalogState.key !== catalogRetryCount;
  const catalogs = catalogsLoading ? emptyCatalogs : catalogState.catalogs;
  const catalogsError = catalogsLoading ? "" : catalogState.error;
  const fetchPage = type === "database" ? getDatabasesPage : getJournalsPage;
  const activeChips = getActiveChips(directoryState, catalogs);
  const hasActiveCriteria = activeChips.length > 0;
  const sortOptions = directoryOrdering[type];

  useEffect(() => {
    let isCurrentRequest = true;

    getDirectoryCatalogs()
      .then((result) => {
        if (isCurrentRequest) {
          setCatalogState({ key: catalogRetryCount, catalogs: result, error: "" });
        }
      })
      .catch((requestError) => {
        if (isCurrentRequest) {
          setCatalogState({
            key: catalogRetryCount,
            catalogs: emptyCatalogs,
            error: requestError.message || "Error al cargar los catálogos públicos.",
          });
        }
      });

    return () => {
      isCurrentRequest = false;
    };
  }, [catalogRetryCount]);

  useEffect(() => {
    const controller = new AbortController();

    fetchPage({
      page,
      page_size: pageSize,
      search: query,
      ordering,
      ...filters,
    }, { signal: controller.signal })
      .then((result) => {
        if (controller.signal.aborted) return;
        setResultState({
          key: requestKey,
          resources: result.results,
          pagination: result,
          error: "",
        });
      })
      .catch((requestError) => {
        if (controller.signal.aborted) return;
        if (isMissingPage(requestError, page)) {
          const nextParams = createDirectorySearchParams({
            ...directoryState,
            page: 1,
          });
          router.replace(`${pathname}?${nextParams.toString()}`, { scroll: false });
          return;
        }
        setResultState({
          key: requestKey,
          resources: [],
          pagination: emptyPagination,
          error: requestError.message || "No se pudieron cargar los recursos.",
        });
      });

    return () => controller.abort();
  }, [directoryState, fetchPage, filters, ordering, page, pathname, query, requestKey, router]);

  function navigate(nextState, method = "push") {
    const params = createDirectorySearchParams({
      ...directoryState,
      ...nextState,
    });
    const href = `${pathname}?${params.toString()}`;
    if (href === `${pathname}?${searchParamsString}`) {
      setRetryCount((current) => current + 1);
      return;
    }
    router[method](href, { scroll: false });
  }

  function submitSearch(event) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    navigate({ query: String(formData.get("search") ?? "").trim(), page: 1 });
  }

  function changeType(nextType) {
    if (nextType === type) return;
    navigate({
      type: nextType,
      filters: {},
      page: 1,
      ordering: defaultDirectoryOrdering(nextType),
    });
  }

  function updateFilter(key, value) {
    const nextFilters = { ...filters };
    if (value) nextFilters[key] = value;
    else delete nextFilters[key];
    navigate({ filters: nextFilters, page: 1 });
  }

  function clearFilters() {
    navigate({ filters: {}, page: 1 });
  }

  function clearAll() {
    navigate({
      query: "",
      filters: {},
      ordering: defaultDirectoryOrdering(type),
      page: 1,
    });
  }

  function changeOrdering(nextOrdering) {
    navigate({ ordering: nextOrdering, page: 1 });
  }

  function changePage(nextPage) {
    const safePage = clampPage(nextPage, Math.max(1, pagination.total_pages));
    navigate({ page: safePage });
  }

  function submitPageNumber() {
    const inputValue = pageInputRef.current?.value ?? "";
    const result = sanitizePageValue(inputValue, Math.max(1, pagination.total_pages));
    if (!result.valid) {
      if (pageInputRef.current) {
        pageInputRef.current.value = String(clampPage(page, Math.max(1, pagination.total_pages)));
      }
      return;
    }
    changePage(result.page);
  }

  function removeChip(key) {
    if (key === "q") {
      navigate({ query: "", page: 1 });
      return;
    }
    const nextFilters = { ...filters };
    delete nextFilters[key];
    navigate({ filters: nextFilters, page: 1 });
  }

  return (
    <>
      <section className="border-b border-[#e2dcd7] bg-[#efedeb]">
        <div className="mx-auto max-w-7xl px-5 py-5 sm:px-8 sm:py-7">
          <p className="text-sm font-bold uppercase tracking-[0.12em] text-[#7f1218]">Biblioteca / Recursos</p>
          <h1 className="mt-1 text-3xl font-bold leading-tight text-[#1f1a1a] sm:text-4xl">Directorio de recursos</h1>
          <p className="mt-1 max-w-3xl text-sm leading-6 text-[#5c5252]">
            Explora bases de datos académicas y revistas disponibles para la comunidad universitaria.
          </p>
          <form className="mt-4 flex flex-col gap-2 sm:flex-row" onSubmit={submitSearch}>
            <SearchBar defaultValue={query} key={`${type}-${query}`} type={type} />
            <button
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-md bg-[#a3141c] px-6 text-sm font-semibold text-white transition hover:bg-[#8a1018] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c] disabled:opacity-60"
              disabled={loading}
              type="submit"
            >
              Buscar
            </button>
          </form>
          <div className="mt-4 flex border-b border-[#d8d0ca]" role="tablist" aria-label="Tipo de recurso">
            {[
              ["database", "Bases de datos"],
              ["journal", "Revistas"],
            ].map(([tabType, label]) => (
              <button
                aria-selected={type === tabType}
                className={`relative min-h-11 px-4 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c] sm:px-5 ${
                  type === tabType
                    ? "text-[#7f1218] after:absolute after:inset-x-0 after:bottom-[-1px] after:h-[3px] after:bg-[#a3141c]"
                    : "text-[#5c5252] hover:text-[#1f1a1a]"
                }`}
                key={tabType}
                onClick={() => changeType(tabType)}
                role="tab"
                type="button"
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </section>

      <section className="mx-auto w-full max-w-7xl flex-1 px-5 pb-12 sm:px-8">
        <div className="grid gap-6 py-5 lg:grid-cols-[260px_minmax(0,1fr)] lg:gap-8">
          <Filters
            variant="desktop"
            onChange={updateFilter}
            onClear={clearFilters}
            onRetry={() => setCatalogRetryCount((current) => current + 1)}
            options={catalogs}
            optionsError={catalogsError}
            optionsLoading={catalogsLoading}
            type={type}
            values={filters}
          />

          <main className="min-w-0" aria-label={type === "journal" ? "Revistas" : "Bases de datos"}>
            <div className="flex flex-col gap-4 border-b border-[#e2dcd7] pb-4 sm:flex-row sm:items-center sm:justify-between">
              <p aria-live="polite" className="text-sm font-semibold text-[#1f1a1a]">
                {loading
                  ? "Cargando recursos…"
                  : `${pagination.total_items} ${pagination.total_items === 1 ? "recurso" : "recursos"}`}
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <Filters
                  variant="mobile"
                  onChange={updateFilter}
                  onClear={clearFilters}
                  onRetry={() => setCatalogRetryCount((current) => current + 1)}
                  options={catalogs}
                  optionsError={catalogsError}
                  optionsLoading={catalogsLoading}
                  type={type}
                  values={filters}
                />
                <label className="flex min-h-11 items-center gap-2 text-sm font-semibold text-[#5c5252]">
                  Ordenar por
                  <select
                    className="min-h-11 rounded-md border border-[#e2dcd7] bg-white px-3 text-sm text-[#1f1a1a] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                    onChange={(event) => changeOrdering(event.target.value)}
                    value={ordering}
                  >
                    {sortOptions.map((option) => (
                      <option key={option.value} value={option.value}>{option.label}</option>
                    ))}
                  </select>
                </label>
              </div>
            </div>

            {activeChips.length > 0 && (
              <div aria-label="Criterios activos" className="flex flex-wrap items-center gap-2 border-b border-[#e2dcd7] py-3">
                {activeChips.map((chip) => (
                  <span className="inline-flex min-h-9 items-center gap-1 rounded-full border border-[#e2dcd7] bg-white pl-3 pr-1 text-sm text-[#3d3330]" key={chip.key}>
                    {chip.label}
                    <button
                      aria-label={`Quitar ${chip.label}`}
                      className="grid h-8 w-8 place-items-center rounded-full text-[#5c5252] hover:bg-[#f4e9e9] hover:text-[#7f1218] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#a3141c]"
                      onClick={() => removeChip(chip.key)}
                      type="button"
                    >
                      <X aria-hidden="true" className="h-4 w-4" />
                    </button>
                  </span>
                ))}
                <button
                  className="min-h-9 px-2 text-sm font-semibold text-[#7f1218] underline underline-offset-2 hover:text-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                  onClick={clearAll}
                  type="button"
                >
                  Limpiar todo
                </button>
              </div>
            )}

            {loading ? (
              <ResultSkeleton type={type} />
            ) : error ? (
              <div aria-live="polite" className="mt-5 rounded-md border border-[#e3b9b8] bg-[#fff7f6] px-5 py-8 text-center" role="alert">
                <p className="text-xl font-bold text-[#7f1218]">No se pudo cargar el directorio</p>
                <p className="mt-2 text-sm leading-6 text-[#5c5252]">{error}</p>
                <button
                  className="mt-4 inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-[#a3141c] px-5 text-sm font-semibold text-white hover:bg-[#8a1018] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                  onClick={() => setRetryCount((current) => current + 1)}
                  type="button"
                >
                  <RotateCw aria-hidden="true" className="h-4 w-4" />
                  Reintentar
                </button>
              </div>
            ) : resources.length > 0 ? (
              type === "database" ? (
                <DatabaseGallery key={requestKey} resources={resources} />
              ) : (
                <ul className="divide-y divide-[#e2dcd7]">
                  {resources.map((resource) => (
                    <li key={`${type}-${resource.id}`}>
                      <ResourceCard resource={resource} type={type} />
                    </li>
                  ))}
                </ul>
              )
            ) : (
              <div className="mt-5 rounded-md border border-dashed border-[#e2dcd7] px-5 py-10 text-center">
                <p className="text-xl font-bold text-[#1f1a1a]">No encontramos resultados</p>
                <p className="mt-2 text-sm leading-6 text-[#5c5252]">
                  Prueba con otros términos o criterios de búsqueda.
                </p>
                {hasActiveCriteria && (
                  <button
                    className="mt-4 min-h-11 rounded-md border border-[#c9a45c] bg-white px-5 text-sm font-semibold text-[#7f1218] hover:bg-[#faf7f4] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                    onClick={clearAll}
                    type="button"
                  >
                    Limpiar todo
                  </button>
                )}
              </div>
            )}

            {!loading && !error && pagination.total_items > 0 && (
              <nav aria-label="Paginación" className="mt-5 flex flex-wrap items-center justify-center gap-3">
                <button
                  aria-label="Página anterior"
                  className="inline-flex min-h-11 items-center gap-2 rounded-md border border-[#e2dcd7] bg-white px-4 text-sm font-semibold text-[#5c5252] hover:border-[#c9a45c] hover:text-[#7f1218] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c] disabled:cursor-not-allowed disabled:opacity-40"
                  disabled={!pagination.previous || loading}
                  onClick={() => changePage(pagination.current_page - 1)}
                  type="button"
                >
                  <ChevronLeft aria-hidden="true" className="h-4 w-4" />
                  Anterior
                </button>
                <label className="flex items-center gap-2 text-sm text-[#5c5252]">
                  <span>Página</span>
                  <input
                    aria-label="Número de página"
                    className="h-11 w-16 rounded-md border border-[#e2dcd7] bg-white px-2 text-center text-sm font-semibold text-[#1f1a1a] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                    defaultValue={page}
                    key={page}
                    max={pagination.total_pages}
                    min={1}
                    ref={pageInputRef}
                    onBlur={() => {
                      if (pageInputRef.current) {
                        pageInputRef.current.value = String(clampPage(pageInputRef.current.value, pagination.total_pages));
                      }
                    }}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") {
                        event.preventDefault();
                        submitPageNumber();
                      }
                    }}
                    type="number"
                  />
                  <span>de {pagination.total_pages}</span>
                </label>
                <button
                  aria-label="Página siguiente"
                  className="inline-flex min-h-11 items-center gap-2 rounded-md border border-[#e2dcd7] bg-white px-4 text-sm font-semibold text-[#5c5252] hover:border-[#c9a45c] hover:text-[#7f1218] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c] disabled:cursor-not-allowed disabled:opacity-40"
                  disabled={!pagination.next || loading}
                  onClick={() => changePage(pagination.current_page + 1)}
                  type="button"
                >
                  Siguiente
                  <ChevronRight aria-hidden="true" className="h-4 w-4" />
                </button>
              </nav>
            )}
          </main>
        </div>
      </section>
    </>
  );
}
