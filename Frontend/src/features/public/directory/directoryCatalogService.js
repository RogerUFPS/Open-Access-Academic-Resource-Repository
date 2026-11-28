import { getAll as getAllPlatforms } from "@/shared/services/databaseService";
import { fetchPublicApi, readPage } from "@/shared/services/publicApi";
import { formatResourceName } from "@/shared/utils/formatText";

const catalogEndpoints = {
  knowledgeAreas: "/api/catalog/knowledge-areas/",
  languages: "/api/catalog/languages/",
  countries: "/api/catalog/countries/",
  materialTypes: "/api/catalog/material-types/",
  academicPrograms: "/api/catalog/academic-programs/",
};
const catalogPageSize = 10;

async function getAllCatalogItems(endpoint) {
  const items = [];
  let page = 1;

  while (true) {
    const response = await fetchPublicApi(endpoint, { page, page_size: catalogPageSize });
    const pageData = readPage(response);
    items.push(...pageData.results);

    if (pageData.next) {
      const nextPage = Number(new URL(pageData.next, "http://localhost").searchParams.get("page"));
      if (!Number.isInteger(nextPage) || nextPage <= page) {
        throw new Error(`La paginación del catálogo ${endpoint} devolvió un enlace siguiente inválido.`);
      }
      page = nextPage;
      continue;
    }

    if (page < pageData.total_pages) {
      page += 1;
      continue;
    }

    break;
  }

  return items.map(({ id, name }) => ({ id, name: formatResourceName(name) }));
}

export async function getDirectoryCatalogs() {
  const [
    knowledgeAreas,
    languages,
    countries,
    materialTypes,
    academicPrograms,
    platforms,
  ] = await Promise.all([
    getAllCatalogItems(catalogEndpoints.knowledgeAreas),
    getAllCatalogItems(catalogEndpoints.languages),
    getAllCatalogItems(catalogEndpoints.countries),
    getAllCatalogItems(catalogEndpoints.materialTypes),
    getAllCatalogItems(catalogEndpoints.academicPrograms),
    getAllPlatforms(),
  ]);

  return {
    knowledge_areas: knowledgeAreas,
    languages,
    countries,
    material_types: materialTypes,
    academic_programs: academicPrograms,
    platforms: platforms.map(({ id, name }) => ({ id, name })),
  };
}
