// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useId, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronDown, Check, Plus, LogOut, LayoutDashboard, ScanSearch } from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import ModuleLauncher from "@/components/layout/ModuleLauncher";
import { groupsForRole, moduleForPath, type Module } from "@/components/layout/modules";
import { MOTION } from "@/lib/motion";
import { DEMO_MODE } from "@/lib/demo";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { useScenarioStore } from "@/store/scenarioStore";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useAnomalies } from "@/hooks/useAnomalies";
import { usePressureStatus } from "@/hooks/usePressureStatus";
import { useNetworks } from "@/hooks/useNetworks";
import DemoBadge from "@/components/DemoBadge";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { ROLE_NAME } from "@/hooks/useUsers";
import { logOut } from "@/lib/api/client";
import AqualityLogo from "@/components/brand/AqualityLogo";
import { colombiaInstant } from "@/lib/format";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

// Modules that work on a single network: the bar does not offer "Todas las redes" and shows the
// network used for the calculation (step 0 of F6).
const NETWORK_ROUTES = ["/watermain", "/contingency", "/calibrations", "/visits", "/water-balance"];

/** First letters of up to two words of the name. */
function initials(name: string): string {
  return name.trim().split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toUpperCase();
}

/**
 * Top bar of the control room: brand, active network, current module (launcher), alarms and time.
 * It is all graphite; colour appears only when something is abnormal (alarms, no connection).
 */
type TopBarProps = {
  /** Floating over the map (platform) or in the page flow (hub). */
  floating?: boolean;
  /** The hub always shows one specific network: without "Todas las redes". */
  requireNetwork?: boolean;
};

