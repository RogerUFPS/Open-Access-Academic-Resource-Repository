export const commonDirectoryFilters = [
  { key: "knowledge_area", label: "Área temática", source: "knowledge_areas" },
  { key: "language", label: "Idioma", source: "languages" },
  { key: "country", label: "País", source: "countries" },
  { key: "material_type", label: "Tipo de material", source: "material_types" },
  { key: "academic_program", label: "Programa académico", source: "academic_programs" },
];

export const directoryFilters = {
  database: [
    ...commonDirectoryFilters,
    {
      key: "requires_registration",
      label: "Registro",
      options: [
        { value: "true", label: "Requiere registro" },
        { value: "false", label: "Sin registro" },
      ],
    },
  ],
  journal: [
    ...commonDirectoryFilters,
    { key: "platform", label: "Plataforma", source: "platforms" },
    {
      key: "has_apc",
      label: "Cargo por artículo",
      options: [
        { value: "true", label: "Con APC" },
        { value: "false", label: "Sin APC" },
      ],
    },
  ],
};

export const directoryOrdering = {
  database: [
    { value: "name", label: "Nombre (A–Z)" },
    { value: "-start_period", label: "Fecha de inicio (más reciente)" },
  ],
  journal: [
    { value: "title", label: "Título (A–Z)" },
    { value: "-publication_date", label: "Fecha de publicación (más reciente)" },
  ],
};

export function defaultDirectoryOrdering(type) {
  return type === "journal" ? "title" : "name";
}

export function readDirectoryState(params) {
  const type = params.get("tipo") === "revistas" ? "journal" : "database";
  const validFilters = new Set(directoryFilters[type].map(({ key }) => key));
  const filters = {};

  for (const key of validFilters) {
    const value = params.get(key);
    if (value) filters[key] = value;
  }

  const requestedOrdering = params.get("ordering");
  const ordering = directoryOrdering[type].some(({ value }) => value === requestedOrdering)
    ? requestedOrdering
    : defaultDirectoryOrdering(type);
  const parsedPage = Number.parseInt(params.get("page") ?? "1", 10);

  return {
    type,
    query: params.get("q") ?? "",
    page: Number.isInteger(parsedPage) && parsedPage > 0 ? parsedPage : 1,
    ordering,
    filters,
  };
}

export function createDirectorySearchParams({ type, query, page, ordering, filters }) {
  const params = new URLSearchParams();
  params.set("tipo", type === "journal" ? "revistas" : "bases");
  params.set("page", String(Number.isInteger(page) && page > 0 ? page : 1));
  params.set("ordering", ordering);

  const trimmedQuery = query.trim();
  if (trimmedQuery) params.set("q", trimmedQuery);

  const validFilters = new Set(directoryFilters[type].map(({ key }) => key));
  for (const [key, value] of Object.entries(filters)) {
    if (validFilters.has(key) && value !== undefined && value !== null && value !== "") {
      params.set(key, String(value));
    }
  }

  return params;
}
