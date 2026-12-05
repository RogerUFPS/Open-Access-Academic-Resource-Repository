"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAccountsApi } from "@/shared/components/AccountsProvider";
import { 
  LayoutGrid, 
  Book, 
  RefreshCw, 
  Bell, 
  Clock, 
  Users, 
  Cpu, 
  Tag, 
  Settings,
  MessageSquare, 
  LogOut, 
  Menu, 
  X 
} from "lucide-react";
import { getLinkAlertsPage } from "@/features/admin/harvesting/harvesting";
import { CONFIRMED_FAILURES_QUERY } from "@/features/admin/harvesting/linkMonitoring";
import LinkAlertsMenu from "@/features/admin/harvesting/components/LinkAlertsMenu";
import { ACCOUNT_FORBIDDEN_EVENT, pendingAccountStep, RECENT_AUTH_REQUIRED_EVENT } from "@/shared/services/apiClient";

const ALERT_POLL_MS = 2 * 60 * 1000;

// Activo si la ruta es la del ítem (o alguna de las que agrupa) o una subruta,
// respetando el límite de segmento: "/admin/chats" no activa "/admin/chatsx".
function isNavItemActive(pathname, item) {
  return [item.href, ...(item.matches ?? [])].some(
    (base) => pathname === base || pathname.startsWith(`${base}/`)
  );
}

export default function AdminLayout({ children, userName = "Usuario" }) {
  return (
    <Suspense fallback={<div role="status" className="p-8">Cargando administración…</div>}>
      <AdminLayoutContent userName={userName}>{children}</AdminLayoutContent>
    </Suspense>
  );
}

