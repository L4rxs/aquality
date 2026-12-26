// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import React, { useMemo, useState } from "react";
import ModulePanel, { ModulePanelMessage, ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import RangeIndicator from "@/components/scada/RangeIndicator";
import Histograma from "@/components/charts/Histogram";
import { useCalidadAgua, type CalidadNodo } from "@/hooks/useWaterQuality";
import { useCodigoRed, useRedes } from "@/hooks/useNetworks";
import { describeApiError } from "@/lib/api/errors";
import { fmtFechaHoraCompleta, fmtInt, fmtNum } from "@/lib/format";
import { useUIStore } from "@/store/uiStore";

type Filtro = "fuera" | "todos";

const MOTIVO: Record<NonNullable<CalidadNodo["alerta"]>, { texto: string; marca: string; clase: string }> = {
  cloro_bajo: { texto: "Cloro bajo", marca: "■", clase: "text-status-alarm" },
  cloro_alto: { texto: "Cloro alto", marca: "▲", clase: "text-status-warning" },
  edad_alta: { texto: "Agua estancada", marca: "▲", clase: "text-status-warning" },
};

const PRIORIDAD: Record<string, number> = { cloro_bajo: 0, cloro_alto: 1, edad_alta: 2 };

/**
 * Calidad y edad del agua (F24b): cloro residual y edad por nudo según la
 * simulación de calidad del modelo, con su banda normal y su distribución.
 * Son resultados del modelo, no muestras de laboratorio, y así se rotula.
 */
export default function CalidadDashboard() {
  const activeRedId = useActiveNetworkId();
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const redCodigo = useCodigoRed(activeRedId);
  const { data: redes } = useRedes();
  const nombreRed = redes?.find((r) => r.codigo === redCodigo)?.nombre ?? redCodigo ?? "";
  const { data, isLoading, error } = useCalidadAgua(redCodigo);
  const [filtro, setFiltro] = useState<Filtro>("fuera");

  const filas = useMemo(() => {
    const todos = [...(data?.datos ?? [])].sort(
      (a, b) =>
        (PRIORIDAD[a.alerta ?? ""] ?? 9) - (PRIORIDAD[b.alerta ?? ""] ?? 9) || a.cloro_mg - b.cloro_mg
    );
    return filtro === "fuera" ? todos.filter((d) => d.alerta) : todos;
  }, [data, filtro]);

  if (isLoading) return <ModulePanelSkeleton width={880} />;
  if (error || !data) {
    return (
      <ModulePanelMessage
        width={880}
        title="No se pudo cargar la calidad del agua"
        message={error ? describeApiError(error) : "No hay una red seleccionada."}
      />
    );
  }
  if (data.total === 0) {
    return (
      <ModulePanelMessage
        width={880}
        title="Sin resultados de calidad todavía"
        message="La simulación de cloro residual y edad del agua aún no ha corrido para esta red. Se ejecuta de forma periódica."
      />
    );
  }

  const { banda, resumen } = data;
  // Sin límites configurados no se dibuja banda: no se supone un valor normativo
  const { cloro_min: cloroMin, cloro_max: cloroMax, edad_max_h: edadMax } = banda;
  const cloros = data.datos.map((d) => d.cloro_mg);
  const edades = data.datos.map((d) => d.edad_h);
  const peorCloro = Math.min(...cloros);
  const peorEdad = Math.max(...edades);
  const fuera = data.datos.filter((d) => d.alerta).length;

  return (
    <ModulePanel title={`Calidad y edad del agua · ${nombreRed}`} width={880}>
      <div className="flex flex-col gap-4 text-fg">
        <p className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
          Resultados de la simulación de calidad del modelo (dosis en las fuentes y decaimiento en tuberías), no muestras
          de laboratorio. Hora evaluada: {fmtFechaHoraCompleta(data.datos[0].timestamp)}.
        </p>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <section aria-label="Cloro residual mínimo" className="rounded-lg bg-surface-base px-4 pb-1">
            <RangeIndicator
              label="Cloro residual mínimo"
              display={fmtNum(peorCloro, 2)}
              unit="mg/L"
              value={peorCloro}
              min={0}
              max={Math.ceil(Math.max(cloroMax != null ? cloroMax + 0.5 : 1, Math.max(...cloros)))}
              bandFrom={cloroMin}
              bandTo={cloroMax}
              observed={{ from: peorCloro, to: Math.max(...cloros) }}
              outOfBand="alarm"
              outLabel={cloroMin != null && peorCloro < cloroMin ? "bajo" : "alto"}
              caption={
                cloroMin != null && cloroMax != null
                  ? `banda ${fmtNum(cloroMin)}–${fmtNum(cloroMax)} mg/L`
                  : "Sin límites configurados"
              }
            />
          </section>
          <section aria-label="Edad máxima del agua" className="rounded-lg bg-surface-base px-4 pb-1">
            <RangeIndicator
              label="Edad máxima del agua"
              display={fmtNum(peorEdad)}
              unit="h"
              value={peorEdad}
              min={0}
              max={Math.ceil(Math.max(edadMax != null ? edadMax * 1.25 : 1, peorEdad))}
              bandFrom={0}
              bandTo={edadMax}
              outOfBand="warning"
              outLabel="estancada"
              caption={edadMax != null ? `normal hasta ${fmtInt(edadMax)} h` : "Sin límite configurado"}
            />
          </section>
          <section aria-label="Nudos fuera de banda" className="flex flex-col justify-center rounded-lg bg-surface-base px-4 py-3">
            <span>Nudos fuera de banda</span>
            <span className={`metric-value text-[32px] font-bold ${fuera > 0 ? "text-status-alarm" : "text-fg"}`}>
              {fuera > 0 && <span aria-hidden>■ </span>}
              {fmtInt(fuera)}
              <span className="ml-1 text-[15px] font-normal text-fg-muted">de {fmtInt(data.total)}</span>
            </span>
            <span className="text-[13px] text-fg-muted">{fmtNum(resumen.porcentajeCumplimiento)} % dentro de la banda de cloro</span>
          </section>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <section aria-label="Distribución del cloro residual" className="rounded-lg bg-surface-base px-4 py-3">
            <h3 className="mb-2 font-bold">Cloro residual por nudo</h3>
            <Histograma
              valores={cloros}
              paso={cloroMin != null && cloroMax != null && cloroMax - cloroMin <= 1 ? 0.05 : 0.1}
              banda={{ min: cloroMin, max: cloroMax }}
              unidad="mg/L"
              decimales={2}
              etiqueta={`Distribución del cloro residual en ${fmtInt(data.total)} nudos, entre ${fmtNum(peorCloro, 2)} y ${fmtNum(Math.max(...cloros), 2)} mg/L`}
            />
          </section>
          <section aria-label="Distribución de la edad del agua" className="rounded-lg bg-surface-base px-4 py-3">
            <h3 className="mb-2 font-bold">Edad del agua por nudo</h3>
            <Histograma
              valores={edades}
              paso={Math.max(1, Math.ceil(peorEdad / 24))}
              banda={{ min: null, max: edadMax }}
              unidad="h"
              decimales={0}
              etiqueta={`Distribución de la edad del agua en ${fmtInt(data.total)} nudos, hasta ${fmtNum(peorEdad)} horas`}
            />
          </section>
        </div>

        <section aria-label="Nudos" className="rounded-lg bg-surface-base px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold">Nudos</h3>
            <div role="group" aria-label="Filtro de nudos" className="flex gap-1">
              {(
                [
                  ["fuera", `Fuera de banda (${fmtInt(fuera)})`],
                  ["todos", `Todos (${fmtInt(data.total)})`],
                ] as const
              ).map(([valor, texto]) => (
                <button
                  key={valor}
                  type="button"
                  aria-pressed={filtro === valor}
                  onClick={() => setFiltro(valor)}
                  className={`h-11 rounded-md px-3 transition-colors ${
                    filtro === valor ? "bg-surface-raised font-bold text-fg" : "text-fg-muted hover:bg-surface-raised"
                  }`}
                >
                  {texto}
                </button>
              ))}
            </div>
          </div>
          {filas.length === 0 ? (
            <p className="py-3 text-fg-muted">Todos los nudos están dentro de la banda de cloro y de edad.</p>
          ) : (
            <div className="mt-2 max-h-[320px] overflow-auto" tabIndex={0} role="region" aria-label="Tabla de nudos">
              <table className="metric-value w-full border-collapse text-right">
                <thead className="sticky top-0 bg-surface-base">
                  <tr className="text-[13px] text-fg-subtle">
                    <th scope="col" className="py-1.5 text-left font-medium">Nudo</th>
                    <th scope="col" className="py-1.5 font-medium">Cloro mg/L</th>
                    <th scope="col" className="py-1.5 font-medium">Edad h</th>
                    <th scope="col" className="py-1.5 text-left font-medium pl-4">Estado</th>
                    <th scope="col" className="py-1.5"><span className="sr-only">Acción</span></th>
                  </tr>
                </thead>
                <tbody>
                  {filas.slice(0, 300).map((d) => {
                    const m = d.alerta ? MOTIVO[d.alerta] : null;
                    return (
                      <tr key={d.nodo} className="border-t border-line">
                        <th scope="row" className="py-1.5 text-left font-mono text-[13px] font-normal">{d.nodo}</th>
                        <td className={d.alerta?.startsWith("cloro") && m ? `font-bold ${m.clase}` : ""}>{fmtNum(d.cloro_mg, 2)}</td>
                        <td className={d.alerta === "edad_alta" && m ? `font-bold ${m.clase}` : ""}>{fmtNum(d.edad_h)}</td>
                        <td className={`pl-4 text-left ${m ? `font-bold ${m.clase}` : "text-fg-muted"}`}>
                          {m ? (
                            <>
                              <span aria-hidden>{m.marca} </span>
                              {m.texto}
                            </>
                          ) : (
                            "Normal"
                          )}
                        </td>
                        <td className="text-right">
                          {d.lon != null && d.lat != null && (
                            <button
                              type="button"
                              onClick={() => setMapFocusTarget({ center: [d.lon as number, d.lat as number], zoom: 17 })}
                              className="h-11 rounded-md px-2 font-sans font-semibold text-fg transition-colors hover:bg-surface-raised"
                              aria-label={`Ir al nudo ${d.nodo}`}
                            >
                              Ir al nudo
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </ModulePanel>
  );
}
