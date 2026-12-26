// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import {
  groupAlerts,
  ORIGIN_NAME,
  alertTypeName,
  type ActiveAlert,
  type AlertGroup,
} from "@/hooks/useActiveAlerts";
import { fmtInt, timeAgo } from "@/lib/format";
import { MOTION } from "@/lib/motion";
import { useMapStore } from "@/store/mapStore";
import { useUIStore } from "@/store/uiStore";

/** Severity mark: filled ■ for an alarm, outlined ▲ for a warning, a dash for informative. */
function Mark({ severity }: { severity: AlertGroup["severity"] }) {
  if (severity === "critical")
    return <span className="grid h-11 w-11 shrink-0 place-items-center bg-status-alarm text-lg font-bold text-surface-base" aria-hidden>■</span>;
  if (severity === "warning")
    return (
      <span className="grid h-11 w-11 shrink-0 place-items-center border-2 border-status-warning text-lg text-status-warning" aria-hidden>
        ▲
      </span>
    );
  return <span className="grid h-11 w-11 shrink-0 place-items-center border border-line-strong text-fg-muted" aria-hidden>—</span>;
}

const SEVERITY_NAME = { critical: "alarma", warning: "advertencia", info: "informativa" } as const;

/**
 * Active alerts grouped by type, severity and origin (F24b). One row per group with how many there
 * are, which nodes they touch and since when; it unfolds to see each alert. Those of the simulation
 * say they come from the model.
 */
export default function GroupedAlerts({ alerts, networkId, loading }: { alerts: ActiveAlert[] | undefined; networkId: number; loading: boolean }) {
  const router = useRouter();
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const [open, setOpen] = useState<string | null>(null);
  const groups = groupAlerts(alerts ?? []);

  const goToMap = (a?: ActiveAlert) => {
    setNetworkId(networkId);
    if (a?.lon != null && a?.lat != null) setMapFocusTarget({ center: [a.lon, a.lat], zoom: 16 });
    router.push("/map");
  };

  return (
    <section aria-label="Alertas activas por tipo" className="rounded-lg bg-surface-card">
      <div className="flex items-baseline justify-between gap-3 border-b border-line px-4 py-3">
        <h2 className="text-lg font-bold">Alertas activas</h2>
        <span className="text-[13px] text-fg-muted">
          {loading ? "Cargando…" : `${alerts?.length ?? 0} en ${groups.length} ${groups.length === 1 ? "grupo" : "grupos"}`}
        </span>
      </div>
      {loading ? (
        <div className="space-y-2 p-4" aria-hidden>
          {[0, 1].map((i) => (
            <div key={i} className="esqueleto h-11 rounded" />
          ))}
        </div>
      ) : groups.length === 0 ? (
        <p className="px-4 py-4 text-fg-muted">La red no tiene alertas vigentes.</p>
      ) : (
        <ul>
          {groups.map((g) => {
            const expanded = open === g.key;
            const listId = `grupo-${g.key.replace(/\W/g, "-")}`;
            const nodes = g.nodes.slice(0, 3).join(", ") + (g.nodes.length > 3 ? ` y ${g.nodes.length - 3} más` : "");
            return (
              <li key={g.key} className="border-b border-line last:border-b-0">
                <div className="flex items-center gap-3 px-4 py-2.5">
                  <Mark severity={g.severity} />
                  <button
                    type="button"
                    onClick={() => setOpen(expanded ? null : g.key)}
                    aria-expanded={expanded}
                    aria-controls={listId}
                    className="pulsable flex min-h-11 min-w-0 flex-1 items-center justify-between gap-3 rounded-md px-1 text-left transition-colors hover:bg-surface-raised"
                  >
                    <span className="min-w-0">
                      <span className="flex flex-wrap items-baseline gap-x-2">
                        <span className="font-bold">{alertTypeName(g.type)}</span>
                        {/* F24c (D-M2-9): the grouped alerts of the simulation count nodes, like
                            the map */}
                        <span className="metric-value font-bold" data-testid="conteo-grupo">
                          {g.affectedNodes != null
                            ? `${fmtInt(g.affectedNodes)} ${g.affectedNodes === 1 ? "nodo" : "nodos"}`
                            : `× ${g.alerts.length}`}
                        </span>
                        <span className="sr-only">, {SEVERITY_NAME[g.severity]}</span>
                      </span>
                      <span className="block truncate text-[13px] text-fg-muted">
                        {ORIGIN_NAME[g.origin] ?? g.origin} · {timeAgo(g.lastOne)}
                        {nodes && (
                          <>
                            {" · "}
                            <span className="font-mono">{nodes}</span>
                          </>
                        )}
                      </span>
                    </span>
                    <ChevronDown
                      className={`h-4 w-4 shrink-0 text-fg-muted transition-transform duration-[var(--duration-normal)] ${expanded ? "rotate-180" : ""}`}
                      aria-hidden
                    />
                  </button>
                  <button
                    type="button"
                    onClick={() => goToMap(g.alerts.find((a) => a.lon != null))}
                    className="pulsable h-11 shrink-0 rounded-md border border-line-strong px-3 font-semibold transition-colors hover:border-fg-subtle"
                  >
                    Ver en el mapa
                  </button>
                </div>
                <AnimatePresence initial={false}>
                  {expanded && (
                    <motion.ul
                      id={listId}
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={MOTION.panel}
                      className="overflow-hidden"
                    >
                      {g.alerts.map((a) => (
                        <li key={a.id} className="border-t border-line py-2 pr-4 pl-[74px] text-fg-muted">
                          {a.description}
                        </li>
                      ))}
                    </motion.ul>
                  )}
                </AnimatePresence>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
