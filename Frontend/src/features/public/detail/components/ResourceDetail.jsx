import Link from "next/link";
import CompactItems from "@/features/public/directory/components/CompactItems";
import ResourceThumb from "@/features/public/components/ResourceThumb";
import { getSafeUrl } from "@/shared/utils/getSafeUrl";

const detailTitleClass = "text-2xl font-bold text-[#1f1a1a]";
const detailTextClass = "text-sm leading-7 text-[#5c5252]";

function ResourceLink({ label, url }) {
  return (
    <li className="py-3">
      <span className="block text-sm text-[#5c5252]">{label}</span>
      <a
        className="mt-1 block max-w-full break-all text-sm font-medium text-[#7f1218] underline decoration-[#c9a45c] underline-offset-2 hover:text-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
        href={url}
        rel="noopener noreferrer"
        target="_blank"
      >
        {url}
      </a>
    </li>
  );
}

function DetailItem({ label, children }) {
  if (!children) return null;

  return (
    <div className="border-b border-[#e7dfd9] py-4 sm:grid sm:grid-cols-[190px_1fr] sm:gap-5">
      <dt className="text-sm font-semibold text-[#5c5252]">{label}</dt>
      <dd className="mt-1 text-sm leading-6 text-[#1f1a1a] sm:mt-0">{children}</dd>
    </div>
  );
}

function ResourceNames({ items, label }) {
  if (!items?.length) return null;

  return (
    <CompactItems
      className="gap-1.5"
      items={items}
      itemClassName="inline-flex min-h-8 items-center rounded-full border border-[#e7dfd9] bg-white px-3 text-sm text-[#3d3330]"
      label={label}
    />
  );
}

