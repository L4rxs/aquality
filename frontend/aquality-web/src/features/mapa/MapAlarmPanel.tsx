// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useScenarioStore } from "@/store/scenarioStore";
import { useAlarmAckStore } from "@/store/alarmAckStore";
import { useAnomalias, type Anomalia } from "@/hooks/useAnomalias";
import { useUmbralesPresion } from "@/hooks/useUmbralesPresion";
import { useEstadoPresion, type AlertaPresion, type ResumenPresion } from "@/hooks/useEstadoPresion";
import { fmtDateTime, fmtInt, fmtNum, timeAgo, instanteColombia } from "@/lib/format";
import { nombreTipoAlerta } from "@/hooks/useAlertasActivas";

export const ALARM_PANEL_WIDTH = 320;

const TIPO_NOMBRE: Record<Anomalia["tipo"], string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
};

const PRIORIDAD: Record<Anomalia["severidad"], number> = { critical: 1, warning: 2, info: 3 };

const TIPO_PRESION: Record<AlertaPresion["tipo"], string> = {
  presion_baja: "Presión bajo la mínima",
  presion_alta: "Presión sobre la máxima",
};

/** "17 de 1.585 nodos", "0 nodos" o "Sin regla". */
/** Umbrales de la red elegida; sin red, ninguno (nunca los de otra red). */
function estadoUmbrales(
  redId: number | null,
  reglas: { minima: { valor: number | null }; maxima: { valor: number | null } } | undefined
): { minima: number | null; maxima: number | null } {
  if (redId == null || !reglas) return { minima: null, maxima: null };
  return { minima: reglas.minima.valor, maxima: reglas.maxima.valor };
}

function textoConteo(r: ResumenPresion | undefined): string {
  if (!r) return "–";
  if (r.sin_regla || r.conteo == null) return "Sin regla";
  return r.evaluados != null ? `${fmtInt(r.conteo)} de ${fmtInt(r.evaluados)}` : fmtInt(r.conteo);
}

/**
 * Panel izquierdo de la vista de mapa: alarmas vigentes (un clic lleva el mapa
 * al activo) y la leyenda de presión.
 *
 * Paso 0 de F9: la leyenda y las alertas de presión salen de una sola fuente
 * (`/red/estado-presion`: alertas agrupadas de la última simulación y umbrales
 * de auditoria_reglas), la misma que marca los nodos en el mapa y el contador de la
 * barra superior. Antes contaba una presión que las teselas no traen (siempre
 * 0) y solo listaba las alertas de IA.
 */