export default function TopBar({ floating = true, requireNetwork: requireProp = false }: TopBarProps) {
  const pathname = usePathname();
  const requireNetwork = requireProp || NETWORK_ROUTES.includes(pathname);
  // Firma, Usuarios and Accesos depend on the role; the backend enforces it too.
  const { data: user } = useCurrentUser();
  const groups = useMemo(() => groupsForRole(user?.role_name), [user?.role_name]);
  // The route in which it was opened is kept: if the route changes (e.g. through the alarm chip),
  // it is closed.
  const accountName = user?.full_name || user?.username || "usuario";
  const [launcherAt, setLauncherAt] = useState<string | null>(null);
  const launcherOpen = launcherAt === pathname;
  // Module just chosen: the pill shows it while the route finishes changing. It is kept with the
  // route from which it was chosen: once the route changes it no longer applies.
  const [chosen, setChosen] = useState<{ module: Module; from: string } | null>(null);
  const fromPath = moduleForPath(pathname, groups);
  const activeModule = chosen && chosen.from === pathname ? chosen.module : fromPath;
  const reduce = useReducedMotion() ?? false;
  // With the launcher open, the clock and the account fade out; the alarms never do.
  const secondary = {
    animate: { opacity: launcherOpen ? 0 : 1 },
    transition: reduce ? { duration: 0 } : MOTION.normal,
    style: { pointerEvents: launcherOpen ? ("none" as const) : undefined },
    "aria-hidden": launcherOpen || undefined,
  };
  const router = useRouter();
  const demoNoticeId = useId();

  const isBackendConnected = useUIStore((s) => s.isBackendConnected);
  const setAlarmCount = useUIStore((s) => s.setAlarmCount);
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const simulationDate = useScenarioStore((s) => s.simulationDate);
  const simulationHour = useScenarioStore((s) => s.simulationHour);

  // Only real networks from the backend (no hard-coded list if the API fails)
  const { data: networks, isError: networksError } = useNetworks();
  const networksList = networks ?? [];
  const workNetwork = useActiveNetworkId();
  const networkId = requireNetwork ? workNetwork : selectedNetworkId;
  const activeNetwork = networksList.find((r) => r.id === networkId);

  const { data: anomalies } = useAnomalies(networkId);
  const { data: pressureStatus } = usePressureStatus(networkId);

  // Alarms active at the simulation time, split by severity
  const count = useMemo(() => {
    const result = { critical: 0, warning: 0, info: 0 };
    const simTime = colombiaInstant(simulationDate, simulationHour);
    for (const a of anomalies ?? []) {
      if (new Date(a.created_at) <= simTime) result[a.severity] += 1;
    }
    // Step 0 of F9: the pressure alerts of the last simulation count with the same shape as on the
    // map (■ below the minimum, ▲ above the maximum).
    for (const a of pressureStatus?.alerts ?? []) {
      result[a.type === "presion_baja" ? "critical" : "warning"] += 1;
    }
    return result;
  }, [anomalies, pressureStatus, simulationDate, simulationHour]);

  useEffect(() => {
    setAlarmCount(count.critical + count.warning + count.info);
  }, [count, setAlarmCount]);

  // Local clock (Colombia time)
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
      className={`z-50 flex h-14 shrink-0 items-center gap-3 max-sm:gap-2 max-sm:px-2.5 border-b border-line bg-surface-card px-4 text-[15px] text-fg select-none ${
        floating ? "absolute inset-x-0 top-0" : "relative"
      }`}
    >
      <AqualityLogo href="/overview" wordmark={false} size={30} label="AQUALITY: ir al centro de operaciones" />

      {/* Active network */}
      <DropdownMenu>
        <DropdownMenuTrigger
          title="Red / Proyecto"
          className="flex h-10 shrink-0 cursor-pointer items-center gap-2 rounded-md bg-surface-raised px-3 font-semibold transition-colors hover:bg-line max-sm:px-2"
        >
          {/* F24a (axe, WCAG 2.5.3): the accessible name contains the visible text */}
          <span className="sr-only">Seleccionar red hidráulica: </span>
          {/* E0e: on a phone the mark goes under the name instead of being hidden */}
          <span className="flex min-w-0 items-center gap-2 max-sm:flex-col max-sm:items-start max-sm:gap-0 max-sm:leading-4">
            <span className="max-w-[160px] truncate max-sm:max-w-[112px]">
              {activeNetwork
                ? activeNetwork.name
                : networksError
                ? "Redes no disponibles"
                : requireNetwork
                ? "Sin red"
                : "Todas las redes"}
            </span>
            {activeNetwork?.is_demo && (
              <DemoBadge className="max-sm:border-0 max-sm:bg-transparent max-sm:p-0 max-sm:leading-3" />
            )}
          </span>
          <ChevronDown className="h-3.5 w-3.5 text-fg-muted max-sm:hidden" aria-hidden />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-56 border border-line bg-surface-raised text-sm text-fg">
          <p className="px-2 pb-1 pt-1.5 text-[13px] font-semibold text-fg-muted">Red / Proyecto</p>
          <span id={demoNoticeId} className="sr-only">
            Red de demostración: no es el modelo del operador
          </span>
          {!networksError && networks && networksList.length === 0 && (
            <p className="px-2 py-2 text-fg-muted">Aún no hay redes cargadas</p>
          )}
          {!requireNetwork && (
            <DropdownMenuItem onClick={() => setNetworkId(null)} className="flex cursor-pointer items-center justify-between px-2 py-2">
              <span>Todas las redes</span>
              {networkId === null && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
          )}
          {networksList.map((r) => (
            <DropdownMenuItem
              key={r.id}
              onClick={() => setNetworkId(r.id)}
              // The accessible name is that of the network; the badge stays as the description
              aria-label={r.name}
              aria-describedby={r.is_demo ? demoNoticeId : undefined}
              className="flex cursor-pointer items-center justify-between px-2 py-2"
            >
              <span className="flex items-center gap-1.5">
                {r.name}
                {r.is_demo && <DemoBadge />}
              </span>
              {networkId === r.id && <Check className="h-4 w-4" aria-hidden />}
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator className="bg-line" />
          <DropdownMenuItem onClick={() => router.push("/add-network")} className="flex cursor-pointer items-center gap-2 px-2 py-2 text-steel">
            <Plus className="h-4 w-4" aria-hidden />
            <span>Añadir red hidráulica</span>
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => router.push("/audits")} className="flex cursor-pointer items-center gap-2 px-2 py-2">
            <ScanSearch className="h-4 w-4" aria-hidden />
            <span>Auditar proyecto nuevo</span>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Current module and module launcher (F24b) */}
      <ModuleLauncher
        groups={groups}
        active={activeModule}
        open={launcherOpen}
        navigating={!!chosen && chosen.from === pathname && chosen.module.path !== fromPath?.path}
        networkId={networkId}
        networkName={activeNetwork?.name ?? (networkId === null ? "Todas las redes" : "Red sin nombre disponible")}
        onOpenChange={(open) => setLauncherAt(open ? pathname : null)}
        onSelect={(m) => {
          setChosen({ module: m, from: pathname });
          setLauncherAt(null);
        }}
      />
      <div className="flex-1" />

      {/* Status: alarms, connection, time */}
      <div data-testid="status-bar" className="flex shrink-0 items-center gap-2.5">
        {count.critical > 0 && (
          <Link
            href="/map"
            onClick={() => setLauncherAt(null)}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-status-alarm px-3 font-bold text-surface-base"
            aria-label={`${count.critical} alarmas críticas. Ver en el mapa`}
          >
            <span aria-hidden>■</span>
            <span className="tabular-nums">{count.critical}</span>
          </Link>
        )}
        {count.warning > 0 && (
          <Link
            href="/map"
            onClick={() => setLauncherAt(null)}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-status-warning px-3 font-semibold text-status-warning"
            aria-label={`${count.warning} advertencias. Ver en el mapa`}
          >
            <span aria-hidden>▲</span>
            <span className="tabular-nums">{count.warning}</span>
          </Link>
        )}
        {count.critical === 0 && count.warning === 0 && (
          <span className="hidden text-sm text-fg-muted lg:inline">
            {/* "Sin alarmas" only if those of a network were really queried */}
            {networkId === null ? "Elija una red para ver sus alarmas" : anomalies && pressureStatus ? "Sin alarmas" : ""}
          </span>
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

        <motion.span {...secondary} data-testid="reloj" className="hidden text-xl font-semibold tabular-nums md:inline">
          <span className="sr-only">Hora de Colombia: </span>
          {time ? (
            <>
              {time.hm}
              <span className="text-fg-subtle">:{time.s}</span>
            </>
          ) : (
            <span className="text-fg-subtle">--:--</span>
          )}
        </motion.span>

        {/* Account */}
        <motion.div {...secondary}>
        <DropdownMenu>
          <DropdownMenuTrigger
            className="flex h-10 w-10 cursor-pointer items-center justify-center rounded-full bg-surface-raised text-sm font-semibold transition-colors hover:bg-line"
          >
            {/* The initials are decorative; the accessible name is the hidden text (WCAG 2.5.3) */}
            <span aria-hidden>{initials(accountName)}</span>
            <span className="sr-only">Cuenta de {accountName}</span>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-60 border border-line bg-surface-raised text-sm text-fg">
            <div className="px-2 py-2">
              <div className="font-semibold">{accountName}</div>
              <div className="text-fg-muted">{user ? (ROLE_NAME as Record<string, string>)[user.role_name] ?? user.role_name : "Sesión activa"}</div>
            </div>
            <DropdownMenuSeparator className="bg-line" />
            <DropdownMenuItem onClick={() => router.push("/overview")} className="flex cursor-pointer items-center gap-2 px-2 py-2">
              <LayoutDashboard className="h-4 w-4 text-fg-muted" aria-hidden />
              <span>Centro de operaciones</span>
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={async () => {
                // Revokes the session on the server (F2) before going back to the login
                await logOut();
                router.push("/login");
              }}
              className="flex cursor-pointer items-center gap-2 px-2 py-2"
            >
              <LogOut className="h-4 w-4 text-fg-muted" aria-hidden />
              <span>Cerrar sesión</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        </motion.div>
      </div>
    </header>
  );
}