export default function ResourceDetail({ resource, type, includedDatabases = [] }) {
  const isDatabase = type === "database";
  const officialUrl = isDatabase ? getSafeUrl(resource.public_url) : null;
  const countries = resource.countries ?? [];
  const languages = resource.languages ?? [];
  const materialTypes = resource.material_types ?? [];
  const licenses = resource.licenses ?? [];
  const knowledgeAreas = resource.knowledge_areas ?? [];
  const identifiers = resource.identifiers ?? [];
  const databaseLinks = officialUrl
    ? [{ link_type: "Sitio oficial", url: officialUrl }]
    : [];
  const journalPlatformLinks = (resource.platforms ?? [])
    .map((platform) => ({
      ...platform,
      journalUrl: getSafeUrl(platform.journal_url),
    }))
    .filter((platform) => platform.journalUrl);
  const availableDatabases = includedDatabases.length ? includedDatabases : resource.platforms ?? [];
  const coveragePeriod = [resource.start_period, resource.finish_period].filter(Boolean).join(" – ");
  const institutionAndCountry = [resource.institution, resource.country].filter(Boolean).join(" · ");

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-5 py-8 sm:px-8 sm:py-12">
      <nav aria-label="Ruta de navegación" className="text-sm text-[#5c5252]">
        <Link className="hover:text-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]" href="/directorio">Directorio</Link>
        <span className="mx-2">/</span>
        {isDatabase ? "Bases de datos" : "Revistas"}
        <span className="mx-2">/</span>
        <span className="text-[#1f1a1a]">{resource.name}</span>
      </nav>

      <header className="mt-6 grid gap-6 border-b border-[#e7dfd9] pb-7 sm:grid-cols-[1fr_auto] sm:items-end sm:pb-9">
        <div className="flex flex-col items-start gap-4 sm:flex-row sm:gap-6">
          {isDatabase ? (
            <ResourceThumb
              className="h-20 w-20 sm:h-24 sm:w-24"
              fallback="BD"
              imageClassName="h-20 w-20 shrink-0 rounded-md border border-[#e7dfd9] bg-white p-2 sm:h-24 sm:w-24"
              name={resource.name}
              src={resource.url_image}
            />
          ) : (
            <ResourceThumb
              fallback="R"
              name={resource.name}
              src={resource.url_image}
              thumbnailSrc={resource.url_image_thumbnail}
              variant="cover"
            />
          )}
          <div>
            <p className="text-sm font-bold uppercase tracking-[0.12em] text-[#7f1218]">
              {isDatabase ? "Base de datos" : "Revista académica"}
            </p>
            <h1 className="mt-2 max-w-4xl text-3xl font-bold leading-tight text-[#1f1a1a] sm:text-4xl">
              {resource.name}
            </h1>
            {institutionAndCountry && <p className="mt-2 text-sm text-[#5c5252]">{institutionAndCountry}</p>}
          </div>
        </div>
        {officialUrl && (
          <a
            className="inline-flex min-h-11 items-center justify-center gap-3 rounded-md bg-[#a3141c] px-6 text-sm font-semibold text-white transition hover:bg-[#8a1018] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
            href={officialUrl}
            rel="noopener noreferrer"
            target="_blank"
          >
            Abrir sitio oficial
          </a>
        )}
      </header>

      <div className="grid gap-8 py-7 lg:grid-cols-[minmax(0,1fr)_300px] lg:gap-14 lg:py-9">
        <div>
          {resource.description?.trim() && (
            <section>
              <h2 className={detailTitleClass}>Descripción</h2>
              <p className={`mt-3 max-w-3xl ${detailTextClass}`}>{resource.description}</p>
            </section>
          )}

          <section className={resource.description?.trim() ? "mt-8" : ""}>
            <h2 className={detailTitleClass}>Datos del recurso</h2>
            <dl className="mt-2">
              {isDatabase ? (
                <>
                  {countries.length > 0 && <DetailItem label="Cobertura geográfica"><ResourceNames items={countries} label="países" /></DetailItem>}
                  {languages.length > 0 && <DetailItem label="Idiomas"><ResourceNames items={languages} label="idiomas" /></DetailItem>}
                  <DetailItem label="Período de cobertura">{coveragePeriod}</DetailItem>
                  {materialTypes.length > 0 && <DetailItem label="Tipos de material"><ResourceNames items={materialTypes} label="tipos de material" /></DetailItem>}
                </>
              ) : (
                <>
                  {countries.length > 0 && <DetailItem label="Países"><ResourceNames items={countries} label="países" /></DetailItem>}
                  {languages.length > 0 && <DetailItem label="Idiomas"><ResourceNames items={languages} label="idiomas" /></DetailItem>}
                  <DetailItem label="Fecha de publicación">{resource.publication_date}</DetailItem>
                  {materialTypes.length > 0 && <DetailItem label="Tipos de material"><ResourceNames items={materialTypes} label="tipos de material" /></DetailItem>}
                  {licenses.length > 0 && <DetailItem label="Licencias"><ResourceNames items={licenses} label="licencias" /></DetailItem>}
                </>
              )}
            </dl>
          </section>

          {identifiers.length > 0 && (
            <section className="mt-8">
              <h2 className={detailTitleClass}>Identificadores</h2>
              <dl className="mt-2 divide-y divide-[#e7dfd9]">
                {identifiers.map((identifier) => (
                  <div className="py-3" key={`${identifier.identifier_type}-${identifier.identifier_value}`}>
                    <dt className="text-sm text-[#5c5252]">{identifier.identifier_type}</dt>
                    <dd className="mt-1 text-sm font-medium text-[#1f1a1a]">{identifier.identifier_value}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}

          {(databaseLinks.length > 0 || journalPlatformLinks.length > 0) && (
            <section className="mt-8">
              <h2 className={detailTitleClass}>Enlaces</h2>
              <ul className="mt-2 divide-y divide-[#e7dfd9]">
                {isDatabase
                  ? databaseLinks.map((link) => (
                    <ResourceLink key={`${link.link_type}-${link.url}`} label={link.link_type} url={link.url} />
                  ))
                  : journalPlatformLinks.map((platform) => (
                    <ResourceLink key={platform.id} label={platform.name} url={platform.journalUrl} />
                  ))}
              </ul>
            </section>
          )}
        </div>

        <aside className="space-y-7">
          {knowledgeAreas.length > 0 && (
            <section className="border-t-2 border-[#a3141c] pt-4">
              <h2 className="text-xl font-bold text-[#1f1a1a]">Áreas temáticas</h2>
              <div className="mt-3">
                <ResourceNames items={knowledgeAreas} label="áreas temáticas" />
              </div>
            </section>
          )}

          {!isDatabase && (
            <section className="border-t-2 border-[#a3141c] pt-4">
              <h2 className="text-xl font-bold text-[#1f1a1a]">Disponible en</h2>
              {availableDatabases.length > 0 ? (
                <ul className="mt-3 space-y-3">
                  {availableDatabases.map((database) => (
                    <li key={database.id}>
                      <Link
                        className="text-sm font-semibold text-[#7f1218] underline decoration-[#c9a45c] underline-offset-2 hover:text-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                        href={`/bases-de-datos/${database.id}`}
                      >
                        {database.name}
                      </Link>
                      {database.has_full_text === true && <span className="mt-1 block text-sm text-[#5c5252]">Texto completo</span>}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-sm leading-6 text-[#5c5252]">
                  Por el momento no hay plataformas disponibles para consultar esta revista.
                </p>
              )}
            </section>
          )}
        </aside>
      </div>
    </main>
  );
}
