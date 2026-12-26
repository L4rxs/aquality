// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { Activity } from "lucide-react";

type MatrixProfileChartProps = {
  nodeId?: string;
};

/**
 * Matrix Profile (STUMPY) of the node.
 *
 * Week 1 (R4 audit): 50 000 synthetic points used to be generated with anomalies "injected" for
 * fictitious nodes. The backend computes the Matrix Profile in the detect_stumpy_anomalies task but
 * does NOT persist it (the anomaly_detections table is not written), so there is no real series to
 * draw.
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