function AdminLayoutContent({ children, userName }) {
  const accountsApi = useAccountsApi();
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [sessionError, setSessionError] = useState("");
  const [alertCount, setAlertCount] = useState(0);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [reauthOpen, setReauthOpen] = useState(false);
  const closeAlerts = useCallback(() => setAlertsOpen(false), []);

  // A critical operation needs a fresh login (and MFA). The mutation is not
  // retried: the user signs in again and repeats it consciously.
  useEffect(() => {
    const requireReauthentication = () => setReauthOpen(true);
    window.addEventListener(RECENT_AUTH_REQUIRED_EVENT, requireReauthentication);
    return () => window.removeEventListener(RECENT_AUTH_REQUIRED_EVENT, requireReauthentication);
  }, []);

  // A 403 can mean the account must now change its password or complete MFA
  // (e.g. after a reset). Re-read /auth/me/ and send it to the pending step.
  useEffect(() => {
    let checking = false;
    async function recheckAccount() {
      if (checking) return;
      checking = true;
      try {
        if (pendingAccountStep(await accountsApi.currentUser())) {
          router.replace("/admin/login");
          router.refresh();
        }
      } catch {
        // 401 is handled by the session-expired dialog; other failures keep the page's own error.
      } finally {
        checking = false;
      }
    }
    window.addEventListener(ACCOUNT_FORBIDDEN_EVENT, recheckAccount);
    return () => window.removeEventListener(ACCOUNT_FORBIDDEN_EVENT, recheckAccount);
  }, [accountsApi, router]);

  // Contador de caídas confirmadas vigentes (total_items de la primera página).
  // Sondeo moderado, pausado mientras la pestaña está oculta.
  useEffect(() => {
    const controller = new AbortController();
    let timer = null;
    const loadAlerts = async () => {
      try {
        const page = await getLinkAlertsPage(CONFIRMED_FAILURES_QUERY, { pageSize: 1 }, controller.signal);
        if (!controller.signal.aborted) setAlertCount(page.total_items ?? page.results.length);
      } catch {
        // The notification bell is passive; a temporary API failure should not interrupt navigation.
      }
    };
    const schedule = () => {
      clearInterval(timer);
      timer = document.visibilityState === "visible" ? setInterval(loadAlerts, ALERT_POLL_MS) : null;
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") loadAlerts();
      schedule();
    };
    loadAlerts();
    schedule();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      controller.abort();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);
  
  // Cálculo dinámico de iniciales (De tu versión)
  const userInitials = userName.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part.charAt(0)).join("").toLocaleUpperCase("es");

  async function signOut({ reason } = {}) {
    if (signingOut) return;
    setSigningOut(true);
    setSessionError("");
    try {
      await accountsApi.logout();
      setSidebarOpen(false);
      setReauthOpen(false);
      router.replace(reason ? `/admin/login?motivo=${encodeURIComponent(reason)}` : "/admin/login");
      router.refresh();
    } catch (error) {
      setSessionError(error.message);
      setSigningOut(false);
    }
  }

  // Mapeo de rutas administrativas
  const menuGroups = [
    {
      title: "DIRECTORIO",
      items: [
        { name: "Indicadores", href: "/admin/indicadores", icon: LayoutGrid },
        { name: "Recursos", href: "/admin/bases-de-datos", icon: Book, matches: ["/admin/revistas"] },
        { name: "Cosecha", href: "/admin/cosecha", icon: RefreshCw },
        { name: "Clasificación", href: "/admin/areas-conocimiento", icon: Tag, matches: ["/admin/programas-academicos"] },
      ]
    },
    
    {
      title: "INTELIGENCIA",
      items: [
        { name: "Módulo de IA", href: "/admin/modulo-ia", icon: Cpu },
        { name: "Ejemplos del agente", href: "/admin/ejemplos-agente", icon: Book },
        { name: "Chats", href: "/admin/chats", icon: MessageSquare },
      ]
    },

    {
      title: "ADMINISTRACIÓN",
      items: [
        { name: "Configuración", href: "/admin/catalogo", icon: Settings },
        { name: "Bitácora", href: "/admin/bitacora", icon: Clock },
        { name: "Administrativos", href: "/admin/usuarios", icon: Users },
      ]
    }
  ];

  return (
    <div className="min-h-screen bg-[#F4F5F8] text-gray-900 flex flex-col md:flex-row antialiased font-sans">
      
      <div className="md:hidden bg-[#7f1218] px-4 py-3 flex items-center justify-between sticky top-0 z-40 text-white shadow-md">
        <div className="flex items-center gap-3">
          <Image
            src="/brand/ufps_logo.png"
            alt="Universidad Francisco de Paula Santander"
            width={200}
            height={157}
            priority
            className="h-[34px] w-[44px] object-contain sm:h-[44px] sm:w-[56px]"
          />
          <div>
            <span className="font-semibold text-sm tracking-tight block">Administración Biblioteca</span>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button type="button" onClick={() => setAlertsOpen(true)} aria-haspopup="dialog" aria-label={`Alertas de enlaces${alertCount ? `: ${alertCount} confirmadas` : ""}`} className="relative rounded-lg p-2 text-white hover:bg-white/10">
            <Bell className="h-5 w-5" />
            {alertCount > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-[#F59E0B] px-1 text-center text-[10px] leading-4 font-bold text-[#321B00]">{alertCount > 99 ? "99+" : alertCount}</span>}
          </button>
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="p-2 rounded-lg text-white hover:bg-white/10 focus:outline-none transition-colors"
            aria-label={sidebarOpen ? "Cerrar menú" : "Abrir menú"}
          >
            {sidebarOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>
      </div>

      <aside
        className={`fixed inset-y-0 left-0 z-50 h-dvh w-64 shrink-0 bg-[#7f1218] flex flex-col justify-between transform transition-transform duration-200 ease-in-out md:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        } md:sticky md:top-0 md:self-start md:z-auto`}
      >
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain no-scrollbar pb-6">
          <div className="p-6 flex items-center gap-3">
            <Image
             src="/brand/ufps_logo.png"
             alt="Universidad Francisco de Paula Santander"
             width={200}
             height={157}
             priority
             className="h-[34px] w-[44px] object-contain sm:h-[44px] sm:w-[56px]"
            />
            <div>
              <h1 className="font-medium text-white text-base tracking-tight leading-none">Administración</h1>
              <p className="text-[11px] text-white/70 mt-1">Biblioteca Eduardo Cote Lamus</p>
            </div>
          </div>

          {/* Navigation Groups */}
          <div className="px-3 space-y-6">
            {menuGroups.map((group, groupIndex) => (
              <nav key={groupIndex} className="space-y-1">
                <p className="px-4 text-[10px] font-bold text-white/50 uppercase tracking-widest mb-3">
                  {group.title}
                </p>
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = isNavItemActive(pathname, item);

                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      // Sin precarga: cada petición de precarga ejecuta el
                      // layout del panel (valida la sesión) y Next las repite
                      // tras cada Server Action. Las vistas ya visitadas se
                      // reutilizan igual gracias a staleTimes y a TanStack Query.
                      prefetch={false}
                      onClick={() => setSidebarOpen(false)}
                      className={`flex items-center gap-3 px-4 py-2.5 rounded-xl text-sm font-medium transition-all relative ${
                        isActive
                          ? "bg-white/15 text-white"
                          : "text-white/70 hover:bg-white/5 hover:text-white"
                      }`}
                    >
                      {/* Indicador visual lateral para la ruta activa */}
                      {isActive && (
                        <div className="absolute left-0 top-1/2 -translate-y-1/2 w-1 h-6 bg-white rounded-r-md" />
                      )}
                      <Icon className={`w-4 h-4 ${isActive ? "text-white" : "text-white/70"}`} />
                      <span>{item.name}</span>
                    </Link>
                  );
                })}
              </nav>
            ))}
          </div>
        </div>

        {/* User Footer - Conservando tu lógica dinámica y accesibilidad pero con el color de texto oscuro */}
        <div className="shrink-0 p-4 mt-auto">
          <button type="button" aria-haspopup="dialog" onClick={() => { setSidebarOpen(false); setAlertsOpen(true); }} className="mb-3 flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm font-medium text-white/85 transition-colors hover:bg-white/10 hover:text-white">
            <span className="relative inline-flex"><Bell className="h-4 w-4" />{alertCount > 0 && <span className="absolute -right-2 -top-2 h-2.5 w-2.5 rounded-full border border-[#7f1218] bg-[#F59E0B]" />}</span>
            <span>Alertas de enlaces</span>
            {alertCount > 0 && <span className="ml-auto rounded-full bg-[#F59E0B] px-2 py-0.5 text-xs font-bold text-[#321B00]">{alertCount > 99 ? "99+" : alertCount}</span>}
          </button>
          <button type="button" onClick={() => signOut()} disabled={signingOut} aria-label={`Cerrar sesión de ${userName}`} className="w-full text-left disabled:opacity-60">
            <div className="flex items-center justify-between p-3 rounded-xl bg-white/10 hover:bg-white/15 transition-colors cursor-pointer group">
              <div className="min-w-0 flex items-center gap-3">
                <div aria-hidden="true" className="w-9 h-9 rounded-full bg-[#EADDD7] text-[#7f1218] font-medium text-sm flex items-center justify-center shrink-0">
                  {userInitials}
                </div>
                <div className="min-w-0">
                  <p title={userName} className="text-sm font-medium text-white truncate">{userName}</p>
                  <p className="text-[11px] text-white/70 group-hover:text-white/90 transition-colors truncate">
                    {signingOut ? "Cerrando sesión…" : "Cerrar sesión"}
                  </p>
                </div>
              </div>
              <LogOut className="ml-2 w-4 h-4 shrink-0 text-white/70 group-hover:text-white transition-colors" />
            </div>
          </button>
          {sessionError && <p role="alert" className="mt-2 text-xs text-white">{sessionError}</p>}
        </div>
      </aside>

      {/* Backdrop overlay for mobile sidebar */}
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 bg-black/40 z-40 md:hidden backdrop-blur-sm"
        />
      )}

      <LinkAlertsMenu open={alertsOpen} onClose={closeAlerts} />

      {reauthOpen && (
        <div className="fixed inset-0 z-[90] flex items-center justify-center bg-[#1F242E]/60 px-4">
          <div role="alertdialog" aria-modal="true" aria-labelledby="reauth-title" aria-describedby="reauth-description" className="w-full max-w-md rounded-xl border border-[#E5E7EB] bg-white p-6 shadow-2xl">
            <h2 id="reauth-title" className="text-xl font-bold text-[#1F242E]">Vuelve a autenticarte</h2>
            <p id="reauth-description" className="mt-2 text-sm leading-6 text-[#4B5563]">
              Esta operación es crítica y requiere un inicio de sesión reciente. Cierra la sesión, vuelve a ingresar
              {" "}(con verificación en dos pasos si aplica) y repite la operación. No se realizó ningún cambio.
            </p>
            {sessionError && <p role="alert" className="mt-3 text-sm text-red-700">{sessionError}</p>}
            <div className="mt-5 flex flex-wrap justify-end gap-3">
              <button type="button" onClick={() => setReauthOpen(false)} disabled={signingOut} className="rounded-md border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-60">Ahora no</button>
              <button type="button" onClick={() => signOut({ reason: "reautenticacion" })} disabled={signingOut} className="rounded-md bg-[#7f1218] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#6a0f14] disabled:opacity-60">{signingOut ? "Cerrando sesión…" : "Cerrar sesión e iniciar de nuevo"}</button>
            </div>
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <main className="flex-1 min-w-0 p-4 md:p-8 w-full max-w-7xl mx-auto [&_h1]:mt-0 [&_h1]:text-2xl [&_h1]:leading-8 sm:[&_h1]:text-3xl sm:[&_h1]:leading-9">
        {children}
      </main>
    </div>
  );
}
