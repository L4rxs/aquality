// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import BarraProgreso, { progresoDeTarea } from "@/components/estado/BarraProgreso";
import React, { useEffect, useMemo, useState } from "react";
import { FileUp } from "lucide-react";
import { toast } from "sonner";
import ModulePanel from "@/components/layout/ModulePanel";
import {
  type CalibracionResumen,
  type DetalleCalibracion,
  type EstadoCalibracion,
  useAprobarCalibracion,
  useDetalleCalibracion,
  useHistorialCalibracion,
  useSubirCalibracion,
  useTareaCalibracion,
  useVersionesModelo,
} from "@/hooks/useCalibracion";
import { puede, useUsuarioActual } from "@/hooks/useUsuarioActual";
import { describeApiError } from "@/lib/api/errors";
import ErrorConReintento from "@/components/ErrorConReintento";
import { fmtDateTime, fmtInt, fmtNum } from "@/lib/format";

const ROLES_APRUEBAN = ["admin", "ingeniero"];

const ROTULO: Record<string, string> = {
  ejecutando: "En curso",
  pendiente_aprobacion: "Pendiente de aprobación",
  calibrado_solo_facturacion: "Solo facturación, sin validar",
  pechoso: "Rechazado por el criterio",
  aprobado: "Aprobado",
  error: "Error",
};

/** Estado con doble codificación (DESIGN.md): ■ alarma, ▲ advertencia, lo normal sin color. */
function Estado({ estado }: { estado: EstadoCalibracion }) {
  const txt = ROTULO[estado] ?? estado;
  if (estado === "error" || estado === "pechoso") return <span className="font-bold text-status-alarm">■ {txt}</span>;
  if (estado === "calibrado_solo_facturacion") return <span className="font-bold text-status-warning">▲ {txt}</span>;
  return <span className="text-fg">{txt}</span>;
}

const mca = (v: number | null | undefined) => (v == null ? "Sin datos" : `${fmtNum(v, 2)} mca`);
const corto = (sha: string | null | undefined) => (sha ? sha.slice(0, 12) : "Sin datos");

function Alarma({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

function Seccion({ titulo, children, testId }: { titulo: string; children: React.ReactNode; testId?: string }) {
  return (
    <section className="border-t border-line pt-3" data-testid={testId}>
      <h3 className="mb-2 text-[15px] font-bold">{titulo}</h3>
      {children}
    </section>
  );
}

function Cargando({ texto }: { texto: string }) {
  return (
    <div className="py-2" aria-live="polite">
      <p className="text-[13px] text-fg-muted">{texto}</p>
      <div className="mt-1.5 h-0.5 w-full overflow-hidden rounded bg-line">
        <div className="barra-indeterminada h-full w-1/3 bg-fg-muted" />
      </div>
    </div>
  );
}

// ───────────────────────────── Subir CSV y seguir la tarea ─────────────────────────────

function NuevaCalibracion({ redId, onTerminada }: { redId: number; onTerminada: (id: number) => void }) {
  const [archivo, setArchivo] = useState<File | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const subir = useSubirCalibracion(redId);
  const tarea = useTareaCalibracion(taskId);
  const estadoDb = tarea.data?.estado_db ?? null;
  const resultado = tarea.data?.result ?? null;

  useEffect(() => {
    if (estadoDb === "COMPLETED" && resultado?.calibracion_id) onTerminada(resultado.calibracion_id);
  }, [estadoDb, resultado, onTerminada]);

  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    if (!archivo) return;
    setTaskId(null);
    subir.mutate(archivo, {
      onSuccess: (d) => {
        setTaskId(d.task_id);
        toast.success(`CSV recibido: ${fmtInt(d.registros)} registros. Calibración en curso.`);
      },
    });
  };

  const fallo =
    estadoDb === "FAILED" || (estadoDb === "COMPLETED" && resultado?.estado === "error")
      ? resultado?.mensaje ?? tarea.data?.error ?? "La calibración terminó con error"
      : null;

  return (
    <Seccion titulo="Nueva calibración" testId="calibracion-nueva">
      <form onSubmit={enviar} className="flex flex-col gap-2">
        <p className="text-[13px] text-fg-muted">
          CSV de facturación (UTF-8, separador coma): <span className="font-mono">conexion_id, periodo_mes, periodo_ano,
          consumo_m3, latitud, longitud</span>. El modelo activo no cambia: se genera un candidato aparte.
        </p>
        <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] hover:bg-line focus-within:ring-2 focus-within:ring-steel">
          <FileUp className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
          <span className="truncate">{archivo ? archivo.name : "Elegir archivo CSV…"}</span>
          <input
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            data-testid="calibracion-csv"
            onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
          />
        </label>
        <button
          type="submit"
          disabled={!archivo || subir.isPending}
          className="min-h-11 rounded-md bg-fg px-4 text-[15px] font-bold text-surface-base transition-colors hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:cursor-not-allowed disabled:opacity-50"
        >
          {subir.isPending ? "Subiendo…" : "Subir y calibrar"}
        </button>
      </form>
      {subir.isError && <div className="mt-2"><Alarma>No se pudo subir el CSV. {describeApiError(subir.error)}</Alarma></div>}
      {taskId && tarea.errorEspera && (
        <div className="mt-2">
          <ErrorConReintento
            titulo="No se pudo seguir la calibración."
            detalle={tarea.errorEspera}
            onReintentar={tarea.reintentar}
            textoBoton="Volver a consultar"
            pista="La calibración puede seguir corriendo en el servidor; consultar de nuevo no la repite."
          />
        </div>
      )}
      {taskId && !tarea.errorEspera && !estadoDb && <Cargando texto="Calibración en cola…" />}
      {taskId && !tarea.errorEspera && estadoDb && !["COMPLETED", "FAILED"].includes(estadoDb) && (
        <div data-testid="calibracion-tarea">
          <div className="py-2">
            <BarraProgreso titulo="Calibración" progreso={progresoDeTarea(tarea.data)} />
          </div>
        </div>
      )}
      {fallo && <div className="mt-2"><Alarma>{fallo}. Revise el CSV y que el worker de calibración esté activo.</Alarma></div>}
      {estadoDb === "COMPLETED" && resultado && resultado.estado !== "error" && (
        <p className="mt-2 text-[13px] text-fg" data-testid="calibracion-tarea-fin">
          Calibración {resultado.calibracion_id} terminada: <Estado estado={resultado.estado} />. {resultado.mensaje}
        </p>
      )}
    </Seccion>
  );
}

