"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ChevronDown, ExternalLink, X } from "lucide-react";
import CompactItems from "@/features/public/directory/components/CompactItems";
import { getSafeUrl } from "@/shared/utils/getSafeUrl";

const MAX_RASTER_UPSCALE = 1.5;
const DEFAULT_PANEL_MAX_HEIGHT = 384;

function getImageUrl(url) {
  if (!url || typeof url !== "string") return "";

  const trimmedUrl = url.trim();
  if (!trimmedUrl) return "";
  if (/^(https?:)?\/\//i.test(trimmedUrl)) {
    return trimmedUrl.startsWith("//") ? `https:${trimmedUrl}` : trimmedUrl;
  }

  const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "");
  if (apiBaseUrl && trimmedUrl.startsWith("/")) {
    return `${apiBaseUrl}${trimmedUrl}`;
  }
  return trimmedUrl.startsWith("/") ? trimmedUrl : "";
}

function isSvgUrl(url) {
  return /\.svg($|[?#])/i.test(url);
}

function getInitials(name) {
  if (!name || typeof name !== "string") return "BD";
  const words = name
    .trim()
    .split(/\s+/)
    .map((word) => word.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, ""))
    .filter(Boolean);

  if (words.length === 0) return "BD";
  if (words.length === 1) {
    return words[0].slice(0, 2).toLocaleUpperCase("es");
  }
  return `${words[0][0]}${words[1][0]}`.toLocaleUpperCase("es");
}

function namedItems(items) {
  return (items ?? []).filter((item) => item?.name);
}

function PanelField({ label, children }) {
  if (!children) return null;

  return (
    <div className="space-y-1">
      <dt className="text-xs font-semibold uppercase tracking-[0.04em] text-[#5c5252]">{label}</dt>
      <dd className="text-sm leading-5 text-[#1f1a1a]">{children}</dd>
    </div>
  );
}

function Tag({ children, variant = "neutral" }) {
  const styles = variant === "area"
    ? "bg-[#f4e9e9] text-[#7f1218]"
    : "border border-[#e7dfd9] bg-[#faf7f4] text-[#3d3330]";

  return (
    <span className={`inline-flex max-w-full items-center rounded-full px-2.5 py-0.5 text-xs font-medium leading-5 break-words ${styles}`}>
      {children}
    </span>
  );
}

function DatabaseLogo({ name, urlImage, urlImageThumbnail }) {
  const primaryUrl = getImageUrl(urlImage);
  const thumbnailUrl = getImageUrl(urlImageThumbnail);
  const candidates = [primaryUrl, thumbnailUrl].filter(
    (url, index, list) => url && list.indexOf(url) === index,
  );

  const [failedUrls, setFailedUrls] = useState([]);
  const [loadedImage, setLoadedImage] = useState(null);
  const imgRef = useRef(null);

  const activeUrl = candidates.find((url) => !failedUrls.includes(url)) ?? "";
  const isCurrentLoaded = Boolean(activeUrl && loadedImage?.url === activeUrl);
  const isSvg = Boolean(activeUrl && isSvgUrl(activeUrl));

  useEffect(() => {
    const node = imgRef.current;
    if (!node || !activeUrl) return undefined;
    if (!node.complete || node.naturalWidth <= 0) return undefined;

    const rafId = window.requestAnimationFrame(() => {
      setLoadedImage((prev) => (
        prev?.url === activeUrl
          && prev.width === node.naturalWidth
          && prev.height === node.naturalHeight
          ? prev
          : { url: activeUrl, width: node.naturalWidth, height: node.naturalHeight }
      ));
    });
    return () => window.cancelAnimationFrame(rafId);
  }, [activeUrl]);

  if (!activeUrl) {
    return (
      <div
        aria-hidden="true"
        className="grid aspect-[4/3] w-full place-items-center rounded-t-md border-b border-[#e7dfd9] bg-[#f8eeee] p-5 text-3xl font-bold tracking-wider text-[#7f1218] select-none sm:p-6"
      >
        {getInitials(name)}
      </div>
    );
  }

  let imgClassName = "max-h-full max-w-full object-contain";
  let imgStyle;

  if (isSvg) {
    imgClassName = "h-full w-full object-contain";
  } else if (isCurrentLoaded && loadedImage.width > 0 && loadedImage.height > 0) {
    imgClassName = "h-full w-full object-contain";
    imgStyle = {
      maxWidth: `${Math.round(loadedImage.width * MAX_RASTER_UPSCALE)}px`,
      maxHeight: `${Math.round(loadedImage.height * MAX_RASTER_UPSCALE)}px`,
    };
  }

  return (
    <div className="flex aspect-[4/3] w-full items-center justify-center overflow-hidden rounded-t-md border-b border-[#e7dfd9] bg-[#f4f4f3] p-5 sm:p-6">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        alt={`Logo de ${name}`}
        className={imgClassName}
        loading="lazy"
        onError={() => {
          setFailedUrls((prev) => (prev.includes(activeUrl) ? prev : [...prev, activeUrl]));
        }}
        onLoad={(event) => {
          const { naturalWidth, naturalHeight } = event.currentTarget;
          setLoadedImage({
            url: activeUrl,
            width: naturalWidth,
            height: naturalHeight,
          });
        }}
        ref={imgRef}
        src={activeUrl}
        style={imgStyle}
      />
    </div>
  );
}

export default function DatabaseCard({
  resource,
  isOpen,
  onToggle,
  registerCardRef,
  registerButtonRef,
}) {
  const cardRef = useRef(null);
  const panelRef = useRef(null);
  const [panelMaxHeight, setPanelMaxHeight] = useState(DEFAULT_PANEL_MAX_HEIGHT);

  const setCardRefs = (node) => {
    cardRef.current = node;
    registerCardRef?.(node);
  };

  useEffect(() => {
    if (!isOpen || !cardRef.current) return undefined;

    const updatePanelBounds = () => {
      if (!cardRef.current) return;
      const cardRect = cardRef.current.getBoundingClientRect();
      const footer = document.querySelector("footer");
      const pageBottom = footer
        ? window.scrollY + footer.getBoundingClientRect().bottom
        : document.documentElement.scrollHeight;
      const spaceBelowPage = pageBottom - (window.scrollY + cardRect.bottom) - 16;
      const viewportCap = Math.max(220, Math.round(window.innerHeight * 0.65));
      const nextMaxHeight = Math.min(
        DEFAULT_PANEL_MAX_HEIGHT,
        viewportCap,
        Math.max(180, Math.floor(spaceBelowPage)),
      );
      setPanelMaxHeight(nextMaxHeight);
    };

    const rafId = window.requestAnimationFrame(() => {
      updatePanelBounds();
      if (panelRef.current) {
        const panelRect = panelRef.current.getBoundingClientRect();
        if (panelRect.bottom > window.innerHeight - 8) {
          panelRef.current.scrollIntoView({ block: "nearest", behavior: "smooth" });
        }
      }
    });

    window.addEventListener("resize", updatePanelBounds);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", updatePanelBounds);
    };
  }, [isOpen]);

  const title = resource.name ?? resource.title;
  const panelId = `database-panel-${resource.id}`;
  const detailPath = `/bases-de-datos/${resource.id}`;
  const publicUrl = getSafeUrl(resource.public_url);

  const institutions = namedItems(resource.institutions);
  const institutionFallback = !institutions.length && resource.institution
    ? [{ id: "institution-text", name: resource.institution }]
    : [];
  const institutionItems = institutions.length ? institutions : institutionFallback;

  const materialTypes = namedItems(resource.material_types);
  const languages = namedItems(resource.languages);
  const countries = namedItems(resource.countries);
  const knowledgeAreas = namedItems(resource.knowledge_areas);
  const academicPrograms = namedItems(resource.academic_programs);
  const hasRegistrationInfo = typeof resource.requires_registration === "boolean";
  const coveragePeriod = [resource.start_period, resource.finish_period].filter(Boolean).join(" – ");

  const hasMetadata = Boolean(
    institutionItems.length
    || materialTypes.length
    || languages.length
    || countries.length
    || knowledgeAreas.length
    || academicPrograms.length
    || hasRegistrationInfo
    || coveragePeriod,
  );

  return (
    <article
      className={`relative flex h-full flex-col border bg-white transition-shadow ${
        isOpen
          ? "z-30 rounded-t-md border-[#c9a45c] shadow-[0_10px_24px_-6px_rgba(31,26,26,0.16)]"
          : "z-0 rounded-md border-[#e2dcd7] hover:border-[#d5cbc4]"
      }`}
      ref={setCardRefs}
    >
      <DatabaseLogo
        name={title}
        urlImage={resource.url_image}
        urlImageThumbnail={resource.url_image_thumbnail}
      />

      <div className="flex flex-1 items-center justify-between gap-3 px-4 py-3.5">
        <h2 className="min-w-0 flex-1 text-base font-bold leading-snug text-[#1f1a1a]">
          {title}
        </h2>
        <button
          aria-controls={panelId}
          aria-expanded={isOpen}
          aria-label={`Ver datos de ${title}`}
          className={`grid h-11 w-11 shrink-0 place-items-center rounded-full border transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c] ${
            isOpen
              ? "border-[#a3141c] bg-[#a3141c] text-white hover:bg-[#8a1018]"
              : "border-[#e2dcd7] bg-[#faf7f4] text-[#5c5252] hover:border-[#c9a45c] hover:text-[#7f1218]"
          }`}
          onClick={onToggle}
          ref={registerButtonRef}
          type="button"
        >
          {isOpen ? (
            <X aria-hidden="true" className="h-5 w-5" />
          ) : (
            <ChevronDown aria-hidden="true" className="h-5 w-5" />
          )}
        </button>
      </div>

      {isOpen && (
        <div
          aria-label={`Información de ${title}`}
          className="absolute left-[-1px] right-[-1px] top-full z-30 flex flex-col overflow-y-auto rounded-b-md border border-t border-[#c9a45c] border-t-[#e7dfd9] bg-white p-4 shadow-[0_18px_32px_-8px_rgba(31,26,26,0.24)]"
          id={panelId}
          ref={panelRef}
          role="region"
          style={{ maxHeight: `${panelMaxHeight}px` }}
        >
          {hasMetadata && (
            <dl className="space-y-3">
              {institutionItems.length > 0 && (
                <PanelField label="Institución">
                  <CompactItems
                    className="gap-1.5"
                    items={institutionItems}
                    label="instituciones"
                    renderItem={(item) => <Tag>{item.name}</Tag>}
                  />
                </PanelField>
              )}

              {materialTypes.length > 0 && (
                <PanelField label="Tipo de material">
                  <CompactItems
                    className="gap-1.5"
                    items={materialTypes}
                    label="tipos de material"
                    renderItem={(item) => <Tag>{item.name}</Tag>}
                  />
                </PanelField>
              )}

              {languages.length > 0 && (
                <PanelField label="Idiomas">
                  <CompactItems
                    className="gap-1.5"
                    items={languages}
                    label="idiomas"
                    renderItem={(item) => <Tag>{item.name}</Tag>}
                  />
                </PanelField>
              )}

              {countries.length > 0 && (
                <PanelField label="Cobertura geográfica">
                  <CompactItems
                    className="gap-1.5"
                    items={countries}
                    label="países"
                    renderItem={(item) => <Tag>{item.name}</Tag>}
                  />
                </PanelField>
              )}

              {knowledgeAreas.length > 0 && (
                <PanelField label="Áreas temáticas">
                  <CompactItems
                    className="gap-1.5"
                    items={knowledgeAreas}
                    label="áreas temáticas"
                    renderItem={(area) => <Tag variant="area">{area.name}</Tag>}
                  />
                </PanelField>
              )}

              {academicPrograms.length > 0 && (
                <PanelField label="Programas académicos">
                  <CompactItems
                    className="gap-1.5"
                    items={academicPrograms}
                    label="programas académicos"
                    renderItem={(item) => <Tag>{item.name}</Tag>}
                  />
                </PanelField>
              )}

              {hasRegistrationInfo && (
                <PanelField label="Acceso">
                  {resource.requires_registration ? "Requiere registro" : "Sin registro"}
                </PanelField>
              )}

              {coveragePeriod && (
                <PanelField label="Fechas de cobertura">
                  {coveragePeriod}
                </PanelField>
              )}
            </dl>
          )}

          <div className={`${hasMetadata ? "mt-4 border-t border-[#e7dfd9] pt-3" : ""} flex flex-wrap items-center justify-between gap-2`}>
            {publicUrl && (
              <a
                className="inline-flex min-h-11 flex-1 items-center justify-center gap-2 rounded-md bg-[#a3141c] px-4 text-sm font-semibold text-white transition hover:bg-[#8a1018] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
                href={publicUrl}
                rel="noopener noreferrer"
                target="_blank"
              >
                Acceder
                <ExternalLink aria-hidden="true" className="h-4 w-4" />
              </a>
            )}
            <Link
              className={`inline-flex min-h-11 items-center justify-center rounded-md px-3 text-sm font-semibold text-[#7f1218] underline decoration-[#c9a45c] underline-offset-4 transition hover:bg-[#faf7f4] hover:text-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c] ${
                publicUrl ? "" : "w-full border border-[#c9a45c] no-underline"
              }`}
              href={detailPath}
            >
              Ver ficha
            </Link>
          </div>
        </div>
      )}
    </article>
  );
}
