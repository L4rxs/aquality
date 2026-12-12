// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import ModulePanel from "@/components/layout/ModulePanel";
import { useNodosRed } from "@/hooks/useNodosRed";
import { puede, useUsuarioActual } from "@/hooks/useUsuarioActual";
import {
  type DetallePlan,
  type Motivo,
  type PuntoPlan,
  type Sugerencia,
  useAgregarPunto,
  useCerrarPlan,
  useRenovarEnlace,
  useCrearPlan,
  useDescargarPdf,
  useEditarPunto,
  usePlan,
  usePlanes,
  useQuitarPunto,
  useRevocarEnlace,
  useSimularPlan,
  useSugerencias,
} from "@/hooks/useVisitas";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt, fmtNum, hoyColombia, isoDesdeLocalColombia } from "@/lib/format";
import type { PuntoMapa } from "@/features/visitas/VisitasMapOverlay";
import { ANCHO_PANEL_VISITAS } from "@/features/visitas/medidas";
import ErrorConReintento from "@/components/ErrorConReintento";

const ROLES_EDICION = ["admin", "ingeniero"];
const SUGERIDOS_POR_DEFECTO = 15;
const NIVEL: Record<number, string> = { 0: "N0", 1: "N1", 2: "N2", 3: "N3" };
const MOTIVO_TIPO: Record<string, string> = {
  confianza: "Confianza",
  auditoria: "Auditoría",
  alerta: "Alerta",
  cierre: "Cierre",
};

const campo =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "placeholder:text-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const etiqueta = "mb-1 block text-[13px] font-semibold text-fg-muted";
const botonPrimario =
  "flex h-11 items-center justify-center gap-2 rounded-md bg-fg px-4 font-bold text-surface-base hover:bg-fg/90 " +
  "disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";
const botonSecundario =
  "flex h-11 items-center justify-center gap-2 rounded-md border border-line-strong px-4 font-semibold text-fg " +
  "hover:bg-surface-raised disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";

const nivelTxt = (n: number | null | undefined) => (n == null ? "Sin calcular" : NIVEL[n] ?? String(n));

/** Mañana a las 9:00, hora de Colombia, para el campo de la visita. */
function mananaNueve(): string {
  return `${hoyColombia(new Date(Date.now() + 24 * 3600 * 1000))}T09:00`;
}

