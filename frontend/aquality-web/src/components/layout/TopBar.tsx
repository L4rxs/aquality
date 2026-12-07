// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useId, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronDown, Check, Plus, LogOut, LayoutDashboard, ScanSearch } from "lucide-react";
import { DEMO_MODE } from "@/lib/demo";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { useScenarioStore } from "@/store/scenarioStore";
import { useAnomalias } from "@/hooks/useAnomalias";
import { useEstadoPresion } from "@/hooks/useEstadoPresion";
import { useRedes } from "@/hooks/useRedes";
import InsigniaDemostracion from "@/components/InsigniaDemostracion";
import { useUsuarioActual } from "@/hooks/useUsuarioActual";
import { cerrarSesion } from "@/lib/api/client";
import AqualityLogo from "@/components/brand/AqualityLogo";
import { instanteColombia } from "@/lib/format";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

// Módulos de la plataforma, en el orden de uso del operador.
const MODULES = [
  { path: "/mapa", name: "Mapa" },
  { path: "/telemetria", name: "Telemetría" },
  { path: "/stumpy", name: "Anomalías" },
  { path: "/nhits", name: "Pronóstico" },
  { path: "/escenarios", name: "Escenarios" },
  { path: "/watermain", name: "Cierres" },
  { path: "/telecontrol", name: "Telecontrol" },
  { path: "/visitas", name: "Visitas" },
  { path: "/campo", name: "Campo" },
  { path: "/calibracion", name: "Calibración" },
  { path: "/auditoria", name: "Auditoría" },
  { path: "/balance", name: "Balance" },
  { path: "/calidad", name: "Calidad" },
  { path: "/reportes", name: "Reportes" },
];

// Módulos que trabajan sobre una sola red: la barra no ofrece "Todas las
// redes" y muestra la red con la que se calcula (paso 0 de F6).
const RUTAS_CON_RED = ["/watermain", "/calibracion", "/visitas"];

/**
 * Barra superior de la sala de control: marca, red activa, módulos, alarmas y hora.
 * Es todo grafito; el color aparece solo cuando hay algo anormal (alarmas, sin conexión).
 */
type TopBarProps = {
  /** Flotante sobre el mapa (plataforma) o en el flujo de la página (hub). */
  floating?: boolean;
  /** El hub siempre muestra una red concreta: sin "Todas las redes". */
  requireNetwork?: boolean;
};

