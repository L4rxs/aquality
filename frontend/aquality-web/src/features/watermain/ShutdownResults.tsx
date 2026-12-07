// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import BarraProgreso, { type ProgresoTarea } from "@/components/estado/BarraProgreso";
import React, { useMemo } from "react";
import { Check, Layers } from "lucide-react";
import type { ElementoCerrado, EstadoNodoCierre, FaseCierre, NodoCierre, ResultadoCierre } from "@/hooks/useShutdownAnalysis";
import { fmtInt, fmtNum } from "@/lib/format";
import ErrorConReintento from "@/components/ErrorConReintento";
import { OcupadoEnLinea } from "@/components/estado/Ocupado";

type ShutdownResultsProps = {
  selectedPipeId: string | null;
  fase: FaseCierre;
  progreso?: ProgresoTarea;
  error: string | null;
  resultado: ResultadoCierre | null;
  confirmados: Set<string>;
  onToggleConfirmado: (id: string) => void;
  /** Reintentar tras un error (paso 0 de F10a). */
  onReintentar?: () => void;
};

// Orden y rótulo de los nodos que cambian con el cierre (lo demás no se lista)
const LISTADOS: EstadoNodoCierre[] = ["sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "con_caida"];
const ROTULO: Record<EstadoNodoCierre, string> = {
  sin_servicio: "Sin servicio",
  bajo_minimo: "Bajo el mínimo",
  empeora_bajo_minimo: "Ya bajo el mínimo, empeora",
  con_caida: "Con caída",
  ya_bajo_minimo: "Ya bajo el mínimo",
  sin_cambio: "Sin cambio",
  fuente: "Fuente",
};
const TIPO_ELEMENTO: Record<ElementoCerrado["tipo"], string> = {
  tuberia: "Tubería",
  valvula: "Válvula",
  bomba: "Bomba",
};

/**
 * ■ alarma (sin servicio) · ▲ advertencia (bajo el mínimo, o ya bajo él y
 * empeora más que el umbral de caída) · resto neutro (DESIGN.md).
 */
function Estado({ nodo }: { nodo: NodoCierre }) {
  const { estado } = nodo;
  if (estado === "sin_servicio") {
    return (
      <span
        className="font-bold text-status-alarm"
        title={nodo.motivo_estado === "presion_nula" ? "Presión ≤ 0 mca con el cierre" : "Sin camino a una fuente"}
      >
        ■ {ROTULO[estado]}
      </span>
    );
  }
  if (estado === "bajo_minimo") {
    return <span className="font-bold text-status-warning">▲ {ROTULO[estado]}</span>;
  }
  if (estado === "empeora_bajo_minimo") {
    return (
      <span className="font-bold text-status-warning" title="Ya bajo la mínima antes del cierre">
        ▲ Empeora {nodo.delta_peor_mca == null ? "" : `${fmtNum(-nodo.delta_peor_mca, 1)} mca`}
      </span>
    );
  }
  return <span className="text-fg-muted">{ROTULO[estado]}</span>;
}

/** Explicación de una fila afectada, en palabras. */
function detalle(n: NodoCierre): string | null {
  if (n.estado === "sin_servicio") {
    return n.motivo_estado === "presion_nula"
      ? "Presión ≤ 0 mca con el cierre"
      : "Sin camino a ninguna fuente con el cierre";
  }
  if (n.estado === "empeora_bajo_minimo" && n.delta_peor_mca != null) {
    return `Ya bajo la mínima antes del cierre; empeora ${fmtNum(-n.delta_peor_mca, 1)} mca`;
  }
  return null;
}

const mca = (v: number | null) => (v == null ? "Sin datos" : fmtNum(v, 1));

export default function ShutdownResults({
  selectedPipeId,
  fase,
  progreso,
  error,
  resultado,
  confirmados,
  onToggleConfirmado,
  onReintentar,
}: ShutdownResultsProps) {
  const listados = useMemo<NodoCierre[]>(() => {
    if (!resultado) return [];
    const peso = (e: EstadoNodoCierre) => (LISTADOS.includes(e) ? LISTADOS.indexOf(e) : LISTADOS.length);
    // El backend ya clasifica como afectados a los que estaban bajo el mínimo
    // y empeoran más que el umbral de caída (empeora_bajo_minimo)
    return resultado.nodos
      .filter((n) => LISTADOS.includes(n.estado))
      .sort((a, b) => peso(a.estado) - peso(b.estado) || (a.delta_peor_mca ?? 0) - (b.delta_peor_mca ?? 0));
  }, [resultado]);

  if (!selectedPipeId) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-fg-muted text-center px-4">
        <Layers className="h-8 w-8 text-fg-muted/30 mb-2.5" />
        <span className="text-xs font-semibold">Ninguna tubería seleccionada</span>
        <span className="text-xs text-fg-subtle mt-1">
          Elija una tubería en la lista o haga clic en el mapa para analizar su cierre.
        </span>
      </div>
    );
  }

  if (fase === "error") {
    return (
      <ErrorConReintento
        titulo="No se pudo analizar el cierre."
        detalle={error}
        onReintentar={onReintentar}
        pista="Si se repite, revise que la API y el worker de simulación interactiva estén activos."
      />
    );
  }

  if (fase === "simulando" && progreso) {
    return (
      <div className="py-8">
        <BarraProgreso titulo="Análisis del cierre" progreso={progreso} />
      </div>
    );
  }

  if (fase !== "listo" || !resultado) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-fg-muted" aria-live="polite">
        <OcupadoEnLinea className="mb-3 w-10 text-fg-muted" />
        <span className="text-xs font-semibold">
          {fase === "encolando" ? "Enviando el análisis al servidor…" : "Simulando la red completa en el servidor (WNTR)…"}
        </span>
      </div>
    );
  }

  const { resumen, aislamiento } = resultado;
  const minimo = resultado.presion_minima_mca;
  const caida = resultado.caida_umbral_mca;
  const empeoran = resumen.por_estado.empeora_bajo_minimo;

  return (
    <div className="flex-1 flex flex-col gap-3 overflow-y-auto text-xs scrollbar-thin" data-testid="cierre-resultado">
      {/* Cobertura: todos los nodos del modelo, sin recorte */}
      <p className="text-fg-muted" data-testid="cierre-cobertura">
        {fmtInt(resumen.total_nodos)} de {fmtInt(resumen.nodos_en_modelo)} nodos analizados · {resultado.simulacion.motor},{" "}
        {fmtNum(resultado.simulacion.duracion_h, 0)} h · {fmtNum(resultado.duracion_s, 1)} s
        {resultado.simulacion.duracion_modelo_h ? ` · primeras ${fmtNum(resultado.simulacion.duracion_h, 0)} h de ${fmtNum(resultado.simulacion.duracion_modelo_h, 0)}` : ""}
        {resultado.simulacion.calidad_omitida ? " · solo presiones (sin calidad)" : ""}
        {resultado.simulacion.base_reutilizada ? " · simulación base reutilizada" : ""}
      </p>

      {/* Qué se cerró en realidad */}
      <div
        className={`rounded-lg border p-2.5 ${
          aislamiento.modo === "solo_tuberia" ? "border-status-warning/40 bg-status-warning/10" : "border-line bg-surface-raised/35"
        }`}
        data-testid="cierre-aislamiento"
      >
        {aislamiento.modo === "solo_tuberia" && (
          <span className="font-bold text-status-warning">▲ Sin válvulas del modelo que aíslen el tramo. </span>
        )}
        <span className="text-fg">{aislamiento.mensaje}</span>
      </div>

      {/* Zona de cierre en el mapa (paso 0A de F27) */}
      <p className="text-fg-muted" data-testid="cierre-zona">
        {resultado.zona_cierre?.geometria ? (
          resumen.por_estado.sin_servicio > 0 ? (
            <><span className="font-bold text-status-alarm">■ Zona de cierre</span> (relleno rojo): deja nodos sin servicio. </>
          ) : (
            <><span className="font-bold text-status-warning">▲ Zona de cierre</span> (contorno ámbar discontinuo). </>
          )
        ) : (
          <>Zona de cierre: sin datos (las tuberías del segmento no tienen geometría). </>
        )}
        {resultado.zona_cierre?.criterio}
      </p>

      {/* Métricas */}
      <div className="grid grid-cols-3 gap-2">
        <div className="p-2.5 rounded-lg border border-line bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-fg-muted font-bold">Sin servicio</span>
          <span className={`text-lg tabular-nums font-bold ${resumen.por_estado.sin_servicio ? "text-status-alarm" : "text-fg"}`}>
            {resumen.por_estado.sin_servicio ? "■ " : ""}
            {fmtInt(resumen.por_estado.sin_servicio)}
          </span>
          <span className="text-fg-muted">sin fuente o ≤ 0 mca</span>
        </div>
        <div className="p-2.5 rounded-lg border border-line bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-fg-muted font-bold">Bajo el mínimo</span>
          <span className={`text-lg tabular-nums font-bold ${resumen.por_estado.bajo_minimo ? "text-status-warning" : "text-fg"}`}>
            {minimo == null ? "Sin datos" : `${resumen.por_estado.bajo_minimo ? "▲ " : ""}${fmtInt(resumen.por_estado.bajo_minimo)}`}
          </span>
          <span
            className="text-fg-muted"
            title={`${resultado.regla_presion_minima.regla ?? ""} ${resultado.regla_presion_minima.nota}`.trim()}
          >
            {minimo == null ? "sin regla de presión" : `< ${fmtNum(minimo, 0)} mca (auditoria_reglas)`}
          </span>
        </div>
        <div className="p-2.5 rounded-lg border border-line bg-surface-raised/35 flex flex-col gap-1">
          <span className="text-fg-muted font-bold">Peor caída</span>
          <span className="text-lg tabular-nums font-bold text-fg">
            {resumen.caida_maxima_mca == null ? "Sin datos" : fmtNum(resumen.caida_maxima_mca, 1)}
          </span>
          <span className="text-fg-muted">mca · {fmtInt(resumen.nodos_con_caida)} nodos con caída</span>
        </div>
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-fg-muted">
        <dt>Demanda sin servicio</dt>
        <dd className="text-fg tabular-nums">
          {resumen.demanda_sin_servicio_ls == null ? "Sin datos" : `${fmtNum(resumen.demanda_sin_servicio_ls, 2)} L/s (demanda base del modelo)`}
        </dd>
        <dt>Usuarios afectados</dt>
        <dd className="text-fg" title={resultado.nota_usuarios}>
          {resultado.usuarios_afectados == null ? "Sin datos" : fmtInt(resultado.usuarios_afectados)}
        </dd>
        <dt>Ya bajo el mínimo y empeoran</dt>
        <dd className="text-fg tabular-nums" data-testid="cierre-empeoran">
          {minimo == null ? (
            "Sin datos (sin regla de presión)"
          ) : (
            <>
              {empeoran > 0 && <span className="font-bold text-status-warning">▲ </span>}
              {fmtInt(empeoran)} nodos empeoran{" "}
              {caida == null
                ? "(sin valor de CAIDA_CRITICA_OPERACION en auditoria_reglas: se cuenta cualquier caída)"
                : `más de ${fmtNum(caida, 1)} mca (${resultado.regla_caida.regla ?? "auditoria_reglas"}${
                    resultado.regla_caida.estado === "pendiente_revision_ingeniero" ? ", pendiente de revisión" : ""
                  })`}
            </>
          )}
        </dd>
        <dt>Ya bajo el mínimo</dt>
        <dd className="text-fg tabular-nums">
          {fmtInt(resumen.por_estado.ya_bajo_minimo)} nodos antes del cierre que no empeoran más que el umbral
        </dd>
      </dl>

      {/* Elementos que se cierran: plan de maniobra confirmable */}
      <div data-testid="cierre-elementos">
        <span className="block text-fg-muted font-bold mb-1.5">
          Elementos que se cierran ({aislamiento.elementos_cerrados.length})
        </span>
        <div className="flex flex-col gap-1.5">
          {aislamiento.elementos_cerrados.map((e) => {
            const ok = confirmados.has(e.id);
            return (
              <button
                key={e.id}
                type="button"
                role="checkbox"
                aria-checked={ok}
                onClick={() => onToggleConfirmado(e.id)}
                className={`min-h-11 flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg border text-left transition-colors cursor-pointer ${
                  ok ? "bg-fg/10 border-line-strong" : "bg-surface-base/40 border-line hover:border-line-strong"
                }`}
              >
                <span className="flex flex-col truncate">
                  <span className="tabular-nums font-bold text-fg truncate">
                    {TIPO_ELEMENTO[e.tipo]} {e.id}
                  </span>
                  <span className="text-fg-muted truncate">
                    {e.nodo_inicio} → {e.nodo_fin} · {e.motivo}
                  </span>
                </span>
                <span
                  aria-hidden
                  className={`h-5 w-5 shrink-0 rounded flex items-center justify-center border ${
                    ok ? "bg-fg border-fg text-surface-base" : "border-line-strong text-transparent"
                  }`}
                >
                  <Check className="h-3.5 w-3.5 stroke-[3px]" />
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Nodos que cambian con el cierre */}
      <div className="flex shrink-0 flex-col min-h-[120px]" data-testid="affected-nodes">
        <span className="block text-fg-muted font-bold mb-1.5">Nodos afectados ({fmtInt(listados.length)})</span>
        {listados.length === 0 ? (
          <div className="rounded-lg border border-line bg-surface-base/20 p-3 text-fg">
            Ningún nodo pierde servicio ni presión con este cierre (tolerancia 0,1 mca).
          </div>
        ) : (
          // Región con scroll alcanzable con el teclado (axe: scrollable-region-focusable)
          <div
            className="border border-line bg-surface-base/20 rounded-lg overflow-y-auto max-h-56 scrollbar-thin focus-visible:outline-2 focus-visible:outline-steel"
            tabIndex={0}
            role="region"
            aria-label="Nodos afectados por el cierre"
          >
            <table className="w-full text-xs text-fg border-collapse">
              <thead className="sticky top-0 bg-surface-card text-fg-muted font-bold border-b border-line z-10">
                <tr>
                  <th className="px-2 py-1.5 text-left">Nodo</th>
                  <th className="px-1.5 py-1.5 text-right">Base</th>
                  <th className="px-1.5 py-1.5 text-right">Cierre</th>
                  <th className="px-1.5 py-1.5 text-right">Δ</th>
                  <th className="px-1.5 py-1.5 text-right">Estado</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line tabular-nums">
                {listados.map((n) => (
                  <tr key={n.id} title={detalle(n) ?? undefined}>
                    <td className="px-2 py-1.5 font-bold text-left break-all">
                      {n.id}
                      {detalle(n) && <span className="block font-normal text-fg-muted">{detalle(n)}</span>}
                    </td>
                    <td className="px-1.5 py-1.5 text-right text-fg-muted">{mca(n.presion_base_min_mca)}</td>
                    <td className="px-1.5 py-1.5 text-right">
                      {n.motivo_estado === "sin_fuente" ? "—" : mca(n.presion_cierre_min_mca)}
                    </td>
                    <td className="px-1.5 py-1.5 text-right">{n.delta_peor_mca == null ? "—" : fmtNum(n.delta_peor_mca, 1)}</td>
                    <td className="px-1.5 py-1.5 text-right whitespace-nowrap">
                      <Estado nodo={n} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <span className="mt-1 text-fg-subtle">
          Presión mínima (mca) de las {fmtNum(resultado.simulacion.duracion_h, 0)} h simuladas; Δ: peor diferencia
          con el cierre.
        </span>
      </div>
    </div>
  );
}