// ───────────────────────────── Comparación y aprobación ─────────────────────────────

function Aprobacion({ d, redId }: { d: DetalleCalibracion; redId: number }) {
  const [abierta, setAbierta] = useState(false);
  const [frase, setFrase] = useState("");
  const aprobar = useAprobarCalibracion(redId);
  const fraseOk = !d.requiere_frase || frase.trim() === d.frase_confirmacion;

  if (!abierta) {
    return (
      <button
        type="button"
        onClick={() => setAbierta(true)}
        data-testid="calibracion-aprobar"
        className="min-h-11 w-full rounded-md bg-fg px-4 text-[15px] font-bold text-surface-base hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel"
      >
        Aprobar candidato…
      </button>
    );
  }

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-line-strong p-3" data-testid="calibracion-confirmacion" role="group" aria-label="Confirmar aprobación">
      <p className="text-[13px] text-fg">
        Al aprobar, el candidato <span className="font-mono">{corto(d.modelo.candidato_sha256)}</span> reemplaza el modelo
        activo de <strong>{d.red.nombre}</strong> (<span className="font-mono">{corto(d.modelo.activo_sha256)}</span>), que
        queda respaldado. Los nodos ajustados pasan a N2 y la red se vuelve a simular. Queda registrado con su usuario.
      </p>
      {d.requiere_frase && (
        <>
          <p className="text-[13px] font-bold text-status-warning">
            ▲ Este candidato no está validado contra mediciones de campo: solo se ajustó con facturación.
          </p>
          <label className="flex flex-col gap-1 text-[13px] text-fg-muted">
            Para aprobarlo de todas formas, escriba: <span className="font-bold text-fg">{d.frase_confirmacion}</span>
            <input
              value={frase}
              onChange={(e) => setFrase(e.target.value)}
              data-testid="calibracion-frase"
              autoComplete="off"
              className="min-h-11 rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg focus:outline-none focus:ring-2 focus:ring-steel"
            />
          </label>
        </>
      )}
      {aprobar.isError && <Alarma>No se aprobó. {describeApiError(aprobar.error)}</Alarma>}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => {
            setAbierta(false);
            setFrase("");
            aprobar.reset();
          }}
          className="min-h-11 flex-1 rounded-md border border-line-strong px-3 text-[15px] hover:bg-surface-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel"
        >
          Cancelar
        </button>
        <button
          type="button"
          disabled={!fraseOk || aprobar.isPending}
          data-testid="calibracion-confirmar"
          onClick={() =>
            aprobar.mutate(
              { id: d.id, frase: d.requiere_frase ? frase.trim() : null },
              {
                onSuccess: () => {
                  toast.success(`Calibración ${d.id} aprobada: es el nuevo modelo activo de ${d.red.nombre}.`);
                  setAbierta(false);
                },
              }
            )
          }
          className="min-h-11 flex-[2] rounded-md bg-fg px-3 text-[15px] font-bold text-surface-base hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:cursor-not-allowed disabled:opacity-50"
        >
          {aprobar.isPending ? "Aprobando…" : "Aprobar y reemplazar el modelo activo"}
        </button>
      </div>
    </div>
  );
}

