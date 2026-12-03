"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { platformService } from "../services/platformService";
import { useToast } from "@/components/ui/use-toast";
import { capitalizeWords } from "@/lib/utils";
import { clampPage, sanitizePageValue } from "@/shared/utils/pagination";
import { extractApiErrorText } from "@/shared/services/apiClient";
import { queryKeys } from "@/shared/query/queryKeys";
import DeleteModal from "./DeleteModal";
import {
  Plus,
  Search,
  CheckCircle,
  AlertCircle,
  Archive,
  Link2,
  Trash2,
  Eye,
  Edit3,
  ChevronLeft,
  ChevronRight,
  UploadCloud,
  Clock,
  RefreshCw,
  RotateCcw
} from "lucide-react";
import HelpTip, { WithHelp } from "@/shared/components/HelpTip";

export default function DatabaseTable() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [actionSuccess, setActionSuccess] = useState(null);
  const { toast } = useToast();

  // Pagination metadata
  const [page, setPage] = useState(1);
  const [pageInput, setPageInput] = useState("1");

  // Search input state with Debounce
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");

  // Filters state
  const [statusFilter, setStatusFilter] = useState("all");
  const [registrationFilter, setRegistrationFilter] = useState("");
  const [accessTextFilter, setAccessTextFilter] = useState("");
  const [ordering, setOrdering] = useState("-updated_at");
  const [showArchived, setShowArchived] = useState(false);

  // Modals state
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [selectedPlatform, setSelectedPlatform] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);

  // Debounce handler (400ms delay) to prevent firing fetch on every keypress
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 400);

    return () => clearTimeout(handler);
  }, [searchInput]);

  // Lista en caché por combinación de filtros: al volver a esta pestaña se
  // muestra lo último visto y se revalida en segundo plano.
  const listParams = showArchived
    ? { archived: true, search: debouncedSearch, page, ordering }
    : {
        page,
        ordering,
        ...(debouncedSearch && { search: debouncedSearch }),
        ...(statusFilter && statusFilter !== "all" && { status: statusFilter }),
        ...(registrationFilter && { requires_registration: registrationFilter }),
        ...(accessTextFilter && { has_access_text: accessTextFilter }),
      };
  const platformsQuery = useQuery({
    queryKey: queryKeys.platforms.list(listParams),
    queryFn: async () => {
      const { archived, ...params } = listParams;
      const data = archived
        ? await platformService.getArchivedPlatforms(params)
        : await platformService.getPlatforms(params);
      const isVisible = (platform) => archived ? platform.deleted_at : !platform.deleted_at;

      if (Array.isArray(data)) {
        const items = data.filter(isVisible);
        return { items, totalItems: items.length, totalPages: 1 };
      }
      if (data && Array.isArray(data.results)) {
        const items = data.results.filter(isVisible);
        return {
          items,
          totalItems: data.total_items || data.count || items.length,
          totalPages: data.total_pages || Math.ceil((data.total_items || data.results.length) / (data.page_size || 10)) || 1,
        };
      }
      return { items: [], totalItems: 0, totalPages: 1 };
    },
  });

  const platforms = platformsQuery.data?.items ?? [];
  const totalItems = platformsQuery.data?.totalItems ?? 0;
  const totalPages = platformsQuery.data?.totalPages ?? 1;
  // Solo hay spinner cuando no existe nada en caché para estos filtros.
  const loading = platformsQuery.isPending || (platformsQuery.isError && platformsQuery.isFetching);
  const error = platformsQuery.isError && !platformsQuery.isFetching
    ? platformsQuery.error?.message || "Error al cargar las plataformas del servidor."
    : null;

  useEffect(() => {
    if (platformsQuery.error) console.error("Error fetching platforms:", platformsQuery.error);
  }, [platformsQuery.error]);

  // El campo de página sigue a la página real cuando cambian los datos.
  const pageSync = platformsQuery.data ? `${page}/${totalPages}` : null;
  const [syncedPage, setSyncedPage] = useState(null);
  if (pageSync && pageSync !== syncedPage) {
    setSyncedPage(pageSync);
    setPageInput(String(clampPage(page, totalPages)));
  }

  const fetchPlatforms = () => queryClient.invalidateQueries({ queryKey: queryKeys.platforms.all });

  const handlePageSubmit = () => {
    const result = sanitizePageValue(pageInput, totalPages);
    if (!result.valid) {
      setPageInput(String(clampPage(page, totalPages)));
      return;
    }
    const nextPage = result.page;
    if (nextPage !== page) setPage(nextPage);
    setPageInput(String(nextPage));
  };

  const showSuccess = (msg) => {
    setActionSuccess(msg);
    setTimeout(() => setActionSuccess(null), 4000);
  };

  // State Transitions
  const handlePublish = async (id, name) => {
    try {
      await platformService.publishPlatform(id);
      showSuccess(`Plataforma "${name}" publicada con éxito.`);
      fetchPlatforms();
    } catch (err) {
      const detail = extractApiErrorText(err.data);
      const fields = err.data && typeof err.data === "object"
        ? Object.entries(err.data).filter(([key]) => !["detail", "message", "error"].includes(key)).map(([key, value]) =>
            ({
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
            })
          )
        : [];
      toast({
        title: `No se pudo publicar “${name}”.`,
        description: fields.length ? (
          <div>
            <p className="mb-2 font-medium">Complete los siguientes datos:</p>
            <ul className="list-disc space-y-1.5 pl-4">
              {fields.map((item, index) => (
                <li key={`${item.field}-${index}`}>
                  <span className="font-semibold">{item.field}:</span> {item.message}
                </li>
              ))}
            </ul>
          </div>
        ) : detail || err.message || "No se pudo publicar.",
        variant: "destructive",
        duration: 9000,
      });
    }
  };

  const handleMarkObsolete = async (id, name) => {
    try {
      await platformService.markObsoletePlatform(id);
      showSuccess(`Plataforma "${name}" marcada como obsoleta.`);
      fetchPlatforms();
    } catch (err) {
      alert(`Error al marcar como obsoleta: ${err.message}`);
    }
  };

  const handleReactivate = async (id, name) => {
    try {
      await platformService.reactivatePlatform(id);
      showSuccess(`Plataforma "${name}" reactivada a borrador.`);
      fetchPlatforms();
    } catch (err) {
      alert(`Error al reactivar: ${err.message}`);
    }
  };

  const handleRestore = async (id, name) => {
    try {
      await platformService.restorePlatform(id);
      showSuccess(`Plataforma "${name}" restaurada desde archivadas.`);
      fetchPlatforms();
    } catch (err) {
      alert(`Error al restaurar: ${err.message}`);
    }
  };

  const toggleArchivedView = () => {
    setShowArchived((current) => !current);
    setPage(1);
    setPageInput("1");
  };

  const confirmDelete = async (explanation) => {
    if (!selectedPlatform) return;
    setIsDeleting(true);
    try {
      await platformService.deletePlatform(selectedPlatform.id, explanation);
      showSuccess(`Plataforma "${selectedPlatform.name}" eliminada.`);
      setDeleteModalOpen(false);
      setSelectedPlatform(null);
      fetchPlatforms();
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
      const d = new Date(dateStr);
      return d.toLocaleDateString("es-ES", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
    } catch {
      return dateStr;
    }
  };

  const renderStatusBadge = (status) => {
    const s = (status || "BORRADOR").toUpperCase();
    if (s === "PUBLICADO") {
      return (
        <span className="bg-[#E6F8ED] text-[#1E7E44] border border-[#BCECCB] font-semibold text-xs rounded-full px-3 py-0.5 inline-flex items-center gap-1">
          Publicado
        </span>
      );
    }
    if (s === "OBSOLETO") {
      return (
        <span className="bg-gray-100 text-gray-600 border border-gray-200 font-semibold text-xs rounded-full px-3 py-0.5 inline-flex items-center gap-1">
          Obsoleto
        </span>
      );
    }
    if (s === "ARCHIVADO" || showArchived) {
      return (
        <span className="bg-rose-50 text-rose-700 border border-rose-200 font-semibold text-xs rounded-full px-3 py-0.5 inline-flex items-center gap-1">
          Archivado
        </span>
      );
    }
    return (
      <span className="bg-[#FEF6E6] text-[#B7791F] border border-[#FDE6BA] font-semibold text-xs rounded-full px-3 py-0.5 inline-flex items-center gap-1">
        Pendiente
      </span>
    );
  };

  return (
    <div className="space-y-6">
      {/* Toast Alert */}
      {actionSuccess && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm font-medium flex items-center justify-between shadow-xs animate-in fade-in">
          <div className="flex items-center gap-2">
            <CheckCircle className="w-5 h-5 text-emerald-600 shrink-0" />
            <span>{actionSuccess}</span>
          </div>
          <button onClick={() => setActionSuccess(null)} className="text-emerald-600 hover:text-emerald-900 text-xs font-semibold cursor-pointer">
            Cerrar
          </button>
        </div>
      )}
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-gray-900 tracking-tight">
            {showArchived ? "Bases de datos eliminadas" : "Bases de datos"}
            <HelpTip text={showArchived ? "Plataformas eliminadas. Puedes restaurarlas al listado activo." : "Plataformas y bases de datos que se muestran en el directorio público."} className="ml-2" />
          </h1>
        </div>
        {showArchived ? (
          <button
            onClick={toggleArchivedView}
            className="bg-white border border-gray-200 text-gray-700 hover:bg-gray-50 font-medium text-sm rounded-lg px-3.5 py-2.5 flex items-center gap-2 shadow-2xs transition-all cursor-pointer"
          >
            <RotateCcw className="w-4 h-4" />
            <span>Volver al listado activo</span>
          </button>
        ) : (
          <div className="flex items-center gap-2 flex-wrap">
            <button
              onClick={toggleArchivedView}
              className="bg-white border border-gray-200 text-gray-700 hover:bg-gray-50 font-medium text-sm rounded-lg px-3.5 py-2.5 flex items-center gap-2 shadow-2xs transition-all cursor-pointer"
              title="Ver bases de datos eliminadas"
            >
              <Archive className="w-4 h-4 text-gray-600" />
              <span>Ver eliminadas</span>
            </button><HelpTip text={"Muestra las plataformas eliminadas para consultarlas o restaurarlas."} />
            <Link href="/admin/bases-de-datos/nueva">
              <button className="bg-[#7f1218] hover:bg-[#6a0f14] text-white font-medium text-sm rounded-lg px-4 py-2.5 flex items-center gap-2 shadow-xs transition-all cursor-pointer">
                <Plus className="w-4 h-4" />
                <span>Nuevo recurso</span>
              </button>
            </Link><HelpTip text={"Registra una nueva plataforma. Se crea como borrador hasta publicarla."} />
          </div>
        )}
      </div>

      {/* Navigation Tabs Bar */}
      {!showArchived &&
      <div className="bg-[#EFEFEF]/60 p-1 rounded-xl inline-flex items-center gap-1 border border-gray-200/50">
        <button className="bg-white text-[#7f1218] font-semibold text-xs px-5 py-2 rounded-lg shadow-2xs transition-all border border-gray-200/60">
          Bases de datos
        </button>
        <Link href="/admin/revistas">
          <button className="text-gray-500 hover:text-gray-800 font-medium text-xs px-5 py-2 rounded-lg transition-all hover:bg-white/50">
            Revistas
          </button>
        </Link>
      </div>
      }

      {/* Filters Bar with Debounced Search Input */}
      {!showArchived &&
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        {/* Buscar con Debounce 400ms */}
        <div className="bg-white border border-gray-200 rounded-xl p-2.5 shadow-2xs flex flex-col justify-center focus-within:border-gray-400">
          <WithHelp help={"Filtra por nombre, institución o URL mientras escribes."}><label className="text-[10px] text-gray-400 font-medium tracking-wide uppercase block">Buscar</label></WithHelp>
          <div className="flex items-center gap-2">
            <Search className="w-3.5 h-3.5 text-gray-400 shrink-0" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Nombre, institución o URL"
              className="w-full text-xs text-gray-800 placeholder:text-gray-400 outline-none bg-transparent"
            />
          </div>
        </div>

        {/* Registro */}
        <div className="bg-white border border-gray-200 rounded-xl p-2.5 shadow-2xs flex flex-col justify-center">
          <WithHelp help={"Filtra según si la plataforma exige crear cuenta para consultarla."}><label className="text-[10px] text-gray-400 font-medium tracking-wide uppercase block">Registro</label></WithHelp>
          <select
            value={registrationFilter}
            onChange={(e) => {
              setRegistrationFilter(e.target.value);
              setPage(1);
            }}
            className="w-full text-xs text-gray-700 outline-none bg-transparent cursor-pointer font-medium"
          >
            <option value="">Todas las instituciones ▾</option>
            <option value="true">Requiere registro</option>
            <option value="false">Acceso libre</option>
          </select>
        </div>

        {/* Tipo de acceso */}
        <div className="bg-white border border-gray-200 rounded-xl p-2.5 shadow-2xs flex flex-col justify-center">
          <WithHelp help={"Filtra según si ofrece texto completo o solo resúmenes."}><label className="text-[10px] text-gray-400 font-medium tracking-wide uppercase block">Tipo de acceso</label></WithHelp>
          <select
            value={accessTextFilter}
            onChange={(e) => {
              setAccessTextFilter(e.target.value);
              setPage(1);
            }}
            className="w-full text-xs text-gray-700 outline-none bg-transparent cursor-pointer font-medium"
          >
            <option value="">Cualquier acceso ▾</option>
            <option value="true">Con texto completo</option>
            <option value="false">Sin texto completo</option>
          </select>
        </div>

        {/* Estado */}
        <div className="bg-white border border-gray-200 rounded-xl p-2.5 shadow-2xs flex flex-col justify-center">
          <WithHelp help={"Borrador: no visible. Publicado: visible en el portal. Obsoleto: retirado."}><label className="text-[10px] text-gray-400 font-medium tracking-wide uppercase block">Estado</label></WithHelp>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="w-full text-xs text-gray-700 outline-none bg-transparent cursor-pointer font-medium"
          >
            <option value="all">Todos los estados ▾</option>
            <option value="borrador">Pendientes (Borrador)</option>
            <option value="publicado">Publicados</option>
            <option value="obsoleto">Obsoletos</option>
          </select>
        </div>
      </div>
      }

      {/* Table Container */}
      <div className="bg-white rounded-2xl border border-gray-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-gray-100/90 text-[11px] font-bold text-gray-500 uppercase tracking-wider border-b border-gray-200/60">
                <th className="py-3 px-6">RECURSO</th>
                <th className="py-3 px-6">TIPO</th>
                <th className="py-3 px-6">ESTADO <HelpTip text="Borrador: no visible. Publicado: visible en el portal. Obsoleto: retirado." className="ml-1" /></th>
                <th className="py-3 px-6">ÚLTIMA REVISIÓN <HelpTip text="Fecha de la última modificación del registro." className="ml-1" /></th>
                <th className="py-3 px-6 text-center">ACCIONES <HelpTip text="Ver, editar, publicar, marcar obsoleta o eliminar. Pasa el cursor sobre cada ícono para ver su nombre." className="ml-1" /></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 text-xs">
              {loading ? (
                [1, 2, 3, 4, 5].map((i) => (
                  <tr key={i} className="animate-pulse">
                    <td className="py-4 px-6"><div className="h-4 bg-gray-200 rounded w-32"></div></td>
                    <td className="py-4 px-6"><div className="h-4 bg-gray-200 rounded w-24"></div></td>
                    <td className="py-4 px-6"><div className="h-4 bg-gray-200 rounded w-16"></div></td>
                    <td className="py-4 px-6"><div className="h-4 bg-gray-200 rounded w-20"></div></td>
                    <td className="py-4 px-6 text-center"><div className="h-6 bg-gray-200 rounded w-28 mx-auto"></div></td>
                  </tr>
                ))
              ) : error ? (
                <tr>
                  <td colSpan={5} className="py-8 px-6 text-center text-rose-600 bg-rose-50/30">
                    <AlertCircle className="w-6 h-6 mx-auto mb-2 text-rose-500" />
                    <p className="font-semibold text-sm">{error}</p>
                    <button
                      onClick={fetchPlatforms}
                      className="mt-3 text-xs bg-rose-100 text-rose-700 px-3 py-1.5 rounded-lg hover:bg-rose-200 transition-colors cursor-pointer"
                    >
                      Reintentar conexión
                    </button>
                  </td>
                </tr>
              ) : platforms.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-12 px-6 text-center text-gray-500">
                    <Archive className="w-8 h-8 mx-auto mb-2 text-gray-300" />
                    <p className="font-medium text-sm text-gray-700">No se encontraron plataformas</p>
                    <p className="text-xs text-gray-400 mt-1">
                      {showArchived
                        ? "No hay bases de datos eliminadas para mostrar."
                        : "Prueba a cambiar los filtros o agregar un nuevo recurso."}
                    </p>
                  </td>
                </tr>
              ) : (
                platforms.map((platform) => {
                  const currentStatus = (platform.status || "BORRADOR").toUpperCase();

                  return (
                    <tr key={platform.id} className="hover:bg-gray-50/60 transition-colors">
                      {/* Recurso (No img preview) */}
                      <td className="py-4 px-6 font-semibold text-gray-900">
                        <div>
                          <span className="block font-semibold text-gray-900">{capitalizeWords(platform.name)}</span>
                          {platform.public_url && (
                            <span className="text-[10px] text-blue-500 block truncate max-w-[220px]">
                              {platform.public_url}
                            </span>
                          )}
                        </div>
                      </td>

                      {/* Tipo */}
                      <td className="py-4 px-6 text-gray-600 font-medium">Base de datos</td>

                      {/* Estado */}
                      <td className="py-4 px-6">{renderStatusBadge(platform.status)}</td>

                      {/* Última revisión */}
                      <td className="py-4 px-6 text-gray-600 font-medium">
                        {formatDate(platform.updated_at || platform.created_at)}
                      </td>

                      {/* Acciones con ICONOS */}
                      <td className="py-4 px-6">
                        <div className="flex items-center justify-center gap-1.5">
                          {/* Ver (Ojo) */}
                          {!showArchived && <Link href={`/admin/bases-de-datos/${platform.id}`}>
                            <button
                              title="Ver detalle de la plataforma"
                              className="p-1.5 rounded-lg border border-gray-200 text-gray-600 hover:bg-[#7f1218] hover:text-white hover:border-[#7f1218] transition-all cursor-pointer"
                            >
                              <Eye className="w-4 h-4" />
                            </button>
                          </Link>}

                          {/* Editar (Lápiz) */}
                          {!showArchived && <Link href={`/admin/bases-de-datos/${platform.id}?edit=true`}>
                            <button
                              title="Editar información de la plataforma"
                              className="p-1.5 rounded-lg border border-blue-200 text-blue-600 hover:bg-[#7f1218] hover:text-white hover:border-[#7f1218] transition-all cursor-pointer"
                            >
                              <Edit3 className="w-4 h-4" />
                            </button>
                          </Link>}

                          {/* Acciones según Estado */}
                          {showArchived ? (
                            <button
                              onClick={() => handleRestore(platform.id, platform.name)}
                              title="Restaurar plataforma"
                              className="p-1.5 rounded-lg border border-emerald-200 text-emerald-600 hover:bg-emerald-600 hover:text-white hover:border-emerald-600 transition-all cursor-pointer"
                            >
                              <RotateCcw className="w-4 h-4" />
                            </button>
                          ) : (
                            <>
                              {currentStatus === "BORRADOR" && (
                                <button
                                  onClick={() => handlePublish(platform.id, platform.name)}
                                  title="Publicar plataforma"
                                  className="p-1.5 rounded-lg border border-emerald-200 text-emerald-600 hover:bg-emerald-600 hover:text-white hover:border-emerald-600 transition-all cursor-pointer"
                                >
                                  <UploadCloud className="w-4 h-4" />
                                </button>
                              )}

                              {currentStatus === "PUBLICADO" && (
                                <button
                                  onClick={() => handleMarkObsolete(platform.id, platform.name)}
                                  title="Marcar como obsoleta"
                                  className="p-1.5 rounded-lg border border-amber-200 text-amber-600 hover:bg-amber-600 hover:text-white hover:border-amber-600 transition-all cursor-pointer"
                                >
                                  <Clock className="w-4 h-4" />
                                </button>
                              )}

                              {currentStatus === "OBSOLETO" && (
                                <button
                                  onClick={() => handleReactivate(platform.id, platform.name)}
                                  title="Reactivar plataforma a borrador"
                                  className="p-1.5 rounded-lg border border-blue-200 text-blue-600 hover:bg-blue-600 hover:text-white hover:border-blue-600 transition-all cursor-pointer"
                                >
                                  <RefreshCw className="w-4 h-4" />
                                </button>
                              )}

                              {/* Eliminar (Caneca) */}
                              <button
                                onClick={() => {
                                  setSelectedPlatform(platform);
                                  setDeleteModalOpen(true);
                                }}
                                title="Eliminar plataforma"
                                className="p-1.5 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-600 hover:text-white hover:border-rose-600 transition-all cursor-pointer"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        {!loading && platforms.length > 0 && (
          <div className="px-6 py-4 border-t border-gray-100 bg-gray-50/50 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-gray-500">
            <div>
              Mostrando <span className="font-semibold text-gray-800">{platforms.length}</span> de{" "}
              <span className="font-semibold text-gray-800">{totalItems}</span> recursos
            </div>
            <div className="flex items-center gap-2">
              <button
                disabled={page <= 1}
                onClick={() => {
                  const nextPage = clampPage(page - 1, totalPages);
                  setPage(nextPage);
                  setPageInput(String(nextPage));
                }}
                className="p-1.5 rounded-lg border border-gray-200 text-gray-600 hover:bg-white disabled:opacity-40 disabled:cursor-not-allowed transition-all cursor-pointer"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <label className="flex items-center gap-2 font-medium text-gray-700">
                <span>Página</span>
                <input
                  aria-label="Número de página actual"
                  type="number"
                  min={1}
                  max={totalPages}
                  value={pageInput}
                  onChange={(event) => setPageInput(event.target.value)}
                  onBlur={() => setPageInput(String(clampPage(page, totalPages)))}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      handlePageSubmit();
                    }
                  }}
                  className="w-12 rounded border border-gray-200 bg-white px-1 py-1 text-center text-xs font-medium text-gray-800 outline-none focus:border-[#7f1218]"
                />
                <span>de {totalPages}</span>
              </label>
              <button
                disabled={page >= totalPages}
                onClick={() => {
                  const nextPage = clampPage(page + 1, totalPages);
                  setPage(nextPage);
                  setPageInput(String(nextPage));
                }}
                className="p-1.5 rounded-lg border border-gray-200 text-gray-600 hover:bg-white disabled:opacity-40 disabled:cursor-not-allowed transition-all cursor-pointer"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Delete Modal */}
      <DeleteModal
        isOpen={deleteModalOpen}
        onClose={() => {
          setDeleteModalOpen(false);
          setSelectedPlatform(null);
        }}
        onConfirm={confirmDelete}
        platformName={selectedPlatform?.name}
        isDeleting={isDeleting}
      />

    </div>
  );
}
