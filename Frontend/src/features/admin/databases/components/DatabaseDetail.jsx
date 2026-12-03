"use client";

import React, { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { platformService } from "../services/platformService";
import { extractApiErrorText, normalizeApiFieldErrors } from "@/shared/services/apiClient";
import { getUserDisplayName, userService } from "@/shared/services/userService";
import { capitalizeWords } from "@/lib/utils";
import { useToast } from "@/components/ui/use-toast";
import { useAccountsApi } from "@/shared/components/AccountsProvider";
import { canCheckLinks, linkActionError, linkStatus } from "@/features/admin/harvesting/linkMonitoring";
import DeleteModal from "./DeleteModal";
import { PublishChecklist } from "@/shared/components/forms/FormParts";
import OriginBadge, { originOf } from "@/shared/components/classification/OriginBadge";
import { buildPlatformChecklist, isChecklistComplete } from "@/shared/utils/publishChecklists";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { 
  ArrowLeft, 
  Edit3, 
  Trash2, 
  Globe, 
  CheckCircle2, 
  AlertTriangle, 
  Clock, 
  Building2, 
  History,
  ExternalLink,
  ShieldCheck,
  UserCheck,
  RefreshCw,
  Link2,
  XCircle,
  HelpCircle,
  GraduationCap,
  Lock,
} from "lucide-react";
import HelpTip from "@/shared/components/HelpTip";

export default function DatabaseDetail({ platformId }) {
  const router = useRouter();
  const [platform, setPlatform] = useState(null);
  const [linkLogs, setLinkLogs] = useState([]);
  const [currentLinkLogId, setCurrentLinkLogId] = useState(null);
  const [linkLogsError, setLinkLogsError] = useState(null);
  const [canCheck, setCanCheck] = useState(null); // null mientras se consultan los permisos
  const accountsApi = useAccountsApi();
  const [catalogs, setCatalogs] = useState({
    institutions: [],
    languages: [],
    countries: [],
    materialTypes: [],
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionMessage, setActionMessage] = useState(null);
  const [userNames, setUserNames] = useState({});
  const { toast } = useToast();

  // Verification status state: 'unverified' | 'available' | 'unavailable'
  const [verificationStatus, setVerificationStatus] = useState("unverified");
  const [currentLinkReason, setCurrentLinkReason] = useState("");
  const [isRechecking, setIsRechecking] = useState(false);
  const [isQueueingAll, setIsQueueingAll] = useState(false);

  // Modals
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  // Permiso efectivo para las acciones POST de verificación de enlaces.
  useEffect(() => {
    const controller = new AbortController();
    accountsApi
      .me(controller.signal)
      .then((user) => setCanCheck(canCheckLinks(user)))
      .catch(() => setCanCheck(false));
    return () => controller.abort();
  }, [accountsApi]);

  /**
   * Estado vigente y historial de la URL general de la plataforma.
   * - Vigente: current=true&journal_platform__isnull=true (excluye revistas).
   * - Historial: todas las páginas, solo el enlace general.
   * `verification_status` es la fuente de verdad del estado mostrado.
   */
  const loadLinkState = async () => {
    const [currentResult, historyResult] = await Promise.allSettled([
      platformService.getCurrentPlatformLinkLog(platformId),
      platformService.getPlatformLinkHistory(platformId),
    ]);
    if (currentResult.status === "fulfilled") {
      const current = currentResult.value;
      setCurrentLinkLogId(current?.id ?? null);
      setVerificationStatus(current?.verification_status || "unverified");
      setCurrentLinkReason(current?.check_reason_display || "");
    } else {
      setCurrentLinkLogId(null);
      setVerificationStatus("unverified");
      setCurrentLinkReason("");
    }
    if (historyResult.status === "fulfilled") {
      setLinkLogs(historyResult.value);
      setLinkLogsError(null);
    } else {
      setLinkLogs([]);
      setLinkLogsError(historyResult.reason?.message || "No se pudo cargar el historial de verificaciones.");
    }
  };

  // Obtiene plataforma, catálogos y nombres de auditoría sin tocar el estado.
  const fetchDetailData = async () => {
    const [data, catData] = await Promise.all([
      platformService.getPlatformById(platformId),
      platformService.loadFormCatalogs(),
    ]);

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
    return { data, catData, userNames: Object.fromEntries(resolvedUsers) };
  };

  const applyDetail = ({ data, catData, userNames: names }) => {
    setError(null);
    setPlatform(data);
    setUserNames(names);
    setCatalogs(catData);
    return loadLinkState();
  };

  const applyDetailError = (err) => {
    console.error("Error loading platform detail:", err);
    setError(err.message || "No se pudo cargar la información de la plataforma.");
  };

  // Recarga explícita tras una acción: muestra el estado de carga.
  const loadDetail = async () => {
    setLoading(true);
    setError(null);
    try {
      await applyDetail(await fetchDetailData());
    } catch (err) {
      applyDetailError(err);
    } finally {
      setLoading(false);
    }
  };

  // Carga inicial (`loading` arranca en true): el estado solo se actualiza
  // dentro de los callbacks de la petición.
  useEffect(() => {
    if (!platformId) return undefined;
    let active = true;
    fetchDetailData()
      .then((result) => (active ? applyDetail(result) : undefined))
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
  }, [platformId]);

  const showToast = (msg) => {
    setActionMessage(msg);
    setTimeout(() => setActionMessage(null), 4000);
  };

  const resolveUserName = (value) => {
    if (value === null || value === undefined || value === "") return "—";
    return typeof value === "object" ? getUserDisplayName(value) : userNames[String(value)] || "—";
  };

  // Encola POST /api/platforms/{id}/check-link/ y espera el resultado de esa ronda.
  const handleCheckLink = async () => {
    if (!canCheck) return;
    setIsRechecking(true);
    try {
      // LinkCheckLog vigente del enlace general producido por la ronda encolada.
      const res = await platformService.checkLink(platformId, null);
      const newStatus = res?.verification_status || "unverified";
      setVerificationStatus(newStatus);
      showToast(
        res?.pending
          ? "Verificación en cola: el resultado aparecerá en unos segundos."
          : newStatus === "available"
          ? "URL verificada con éxito: enlace Disponible."
          : newStatus === "unavailable"
          ? "Verificación completada: enlace No disponible."
          : "Verificación de enlace ejecutada."
      );

      // Refrescar estado vigente e historial.
      await loadLinkState();
    } catch (err) {
      toast({
        title: "No se pudo verificar la URL",
        description: linkActionError(err),
        variant: "destructive",
      });
    } finally {
      setIsRechecking(false);
    }
  };

  // Encola POST /api/platforms/{id}/check-links/: URL pública + URL de cada revista.
  const handleCheckAllLinks = async () => {
    if (!canCheck) return;
    setIsQueueingAll(true);
    try {
      await platformService.checkAllLinks(platformId);
      showToast("Verificación de todos los enlaces en cola: los resultados aparecerán en Alertas en unos minutos.");
    } catch (err) {
      toast({
        title: "No se pudo encolar la verificación",
        description: linkActionError(err),
        variant: "destructive",
      });
    } finally {
      setIsQueueingAll(false);
    }
  };

  // Requisitos de publicación (sección 3.4). La URL debe estar verificada.
  const publishChecklist = platform
    ? buildPlatformChecklist({
        publicUrl: platform.public_url,
        urlStatus: verificationStatus,
        urlImage: platform.url_image,
        validSintaxis: typeof platform.valid_sintaxis === "object" ? platform.valid_sintaxis?.id : platform.valid_sintaxis,
        institutions: platform.institutions,
        countries: platform.countries,
        languages: platform.languages,
        materialTypes: platform.material_types,
        isHarvestable: platform.is_harvestable,
        baseApiUrl: platform.base_api_url,
        hasApiKey: false, // write-only: el backend no la devuelve
      }).map((item) => ({ ...item, failed: item.key === "public_url" && verificationStatus === "unavailable" }))
    : [];

  // Action Handlers
  const handlePublish = async () => {
    if (!isChecklistComplete(publishChecklist)) {
      toast({
        title: "No se pudo publicar la plataforma",
        description: publishChecklist
          .filter((item) => !item.done)
          .map((item) => `• ${item.label}`)
          .join("\n"),
        variant: "destructive",
      });
      return;
    }
    try {
      await platformService.publishPlatform(platformId);
      showToast("La plataforma ha sido publicada exitosamente.");
      loadDetail();
    } catch (err) {
      const payload = err.data && typeof err.data === "object" ? err.data : {};
      const fieldErrors = Object.entries(payload)
        .filter(([key]) => !["detail", "message", "error"].includes(key))
        .map(([key, value]) => ({
          field: ({
            name: "Nombre",
            url: "URL pública",
            url_image: "URL de imagen",
            public_url: "URL pública",
            base_api_url: "URL base de API",
            is_harvestable: "Cosechable vía API",
            start_period: "Fecha de registro",
            finish_period: "Fecha de obsolescencia",
            valid_sintaxis: "Sintaxis de búsqueda",
            institutions: "Instituciones responsables",
            countries: "Países",
            material_types: "Tipos de material",
            languages: "Idiomas",
            academic_programs: "Programas académicos",
            status: "Estado",
          })[key] || key,
          message: extractApiErrorText(value) || "Revisa este campo.",
        }));
      const message = fieldErrors.length
        ? fieldErrors.map((item) => `${item.field}: ${item.message}`).join("\n")
        : payload.detail || payload.message || payload.error || err.message || "No se pudo publicar la plataforma.";
      const fieldErrorData = normalizeApiFieldErrors(payload);
      toast({
        title: "No se pudo publicar la plataforma",
        description: fieldErrors.length ? (
          <div>
            <ul className="list-disc space-y-1 pl-4">
              {fieldErrors.map((item, index) => (
                <li key={`${item.field}-${index}`}><span className="font-semibold">{item.field}:</span> {item.message}</li>
              ))}
            </ul>
            <Link href={`/admin/bases-de-datos/${platform.id}?edit=true&publishErrors=${encodeURIComponent(JSON.stringify(fieldErrorData))}`} className="mt-2 inline-block font-semibold text-[#7f1218] underline">Revisar datos de la plataforma</Link>
          </div>
        ) : message,
        variant: "destructive",
        duration: 9000,
      });
    }
  };

  const handleMarkObsolete = async () => {
    try {
      await platformService.markObsoletePlatform(platformId);
      showToast("La plataforma ha sido marcada como obsoleta.");
      loadDetail();
    } catch (err) {
      alert(`Error al marcar como obsoleta: ${err.message}`);
    }
  };

  const handleReactivate = async () => {
    try {
      await platformService.reactivatePlatform(platformId);
      showToast("La plataforma ha sido reactivada a estado borrador.");
      loadDetail();
    } catch (err) {
      alert(`Error al reactivar: ${err.message}`);
    }
  };

  const confirmDelete = async (explanation) => {
    setIsDeleting(true);
    try {
      await platformService.deletePlatform(platformId, explanation);
      setDeleteModalOpen(false);
      router.push("/admin/bases-de-datos");
      return true;
    } catch (err) {
      alert(`Error al eliminar: ${err.message}`);
      return false;
    } finally {
      setIsDeleting(false);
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

  const formatItemName = (item, catalogList = []) => {
    if (!item) return "";
    if (typeof item === "object" && item !== null) {
      return capitalizeWords(item.name || item.nombre);
    }
    const found = catalogList.find((c) => c.id === Number(item));
    if (found) {
      return capitalizeWords(found.name || found.nombre);
    }
    return `ID #${item}`;
  };

  const renderStatusBadge = (status) => {
    const s = (status || "BORRADOR").toUpperCase();
    if (s === "PUBLICADO") {
      return (
        <span className="bg-[#E6F8ED] text-[#1E7E44] border border-[#BCECCB] font-semibold text-xs rounded-full px-3.5 py-1 inline-flex items-center gap-1.5 shadow-2xs">
          <CheckCircle2 className="w-3.5 h-3.5" />
          Publicado
        </span>
      );
    }
    if (s === "OBSOLETO") {
      return (
        <span className="bg-gray-100 text-gray-700 border border-gray-200 font-semibold text-xs rounded-full px-3.5 py-1 inline-flex items-center gap-1.5 shadow-2xs">
          <Clock className="w-3.5 h-3.5 text-gray-500" />
          Obsoleto
        </span>
      );
    }
    return (
      <span className="bg-[#FEF6E6] text-[#B7791F] border border-[#FDE6BA] font-semibold text-xs rounded-full px-3.5 py-1 inline-flex items-center gap-1.5 shadow-2xs">
        <AlertTriangle className="w-3.5 h-3.5" />
        Borrador (Pendiente)
      </span>
    );
  };

  const renderVerificationBadge = (status) => {
    if (status === "available") {
      return (
        <span className="bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold text-xs rounded-full px-3 py-1 inline-flex items-center gap-1.5">
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
          Disponible
        </span>
      );
    }
    if (status === "unavailable") {
      return (
        <span className="bg-rose-50 text-rose-800 border border-rose-200 font-semibold text-xs rounded-full px-3 py-1 inline-flex items-center gap-1.5">
          <XCircle className="w-3.5 h-3.5 text-rose-600" />
          No disponible
        </span>
      );
    }
    return (
      <span className="bg-amber-50 text-amber-800 border border-amber-200 font-semibold text-xs rounded-full px-3 py-1 inline-flex items-center gap-1.5">
        <HelpCircle className="w-3.5 h-3.5 text-amber-600" />
        Sin verificar
      </span>
    );
  };

  if (loading) {
    return (
      <div className="p-16 text-center text-gray-500">
        <div className="w-8 h-8 border-2 border-[#7f1218] border-t-transparent rounded-full animate-spin mx-auto mb-3"></div>
        <p className="text-xs font-medium">Cargando detalles de la plataforma...</p>
      </div>
    );
  }

  if (error || !platform) {
    return (
      <div className="p-12 text-center bg-white rounded-2xl border border-gray-200 max-w-xl mx-auto space-y-4">
        <AlertTriangle className="w-10 h-10 text-rose-500 mx-auto" />
        <h2 className="text-lg font-bold text-gray-900">Error al cargar la plataforma</h2>
        <p className="text-xs text-gray-500">{error || "No se encontró el recurso solicitado."}</p>
        <button
          onClick={() => router.push("/admin/bases-de-datos")}
          className="bg-[#7f1218] hover:bg-[#6a0f14] text-white px-4 py-2 rounded-xl text-xs font-medium cursor-pointer"
        >
          Volver a Bases de datos
        </button>
      </div>
    );
  }

  const currentStatus = (platform.status || "BORRADOR").toUpperCase();
  const canPublish = currentStatus === "BORRADOR" && isChecklistComplete(publishChecklist);

  return (
    <div className="w-full space-y-6">
      {/* Toast Notification */}
      {actionMessage && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <span>{actionMessage}</span>
          </div>
          <button onClick={() => setActionMessage(null)} className="text-emerald-700 hover:text-emerald-950 font-semibold cursor-pointer">
            Cerrar
          </button>
        </div>
      )}

      {/* Top Bar Navigation & Main Actions */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-gray-200">
        <div className="flex items-center gap-3">
          <button
            onClick={() => router.push("/admin/bases-de-datos")}
            className="p-2 rounded-xl bg-white border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-2xl font-bold text-gray-900 tracking-tight">{capitalizeWords(platform.name)}</h1>
              {renderStatusBadge(platform.status)}
            </div>
            <p className="text-xs text-gray-500 mt-0.5">ID Recurso: #{platform.id}</p>
          </div>
        </div>

        {/* Action buttons (Editar, Publicar, Obsoleto, Reactivar, Eliminar) */}
        <div className="flex items-center gap-2 flex-wrap">
          <Link href={`/admin/bases-de-datos/${platform.id}?edit=true`}>
            <Button variant="outline" className="rounded-xl border-gray-200 text-xs gap-1.5 hover:bg-gray-50 cursor-pointer">
              <Edit3 className="w-3.5 h-3.5 text-gray-600" />
              Editar
            </Button>
          </Link><HelpTip text={"Modifica los datos. Si está publicada, vuelve a borrador al guardar."} className="-ml-1" />

          {currentStatus === "BORRADOR" && (
            <>
            <div className="relative group">
              <Button
                onClick={handlePublish}
                disabled={!canPublish}
                className={`rounded-xl text-white text-xs font-medium gap-1.5 cursor-pointer ${
                  canPublish 
                    ? "bg-emerald-600 hover:bg-emerald-700" 
                    : "bg-gray-300 text-gray-500 cursor-not-allowed"
                }`}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                Publicar
              </Button>
              {!canPublish && (
                <span className="hidden group-hover:block absolute right-0 top-full mt-1 w-64 p-2 bg-[#7f1218] text-white text-[11px] rounded-lg shadow-lg z-20">
                  Para publicar, completa los requisitos de publicación (panel lateral).
                </span>
              )}
            </div>
              <HelpTip text={"Hace visible la plataforma en el portal. Requiere cumplir todos los requisitos."} className="-ml-1" />
            </>
          )}

          {currentStatus === "PUBLICADO" && (
            <><Button
              onClick={handleMarkObsolete}
              className="rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium gap-1.5 cursor-pointer"
            >
              <Clock className="w-3.5 h-3.5" />
              Marcar Obsoleto
            </Button><HelpTip text={"Retira la plataforma del portal sin eliminarla."} className="-ml-1" /></>
          )}

          {currentStatus === "OBSOLETO" && (
            <><Button
              onClick={handleReactivate}
              className="rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium gap-1.5 cursor-pointer"
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              Reactivar a Borrador
            </Button><HelpTip text={"Devuelve la plataforma a borrador para editarla y publicarla de nuevo."} className="-ml-1" /></>
          )}

          <Button
            onClick={() => setDeleteModalOpen(true)}
            className="rounded-xl bg-[#7f1218] hover:bg-[#6a0f14] text-white text-xs font-medium gap-1.5 cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            Eliminar
          </Button><HelpTip text={"Envía la plataforma a eliminadas. Se puede restaurar después."} className="-ml-1" />
        </div>
      </div>

      {/* Grid Overview */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Main Details (2 Cols) */}
        <div className="md:col-span-2 space-y-6">
          {/* Información General Card */}
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4 flex flex-row items-center justify-between">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <Globe className="w-4 h-4 text-[#7f1218]" />
                Información General
              </CardTitle>
              <div>{renderVerificationBadge(verificationStatus)}</div>
            </CardHeader>
            <CardContent className="pt-6 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {/* URL Pública de Acceso con flujo visual de verificación */}
                <div className="sm:col-span-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">URL Pública de Acceso <HelpTip text="Dirección web por la que los usuarios acceden a la plataforma." className="ml-1" /></span>
                    <span className="text-xs text-gray-500">Estado: {renderVerificationBadge(verificationStatus)}</span>
                  </div>
                  {currentLinkReason && (
                    <p className="mt-1 text-[11px] font-medium text-gray-600">Motivo: {currentLinkReason}</p>
                  )}
                  <div className="mt-1.5 p-3 bg-slate-50 border border-slate-200 rounded-xl flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2 min-w-0">
                      <Link2 className="w-4 h-4 text-blue-500 shrink-0" />
                      {platform.public_url ? (
                        <a
                          href={platform.public_url}
                          target="_blank"
                          rel="noreferrer"
                          className="font-semibold text-blue-700 hover:underline text-sm break-all flex items-center gap-1.5"
                        >
                          {platform.public_url}
                          <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                        </a>
                      ) : (
                        <span className="text-slate-400 italic text-sm">Sin URL pública registrada</span>
                      )}
                    </div>
                    <div className="flex flex-wrap justify-end gap-2 shrink-0">
                    {platform.public_url && canCheck && (
                      <><Button
                        size="sm"
                        disabled={isRechecking}
                        onClick={handleCheckLink}
                        className="rounded-lg text-xs bg-[#7f1218] hover:bg-[#6a0f14] text-white font-medium gap-1.5 shrink-0 cursor-pointer"
                      >
                        <RefreshCw className={`w-3.5 h-3.5 ${isRechecking ? "animate-spin" : ""}`} />
                        <span>{isRechecking ? "Verificando..." : "Verificar URL"}</span>
                      </Button><HelpTip text={"Comprueba ahora si la URL pública responde."} className="self-center" /></>
                    )}
                    {canCheck && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={isQueueingAll || verificationStatus !== "available"}
                        onClick={handleCheckAllLinks}
                        title={
                          verificationStatus === "available"
                            ? "Verifica la URL pública y la URL de cada revista asociada a esta plataforma"
                            : "Primero verifica la URL pública: debe estar disponible"
                        }
                        className="rounded-lg text-xs font-medium gap-1.5 shrink-0 cursor-pointer"
                      >
                        <RefreshCw className={`w-3.5 h-3.5 ${isQueueingAll ? "animate-spin" : ""}`} />
                        <span>{isQueueingAll ? "Encolando..." : "Verificar todos los enlaces"}</span>
                      </Button>
                    )}
                    </div>
                  </div>
                  {canCheck === false && (
                    <p className="mt-1 text-[11px] text-gray-500">
                      Verificar enlaces requiere el permiso platforms.platforms.check_link.
                    </p>
                  )}
                  {canCheck && verificationStatus !== "available" && (
                    <p className="mt-1 text-[11px] text-gray-500">
                      &quot;Verificar todos los enlaces&quot; se habilita cuando la URL pública está disponible:
                      si la plataforma no responde, ninguna de sus revistas sirve.
                    </p>
                  )}
                </div>

                {/* Nombre */}
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Nombre</span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="text-sm font-semibold text-slate-900">{capitalizeWords(platform.name)}</span>
                  </div>
                </div>

                {/* Requiere Registro */}
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Requiere Registro <HelpTip text="Indica si el usuario debe crear una cuenta para consultar el contenido." className="ml-1" /></span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg flex items-center">
                    <span className={`inline-block px-2.5 py-1 rounded-md text-xs font-semibold ${platform.requires_registration ? "bg-amber-50 text-amber-800 border border-amber-200/60" : "bg-emerald-50 text-emerald-800 border border-emerald-200/60"}`}>
                      {platform.requires_registration ? "Sí (Registro obligatorio)" : "No (Acceso libre)"}
                    </span>
                  </div>
                </div>

                {/* Acceso a Texto Completo */}
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Acceso a Texto Completo <HelpTip text="Indica si ofrece el documento completo o solo resúmenes." className="ml-1" /></span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg flex items-center">
                    <span className={`inline-block px-2.5 py-1 rounded-md text-xs font-semibold ${platform.has_access_text ? "bg-blue-50 text-blue-700 border border-blue-200/60" : "bg-gray-100 text-gray-700 border border-gray-200"}`}>
                      {platform.has_access_text ? "Sí disponible" : "Únicamente resúmenes / citas"}
                    </span>
                  </div>
                </div>

                {/* Sintaxis Válida */}
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Sintaxis Válida <HelpTip text="Formato que usa el portal para armar búsquedas en esta plataforma." className="ml-1" /></span>
                  <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="text-sm font-semibold text-slate-900">
                      {platform.valid_sintaxis
                        ? typeof platform.valid_sintaxis === "object"
                          ? capitalizeWords(platform.valid_sintaxis.name)
                          : capitalizeWords(catalogs.sintaxis?.find(s => s.id === Number(platform.valid_sintaxis))?.name || "Sin sintaxis")
                        : "Sin sintaxis"}
                    </span>
                  </div>
                </div>
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Imagen</span>
                  <div className="mt-1.5 flex items-center gap-3 rounded-lg bg-slate-50 p-2.5">
                    {platform.url_image ? (
                      <img
                        src={platform.url_image}
                        alt={`Imagen de ${platform.name}`}
                        onError={(event) => {
                          event.currentTarget.style.display = "none";
                          event.currentTarget.nextElementSibling?.classList.remove("hidden");
                        }}
                        className="h-24 w-24 rounded-lg object-cover"
                      />
                    ) : null}
                    <span className={platform.url_image ? "hidden text-xs text-slate-400" : "text-xs text-slate-400"}>Sin imagen</span>
                    <Button asChild variant="outline" className="text-xs">
                      <Link href={`/admin/bases-de-datos/${platform.id}?edit=true`}>Reemplazar / eliminar</Link>
                    </Button>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Configuración de API & Cosecha Card */}
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <ExternalLink className="w-4 h-4 text-amber-600" />
                Configuración de Cosecha
                <HelpTip text="Datos para importar revistas automáticamente desde la API de la plataforma." />
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-1 space-y-4">
              <div className="flex items-center gap-2">
                <span className={`px-2.5 py-1 rounded-full text-xs font-bold ${
                  platform.is_harvestable
                    ? "bg-amber-100 text-amber-800 border border-amber-200"
                    : "bg-gray-100 text-gray-600 border border-gray-200"
                }`}>
                  {platform.is_harvestable ? "Cosechable vía API" : "Solo acceso manual"}
                </span>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">URL Base de API de cosecha <HelpTip text="Dirección de la API desde la que se importan las revistas." className="ml-1" /></span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {platform.base_api_url ? (
                    <a
                      href={platform.base_api_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-blue-600 hover:underline flex items-center gap-1.5 text-sm break-all font-semibold"
                    >
                      {platform.base_api_url}
                      <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                    </a>
                  ) : (
                    <span className="text-slate-400 italic text-sm">Sin URL de API configurada</span>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Historial de Verificaciones de URL (LinkCheckLog) Card */}
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            {/* Las acciones de verificación están junto a la URL pública (arriba). */}
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <History className="w-4 h-4 text-blue-600" />
                Historial de Verificaciones de Enlace
                <HelpTip text="Resultados de las últimas comprobaciones de la URL pública." />
              </CardTitle>
              <CardDescription className="text-xs text-gray-500">
                URL general de la plataforma (vigente e historial)
              </CardDescription>
            </CardHeader>

            <CardContent className="pt-4">
              {linkLogsError ? (
                <div className="py-6 text-center text-rose-600 text-xs">{linkLogsError}</div>
              ) : linkLogs.length === 0 ? (
                <div className="py-6 text-center text-gray-400 text-xs">
                  No hay registros de verificación de enlace aún.
                </div>
              ) : (
                <div className="space-y-2 max-h-56 overflow-y-auto">
                  {linkLogs.map((log, idx) => {
                    const status = linkStatus(log, false);
                    const isCurrent = log.id != null && log.id === currentLinkLogId;
                    return (
                      <div
                        key={log.id || idx}
                        className="p-3 rounded-xl border border-gray-100 bg-gray-50/50 flex items-center justify-between text-xs"
                      >
                        <div className="truncate pr-2">
                          <span className="text-gray-800 block truncate font-semibold">{log.url}</span>
                          <span className="text-[10px] text-gray-400">
                            {log.last_check ? formatDate(log.last_check) : "Nunca comprobada"}
                            {isCurrent ? " · Vigente" : log.id != null && currentLinkLogId != null ? " · Sustituida" : ""}
                          </span>
                          {log.check_reason_display && (
                            <span className="block text-[10px] text-gray-500">Motivo: {log.check_reason_display}</span>
                          )}
                        </div>
                        <span
                          className={`px-2.5 py-1 rounded-full text-[10px] font-bold shrink-0 ${
                            status.state === "success"
                              ? "bg-emerald-100 text-emerald-800"
                              : status.state === "info"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-rose-100 text-rose-800"
                          }`}
                        >
                          {status.state === "success" ? "Disponible" : status.label}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Sidebar Cards (1 Col) */}
        <div className="space-y-6">
          {currentStatus === "BORRADOR" && (
            <PublishChecklist
              items={publishChecklist}
              description="Programas académicos y áreas no son obligatorios para publicar."
            />
          )}

          {/* Clasificación académica (opcional) */}
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <GraduationCap className="w-4 h-4 text-blue-600" />
                Clasificación académica
              </CardTitle>
              <CardDescription className="text-xs text-gray-500">
                Opcional. Las áreas se derivan de los programas.
              </CardDescription>
            </CardHeader>
            <CardContent className="pt-6 space-y-4">
              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Programas académicos <HelpTip text="Programas de la universidad relacionados con la plataforma." className="ml-1" /></span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {Array.isArray(platform.academic_programs) && platform.academic_programs.length > 0 ? (
                    <ul className="flex flex-wrap gap-1.5">
                      {platform.academic_programs.map((program, i) => {
                        const { isManual, isDerived } = originOf(program);
                        return (
                          <li key={(typeof program === "object" && program?.id) || i}>
                            <span
                              aria-disabled={isDerived ? "true" : undefined}
                              className="bg-white border border-gray-200 text-slate-800 font-semibold px-2.5 py-1 rounded-md text-xs inline-flex items-center gap-1.5"
                            >
                              {isDerived && <Lock className="w-3 h-3 text-gray-500" aria-hidden="true" />}
                              {formatItemName(program)}
                              <OriginBadge isManual={isManual} isDerived={isDerived} />
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Clasificación académica opcional.</span>
                  )}
                </div>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Áreas del conocimiento (automáticas) <HelpTip text="Se calculan a partir de los programas académicos." className="ml-1" /></span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {Array.isArray(platform.knowledge_areas) && platform.knowledge_areas.length > 0 ? (
                    <ul className="flex flex-wrap gap-1.5">
                      {platform.knowledge_areas.map((area, i) => {
                        const { isManual, isDerived } = originOf(area);
                        return (
                          <li key={(typeof area === "object" && area?.id) || i}>
                            <span
                              aria-disabled="true"
                              className="bg-white border border-gray-200 text-slate-800 font-semibold px-2.5 py-1 rounded-md text-xs inline-flex items-center gap-1.5"
                            >
                              <Lock className="w-3 h-3 text-gray-500" aria-hidden="true" />
                              {formatItemName(area)}
                              <OriginBadge isManual={isManual} isDerived={isDerived} />
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin áreas derivadas. Puedes publicar sin clasificación.</span>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Clasificación y Relaciones Card */}
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <Building2 className="w-4 h-4 text-emerald-600" />
                Clasificación y Cobertura
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-6 space-y-4">
              {/* Instituciones */}
              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Instituciones</span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {platform.institutions && platform.institutions.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {platform.institutions.map((inst, i) => (
                        <span key={i} className="bg-slate-200/80 text-slate-800 font-semibold px-2.5 py-0.5 rounded-md text-xs">
                          {formatItemName(inst, catalogs.institutions)}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin instituciones asociadas</span>
                  )}
                </div>
              </div>

              {/* Idiomas */}
              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Idiomas</span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {platform.languages && platform.languages.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {platform.languages.map((lang, i) => (
                        <span key={i} className="bg-slate-200/80 text-slate-800 font-semibold px-2.5 py-0.5 rounded-md text-xs">
                          {formatItemName(lang, catalogs.languages)}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin idiomas especificados</span>
                  )}
                </div>
              </div>

              {/* Países */}
              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Países</span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {platform.countries && platform.countries.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {platform.countries.map((country, i) => (
                        <span key={i} className="bg-slate-200/80 text-slate-800 font-semibold px-2.5 py-0.5 rounded-md text-xs">
                          {formatItemName(country, catalogs.countries)}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400 italic text-xs">Sin países especificados</span>
                  )}
                </div>
              </div>

              {/* Tipos de material */}
              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Tipos de material</span>
                <div className="mt-1.5 p-2.5 bg-slate-50 border border-slate-100 rounded-lg">
                  {platform.material_types && platform.material_types.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {platform.material_types.map((mat, i) => (
                        <span key={i} className="bg-slate-200/80 text-slate-800 font-semibold px-2.5 py-0.5 rounded-md text-xs">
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

          {/* Auditoría y Trazabilidad Card */}
          <Card className="rounded-2xl border-gray-200/80 shadow-xs bg-white">
            <CardHeader className="border-b border-gray-100 pb-4">
              <CardTitle className="text-base font-bold text-gray-900 flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-purple-600" />
                Auditoría y Trazabilidad
                <HelpTip text="Quién creó, publicó y modificó por última vez el registro." />
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-6 space-y-3">
              {platform.validated_by != null && (
                <div>
                  <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Validado por <HelpTip text="Usuario que publicó la plataforma." className="ml-1" /></span>
                  <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                    <span className="font-semibold text-slate-900 text-xs block">{resolveUserName(platform.validated_by)}</span>
                    {platform.validated_at && <span className="text-[10px] text-gray-400 block">{formatDate(platform.validated_at)}</span>}
                  </div>
                </div>
              )}

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Creado por <HelpTip text="Usuario que registró la plataforma." className="ml-1" /></span>
                <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                  <span className="font-semibold text-slate-900 text-xs block">{resolveUserName(platform.created_by)}</span>
                  <span className="text-[10px] text-gray-400 block">{formatDate(platform.created_at)}</span>
                </div>
              </div>

              <div>
                <span className="text-xs uppercase tracking-wide text-gray-500 font-semibold block">Última actualización</span>
                <div className="mt-1 p-2 bg-slate-50 border border-slate-100 rounded-lg">
                  <span className="font-semibold text-slate-900 text-xs block">{resolveUserName(platform.updated_by)}</span>
                  <span className="text-[10px] text-gray-400 block">{formatDate(platform.updated_at)}</span>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Delete Modal */}
      <DeleteModal
        isOpen={deleteModalOpen}
        onClose={() => setDeleteModalOpen(false)}
        onConfirm={confirmDelete}
        platformName={platform.name}
        isDeleting={isDeleting}
      />
    </div>
  );
}
