"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { journalService } from "../services/journalService";
import { getUserDisplayName, userService } from "@/shared/services/userService";
import { capitalizeWords } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import PublishJournalModal from "./PublishJournalModal";
import { LinkStatusBadge, ServingBadge } from "@/shared/components/LinkStatusBadge";
import { canDo, useViewer } from "@/shared/hooks/useViewer";
import OriginBadge, { originOf } from "@/shared/components/classification/OriginBadge";
import {
  ArrowLeft,
  Edit3,
  RefreshCw,
  Globe,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Building2,
  ExternalLink,
  UserCheck,
  Link2,
  Ban,
  Database,
  FileText,
  Lock,
} from "lucide-react";
import HelpTip from "@/shared/components/HelpTip";

function renderStatusBadge(journal) {
  if (journal?.active) {
    return (
      <span className="bg-[#E6F8ED] text-[#1E7E44] border border-[#BCECCB] font-semibold text-xs rounded-full px-3.5 py-1 inline-flex items-center gap-1.5 shadow-2xs">
        <CheckCircle2 className="w-3.5 h-3.5" />
        Activa
      </span>
    );
  }
  if (journal?.validated_at) {
    return (
      <span className="bg-gray-100 text-gray-700 border border-gray-200 font-semibold text-xs rounded-full px-3.5 py-1 inline-flex items-center gap-1.5 shadow-2xs">
        <Clock className="w-3.5 h-3.5 text-gray-500" />
        Desactivada
      </span>
    );
  }
  return (
    <span className="bg-[#FEF6E6] text-[#B7791F] border border-[#FDE6BA] font-semibold text-xs rounded-full px-3.5 py-1 inline-flex items-center gap-1.5 shadow-2xs">
      <AlertTriangle className="w-3.5 h-3.5" />
      Pendiente
    </span>
  );
}