function Alarma({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

function Cargando({ texto }: { texto: string }) {
  return (
    <div className="py-2" aria-live="polite">
      <p className="text-[13px] text-fg-muted">{texto}</p>
      <div className="mt-1.5 h-0.5 w-full overflow-hidden rounded bg-line">
        <div className="h-full w-1/3 animate-[barra-indeterminada_1.4s_ease-in-out_infinite] bg-fg-muted" />
      </div>
    </div>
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

function Motivos({ motivos }: { motivos: Motivo[] }) {
  if (!motivos.length) return <span className="text-fg-subtle">Agregado a mano, sin evidencia previa</span>;
  return (
    <ul className="flex flex-col gap-0.5">
      {motivos.map((m, i) => (
        <li key={i} className="text-[13px] text-fg-muted">
          <span className="font-semibold text-fg">{MOTIVO_TIPO[m.tipo] ?? m.tipo}:</span> {m.texto}
        </li>
      ))}
    </ul>
  );
}

/** Presión esperada con su banda, o el motivo honesto de por qué no la hay. */
function PresionEsperada({ p }: { p: PuntoPlan }) {
  if (p.presion_esperada_mca == null)
    return <span className="text-fg-muted" data-testid="sin-simulacion">Sin simulación para esa hora</span>;
  return (
    <span className="metric-value">
      {fmtNum(p.presion_esperada_mca, 1)} mca
      <span className="block text-[13px] text-fg-muted">
        banda {fmtNum(p.banda_min_mca ?? 0, 1)}–{fmtNum(p.banda_max_mca ?? 0, 1)}
      </span>
    </span>
  );
}

// ─────────────────────────────── Nuevo plan ────────────────────────────────

function NuevoPlan({
  redId,
  onCreado,
  onCancelar,
  onVistaPrevia,
}: {
  redId: number;
  onCreado: (id: number) => void;
  onCancelar: () => void;
  onVistaPrevia: (puntos: PuntoMapa[] | null) => void;
}) {
  const sug = useSugerencias(redId, true);
  const { data: nodos = [] } = useNodosRed(redId);
  const crear = useCrearPlan();
  const [nombre, setNombre] = useState("");
  const [fecha, setFecha] = useState(mananaNueve);
  const [notas, setNotas] = useState("");
  const [elegidos, setElegidos] = useState<string[] | null>(null);
  const [manual, setManual] = useState("");
  const [error, setError] = useState<string | null>(null);

  const lista: Sugerencia[] = useMemo(() => sug.data?.sugerencias ?? [], [sug.data]);
  // Por defecto, las primeras sugerencias quedan marcadas
  const marcados = elegidos ?? lista.slice(0, SUGERIDOS_POR_DEFECTO).map((s) => s.nodo_id);
  const manuales = marcados.filter((n) => !lista.some((s) => s.nodo_id === n));

  // Vista previa en el mapa: las sugerencias, y las elegidas (y las agregadas a
  // mano) con el número que tendrán en el plan, la tabla y el PDF (el orden de
  // la lista que se envía).
  const clavePrevia = `${lista.map((s) => s.nodo_id).join(",")}|${marcados.join(",")}|${nodos.length}`;
  useEffect(() => {
    const ubic = new Map(nodos.map((n) => [n.id, n]));
    const puntos: PuntoMapa[] = [
      ...marcados.map((id, i) => {
        const s = lista.find((x) => x.nodo_id === id);
        const n = ubic.get(id);
        return { nodo_id: id, numero: i + 1, lat: s?.lat ?? n?.lat ?? null, lon: s?.lon ?? n?.lon ?? null };
      }),
      ...lista
        .filter((s) => !marcados.includes(s.nodo_id))
        .map((s) => ({ nodo_id: s.nodo_id, numero: null, lat: s.lat, lon: s.lon })),
    ];
    onVistaPrevia(puntos);
    // Solo cuando cambia lo que se ve (marcados se recalcula en cada render)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clavePrevia]);
  // Al cancelar o crear, la vista previa desaparece del mapa
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => () => onVistaPrevia(null), []);

  const alternar = (id: string) =>
    setElegidos(marcados.includes(id) ? marcados.filter((n) => n !== id) : [...marcados, id]);

  const agregarManual = () => {
    const id = manual.trim();
    setError(null);
    if (!id) return;
    const nodo = nodos.find((n) => n.id === id);
    if (!nodo) return setError(`El nodo ${id} no existe en la red.`);
    if (nodo.tipo !== "junction") return setError("Solo se miden nudos de consumo (no tanques ni embalses).");
    if (!marcados.includes(id)) setElegidos([...marcados, id]);
    setManual("");
  };

  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (nombre.trim().length < 3) return setError("Escriba un nombre para el plan (mínimo 3 caracteres).");
    if (!fecha) return setError("Indique la fecha y hora prevista de la visita.");
    if (marcados.length === 0) return setError("Elija al menos un punto.");
    crear.mutate(
      { red_id: redId, nombre: nombre.trim(), fecha_visita: isoDesdeLocalColombia(fecha), notas: notas.trim() || undefined, nodos: marcados },
      { onSuccess: (d) => onCreado(d.id) }
    );
  };

  return (
    <form onSubmit={enviar} className="flex flex-col gap-3" aria-label="Nuevo plan de visita">
      <div className="grid gap-3 sm:grid-cols-[1fr_220px]">
        <div>
          <label htmlFor="plan-nombre" className={etiqueta}>Nombre del plan</label>
          <input id="plan-nombre" className={campo} value={nombre} onChange={(e) => setNombre(e.target.value)}
                 placeholder="p. ej. Campaña sector norte" />
        </div>
        <div>
          <label htmlFor="plan-fecha" className={etiqueta}>Visita prevista (hora de Colombia)</label>
          <input id="plan-fecha" type="datetime-local" className={campo} value={fecha} onChange={(e) => setFecha(e.target.value)} />
        </div>
      </div>
      <div>
        <label htmlFor="plan-notas" className={etiqueta}>Indicaciones para la cuadrilla (opcional)</label>
        <textarea id="plan-notas" rows={2} className={`${campo} h-auto py-2`} value={notas} onChange={(e) => setNotas(e.target.value)} />
      </div>

      <Seccion titulo={`Puntos sugeridos (${fmtInt(marcados.length)} elegidos)`} testId="sugerencias">
        {sug.data && <p className="mb-2 text-[13px] text-fg-muted">{sug.data.criterio}</p>}
        {sug.isLoading && <Cargando texto="Buscando qué medir…" />}
        {sug.error && <Alarma>{describeApiError(sug.error)}</Alarma>}
        {sug.data && lista.length === 0 && (
          <p className="text-fg-muted">
            No hay evidencia para sugerir puntos en esta red (ningún nodo en N0/N1, sin hallazgos, alertas ni cierres
            recientes). Agregue los nodos a mano.
          </p>
        )}
        <ul className="flex max-h-[360px] flex-col divide-y divide-line overflow-y-auto">
          {lista.map((s) => (
            <li key={s.nodo_id}>
              <label className="flex min-h-[44px] cursor-pointer items-start gap-3 py-2">
                <input type="checkbox" className="mt-1 h-5 w-5 accent-current" checked={marcados.includes(s.nodo_id)}
                       onChange={() => alternar(s.nodo_id)} aria-label={`Incluir ${s.nodo_id}`} />
                {/* El mismo número que tendrá en el mapa, la tabla y el PDF */}
                <span className="metric-value mt-0.5 w-7 shrink-0 text-right text-fg-muted" data-testid="numero-previo">
                  {marcados.includes(s.nodo_id) ? marcados.indexOf(s.nodo_id) + 1 : ""}
                </span>
                <span className="min-w-0">
                  <span className="font-mono text-[15px]">{s.nodo_id}</span>
                  <span className="ml-2 text-[13px] text-fg-subtle">{nivelTxt(s.nivel)}</span>
                  <Motivos motivos={s.motivos} />
                  {s.cercanos && s.cercanos.length > 0 && (
                    <span className="block text-[13px] text-fg-muted" data-testid="cercanos">
                      También cubre {s.cercanos.map((c) => `${c.nodo_id} (${fmtInt(Math.round(c.distancia_m))} m)`).join(", ")}
                    </span>
                  )}
                </span>
              </label>
            </li>
          ))}
        </ul>
        <div className="mt-2 flex gap-2">
          <input aria-label="Agregar nodo a mano" list="visitas-nodos" className={`${campo} font-mono`} value={manual}
                 onChange={(e) => setManual(e.target.value)} placeholder="Agregar nodo a mano (ID)" />
          <datalist id="visitas-nodos">
            {nodos.filter((n) => n.tipo === "junction").map((n) => <option key={n.id} value={n.id} />)}
          </datalist>
          <button type="button" className={botonSecundario} onClick={agregarManual}>Agregar</button>
        </div>
        {manuales.length > 0 && (
          <p className="mt-2 text-[13px] text-fg-muted">
            Agregados a mano: <span className="font-mono">{manuales.join(", ")}</span>{" "}
            <button type="button" className="underline" onClick={() => setElegidos(marcados.filter((n) => !manuales.includes(n)))}>
              quitar
            </button>
          </p>
        )}
      </Seccion>

      {error && <Alarma>{error}</Alarma>}
      {crear.error != null && <Alarma>{describeApiError(crear.error)}</Alarma>}
      <div className="flex gap-2">
        <button type="submit" className={botonPrimario} disabled={crear.isPending}>
          Crear plan con {fmtInt(marcados.length)} puntos
        </button>
        <button type="button" className={botonSecundario} onClick={onCancelar}>Cancelar</button>
      </div>
    </form>
  );
}

// ─────────────────────────────── Detalle ───────────────────────────────────

function FilaPunto({ p, editable, planId }: { p: PuntoPlan; editable: boolean; planId: number }) {
  const editar = useEditarPunto(planId);
  const quitar = useQuitarPunto(planId);
  const [acceso, setAcceso] = useState(p.acceso ?? "");
  const [instr, setInstr] = useState(p.instrumento);
  const subio = p.nivel_inicial != null && p.nivel_actual != null && p.nivel_actual > p.nivel_inicial;
  return (
    <tr className="border-t border-line align-top" data-testid="punto-plan">
      <td className="py-2 pr-2 metric-value">{p.numero}</td>
      <td className="py-2 pr-2">
        <span className="font-mono">{p.nodo_id}</span>
        <span className="block font-mono text-[13px] text-fg-subtle">
          {p.lat != null && p.lon != null ? `${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}` : "Sin ubicación"}
        </span>
      </td>
      <td className="py-2 pr-2"><PresionEsperada p={p} /></td>
      <td className="py-2 pr-2">
        {editable ? (
          <div className="flex flex-col gap-1">
            <input aria-label={`Instrumento de ${p.nodo_id}`} className={`${campo} h-9 text-[13px]`} value={instr}
                   onChange={(e) => setInstr(e.target.value)}
                   onBlur={() => instr !== p.instrumento && editar.mutate({ id: p.id, instrumento: instr })} />
            <input aria-label={`Acceso a ${p.nodo_id}`} className={`${campo} h-9 text-[13px]`} value={acceso}
                   placeholder="Acceso (hidrante, acometida…)"
                   onChange={(e) => setAcceso(e.target.value)}
                   onBlur={() => acceso !== (p.acceso ?? "") && editar.mutate({ id: p.id, acceso })} />
          </div>
        ) : (
          <span className="text-[13px]">
            {p.instrumento}
            <span className="block text-fg-muted">{p.acceso ?? "Sin indicación de acceso"}</span>
          </span>
        )}
      </td>
      <td className="max-w-[240px] py-2 pr-2"><Motivos motivos={p.motivos} /></td>
      <td className="py-2 pr-2" data-testid="lectura-punto">
        {p.lectura ? (
          <span className="metric-value">
            {fmtNum(p.lectura.presion_mca ?? 0, 1)} mca
            <span className="block text-[13px] text-fg-muted">{fmtDateTime(p.lectura.fecha_hora)}</span>
          </span>
        ) : (
          <span className="text-fg-muted">Pendiente</span>
        )}
      </td>
      <td className="py-2 pr-2 whitespace-nowrap">
        {nivelTxt(p.nivel_inicial)} → <strong>{nivelTxt(p.nivel_actual)}</strong>
        {subio && <span className="sr-only"> (subió)</span>}
      </td>
      <td className="py-2">
        {editable && !p.lectura && (
          <button type="button" className="h-11 rounded-md px-3 text-[13px] text-fg-muted hover:bg-surface-raised hover:text-fg"
                  onClick={() => {
                    // F24c: quitar un punto del plan se confirma (se pierde su orden en la ruta)
                    if (window.confirm(`¿Quitar ${p.nodo_id} del plan de visita?`)) quitar.mutate(p.id);
                  }}
                  disabled={quitar.isPending} aria-label={`Quitar ${p.nodo_id}`}>
            Quitar
          </button>
        )}
      </td>
    </tr>
  );
}

function Enlaces({ plan, editable }: { plan: DetallePlan; editable: boolean }) {
  const crear = useRenovarEnlace(plan.id);
  const revocar = useRevocarEnlace(plan.id);
  const pdf = useDescargarPdf(plan.id);
  const [dias, setDias] = useState("7");
  const [nuevo, setNuevo] = useState<{ url: string; esNuevo: boolean } | null>(null);
  const hayVigente = plan.enlaces.some((e) => e.vigente);
  const nDias = Math.min(90, Math.max(1, Number(dias) || 7));
  const abierto = plan.estado === "abierto";

  return (
    <Seccion titulo="Hoja imprimible y enlace para la cuadrilla" testId="enlaces">
      {editable && abierto ? (
        <>
          <div className="flex flex-wrap items-end gap-2">
            <div className="w-32">
              <label htmlFor="enlace-dias" className={etiqueta}>Vigencia (días)</label>
              <input id="enlace-dias" inputMode="numeric" className={campo} value={dias} onChange={(e) => setDias(e.target.value)} />
            </div>
            <button type="button" className={botonPrimario} disabled={pdf.isPending}
                    onClick={() =>
                      pdf.mutate(nDias, { onSuccess: (r) => r.enlace && setNuevo({ url: r.enlace, esNuevo: r.nuevo }) })
                    }>
              Imprimir hoja (PDF)
            </button>
            <button type="button" className={botonSecundario} disabled={crear.isPending}
                    onClick={() => {
                      if (hayVigente && !window.confirm(
                        "¿Generar un enlace nuevo? El enlace vigente queda revocado: las hojas ya impresas dejan de abrir el plan."
                      )) return;
                      crear.mutate(nDias, { onSuccess: (e) => setNuevo({ url: e.url, esNuevo: true }) });
                    }}>
              Generar enlace nuevo
            </button>
          </div>
          <p className="mt-1 text-[13px] text-fg-muted">
            El PDF lleva un QR al enlace vigente del plan; si no hay ninguno, crea uno con esta vigencia. Reimprimir
            no crea enlaces nuevos. «Generar enlace nuevo» revoca el anterior. El enlace solo muestra este plan, sin
            iniciar sesión, y todo queda en la bitácora de accesos.
          </p>
        </>
      ) : (
        <p className="text-[13px] text-fg-muted">
          {abierto ? "Solo ingeniero o admin generan la hoja y los enlaces." : "Plan cerrado: sus enlaces se revocaron al cerrarlo."}
        </p>
      )}
      {pdf.error != null && <Alarma>{describeApiError(pdf.error)}</Alarma>}
      {crear.error != null && <Alarma>{describeApiError(crear.error)}</Alarma>}
      {nuevo && (
        <div className="mt-2 rounded-md border border-line-strong p-3" data-testid="enlace-nuevo">
          <p className="text-[13px] font-semibold">
            {nuevo.esNuevo ? "Enlace nuevo del plan" : "Enlace vigente del plan (el mismo de la hoja anterior)"}
          </p>
          <div className="mt-1 flex gap-2">
            <input readOnly aria-label="Enlace del plan" className={`${campo} font-mono text-[13px]`} value={nuevo.url}
                   data-testid="enlace-url" onFocus={(e) => e.currentTarget.select()} />
            <button type="button" className={botonSecundario}
                    onClick={() => navigator.clipboard?.writeText(nuevo.url).catch(() => undefined)}>
              Copiar
            </button>
          </div>
        </div>
      )}
      {plan.enlaces.length > 0 && (
        <ul className="mt-2 flex flex-col divide-y divide-line text-[13px]">
          {plan.enlaces.map((e) => (
            <li key={e.id} className="flex min-h-[44px] items-center justify-between gap-2 py-1">
              <span>
                Enlace {e.id} · creado {fmtDateTime(e.creado_en)} por {e.creado_por ?? "Sin datos"} ·{" "}
                {e.vigente ? `vence ${fmtDateTime(e.vence_en)}` : e.revocado_en ? `revocado ${fmtDateTime(e.revocado_en)}` : "vencido"}
                {" · "}
                {fmtInt(e.usos)} {e.usos === 1 ? "apertura" : "aperturas"}
              </span>
              {editable && e.vigente && (
                <button type="button" className={botonSecundario} onClick={() => revocar.mutate(e.id)} disabled={revocar.isPending}>
                  Revocar
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Seccion>
  );
}

function ResumenCierreVista({ plan }: { plan: DetallePlan }) {
  const r = plan.resumen_cierre;
  if (!r) return null;
  return (
    <Seccion titulo="Resumen del cierre" testId="resumen-cierre">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div><dt className="text-[13px] text-fg-muted">Cubiertos</dt><dd className="metric-value text-[26px] font-bold">{fmtInt(r.cubiertos)} <span className="text-[15px] font-normal">de {fmtInt(r.puntos)}</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Nodos que pasaron a N3</dt><dd className="metric-value text-[26px] font-bold" data-testid="nuevos-n3">{fmtInt(r.nuevos_n3.length)}</dd></div>
        <div><dt className="text-[13px] text-fg-muted">Red en N3</dt><dd className="metric-value text-[19px] font-bold">{r.porcentaje_n3_antes != null ? `${fmtNum(r.porcentaje_n3_antes, 1)} %` : "Sin datos"} → {fmtNum(r.porcentaje_n3_despues, 1)} %</dd></div>
        <div><dt className="text-[13px] text-fg-muted">MAE de las lecturas</dt><dd className="metric-value text-[19px] font-bold">{r.mae_mca != null ? `${fmtNum(r.mae_mca, 2)} mca` : "Sin datos"}</dd></div>
      </dl>
      {r.pendientes.length > 0 && (
        <p className="mt-2 font-bold text-status-warning">▲ Cerrado con {fmtInt(r.pendientes.length)} puntos sin lectura: <span className="font-mono font-normal">{r.pendientes.join(", ")}</span></p>
      )}
      {r.sin_comparar.length > 0 && (
        <p className="mt-1 text-status-warning">▲ Lecturas sin simulación de su hora (no suben a N3): <span className="font-mono">{r.sin_comparar.join(", ")}</span></p>
      )}
      <p className="mt-2 text-[13px] text-fg-muted">{r.nota} Cerrado por {plan.cerrado_por ?? "Sin datos"} el {fmtDateTime(plan.cerrado_en)}.</p>
    </Seccion>
  );
}

function Detalle({ planId, editable }: { planId: number; editable: boolean }) {
  const consultaPlan = usePlan(planId);
  const { data: plan, error, isLoading } = consultaPlan;
  const { data: nodos = [] } = useNodosRed(plan?.red.id ?? 0);
  const simular = useSimularPlan(planId);
  const agregar = useAgregarPunto(planId);
  const cerrar = useCerrarPlan(planId);
  const [manual, setManual] = useState("");
  const [confirmando, setConfirmando] = useState(false);

  if (isLoading) return <Cargando texto="Cargando el plan…" />;
  if (!plan) {
    return error ? (
      <ErrorConReintento titulo="No se pudo abrir el plan." detalle={consultaPlan.errorEspera} onReintentar={consultaPlan.reintentar} />
    ) : null;
  }
  const abierto = plan.estado === "abierto";
  const sim = plan.simulacion;
  const enCurso = sim.estado === "pendiente" || sim.estado === "ejecutando";

  return (
    <div className="flex flex-col gap-3" data-testid="detalle-plan">
      <div>
        <h3 className="text-[17px] font-bold">{plan.nombre}</h3>
        <p className="text-[13px] text-fg-muted">
          Visita prevista {fmtDateTime(plan.fecha_visita)} · {fmtInt(plan.puntos.length)} puntos · creado por{" "}
          {plan.creado_por ?? "Sin datos"} · <span data-testid="estado-plan">{abierto ? "Abierto" : "Cerrado"}</span>
        </p>
        {plan.notas && <p className="mt-1 text-[15px]">{plan.notas}</p>}
      </div>

      <div data-testid="estado-simulacion">
        {consultaPlan.errorEspera ? (
          <ErrorConReintento
            titulo="No se pudo seguir la simulación del plan."
            detalle={consultaPlan.errorEspera}
            onReintentar={consultaPlan.reintentar}
            textoBoton="Volver a consultar"
          />
        ) : enCurso ? (
          <Cargando texto={`Simulando el modelo activo a las ${String(sim.hora).padStart(2, "0")}:00 con su banda Monte Carlo…`} />
        ) : sim.vigente ? (
          <p className="text-[13px] text-fg-muted">
            Presión esperada: modelo activo a las {String(sim.hora).padStart(2, "0")}:00 (hora del patrón) y banda
            p05–p95 Monte Carlo a esa hora, calculada {fmtDateTime(sim.calculada_en)}. Es una simulación, no una medición.
          </p>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-bold text-status-warning">▲ {sim.motivo}</p>
            {editable && abierto && (
              <button type="button" className={botonSecundario} onClick={() => simular.mutate()} disabled={simular.isPending}>
                Simular de nuevo
              </button>
            )}
          </div>
        )}
      </div>

      <p className="text-[15px]" data-testid="cobertura">
        Cubiertos {fmtInt(plan.cobertura.cubiertos)} de {fmtInt(plan.cobertura.total)} · pendientes{" "}
        {fmtInt(plan.cobertura.pendientes)}
      </p>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[780px] text-left text-[15px]">
          <thead className="text-[13px] text-fg-muted">
            <tr>
              <th className="py-1.5 font-semibold">#</th>
              <th className="py-1.5 font-semibold">Nodo y coordenadas</th>
              <th className="py-1.5 font-semibold">Presión esperada</th>
              <th className="py-1.5 font-semibold">Instrumento y acceso</th>
              <th className="py-1.5 font-semibold">Por qué se mide</th>
              <th className="py-1.5 font-semibold">Lectura</th>
              <th className="py-1.5 font-semibold">Confianza</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {plan.puntos.map((p) => (
              <FilaPunto key={`${p.id}-${p.acceso}-${p.instrumento}`} p={p} planId={plan.id} editable={editable && abierto} />
            ))}
          </tbody>
        </table>
      </div>

      {editable && abierto && (
        <div className="flex gap-2">
          <input aria-label="Agregar nodo al plan" list="plan-nodos" className={`${campo} font-mono`} value={manual}
                 onChange={(e) => setManual(e.target.value)} placeholder="Agregar nodo a mano (ID)" />
          <datalist id="plan-nodos">
            {nodos.filter((n) => n.tipo === "junction" && !plan.puntos.some((p) => p.nodo_id === n.id))
              .map((n) => <option key={n.id} value={n.id} />)}
          </datalist>
          <button type="button" className={botonSecundario} disabled={!manual.trim() || agregar.isPending}
                  onClick={() => agregar.mutate({ nodo_id: manual.trim() }, { onSuccess: () => setManual("") })}>
            Agregar
          </button>
        </div>
      )}
      {agregar.error != null && <Alarma>{describeApiError(agregar.error)}</Alarma>}

      <Enlaces plan={plan} editable={editable} />

      {abierto && (
        <Seccion titulo="Lecturas y cierre">
          <div className="flex flex-wrap gap-2">
            <Link href={`/campo?red=${plan.red.id}&plan=${plan.id}`} className={botonSecundario} data-testid="ir-a-campo">
              Registrar lecturas en /campo
            </Link>
            {editable && !confirmando && (
              <button type="button" className={botonPrimario} disabled={cerrar.isPending}
                      onClick={() => (plan.cobertura.pendientes > 0 ? setConfirmando(true) : cerrar.mutate(false))}>
                Cerrar plan
              </button>
            )}
          </div>
          {confirmando && (
            <div className="mt-2 rounded-md border border-status-warning p-3">
              <p className="font-bold text-status-warning">
                ▲ Quedan {fmtInt(plan.cobertura.pendientes)} puntos sin lectura. Al cerrar, quedan como pendientes en el
                resumen y se revocan los enlaces.
              </p>
              <div className="mt-2 flex gap-2">
                <button type="button" className={botonPrimario} onClick={() => cerrar.mutate(true, { onSuccess: () => setConfirmando(false) })}>
                  Cerrar con pendientes
                </button>
                <button type="button" className={botonSecundario} onClick={() => setConfirmando(false)}>Cancelar</button>
              </div>
            </div>
          )}
          {cerrar.error != null && <Alarma>{describeApiError(cerrar.error)}</Alarma>}
        </Seccion>
      )}
      <ResumenCierreVista plan={plan} />
    </div>
  );
}

// ─────────────────────────────── Panel ─────────────────────────────────────

export default function VisitasPanel({
  redId,
  redNombre,
  seleccion,
  onSeleccion,
  onVistaPrevia,
}: {
  redId: number | null;
  redNombre: string | null;
  seleccion: number | null;
  onSeleccion: (id: number | null) => void;
  /** Puntos de un plan nuevo para el mapa, antes de crearlo (`null` al salir). */
  onVistaPrevia: (puntos: PuntoMapa[] | null) => void;
}) {
  const { data: usuario } = useUsuarioActual();
  const editable = puede(usuario, ROLES_EDICION);
  const planes = usePlanes(redId);
  // El formulario abierto pertenece a una red: al cambiar de red se cierra
  const [creandoEn, setCreandoEn] = useState<number | null>(null);
  const creando = creandoEn != null && creandoEn === redId;
  const setCreando = (si: boolean) => setCreandoEn(si ? redId : null);

  return (
    <ModulePanel title="Visitas de campo" width={ANCHO_PANEL_VISITAS}>
      <div className="flex flex-col gap-3 text-[15px]">
        <p className="text-[13px] text-fg-muted">
          Red: <span className="font-semibold text-fg">{redNombre ?? "Sin red"}</span>. La oficina prepara la visita;
          la cuadrilla mide y la lectura se registra en /campo contra el plan.
        </p>
        {redId == null ? (
          <Cargando texto="Cargando redes…" />
        ) : creando ? (
          <NuevoPlan redId={redId} onCancelar={() => setCreando(false)} onVistaPrevia={onVistaPrevia}
                     onCreado={(id) => { setCreando(false); onSeleccion(id); }} />
        ) : (
          <>
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-[260px] flex-1">
                <label htmlFor="plan-elegido" className={etiqueta}>Plan de visita</label>
                <select id="plan-elegido" className={campo} value={seleccion ?? ""}
                        onChange={(e) => onSeleccion(e.target.value ? Number(e.target.value) : null)}>
                  <option value="">{planes.data?.length ? "Elija un plan" : "Sin planes en esta red"}</option>
                  {(planes.data ?? []).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.nombre} · {fmtDateTime(p.fecha_visita)} · {p.cubiertos}/{p.puntos} · {p.estado === "abierto" ? "abierto" : "cerrado"}
                    </option>
                  ))}
                </select>
              </div>
              {editable && (
                <button type="button" className={botonPrimario} onClick={() => setCreando(true)}>Nuevo plan</button>
              )}
            </div>
            {planes.error != null && <Alarma>{describeApiError(planes.error)}</Alarma>}
            {seleccion != null && <Detalle planId={seleccion} editable={editable} />}
          </>
        )}
      </div>
    </ModulePanel>
  );
}
