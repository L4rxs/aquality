// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import Link from "next/link";
import { Gauge } from "lucide-react";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNetworkNodes } from "@/hooks/useNetworkNodes";
import { CONFIDENCE_STYLE, deltaTrafficLight } from "@/lib/maplibre/styles";
import { useValidationThresholds } from "@/hooks/usePressureThresholds";
import { fmtDateTime, fmtNum } from "@/lib/format";

const WHAT_IT_MEANS: Record<number, string> = {
  0: "Solo topología: no hay simulación reciente de este nodo.",
  1: "Calculado por el modelo con demandas base; sin medición que lo confirme.",
  2: "Demanda ajustada con facturación real (calibración aprobada); sin medición de presión.",
  3: "Contrastado con una medición física de presión en campo.",
};

/** Nivel de confianza del dato del nodo (N0–N3), banda y última validación. */
export default function ConfidenceNode({ nodeId }: { nodeId: string }) {
  const networkId = useActiveNetworkId();
  const { data, isLoading, isError } = useNetworkNodes(networkId);
  // F6: |medido − simulado| que se marca ▲/■ sale de auditoria_reglas
  const { validation } = useValidationThresholds(networkId);
  const node = data?.find((n) => n.id === nodeId);

  if (isLoading) return <p className="mt-4 text-sm text-fg-muted">Cargando confianza del dato…</p>;
  if (isError || !node) {
    return <p className="mt-4 text-sm text-fg-subtle">Confianza del dato no disponible para este elemento.</p>;
  }

  const delta = node.delta_mwc;
  const deltaAbs = delta != null ? Math.abs(delta) : null;
  const trafficLight = deltaTrafficLight(deltaAbs, validation);
  const classDelta =
    trafficLight === "alarma" ? "bg-status-alarm px-1.5 text-surface-base font-bold" :
    trafficLight === "advertencia" ? "text-status-warning font-bold" : "";
  const deltaSymbol = trafficLight === "alarma" ? "■ " : trafficLight === "advertencia" ? "▲ " : "";

  return (
    <section aria-label="Confianza del dato" className="mt-4 border-y border-line py-3" data-testid="nodo-confianza">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-bold">Confianza del dato</h3>
        <span className="rounded-md border border-line-strong px-2 py-0.5 text-sm font-semibold" data-testid="nivel-confianza">
          {CONFIDENCE_STYLE[node.level].tag}
        </span>
      </div>
      <p className="mt-1 text-sm text-fg-muted">{WHAT_IT_MEANS[node.level]}</p>

      <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 text-sm">
        <dt className="py-1 text-fg-muted">Banda estimada (p05–p95)</dt>
        <dd className="metric-value py-1 text-right">
          {node.estimated_min_pressure != null && node.estimated_max_pressure != null
            ? `${fmtNum(node.estimated_min_pressure)}–${fmtNum(node.estimated_max_pressure)} mca`
            : "Sin calcular"}
        </dd>
        {node.reference_hour != null && (
          <>
            <dt className="py-1 text-fg-muted">Hora de referencia</dt>
            <dd className="metric-value py-1 text-right">{node.reference_hour}:00</dd>
          </>
        )}
        <dt className="py-1 text-fg-muted">Última validación</dt>
        <dd className="metric-value py-1 text-right">
          {node.last_validation ? fmtDateTime(node.last_validation) : "Nunca"}
        </dd>
        {delta != null && (
          <>
            <dt className="py-1 text-fg-muted">Medido − simulado</dt>
            <dd className="metric-value py-1 text-right">
              <span className={classDelta}>
                {deltaSymbol}
                {delta > 0 ? "+" : ""}
                {fmtNum(delta, 2)} mca
              </span>
            </dd>
          </>
        )}
      </dl>

      <Link
        href={`/field?node=${encodeURIComponent(node.id)}&network=${networkId}`}
        className="mt-2 flex h-11 items-center justify-center gap-2 rounded-md border border-line-strong text-sm font-semibold hover:bg-surface-raised focus-visible:outline-2 focus-visible:outline-steel"
      >
        <Gauge className="h-4 w-4" aria-hidden />
        Registrar medición de campo aquí
      </Link>
    </section>
  );
}