export default function JournalDetail({ journalId }) {
  const router = useRouter();
  const [journal, setJournal] = useState(null);
  const [catalogs, setCatalogs] = useState({
    academicPrograms: [],
    languages: [],
    countries: [],
    materialTypes: [],
    editorials: [],
    platforms: [],
    licenses: [],
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionMessage, setActionMessage] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [publishModalOpen, setPublishModalOpen] = useState(false);
  const [checkingLinks, setCheckingLinks] = useState(false);
  const [linkCheckError, setLinkCheckError] = useState(null);
  const viewer = useViewer();
  const canCheckLinks = canDo(viewer, "platforms", "platforms", "check_link");
  const [userNames, setUserNames] = useState({});
  const [editorialName, setEditorialName] = useState("");
  const [editorialError, setEditorialError] = useState(null);

  // Obtiene revista, catálogos, editorial y nombres de auditoría sin tocar el estado.
  const fetchDetailData = async () => {
    const [data, catData, licData] = await Promise.all([
      journalService.getJournalById(journalId),
      journalService.loadFormCatalogs(),
      journalService.getLicenses().catch(() => []),
    ]);

    const editorialId =
      typeof data.editorial === "object" && data.editorial !== null
        ? data.editorial.id ?? data.editorial.pk
        : data.editorial;
    let resolvedEditorialName = "";
    let editorialRequestError = null;

    if (editorialId !== null && editorialId !== undefined && editorialId !== "") {
      try {
        const editorialData = await journalService.getEditorialById(editorialId);
        resolvedEditorialName =
          typeof editorialData?.name === "string" ? editorialData.name.trim() : "";

        if (!resolvedEditorialName) {
          editorialRequestError =
            "La respuesta de la editorial no contiene un nombre válido.";
        }
      } catch (editorialErr) {
        console.error("[JournalDetail] Editorial request failed:", editorialErr);
        editorialRequestError =
          editorialErr?.message || "No se pudo cargar el nombre de la editorial.";
      }
    }

    const auditUserIds = [...new Set(
      ["created_by", "updated_by", "validated_by", "deleted_by"]
        .map((field) => data[field])
        .filter((value) => value !== null && value !== undefined && value !== "" && typeof value !== "object")
    )];
    const resolvedUsers = await Promise.all(
      auditUserIds.map(async (id) => {
        try {
          return [String(id), getUserDisplayName(await userService.getUserById(id))];
        } catch {
          return [String(id), "—"];
        }
      })
    );

    return {
      data,
      editorialName: resolvedEditorialName,
      editorialError: editorialRequestError,
      userNames: Object.fromEntries(resolvedUsers),
      catalogs: { ...catData, licenses: Array.isArray(licData) ? licData : [] },
    };
  };

  const applyDetail = (result) => {
    setError(null);
    setJournal(result.data);
    setEditorialName(result.editorialName);
    setEditorialError(result.editorialError);
    setUserNames(result.userNames);
    setCatalogs(result.catalogs);
  };

  const applyDetailError = (err) => {
    console.error("Error loading journal detail:", err);
    setError(err.message || "No se pudo cargar la información de la revista.");
  };

  // Recarga explícita tras una acción: muestra el estado de carga.
  const loadDetail = async () => {
    setLoading(true);
    setError(null);
    setEditorialName("");
    setEditorialError(null);
    try {
      applyDetail(await fetchDetailData());
    } catch (err) {
      applyDetailError(err);
    } finally {
      setLoading(false);
    }
  };

  // Carga inicial (`loading` arranca en true): el estado solo se actualiza
  // dentro de los callbacks de la petición.
  useEffect(() => {
    if (!journalId) return undefined;
    let active = true;
    fetchDetailData()
      .then((result) => {
        if (active) applyDetail(result);
      })
      .catch((err) => {
        if (active) applyDetailError(err);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [journalId]);

  const showToast = (msg) => {
    setActionMessage(msg);
    setTimeout(() => setActionMessage(null), 4000);
  };

  // Verifica las URLs de todas las asociaciones y refresca su estado.
  const handleVerifyLinks = async () => {
    setCheckingLinks(true);
    setLinkCheckError(null);
    try {
      const result = await journalService.checkJournalLinks(journalId);
      setJournal((current) => (current ? { ...current, platforms: result?.platforms ?? current.platforms } : current));
      showToast(
        result?.publishable
          ? "Enlaces verificados: al menos una plataforma publicada cuenta para publicar."
          : "Enlaces verificados: ninguna asociación cuenta para publicar todavía."
      );
    } catch (err) {
      setLinkCheckError(err.message || "No se pudieron verificar los enlaces.");
    } finally {
      setCheckingLinks(false);
    }
  };

  const handleDeactivate = async () => {
    setActionBusy(true);
    try {
      await journalService.deactivateJournal(journalId);
      showToast("La revista ha sido desactivada.");
      await loadDetail();
    } catch (err) {
      alert(`Error al desactivar: ${err.message}`);
    } finally {
      setActionBusy(false);
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return "N/A";
    try {
      return new Date(dateStr).toLocaleString("es-ES", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return dateStr;
    }
  };

  const formatSimpleDate = (dateStr) => {
    if (!dateStr) return "Sin definir";
    try {
      const parts = String(dateStr).slice(0, 10).split("-");
      if (parts.length === 3) {
        const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
        return d.toLocaleDateString("es-ES", {
          day: "2-digit",
          month: "short",
          year: "numeric",
        });
      }
      return dateStr;
    } catch {
      return dateStr;
    }
  };

  const formatItemName = (item, catalogList = []) => {
    if (!item) return "";

    if (typeof item === "object" && item !== null) {
      return capitalizeWords(item.name || item.nombre || "");
    }

    const found = catalogList.find(
      (c) =>
        Number(c.id ?? c.pk ?? c.value) === Number(item)
    );

    if (found) {
      return capitalizeWords(found.name || found.nombre || "");
    }

    return `ID #${item}`;
  };

  const resolvePlatformName = (entry) => {
    if (!entry) return "Plataforma";
    if (typeof entry.platform === "object" && entry.platform !== null) {
      return capitalizeWords(entry.platform.name || entry.platform.nombre) || `ID #${entry.platform.id}`;
    }
    if (entry.platform_name) return capitalizeWords(entry.platform_name);
    if (entry.name) return capitalizeWords(entry.name);
    return formatItemName(entry.platform, catalogs.platforms);
  };

  const resolvePlatformId = (entry) => {
    if (typeof entry?.platform === "object") return entry.platform.id;
    return entry?.platform ?? "—";
  };

  const resolvePlatformPublicUrl = (entry) => {
    if (entry?.public_url) return entry.public_url;
    if (typeof entry?.platform === "object" && entry.platform?.public_url) {
      return entry.platform.public_url;
    }
    const platId = resolvePlatformId(entry);
    const found = catalogs.platforms.find((p) => String(p.id) === String(platId));
    return found?.public_url || null;
  };

  const resolveLicenseName = (lic) => {
    if (!lic) return "";
    if (typeof lic === "object" && lic !== null) {
      return lic.name || `ID #${lic.id}`;
    }
    const idNum = Number(lic);
    const found = (catalogs.licenses || []).find((l) => l.id === idNum);
    return found?.name || `Licencia #${idNum}`;
  };

  const resolveUserName = (value) => {
    if (value === null || value === undefined || value === "") return "—";
    return typeof value === "object" ? getUserDisplayName(value) : userNames[String(value)] || "—";
  };

  if (loading) {
    return (
      <div className="p-16 text-center text-gray-500">
        <div className="w-8 h-8 border-2 border-[#7f1218] border-t-transparent rounded-full animate-spin mx-auto mb-3"></div>
        <p className="text-xs font-medium">Cargando detalles de la revista...</p>
      </div>
    );
  }

  if (error || !journal) {
    return (
      <div className="p-12 text-center bg-white rounded-2xl border border-gray-200 max-w-xl mx-auto space-y-4">
        <AlertTriangle className="w-10 h-10 text-rose-500 mx-auto" />
        <h2 className="text-lg font-bold text-gray-900">Error al cargar la revista</h2>
        <p className="text-xs text-gray-500">{error || "No se encontró el recurso solicitado."}</p>
        <button
          onClick={() => router.push("/admin/revistas")}
          className="bg-[#7f1218] hover:bg-[#6a0f14] text-white px-4 py-2 rounded-xl text-xs font-medium cursor-pointer"
        >
          Volver a Revistas
        </button>
      </div>
    );
  }

  const associatedPlatforms = Array.isArray(journal.platforms) ? journal.platforms : [];

  return (
    <div className="w-full space-y-6">
      {actionMessage && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <span>{actionMessage}</span>
          </div>
          <button
            onClick={() => setActionMessage(null)}
            className="text-emerald-700 hover:text-emerald-950 font-semibold cursor-pointer"
          >
            Cerrar
          </button>
        </div>
      )}

      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-gray-200">
        <div className="flex items-center gap-3">
          <button
            onClick={() => router.push("/admin/revistas")}
            className="p-2 rounded-xl bg-white border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-2xl font-bold text-gray-900 tracking-tight">
                {capitalizeWords(journal.title)}
              </h1>
              {renderStatusBadge(journal)}
            </div>
            <p className="text-xs text-gray-500 mt-0.5">ISSN: {journal.issn || "—"}</p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <Link href={`/admin/revistas/nueva?id=${journal.id}`}>
            <Button
              variant="outline"
              className="rounded-xl border-gray-200 text-xs gap-1.5 hover:bg-gray-50 cursor-pointer"
            >
              <Edit3 className="w-3.5 h-3.5 text-gray-600" />
              Editar
            </Button>
          </Link><HelpTip text={"Modifica los datos de la revista. Si está activa, queda inactiva hasta publicarla de nuevo."} className="-ml-1" />

          {!journal.active && (
            <>
            <Button
              onClick={() => setPublishModalOpen(true)}
              disabled={actionBusy}
              className="rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium gap-1.5 cursor-pointer"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Publicar
            </Button>
            <HelpTip text="Revisa los requisitos, asigna licencias y hace visible la revista en el portal." className="-ml-1" />
            </>
          )}

          {journal.active && (
            <>
              <Button
                onClick={() => setPublishModalOpen(true)}
                disabled={actionBusy}
                variant="outline"
                className="rounded-xl border-purple-200 text-purple-700 hover:bg-purple-50 text-xs font-medium gap-1.5 cursor-pointer"
                title="Actualizar las licencias asignadas a esta revista"
              >
                <FileText className="w-3.5 h-3.5 text-purple-600" />
                Actualizar Licencias
              </Button><HelpTip text={"Cambia las licencias asignadas sin despublicar la revista."} className="-ml-1" />

              <Button
                onClick={handleDeactivate}
                disabled={actionBusy}
                className="rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium gap-1.5 cursor-pointer"
              >
                <Ban className="w-3.5 h-3.5" />
                Desactivar
              </Button><HelpTip text={"Retira la revista del portal sin eliminarla."} className="-ml-1" />
            </>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="md:col-span-2 space-y-6">
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <Globe className="w-4 h-4 text-[#7f1218]" />
                Información General
                <HelpTip text="Datos básicos de identificación de la revista." />
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-6 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                    Título
                  </span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="text-[14px] sm:text-[15px] font-semibold text-slate-900">
                      {capitalizeWords(journal.title)}
                    </span>
                  </div>
                </div>

                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">ISSN</span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="text-[14px] sm:text-[15px] font-semibold text-slate-900">
                      {journal.issn || "—"}
                    </span>
                  </div>
                </div>

                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                    Fecha de publicación
                  </span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="text-[14px] sm:text-[15px] font-semibold text-slate-900">
                      {formatSimpleDate(journal.publication_date)}
                    </span>
                  </div>
                </div>

                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                    Editorial
                  </span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="text-[14px] sm:text-[15px] font-semibold text-slate-900">
                      {!journal.editorial
                        ? "Sin editorial"
                        : editorialError
                        ? editorialError
                        : editorialName
                        ? capitalizeWords(editorialName)
                        : "No se pudo cargar el nombre de la editorial."}
                    </span>
                  </div>
                </div>

                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">APC <HelpTip text="Cobro a los autores por publicar (Article Processing Charge)." className="ml-1" /></span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg flex items-center">
                    <span
                      className={`inline-block px-2.5 py-1 rounded-md text-xs font-semibold ${
                        journal.has_apc
                          ? "bg-amber-50 text-amber-800 border border-amber-200/60"
                          : "bg-emerald-50 text-emerald-800 border border-emerald-200/60"
                      }`}
                    >
                      {journal.has_apc ? "Sí" : "No"}
                    </span>
                  </div>
                </div>

                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                    Licencias <HelpTip text="Licencias de uso del contenido de la revista." className="ml-1" />
                  </span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                    {Array.isArray(journal.licenses) && journal.licenses.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {journal.licenses.map((lic, i) => (
                          <span
                            key={i}
                            className="bg-purple-50 text-purple-800 border border-purple-200/60 font-semibold px-2.5 py-0.5 rounded-md text-xs flex items-center gap-1"
                          >
                            <FileText className="w-3 h-3 text-purple-600" />
                            <span>{resolveLicenseName(lic)}</span>
                          </span>
                        ))}
                      </div>
                    ) : (
                      <span className="text-slate-400 italic text-xs">Sin licencias asignadas</span>
                    )}
                  </div>
                </div>

                <div className="sm:col-span-2">
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Imagen</span>
                  <div className="mt-1.5 flex items-center gap-3 rounded-lg bg-slate-50 p-3">
                    {journal.url_image ? (
                      <img
                        src={journal.url_image}
                        alt={`Imagen de ${journal.title}`}
                        onError={(event) => {
                          event.currentTarget.style.display = "none";
                          event.currentTarget.nextElementSibling?.classList.remove("hidden");
                        }}
                        className="h-24 w-24 rounded-lg object-cover"
                      />
                    ) : null}
                    <span className={journal.url_image ? "hidden text-xs text-slate-400" : "text-xs text-slate-400"}>Sin imagen</span>
                    <Button asChild variant="outline" className="text-xs">
                      <Link href={`/admin/revistas/nueva?id=${journal.id}`}>Reemplazar / eliminar</Link>
                    </Button>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Indexación / Bases de datos */}
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                  <Database className="w-4 h-4 text-[#7f1218]" />
                  Indexación / Bases de Datos
                  <HelpTip text="Plataformas donde está alojada la revista y estado de sus enlaces." />
                </CardTitle>
                {canCheckLinks && associatedPlatforms.length > 0 && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleVerifyLinks}
                    disabled={checkingLinks}
                    className="text-xs gap-1.5 cursor-pointer"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${checkingLinks ? "animate-spin" : ""}`} aria-hidden="true" />
                    {checkingLinks ? "Verificando..." : "Verificar enlaces"}
                  </Button>
                )}
              </div>
              <p className="text-[11px] text-gray-500 mt-1">
                Para publicar, al menos una plataforma publicada debe tener disponibles su URL pública y la URL de la revista.
              </p>
            </CardHeader>
            <CardContent className="pt-6">
              {linkCheckError && (
                <p role="alert" className="mb-4 text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg p-2">
                  {linkCheckError}
                </p>
              )}
              {associatedPlatforms.length === 0 ? (
                <div className="py-6 text-center text-gray-400 text-xs">
                  Sin plataformas asociadas.
                </div>
              ) : (
                <div className="space-y-4">
                  {associatedPlatforms.map((entry, idx) => {
                    const publicUrl = resolvePlatformPublicUrl(entry);

                    return (
                      <div
                        key={entry.id || idx}
                        className="p-4 rounded-xl border border-gray-100 bg-slate-50 space-y-3"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <p className="text-[11px] uppercase tracking-wide text-gray-500 font-semibold">
                              Plataforma ID #{resolvePlatformId(entry)}
                            </p>
                            <p className="text-sm font-bold text-slate-900 mt-0.5">
                              {resolvePlatformName(entry)}
                            </p>
                            <div className="flex flex-wrap gap-1.5 mt-2">
                              <LinkStatusBadge label="URL pública" status={entry.public_url_status} reason={entry.public_url_reason} />
                              <LinkStatusBadge label="URL de la revista" status={entry.journal_url_status} reason={entry.journal_url_reason} />
                              <ServingBadge serving={entry.is_serving === true} />
                            </div>
                          </div>
                          <span
                            className={`inline-block px-2.5 py-1 rounded-md text-xs font-semibold ${
                              entry.has_full_text
                                ? "bg-blue-50 text-blue-700 border border-blue-200/60"
                                : "bg-gray-100 text-gray-700 border border-gray-200"
                            }`}
                          >
                            {entry.has_full_text ? "Texto completo" : "Sin texto completo"}
                          </span>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                          <div>
                            <span className="text-gray-500 font-semibold uppercase tracking-wide block">
                              Fecha de vinculación con la plataforma
                            </span>
                            <span className="text-slate-900 font-semibold">
                              {entry.start_period || "Sin definir"}
                            </span>
                          </div>
                          <div>
                            <span className="text-gray-500 font-semibold uppercase tracking-wide block">
                              Fecha de finalización de la vinculación
                            </span>
                            <span className="text-slate-900 font-semibold">
                              {entry.finish_period || "Indefinida"}
                            </span>
                          </div>
                        </div>

                        {/* URL contextual de la revista */}
                        {entry.journal_url && (
                          <div>
                            <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                              URL de la revista (contextual) <HelpTip text="Enlace directo a la revista dentro de esta plataforma." className="ml-1" />
                            </span>
                            <div className="mt-1.5 p-3 bg-blue-50 border border-blue-200/80 rounded-lg flex items-center justify-between gap-2">
                              <div className="flex items-center gap-2 truncate">
                                <Link2 className="w-4 h-4 text-blue-500 shrink-0" />
                                <span className="font-semibold text-blue-700 text-xs truncate">
                                  {entry.journal_url}
                                </span>
                              </div>
                              <a
                                href={entry.journal_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-blue-600 hover:text-blue-800 shrink-0 p-1 hover:bg-blue-100 rounded"
                                title="Abrir URL de revista"
                              >
                                <ExternalLink className="w-3.5 h-3.5" />
                              </a>
                            </div>
                          </div>
                        )}

                        {/* URL general de la plataforma (solo lectura) */}
                        {publicUrl && (
                          <div>
                            <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                              URL general de la plataforma (pública)
                            </span>
                            <div className="mt-1.5 p-3 bg-slate-100 border border-slate-200 rounded-lg flex items-center justify-between gap-2">
                              <div className="flex items-center gap-2 truncate">
                                <Globe className="w-4 h-4 text-slate-500 shrink-0" />
                                <span className="font-medium text-slate-700 text-xs truncate">
                                  {publicUrl}
                                </span>
                              </div>
                              <a
                                href={publicUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="text-slate-600 hover:text-slate-900 shrink-0 p-1 hover:bg-slate-200 rounded"
                                title="Abrir URL pública de plataforma"
                              >
                                <ExternalLink className="w-3.5 h-3.5" />
                              </a>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <Building2 className="w-4 h-4 text-emerald-600" />
                Clasificación y Relaciones
                <HelpTip text="Datos usados como filtros en la búsqueda del portal." />
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-6 space-y-4">
              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                  Áreas de Conocimiento (automáticas) <HelpTip text="Se calculan a partir de los programas académicos." className="ml-1" />
                </span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {journal.knowledge_areas && journal.knowledge_areas.length > 0 ? (
                    <ul className="flex flex-wrap gap-2">
                      {journal.knowledge_areas.map((ka, i) => {
                        const name = typeof ka === "object" && ka ? ka.name : `ID #${ka}`;
                        const { isManual, isDerived } = originOf(ka);
                        return (
                          <li key={(typeof ka === "object" && ka?.id) || i}>
                            <span
                              aria-disabled="true"
                              className="bg-white border border-gray-200 font-semibold px-2.5 py-1 rounded-lg text-xs flex items-center gap-1.5 shadow-2xs"
                            >
                              {isDerived && <Lock className="w-3 h-3 text-gray-500" aria-hidden="true" />}
                              <span className="text-gray-900">{capitalizeWords(name)}</span>
                              <OriginBadge isManual={isManual} isDerived={isDerived} />
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin áreas asociadas</span>
                  )}
                </div>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                  Programas Académicos <HelpTip text="Programas de la universidad a los que sirve la revista." className="ml-1" />
                </span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {journal.academic_programs && journal.academic_programs.length > 0 ? (
                    <ul className="space-y-1 list-disc list-inside text-slate-900 font-semibold text-[14px]">
                      {journal.academic_programs.map((ap, i) => (
                        <li key={i}>{formatItemName(ap, catalogs.academicPrograms)}</li>
                      ))}
                    </ul>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin programas asociados</span>
                  )}
                </div>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                  Idiomas
                </span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {journal.languages && journal.languages.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {journal.languages.map((lang, i) => (
                        <span
                          key={i}
                          className="bg-slate-200/80 text-slate-800 font-semibold px-2.5 py-0.5 rounded-md text-xs"
                        >
                          {formatItemName(lang, catalogs.languages)}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin idiomas especificados</span>
                  )}
                </div>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Países</span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {journal.countries && journal.countries.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {journal.countries.map((country, i) => (
                        <span
                          key={i}
                          className="bg-slate-200/80 text-slate-800 font-semibold px-2.5 py-0.5 rounded-md text-xs"
                        >
                          {formatItemName(country, catalogs.countries)}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin países especificados</span>
                  )}
                </div>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                  Tipos de material
                </span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {journal.material_types && journal.material_types.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {journal.material_types.map((mat, i) => (
                        <span
                          key={i}
                          className="bg-slate-200/80 text-slate-800 font-semibold px-2.5 py-0.5 rounded-md text-xs"
                        >
                          {formatItemName(mat, catalogs.materialTypes)}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin tipos de material</span>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-purple-600" />
                Auditoría y Trazabilidad
                <HelpTip text="Quién creó, publicó y modificó por última vez el registro." />
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-6 space-y-3">
              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                  Validada en
                </span>
                <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                  <span className="font-semibold text-slate-900 text-xs block">
                    {journal.validated_at ? formatDate(journal.validated_at) : "Aún no validada"}
                  </span>
                </div>
              </div>

              {journal.validated_by != null && (
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Validado por</span>
                  <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="font-semibold text-slate-900 text-xs block">{resolveUserName(journal.validated_by)}</span>
                  </div>
                </div>
              )}

              {journal.deleted_by != null && (
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Eliminado por</span>
                  <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="font-semibold text-slate-900 text-xs block">{resolveUserName(journal.deleted_by)}</span>
                    {journal.deleted_at && <span className="text-[10px] text-gray-400 block">{formatDate(journal.deleted_at)}</span>}
                  </div>
                </div>
              )}

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                  Creado por
                </span>
                <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                  <span className="font-semibold text-slate-900 text-xs block">
                    {resolveUserName(journal.created_by)}
                  </span>
                  <span className="text-[10px] text-gray-400 block">{formatDate(journal.created_at)}</span>
                </div>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">
                  Última actualización
                </span>
                <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                  <span className="font-semibold text-slate-900 text-xs block">
                    {resolveUserName(journal.updated_by)}
                  </span>
                  <span className="text-[10px] text-gray-400 block">{formatDate(journal.updated_at)}</span>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Modal para publicar con selección de licencias */}
      <PublishJournalModal
        journal={journal}
        isOpen={publishModalOpen}
        onClose={() => setPublishModalOpen(false)}
        onSuccess={(msg) => {
          showToast(msg);
          loadDetail();
        }}
      />
    </div>
  );
}