export default function MapAlarmPanel() {
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const selectedNetworkId = useMapStore((s) => s.selectedNetworkId);
  const simulationDate = useScenarioStore((s) => s.simulationDate);
  const simulationHour = useScenarioStore((s) => s.simulationHour);
  const acks = useAlarmAckStore((s) => s.acks);
  const { data: anomalias } = useAnomalias(selectedNetworkId || 1);
  // Solo para el nombre de la regla en la ayuda; los valores vienen del estado
  const { data: reglas } = useUmbralesPresion(selectedNetworkId);
  const umbrales = estadoUmbrales(selectedNetworkId, reglas);
  const { data: estado, isError: estadoError } = useEstadoPresion(selectedNetworkId);

  const [abierto, setAbierto] = useState(true);
  const [activa, setActiva] = useState<number | null>(null);

  // Alarmas vigentes a la hora de la línea de tiempo, por prioridad y antigüedad
  const vigentes = useMemo(() => {
    if (!anomalias) return [];
    const simTime = instanteColombia(simulationDate, simulationHour);
    return anomalias
      .filter((a) => new Date(a.creada_en) <= simTime)
      .sort(
        (a, b) =>
          PRIORIDAD[a.severidad] - PRIORIDAD[b.severidad] ||
          new Date(b.creada_en).getTime() - new Date(a.creada_en).getTime()
      );
  }, [anomalias, simulationDate, simulationHour]);

  // El mapa cede el ancho del panel
  useEffect(() => {
    if (!mapInstance) return;
    mapInstance.easeTo({ padding: { left: abierto ? ALARM_PANEL_WIDTH : 0 }, duration: 300 });
    return () => {
      mapInstance.easeTo({ padding: { left: 0 }, duration: 300 });
    };
  }, [abierto, mapInstance]);

  const alertasPresion = estado?.alertas ?? [];
  const totalVigentes = vigentes.length + alertasPresion.length;

  // Alerta de presión: el mapa va al peor nodo
  const irAPeor = (a: AlertaPresion) => {
    const peor = a.peores[0];
    if (!peor || !estado) return;
    const lista = a.tipo === "presion_baja" ? estado.bajo_minimo.nodos : estado.sobre_maximo.nodos;
    if (!lista.some((n) => n.nodo_id === peor.nodo_id)) return;
    useMapStore.getState().selectElement({ id: peor.nodo_id, type: "nodo", properties: { id: peor.nodo_id } });
  };

  const irA = (a: Anomalia) => {
    setActiva(a.id);
    if (a.lon != null && a.lat != null) {
      mapInstance?.flyTo({ center: [a.lon, a.lat], zoom: 16, duration: 1200 });
    }
  };

  if (!abierto) {
    return (
      <button
        type="button"
        onClick={() => setAbierto(true)}
        aria-label="Mostrar el panel de alarmas"
        className="absolute top-[72px] left-0 z-30 flex h-11 items-center gap-2 rounded-r-md border border-l-0 border-line bg-surface-card pr-2 pl-3 text-[15px] font-semibold text-fg"
      >
        Alarmas
        <span className="tabular-nums">{totalVigentes}</span>
        <ChevronRight className="h-4 w-4 text-fg-muted" aria-hidden />
      </button>
    );
  }

  return (
    <aside
      aria-label="Alarmas en el mapa"
      className="absolute top-14 bottom-24 left-0 z-30 flex flex-col border-r border-line bg-surface-card text-[15px] text-fg"
      style={{ width: ALARM_PANEL_WIDTH }}
    >
      <div className="flex items-center justify-between py-1.5 pr-1.5 pl-4">
        <h2 className="text-[17px] font-bold">Alarmas en el mapa</h2>
        <div className="flex items-center">
          <Link href="/stumpy" className="rounded-sm px-2 py-1 text-sm text-steel hover:underline">
            Ver detalle
          </Link>
          <button
            type="button"
            onClick={() => setAbierto(false)}
            aria-label="Ocultar el panel de alarmas"
            className="grid h-11 w-11 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* Alertas de presión de la última simulación (resultado del modelo, no medición) */}
        {alertasPresion.length > 0 && (
          <ul aria-label="Alertas de presión de la simulación" data-testid="alertas-presion">
            {alertasPresion.map((a) => (
              <li key={`p-${a.id}`} className="border-t border-surface-raised">
                <button
                  type="button"
                  onClick={() => irAPeor(a)}
                  className="grid w-full grid-cols-[32px_minmax(0,1fr)] items-start gap-x-3 px-4 py-2.5 text-left hover:bg-surface-raised"
                >
                  <span
                    className={`grid h-8 w-8 place-items-center font-bold ${
                      a.tipo === "presion_baja" ? "bg-status-alarm text-surface-base" : "border-2 border-status-warning text-status-warning"
                    }`}
                    aria-hidden
                  >
                    {a.tipo === "presion_baja" ? "■" : "▲"}
                  </span>
                  <span className="min-w-0">
                    <span className="block font-bold text-fg">
                      {TIPO_PRESION[a.tipo]}: {a.nodos_afectados != null ? fmtInt(a.nodos_afectados) : "Sin datos"} nodos
                    </span>
                    <span className="block text-[13px] text-fg-muted" data-variable-visual>
                      Simulación{a.periodo ? ` ${fmtDateTime(a.periodo.inicio)} a ${fmtDateTime(a.periodo.fin)}` : ""}.
                      Peores:{" "}
                      <span className="font-mono">
                        {a.peores.map((n) => `${n.nodo_id} (${fmtNum(n.presion_mca, 1)} mca)`).join(", ")}
                      </span>
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {totalVigentes === 0 ? (
          <p className="px-4 py-3 text-fg-muted">
            {estadoError
              ? "No se pudo consultar el estado de presión de la red."
              : "Sin alarmas a esta hora. Mueve la línea de tiempo para ver las de otro momento del día."}
          </p>
        ) : vigentes.length === 0 ? null : (
          <ul>
            {vigentes.map((a) => {
              const reconocida = !!acks[a.id];
              const sel = activa === a.id;
              const badge =
                a.severidad === "critical"
                  ? "bg-status-alarm text-surface-base"
                  : a.severidad === "warning"
                    ? "border-2 border-status-warning text-status-warning"
                    : "border border-line-strong text-fg-muted";
              return (
                <li key={a.id} className="border-t border-surface-raised">
                  <button
                    type="button"
                    onClick={() => irA(a)}
                    aria-pressed={sel}
                    className={`grid w-full grid-cols-[32px_minmax(0,1fr)_auto] items-center gap-x-3 px-4 py-2.5 text-left transition-colors ${
                      sel ? "bg-line" : "hover:bg-surface-raised"
                    } ${reconocida ? "text-fg-muted" : ""}`}
                  >
                    <span
                      className={`grid h-8 w-8 place-items-center font-bold tabular-nums ${badge} ${
                        !reconocida && a.severidad !== "info" ? "alarm-unack" : ""
                      }`}
                      aria-hidden
                    >
                      {PRIORIDAD[a.severidad]}
                    </span>
                    <span className="min-w-0">
                      <span className={`block text-fg ${reconocida ? "font-semibold" : "font-bold"}`}>
                        {TIPO_NOMBRE[a.tipo] ?? nombreTipoAlerta(a.tipo)}
                      </span>
                      <span className="block truncate font-mono text-[13px] text-fg-muted">{a.nodo_id}</span>
                    </span>
                    <span className="text-right text-[13px] text-fg-muted">
                      {reconocida ? "Reconocida" : timeAgo(a.creada_en).replace("hace ", "")}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="border-t border-line px-4 py-3.5">
        <h3 className="mb-2 font-bold">Presión en nodos</h3>
        <div className="grid grid-cols-[22px_minmax(0,1fr)_auto] items-center gap-y-2 text-sm">
          <span className="h-3.5 w-3.5 bg-status-alarm" aria-hidden />
          <span title={reglas ? `${reglas.minima.regla ?? ""} ${reglas.minima.nota}`.trim() : undefined}>
            {umbrales.minima == null ? "Bajo el mínimo: sin regla para esta red" : `Menor de ${fmtNum(umbrales.minima, 1)} mca`}
          </span>
          <span className="font-bold tabular-nums" data-testid="conteo-bajo-minimo">{textoConteo(estado?.bajo_minimo)}</span>

          <span className="text-[15px] leading-none text-status-warning" aria-hidden>▲</span>
          <span title={reglas ? `${reglas.maxima.regla ?? ""} ${reglas.maxima.nota}`.trim() : undefined}>
            {umbrales.maxima == null ? "Sobre el máximo: sin regla" : `Mayor de ${fmtNum(umbrales.maxima, 1)} mca (estática máx.)`}
          </span>
          <span className="font-bold tabular-nums" data-testid="conteo-sobre-maximo">{textoConteo(estado?.sobre_maximo)}</span>
        </div>
        {(estado?.bajo_minimo.nodos_coinciden === false || estado?.sobre_maximo.nodos_coinciden === false) && (
          <p className="mt-2 text-[13px] font-semibold text-status-warning" role="status">
            ▲ Los resultados de la simulación cambiaron después de la alerta: el mapa marca los nodos de los resultados
            actuales y el conteo es el de la alerta. Se corrige con la próxima simulación.
          </p>
        )}
        <p className="mt-2 text-[13px] text-fg-subtle">
          {selectedNetworkId == null
            ? "Elija una red para ver su estado de presión."
            : "Nodos de consumo de toda la red en la última simulación (24 h), con los umbrales de las reglas normativas (Res. 0330, Art. 61 y 62). Es el resultado del modelo, no una medición; los mismos nodos se marcan en el mapa."}
        </p>
      </div>
    </aside>
  );
}
