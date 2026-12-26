// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { Activity } from "lucide-react";

type MatrixProfileChartProps = {
  nodeId?: string;
};

/**
 * Matrix Profile (STUMPY) del nodo.
 *
 * Semana 1 (auditoría R4): antes se generaban 50 000 puntos sintéticos con
 * anomalías "inyectadas" para nodos ficticios. El backend calcula el Matrix
 * Profile en la tarea detectar_anomalias_stumpy pero NO lo persiste (la tabla
 * detecciones_anomalias no se escribe), así que no hay serie real que dibujar.
 */
export default function MatrixProfileChart({ nodeId }: MatrixProfileChartProps) {
  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-fg/10 px-6 text-center">
      <Activity className="h-5 w-5 text-fg-subtle" aria-hidden />
      <span className="text-xs font-bold text-fg">Sin datos reales disponibles aún</span>
      <p className="max-w-md text-xs text-fg-muted">
        El servidor todavía no guarda el Matrix Profile de STUMPY
        {nodeId ? ` para el nodo ${nodeId}` : ""}. Las alertas detectadas sí se listan en la tabla.
      </p>
    </div>
  );
}