export default function TopBar({ floating = true, requireNetwork: requireProp = false }: TopBarProps) {
  const pathname = usePathname();
  const requireNetwork = requireProp || RUTAS_CON_RED.includes(pathname);
  // "Accesos" (bloqueos de login, F6) solo se ofrece al admin; el backend lo exige igual
  const { data: usuario } = useUsuarioActual();
  const firma = usuario?.rol_nombre === "admin" || usuario?.rol_nombre === "ingeniero" ? [{ path: "/firma", name: "Firma" }] : [];
  const admin = usuario?.rol_nombre === "admin" ? [{ path: "/usuarios", name: "Usuarios" }, { path: "/accesos", name: "Accesos" }] : [];
  const modulos = [...MODULES, ...firma, ...admin];
  const router = useRouter();
  const idAvisoDemo = useId();

  const isBackendConnected = useUIStore((s) => s.isBackendConnected);
  const setAlarmCount = useUIStore((s) => s.setAlarmCount);
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const simulationDate = useScenarioStore((s) => s.simulationDate);
  const simulationHour = useScenarioStore((s) => s.simulationHour);

  // Solo redes reales del backend (sin lista quemada si la API falla)
  const { data: redes, isError: redesError } = useRedes();
  const listaRedes = redes ?? [];
  const networkId = requireNetwork ? selectedNetworkId ?? 1 : selectedNetworkId;
  const redActiva = listaRedes.find((r) => r.id === networkId);

  const { data: anomalias } = useAnomalias(selectedNetworkId || 1);
  const { data: estadoPresion } = useEstadoPresion(selectedNetworkId);

  // Alarmas vigentes a la hora de simulación, separadas por severidad
  const conteo = useMemo(() => {
    const result = { critical: 0, warning: 0, info: 0 };
    const simTime = instanteColombia(simulationDate, simulationHour);
    for (const a of anomalias ?? []) {
      if (new Date(a.creada_en) <= simTime) result[a.severidad] += 1;
    }
    // Paso 0 de F9: las alertas de presión de la última simulación cuentan con
    // la misma forma que en el mapa (■ bajo la mínima, ▲ sobre la máxima).
    for (const a of estadoPresion?.alertas ?? []) {
      result[a.tipo === "presion_baja" ? "critical" : "warning"] += 1;
    }
    return result;
  }, [anomalias, estadoPresion, simulationDate, simulationHour]);

  useEffect(() => {
    setAlarmCount(conteo.critical + conteo.warning + conteo.info);
  }, [conteo, setAlarmCount]);

  // Reloj local (hora de Colombia)
  const [time, setTime] = useState<{ hm: string; s: string } | null>(null);
  useEffect(() => {
    const update = () => {
      const parts = new Date()
        .toLocaleTimeString("es-CO", {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false,
          timeZone: "America/Bogota",
        })
        .split(":");
      setTime({ hm: `${parts[0]}:${parts[1]}`, s: parts[2] });
    };
    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <header
      className={`z-50 flex h-14 shrink-0 items-center gap-3 border-b border-line bg-surface-card px-4 text-[15px] text-fg select-none ${
        floating ? "absolute inset-x-0 top-0" : "relative"
      }`}
    >
      <AqualityLogo href="/overview" wordmark={false} size={30} label="AQUALITY: ir al centro de operaciones" />

      {/* Red activa */}
      <DropdownMenu>
        <DropdownMenuTrigger
          title="Red / Proyecto"
          className="flex h-10 shrink-0 cursor-pointer items-center gap-2 rounded-md bg-surface-raised px-3 font-semibold transition-colors hover:bg-line"
        >
          {/* F24a (axe, WCAG 2.5.3): el nombre accesible contiene el texto visible */}
          <span className="sr-only">Seleccionar red hidráulica: </span>
          <span className="max-w-[160px] truncate">
            {redActiva
              ? redActiva.nombre
              : redesError
              ? "Redes no disponibles"
              : requireNetwork
              ? "Sin red"
              : "Todas las redes"}
          </span>
          {redActiva?.es_demostracion && <InsigniaDemostracion />}
          <ChevronDown className="h-3.5 w-3.5 text-fg-muted" aria-hidden />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-56 border border-line bg-surface-raised text-sm text-fg">
          <p className="px-2 pb-1 pt-1.5 text-[13px] font-semibold text-fg-muted">Red / Proyecto</p>
          <span id={idAvisoDemo} className="sr-only">
            Red de demostración: no es el modelo del operador
          </span>
          {!redesError && redes && listaRedes.length === 0 && (
            <p className="px-2 py-2 text-fg-muted">Aún no hay redes cargadas</p>
          )}
          {!requireNetwork && (
            <DropdownMenuItem onClick={() => setNetworkId(null)} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Todas las redes</span>
              {networkId === null && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
          )}
          {listaRedes.map((r) => (
            <DropdownMenuItem
              key={r.id}
              onClick={() => setNetworkId(r.id)}
              // El nombre accesible es el de la red; la insignia queda como descripción
              aria-label={r.nombre}
              aria-describedby={r.es_demostracion ? idAvisoDemo : undefined}
              className="flex cursor-pointer items-center justify-between px-2 py-2"
            >
              <span className="flex items-center gap-1.5">
                {r.nombre}
                {r.es_demostracion && <InsigniaDemostracion />}
              </span>
              {networkId === r.id && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator className="bg-line" />
          <DropdownMenuItem onClick={() => router.push("/anadir-red")} className="flex cursor-pointer items-center gap-2 px-2 py-2 text-steel">
            <Plus className="h-4 w-4" aria-hidden />
            <span>Añadir red hidráulica</span>
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => router.push("/auditoria")} className="flex cursor-pointer items-center gap-2 px-2 py-2">
            <ScanSearch className="h-4 w-4" aria-hidden />
            <span>Auditar proyecto nuevo</span>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Módulos */}
      <nav
        data-testid="app-sidebar"
        aria-label="Módulos"
        className="scrollbar-none flex min-w-0 flex-1 items-stretch gap-0.5 self-stretch overflow-x-auto whitespace-nowrap"
      >
        {modulos.map((m) => {
          const isActive = pathname === m.path || (pathname === "/" && m.path === "/mapa");
          return (
            <Link
              key={m.path}
              href={m.path}
              aria-current={isActive ? "page" : undefined}
              className={`flex items-center border-b-[3px] px-3 pt-[3px] transition-colors ${
                isActive
                  ? "border-fg font-bold text-fg"
                  : "border-transparent text-fg-muted hover:text-fg"
              }`}
            >
              {m.name}
            </Link>
          );
        })}
      </nav>

      {/* Estado: alarmas, conexión, hora */}
      <div data-testid="status-bar" className="flex shrink-0 items-center gap-2.5">
        {conteo.critical > 0 && (
          <Link
            href="/mapa"
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-status-alarm px-3 font-bold text-surface-base"
            aria-label={`${conteo.critical} alarmas críticas. Ver en el mapa`}
          >
            <span aria-hidden>■</span>
            <span className="tabular-nums">{conteo.critical}</span>
          </Link>
        )}
        {conteo.warning > 0 && (
          <Link
            href="/mapa"
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-status-warning px-3 font-semibold text-status-warning"
            aria-label={`${conteo.warning} advertencias. Ver en el mapa`}
          >
            <span aria-hidden>▲</span>
            <span className="tabular-nums">{conteo.warning}</span>
          </Link>
        )}
        {conteo.critical === 0 && conteo.warning === 0 && (
          <span className="hidden text-sm text-fg-muted lg:inline">Sin alarmas</span>
        )}

        {!isBackendConnected && (
          <span className="inline-flex h-9 items-center rounded-md bg-status-alarm px-3 text-sm font-bold text-surface-base">
            Sin conexión
          </span>
        )}

        {DEMO_MODE && (
          <span
            className="rounded border border-status-warning px-2 py-0.5 text-[13px] font-semibold text-status-warning"
            title="Modo demo: las cifras y la red mostradas son simuladas"
          >
            DEMO
          </span>
        )}

        <span className="hidden text-xl font-semibold tabular-nums md:inline">
          <span className="sr-only">Hora de Colombia: </span>
          {time ? (
            <>
              {time.hm}
              <span className="text-fg-subtle">:{time.s}</span>
            </>
          ) : (
            <span className="text-fg-subtle">--:--</span>
          )}
        </span>

        {/* Cuenta */}
        <DropdownMenu>
          <DropdownMenuTrigger
            className="flex h-10 w-10 cursor-pointer items-center justify-center rounded-full bg-surface-raised text-sm font-semibold transition-colors hover:bg-line"
          >
            {/* Las iniciales son decorativas; el nombre accesible es el texto oculto (WCAG 2.5.3) */}
            <span aria-hidden>AD</span>
            <span className="sr-only">Cuenta de Administrador</span>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-60 border border-line bg-surface-raised text-sm text-fg">
            <div className="px-2 py-2">
              <div className="font-semibold">Administrador</div>
              <div className="text-fg-muted">Sesión activa</div>
            </div>
            <DropdownMenuSeparator className="bg-line" />
            <DropdownMenuItem onClick={() => router.push("/overview")} className="flex cursor-pointer items-center gap-2 px-2 py-2">
              <LayoutDashboard className="h-4 w-4 text-fg-muted" aria-hidden />
              <span>Centro de operaciones</span>
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={async () => {
                // Revoca la sesión en el servidor (F2) antes de volver al login
                await cerrarSesion();
                router.push("/login");
              }}
              className="flex cursor-pointer items-center gap-2 px-2 py-2"
            >
              <LogOut className="h-4 w-4 text-fg-muted" aria-hidden />
              <span>Cerrar sesión</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
