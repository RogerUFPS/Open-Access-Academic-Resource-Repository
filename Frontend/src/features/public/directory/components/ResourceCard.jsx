"use client";

import Link from "next/link";
import { useState } from "react";
import { ExternalLink } from "lucide-react";
import CompactItems from "@/features/public/directory/components/CompactItems";
import ResourceThumb from "@/features/public/components/ResourceThumb";
import { getSafeUrl } from "@/shared/utils/getSafeUrl";

function namedItems(items) {
  return (items ?? []).filter((item) => item?.name);
}

function InfoLine({ label, children }) {
  if (!children) return null;

  return (
    <div className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-1 text-sm leading-6 text-[#1f1a1a]">
      <span className="font-semibold text-[#5c5252]">{label}:</span>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

function Tag({ children }) {
  return (
    <span className="inline-flex min-h-8 items-center rounded-full border border-[#e7dfd9] bg-[#faf7f4] px-3 text-sm text-[#3d3330]">
      {children}
    </span>
  );
}

function ResourceActions({ resource, type, journalLinks, selectedPlatformId, onSelectPlatform }) {
  const isDatabase = type === "database";
  const detailPath = isDatabase ? `/bases-de-datos/${resource.id}` : `/revistas/${resource.id}`;
  const publicUrl = isDatabase ? getSafeUrl(resource.public_url) : null;
  const selectedJournalLink = journalLinks.find((platform) => String(platform.id) === selectedPlatformId)
    ?? journalLinks[0];

  return (
    <div className="flex flex-wrap gap-2 sm:w-40 sm:flex-col">
      <Link
        className="inline-flex min-h-11 items-center justify-center rounded-md bg-[#a3141c] px-4 text-sm font-semibold text-white transition hover:bg-[#8a1018] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
        href={detailPath}
      >
        Ver ficha
      </Link>
      {publicUrl && (
        <a
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-[#c9a45c] bg-white px-4 text-sm font-semibold text-[#7f1218] transition hover:bg-[#faf7f4] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
          href={publicUrl}
          rel="noopener noreferrer"
          target="_blank"
        >
          Abrir sitio
          <ExternalLink aria-hidden="true" className="h-4 w-4" />
        </a>
      )}
      {!isDatabase && journalLinks.length === 1 && (
        <a
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-[#c9a45c] bg-white px-4 text-sm font-semibold text-[#7f1218] transition hover:bg-[#faf7f4] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
          href={journalLinks[0].journalUrl}
          rel="noopener noreferrer"
          target="_blank"
        >
          Ir a la revista
          <ExternalLink aria-hidden="true" className="h-4 w-4" />
        </a>
      )}
      {!isDatabase && journalLinks.length > 1 && (
        <>
          <label className="grid gap-1 text-sm font-semibold text-[#5c5252]">
            Elegir plataforma
            <select
              className="min-h-11 min-w-0 rounded-md border border-[#e2dcd7] bg-white px-2 text-sm text-[#1f1a1a] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
              onChange={(event) => onSelectPlatform(event.target.value)}
              value={selectedJournalLink?.id ?? ""}
            >
              {journalLinks.map((platform) => (
                <option key={platform.id} value={platform.id}>{platform.name}</option>
              ))}
            </select>
          </label>
          {selectedJournalLink && (
            <a
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-[#c9a45c] bg-white px-4 text-sm font-semibold text-[#7f1218] transition hover:bg-[#faf7f4] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
              href={selectedJournalLink.journalUrl}
              rel="noopener noreferrer"
              target="_blank"
            >
              Ir a la revista
              <ExternalLink aria-hidden="true" className="h-4 w-4" />
            </a>
          )}
        </>
      )}
    </div>
  );
}

export default function ResourceCard({ resource, type }) {
  const isDatabase = type === "database";
  const detailPath = isDatabase ? `/bases-de-datos/${resource.id}` : `/revistas/${resource.id}`;
  const journalPlatforms = isDatabase ? [] : namedItems(resource.platforms);
  const safeJournalPlatforms = journalPlatforms
    .map((platform) => ({ ...platform, journalUrl: getSafeUrl(platform.journal_url) }))
    .filter((platform) => platform.journalUrl);
  const [selectedPlatformId, setSelectedPlatformId] = useState(String(safeJournalPlatforms[0]?.id ?? ""));
  const languages = namedItems(resource.languages);
  const countries = namedItems(resource.countries);
  const materialTypes = namedItems(resource.material_types);
  const knowledgeAreas = namedItems(resource.knowledge_areas);
  const licenses = namedItems(resource.licenses);
  const title = resource.name ?? resource.title;
  const institution = resource.institution ?? resource.editorial_name;

  const cardGridClass = isDatabase
    ? "grid gap-x-4 gap-y-4 border-b border-[#e2dcd7] px-2 py-5 sm:grid-cols-[56px_minmax(0,1fr)_auto] sm:items-start sm:px-3"
    : "grid grid-cols-[90px_minmax(0,1fr)] items-start gap-x-4 gap-y-4 border-b border-[#e2dcd7] px-2 py-5 sm:grid-cols-[130px_minmax(0,1fr)_auto] sm:px-3";

  return (
    <article className={cardGridClass}>
      {isDatabase ? (
        <ResourceThumb
          className="h-12 w-12"
          fallback="BD"
          imageClassName="h-12 w-12 rounded-md border border-[#e7dfd9] bg-white p-1"
          loading="lazy"
          name={title}
          thumbnailSrc={resource.url_image_thumbnail}
          src={resource.url_image}
        />
      ) : (
        <ResourceThumb
          fallback="R"
          loading="lazy"
          name={title}
          thumbnailSrc={resource.url_image_thumbnail}
          src={resource.url_image}
          variant="cover"
        />
      )}

      <div className="min-w-0">
        <h2 className="text-lg font-bold leading-6 text-[#1f1a1a] sm:text-xl">
          <Link className="underline decoration-transparent underline-offset-4 hover:text-[#7f1218] hover:decoration-[#c9a45c] focus-visible:rounded-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]" href={detailPath}>
            {title}
          </Link>
        </h2>
        {institution && <p className="mt-1 text-sm leading-6 text-[#5c5252]">{institution}</p>}

        <div className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2">
          {isDatabase ? (
            <>
              {materialTypes.length > 0 && (
                <InfoLine label="Tipo de material">
                  <CompactItems items={materialTypes} label="tipos de material" renderItem={(item) => <Tag>{item.name}</Tag>} />
                </InfoLine>
              )}
              {languages.length > 0 && (
                <InfoLine label="Idiomas">
                  <CompactItems items={languages} label="idiomas" renderItem={(item) => <Tag>{item.name}</Tag>} />
                </InfoLine>
              )}
              {countries.length > 0 && (
                <InfoLine label="Cobertura geográfica">
                  <CompactItems items={countries} label="países" renderItem={(item) => <Tag>{item.name}</Tag>} />
                </InfoLine>
              )}
              {typeof resource.requires_registration === "boolean" && (
                <InfoLine label="Acceso">
                  {resource.requires_registration ? "Requiere registro" : "Sin registro"}
                </InfoLine>
              )}
            </>
          ) : (
            <>
              {resource.issn && <InfoLine label="ISSN">{resource.issn}</InfoLine>}
              {countries.length > 0 && (
                <InfoLine label="Países">
                  <CompactItems items={countries} label="países" renderItem={(item) => <Tag>{item.name}</Tag>} />
                </InfoLine>
              )}
              {languages.length > 0 && (
                <InfoLine label="Idiomas">
                  <CompactItems items={languages} label="idiomas" renderItem={(item) => <Tag>{item.name}</Tag>} />
                </InfoLine>
              )}
              {licenses.length > 0 && (
                <InfoLine label="Licencias">
                  <CompactItems items={licenses} label="licencias" renderItem={(item) => <Tag>{item.name}</Tag>} />
                </InfoLine>
              )}
              {typeof resource.has_apc === "boolean" && (
                <InfoLine label="Cargo por artículo">{resource.has_apc ? "Con APC" : "Sin APC"}</InfoLine>
              )}
            </>
          )}
        </div>

        {knowledgeAreas.length > 0 && (
          <div className="mt-3">
            <p className="mb-1 text-sm font-semibold text-[#5c5252]">Áreas temáticas</p>
            <CompactItems
              className="gap-1.5"
              items={knowledgeAreas}
              label="áreas temáticas"
              renderItem={(area) => (
                <span className="inline-flex min-h-8 items-center rounded-full bg-[#f4e9e9] px-3 text-sm text-[#7f1218]">
                  {area.name}
                </span>
              )}
            />
          </div>
        )}

        {!isDatabase && journalPlatforms.length > 0 && (
          <div className="mt-3">
            <p className="mb-1 text-sm font-semibold text-[#5c5252]">Disponible en</p>
            <CompactItems
              className="gap-1.5"
              items={journalPlatforms}
              label="plataformas disponibles"
              renderItem={(platform) => (
                <span className="inline-flex min-h-8 flex-wrap items-center gap-x-2 rounded-full border border-[#e7dfd9] bg-white px-3 text-sm text-[#3d3330]">
                  <Link
                    className="font-semibold text-[#7f1218] underline decoration-[#c9a45c] underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                    href={`/bases-de-datos/${platform.id}`}
                  >
                    {platform.name}
                  </Link>
                  {platform.has_full_text === true && <span>Texto completo</span>}
                </span>
              )}
            />
          </div>
        )}
      </div>

      <div className="col-span-2 sm:col-span-1">
        <ResourceActions
          journalLinks={safeJournalPlatforms}
          onSelectPlatform={setSelectedPlatformId}
          resource={resource}
          selectedPlatformId={selectedPlatformId}
          type={type}
        />
      </div>
    </article>
  );
}