function Comparacion({ id, redId, puedeAprobar }: { id: number; redId: number; puedeAprobar: boolean }) {
  const { data: d, isLoading, isError, error } = useDetalleCalibracion(id);
  const limitados = useMemo(() => (d ? d.nodos.filter((n) => n.fue_limitado) : []), [d]);

  if (isLoading) return <Cargando texto="Cargando la comparación…" />;
  if (isError || !d) return <Alarma>No se pudo leer la calibración {id}. {describeApiError(error)}</Alarma>;

  const m = d.metricas;
  return (
    <Seccion titulo={`Calibración ${d.id}: candidato frente al modelo activo`} testId="calibracion-comparacion">
      <p className="text-[13px]">
        <Estado estado={d.estado} /> <span className="text-fg-muted">· periodo {d.periodo} · {fmtDateTime(d.ejecutado_en)}
        {d.ejecutado_por_usuario ? ` · ${d.ejecutado_por_usuario}` : ""}</span>
      </p>
      {d.mensaje && <p className="mt-1 text-[13px] text-fg-muted">{d.mensaje}</p>}

      <dl className="mt-3 grid grid-cols-3 gap-3" data-testid="calibracion-mae">
        <div>
          <dt className="text-[13px] text-fg-muted">MAE activo</dt>
          <dd className="metric-value text-[19px] font-bold">{mca(m.mae_antes_mca)}</dd>
        </div>
        <div>
          <dt className="text-[13px] text-fg-muted">MAE candidato</dt>
          <dd className={`metric-value text-[19px] font-bold ${m.mae_despues_mca != null && m.mae_despues_mca >= m.criterio_mae_mca ? "text-status-alarm" : ""}`}>
            {m.mae_despues_mca != null && m.mae_despues_mca >= m.criterio_mae_mca ? "■ " : ""}
            {mca(m.mae_despues_mca)}
          </dd>
        </div>
        <div>
          <dt className="text-[13px] text-fg-muted">Lecturas</dt>
          <dd className="metric-value text-[19px] font-bold">{m.pares_validados ? fmtInt(m.pares_validados) : "Sin datos"}</dd>
        </div>
      </dl>
      <p className="mt-1 text-[13px] text-fg-subtle">
        MAE contra mediciones de presión reales de campo o telemetría (criterio: menos de {fmtNum(m.criterio_mae_mca, 0)} mca y
        no empeorar el activo). Sin mediciones no hay MAE: se muestra «Sin datos».
      </p>
      {d.advertencia && <p className="mt-2 text-[13px] font-bold text-status-warning">▲ {d.advertencia}</p>}

      <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-[13px]" data-testid="calibracion-factores">
        <dt className="text-fg-muted">Nodos ajustados</dt>
        <dd className="metric-value text-right">{fmtInt(d.factores.aplicados)}</dd>
        <dt className="text-fg-muted">Factor aplicado (mín.–máx.)</dt>
        <dd className="metric-value text-right">
          {d.factores.minimo == null ? "Sin datos" : `${fmtNum(d.factores.minimo, 2)}–${fmtNum(d.factores.maximo ?? 0, 2)}`}
        </dd>
        <dt className="text-fg-muted">
          Limitados al rango {fmtNum(d.factores.rango[0], 1)}–{fmtNum(d.factores.rango[1], 1)}
        </dt>
        <dd className={`metric-value text-right ${d.factores.limitados ? "font-bold text-status-warning" : ""}`}>
          {d.factores.limitados == null ? "Sin datos" : `${d.factores.limitados ? "▲ " : ""}${fmtInt(d.factores.limitados)}`}
        </dd>
      </dl>
      {d.factores.sin_dato_de_limite > 0 && (
        <p className="mt-1 text-[13px] text-fg-subtle">
          {fmtInt(d.factores.sin_dato_de_limite)} nodos de una calibración anterior a F6: no se registró si su factor se limitó.
        </p>
      )}

      <div className="mt-3 max-h-56 overflow-y-auto rounded-md border border-line" data-testid="calibracion-nodos">
        <table className="w-full border-collapse text-[13px] tabular-nums">
          <thead className="sticky top-0 bg-surface-card text-fg-muted">
            <tr className="border-b border-line">
              <th className="px-2 py-1.5 text-left font-semibold">Nodo</th>
              <th className="px-2 py-1.5 text-right font-semibold">Antes L/s</th>
              <th className="px-2 py-1.5 text-right font-semibold">Después L/s</th>
              <th className="px-2 py-1.5 text-right font-semibold">Factor</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {d.nodos.map((n) => (
              <tr key={n.nodo_id}>
                <td className="px-2 py-1.5 font-mono break-all">{n.nodo_id}</td>
                <td className="px-2 py-1.5 text-right">{fmtNum(n.demanda_antes_lps, 3)}</td>
                <td className="px-2 py-1.5 text-right">{fmtNum(n.demanda_despues_lps, 3)}</td>
                <td className="px-2 py-1.5 text-right whitespace-nowrap" title={n.factor_calculado != null ? `Calculado: ${fmtNum(n.factor_calculado, 2)}` : undefined}>
                  {n.fue_limitado ? <span className="font-bold text-status-warning">▲ </span> : null}
                  {n.factor_aplicado == null ? "Sin datos" : fmtNum(n.factor_aplicado, 2)}
                </td>
              </tr>
            ))}
            {d.nodos.length === 0 && (
              <tr><td colSpan={4} className="px-2 py-2 text-fg-muted">Ningún nodo ajustado.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-[13px] text-fg-subtle">
        En el mapa: nodos ajustados con anillo claro; ▲ factor limitado ({fmtInt(limitados.length)}).
        {d.nodos_sin_ubicacion > 0 ? ` ${fmtInt(d.nodos_sin_ubicacion)} sin ubicación en la base.` : ""}
      </p>

      <div className="mt-3 flex flex-col gap-2">
        {d.modelo.obsoleto && (
          <Alarma>El modelo activo cambió después de generar este candidato: no se puede aprobar. Calibre de nuevo.</Alarma>
        )}
        {!d.modelo.candidato_existe && d.estado !== "aprobado" && d.estado !== "ejecutando" && (
          <Alarma>El archivo del candidato ya no existe en el servidor.</Alarma>
        )}
        {d.estado === "aprobado" && (
          <p className="text-[13px] text-fg">
            Aprobada por {d.aprobado_por_usuario ?? "Sin datos"} el {fmtDateTime(d.aprobado_en)}. Modelo resultante{" "}
            <span className="font-mono">{corto(d.modelo.aprobado_sha256)}</span>.
          </p>
        )}
        {d.aprobable && puedeAprobar && <Aprobacion key={d.id} d={d} redId={redId} />}
        {d.aprobable && !puedeAprobar && (
          <p className="text-[13px] text-fg-muted">Solo los roles admin e ingeniero pueden aprobar un candidato.</p>
        )}
      </div>
    </Seccion>
  );
}

// ───────────────────────────── Historial y versiones ─────────────────────────────

function Historial({
  filas,
  seleccion,
  onElegir,
}: {
  filas: CalibracionResumen[];
  seleccion: number | null;
  onElegir: (id: number) => void;
}) {
  if (filas.length === 0) {
    return (
      <p className="text-[13px] text-fg-muted">
        Esta red aún no tiene calibraciones. Suba el CSV de facturación del último periodo para generar el primer candidato.
      </p>
    );
  }
  return (
    <ul className="flex max-h-72 flex-col gap-1 overflow-y-auto scrollbar-thin" data-testid="calibracion-historial">
      {filas.map((c) => (
        <li key={c.id}>
          <button
            type="button"
            onClick={() => onElegir(c.id)}
            aria-pressed={seleccion === c.id}
            className={`flex min-h-11 w-full items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 text-left text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel ${
              seleccion === c.id ? "border-line-strong bg-surface-raised" : "border-line hover:border-line-strong"
            }`}
          >
            <span className="flex min-w-0 flex-col">
              <span className="font-bold">Calibración {c.id} · periodo {c.periodo}</span>
              <span className="truncate text-fg-muted">
                {fmtDateTime(c.fecha)} · {c.nodos_ajustados == null ? "Sin datos" : `${fmtInt(c.nodos_ajustados)} nodos`} · MAE{" "}
                {c.mae_despues == null ? "Sin datos" : `${fmtNum(c.mae_despues, 2)} mca`}
              </span>
            </span>
            <span className="shrink-0 text-right"><Estado estado={c.estado} /></span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function VersionesModelo({ redId }: { redId: number }) {
  const { data, isLoading, isError, error } = useVersionesModelo(redId);
  if (isLoading) return <Cargando texto="Cargando versiones del modelo…" />;
  if (isError || !data) return <Alarma>No se pudieron leer las versiones. {describeApiError(error)}</Alarma>;
  return (
    <div data-testid="calibracion-versiones">
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
        <dt className="text-fg-muted">Modelo activo</dt>
        <dd className="font-mono" title={data.activo?.sha256}>{data.activo ? corto(data.activo.sha256) : "Sin modelo"}</dd>
        <dt className="text-fg-muted">Desde</dt>
        <dd>
          {data.activo_desde_calibracion
            ? `Calibración ${data.activo_desde_calibracion}`
            : "Importación del modelo (sin calibración aprobada)"}
          {data.activo ? ` · archivo del ${fmtDateTime(data.activo.modificado_en)}` : ""}
        </dd>
      </dl>
      {data.versiones.length > 0 ? (
        <ol className="mt-2 flex flex-col gap-1 text-[13px]">
          {data.versiones.map((v) => (
            <li key={v.calibracion_id} className="rounded-md border border-line px-2.5 py-1.5">
              <span className="font-bold">Calibración {v.calibracion_id}</span>
              {v.es_activo ? <span className="text-fg-muted"> · activa</span> : null}
              <span className="block text-fg-muted">
                {fmtDateTime(v.aprobado_en)} · {v.aprobado_por ?? "Sin datos"} ·{" "}
                {v.validado_en_campo ? "validada en campo" : "sin validación de campo (confirmada por escrito)"}
              </span>
              <span className="block font-mono text-fg-subtle">
                {corto(v.sha256_anterior)} → {corto(v.sha256)}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-2 text-[13px] text-fg-muted">Ninguna calibración aprobada todavía en esta red.</p>
      )}
      <p className="mt-2 text-[13px] text-fg-subtle">{data.nota}</p>
    </div>
  );
}

// ───────────────────────────── Panel ─────────────────────────────

export default function CalibracionPanel({
  redId,
  redNombre,
  seleccion,
  onSeleccion,
}: {
  redId: number | null;
  redNombre: string | null;
  seleccion: number | null;
  onSeleccion: (id: number | null) => void;
}) {
  const { data: usuario } = useUsuarioActual();
  const historial = useHistorialCalibracion(redId);
  const puedeEditar = puede(usuario, ROLES_APRUEBAN);
  const filas = useMemo(() => historial.data?.calibraciones ?? [], [historial.data]);

  // Al abrir, la calibración más reciente de la red
  useEffect(() => {
    if (seleccion == null && filas.length > 0) onSeleccion(filas[0].id);
  }, [seleccion, filas, onSeleccion]);

  const alTerminar = React.useCallback(
    (id: number) => {
      historial.refetch();
      onSeleccion(id);
    },
    [historial, onSeleccion]
  );

  return (
    <ModulePanel title="Calibración del modelo" width={460}>
      <div className="flex h-full flex-col gap-3 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="calibracion-panel">
        <p className="text-[13px] text-fg-muted" data-testid="calibracion-red">
          Red: <span className="font-bold text-fg">{redNombre ?? "Sin red seleccionada"}</span>
        </p>
        {redId == null ? (
          <p className="text-[13px] text-fg-muted">Elija una red en la barra superior.</p>
        ) : (
          <>
            {puedeEditar && <NuevaCalibracion key={redId} redId={redId} onTerminada={alTerminar} />}
            <Seccion titulo="Calibraciones de la red">
              {historial.isLoading ? (
                <Cargando texto="Cargando el historial…" />
              ) : historial.isError ? (
                <Alarma>No se pudo leer el historial. {describeApiError(historial.error)}</Alarma>
              ) : (
                <Historial filas={filas} seleccion={seleccion} onElegir={onSeleccion} />
              )}
            </Seccion>
            {seleccion != null && <Comparacion key={seleccion} id={seleccion} redId={redId} puedeAprobar={puedeEditar} />}
            <Seccion titulo="Versiones del modelo activo">
              <VersionesModelo redId={redId} />
            </Seccion>
          </>
        )}
      </div>
    </ModulePanel>
  );
}
