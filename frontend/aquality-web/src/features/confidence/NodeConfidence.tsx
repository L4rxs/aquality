// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import Link from "next/link";
import { Gauge } from "lucide-react";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNodosRed } from "@/hooks/useNetworkNodes";
import { CONFIANZA_ESTILO, semaforoDelta } from "@/lib/maplibre/styles";
import { useUmbralesValidacion } from "@/hooks/usePressureThresholds";
import { fmtDateTime, fmtNum } from "@/lib/format";

const QUE_SIGNIFICA: Record<number, string> = {
  0: "Solo topología: no hay simulación reciente de este nodo.",
  1: "Calculado por el modelo con demandas base; sin medición que lo confirme.",
  2: "Demanda ajustada con facturación real (calibración aprobada); sin medición de presión.",
  3: "Contrastado con una medición física de presión en campo.",
};

/** Nivel de confianza del dato del nodo (N0–N3), banda y última validación. */
export default function NodoConfianza({ nodoId }: { nodoId: string }) {
  const redId = useActiveNetworkId();
  const { data, isLoading, isError } = useNodosRed(redId);
  // F6: |medido − simulado| que se marca ▲/■ sale de auditoria_reglas
  const { validacion } = useUmbralesValidacion(redId);
  const nodo = data?.find((n) => n.id === nodoId);

  if (isLoading) return <p className="mt-4 text-sm text-fg-muted">Cargando confianza del dato…</p>;
  if (isError || !nodo) {
    return <p className="mt-4 text-sm text-fg-subtle">Confianza del dato no disponible para este elemento.</p>;
  }

  const delta = nodo.delta_mca;
  const deltaAbs = delta != null ? Math.abs(delta) : null;
  const semaforo = semaforoDelta(deltaAbs, validacion);
  const deltaClase =
    semaforo === "alarma" ? "bg-status-alarm px-1.5 text-surface-base font-bold" :
    semaforo === "advertencia" ? "text-status-warning font-bold" : "";
  const deltaSimbolo = semaforo === "alarma" ? "■ " : semaforo === "advertencia" ? "▲ " : "";

  return (
    <section aria-label="Confianza del dato" className="mt-4 border-y border-line py-3" data-testid="nodo-confianza">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-bold">Confianza del dato</h3>
        <span className="rounded-md border border-line-strong px-2 py-0.5 text-sm font-semibold" data-testid="nivel-confianza">
          {CONFIANZA_ESTILO[nodo.nivel].etiqueta}
        </span>
      </div>
      <p className="mt-1 text-sm text-fg-muted">{QUE_SIGNIFICA[nodo.nivel]}</p>

      <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 text-sm">
        <dt className="py-1 text-fg-muted">Banda estimada (p05–p95)</dt>
        <dd className="metric-value py-1 text-right">
          {nodo.presion_min_estimada != null && nodo.presion_max_estimada != null
            ? `${fmtNum(nodo.presion_min_estimada)}–${fmtNum(nodo.presion_max_estimada)} mca`
            : "Sin calcular"}
        </dd>
        {nodo.hora_referencia != null && (
          <>
            <dt className="py-1 text-fg-muted">Hora de referencia</dt>
            <dd className="metric-value py-1 text-right">{nodo.hora_referencia}:00</dd>
          </>
        )}
        <dt className="py-1 text-fg-muted">Última validación</dt>
        <dd className="metric-value py-1 text-right">
          {nodo.ultima_validacion ? fmtDateTime(nodo.ultima_validacion) : "Nunca"}
        </dd>
        {delta != null && (
          <>
            <dt className="py-1 text-fg-muted">Medido − simulado</dt>
            <dd className="metric-value py-1 text-right">
              <span className={deltaClase}>
                {deltaSimbolo}
                {delta > 0 ? "+" : ""}
                {fmtNum(delta, 2)} mca
              </span>
            </dd>
          </>
        )}
      </dl>

      <Link
        href={`/field?nodo=${encodeURIComponent(nodo.id)}&red=${redId}`}
        className="mt-2 flex h-11 items-center justify-center gap-2 rounded-md border border-line-strong text-sm font-semibold hover:bg-surface-raised focus-visible:outline-2 focus-visible:outline-steel"
      >
        <Gauge className="h-4 w-4" aria-hidden />
        Registrar medición de campo aquí
      </Link>
    </section>
  );
}
