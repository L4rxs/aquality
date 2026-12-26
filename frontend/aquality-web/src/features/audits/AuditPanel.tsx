// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import Link from "next/link";
import React, { useEffect, useMemo, useState } from "react";
import { ArrowLeft, FileDown, Play, Plus, ScanSearch } from "lucide-react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useRedes } from "@/hooks/useNetworks";
import {
  descargarDictamen,
  useActualizarRegla,
  useConfirmarEmpalmes,
  useCrearProyecto,
  useDiagnosticar,
  useEjecutarAuditoria,
  useProyectoAuditoria,
  useProyectosAuditoria,
  useReglasAuditoria,
  useResultadoAuditoria,
  type Diagnostico,
  type ErrorAuditoria,
  type Regla,
  type ResultadoDiagnostico,
  type Veredicto,
} from "@/hooks/useAudits";
import { describeApiError } from "@/lib/api/errors";
import { describirErrorEspera } from "@/lib/tasks/wait";
import ErrorConReintento from "@/components/ErrorWithRetry";
import { ResumenAval } from "@/features/signatures/RuleEndorsement";
import { fmtDateTime, fmtInt, fmtNum } from "@/lib/format";
import { TIPO_FUENTE_TXT, useAuditoriaMapa, type Severidad } from "./store";
import { OcupadoEnLinea } from "@/components/status/Busy";
import { useUsuarioActual } from "@/hooks/useCurrentUser";
import { ExcepcionVista, FormularioExcepcion, ImpactoExistentesVista } from "./ImpactOnExisting";

const campo =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "placeholder:text-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const etiqueta = "mb-1 block text-[13px] font-semibold text-fg-muted";
const botonPrimario =
  "flex h-11 w-full items-center justify-center gap-2 rounded-md bg-fg font-bold text-surface-base " +
  "hover:bg-fg/90 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";
const botonSecundario =
  "flex h-11 items-center justify-center gap-2 rounded-md border border-line-strong px-3 font-semibold " +
  "hover:bg-surface-raised disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-steel";

const ESCENARIOS: Record<string, string> = {
  estatico: "Estático / demanda mínima",
  qmh: "Hora de máximo consumo",
  eps72: "Extendida 72 h",
  incendio: "Incendio",
  empalme: "Empalme con red existente",
  topologia: "Saneamiento topológico",
  diseno: "Criterios de diseño",
  operacion: "Operación (escenarios y telecontrol)",
};

const ORDEN = Object.keys(ESCENARIOS);

function esErrorAuditoria(e: unknown): e is ErrorAuditoria {
  return !!e && typeof e === "object" && "status" in e && "detail" in e;
}
function mensajeError(e: unknown): string {
  return esErrorAuditoria(e) ? e.detail : describeApiError(e);
}

function Alerta({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[15px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

export function VeredictoBadge({ v }: { v: Veredicto | null }) {
  if (!v) return <span className="text-fg-subtle">Sin auditar</span>;
  if (v === "RECHAZADO")
    return <span data-testid="veredicto" className="rounded bg-status-alarm px-2 py-0.5 font-bold text-surface-base">■ Rechazado</span>;
  if (v === "APROBADO_CON_OBSERVACIONES")
    return <span data-testid="veredicto" className="rounded border border-status-warning px-2 py-0.5 font-bold text-status-warning">▲ Con observaciones</span>;
  return <span data-testid="veredicto" className="rounded border border-line-strong px-2 py-0.5 font-bold">Aprobado</span>;
}

// ─────────────────────────────── Diagnóstico ──────────────────────────────

function DiagnosticoVista({ d, crs }: { d: Diagnostico; crs?: ResultadoDiagnostico["crs"] }) {
  const r = d.resumen;
  return (
    <section aria-label="Diagnóstico topológico" data-testid="diagnostico" className="flex flex-col gap-2">
      <h3 className="font-bold">Diagnóstico topológico</h3>
      {crs && (
        <p className="text-[15px]">
          Coordenadas: <strong>{crs.origen}</strong> ({crs.detectado ? "detectado" : "indicado"}) → EPSG:4326
        </p>
      )}
      {r && (
        <p className="text-[13px] text-fg-muted">
          {fmtInt(r.nudos as number | undefined)} nudos · {fmtInt(r.tuberias as number | undefined)} tuberías ·{" "}
          {fmtInt(r.embalses as number | undefined)} embalses · {fmtInt(r.tanques as number | undefined)} tanques ·{" "}
          {fmtInt(r.tramos_con_vertices as number | undefined)} tramos con vértices · {String(r.unidades ?? "")} / {String(r.formula_perdidas ?? "")}
        </p>
      )}
      {d.problemas.length === 0 ? (
        <p className="text-[15px]">Sin problemas topológicos.</p>
      ) : (
        <ul className="max-h-48 overflow-y-auto rounded-md border border-line text-[13px]">
          {d.problemas.map((p, i) => (
            <li key={i} className="flex gap-2 border-b border-line px-2 py-1.5 last:border-0">
              <span className={p.severidad === "bloqueante" ? "font-bold text-status-alarm" : "font-bold text-status-warning"}>
                {p.severidad === "bloqueante" ? "■" : "▲"}
              </span>
              <span className="min-w-0">
                <span className="font-mono">{p.elemento_id}</span> — {p.mensaje}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="text-[13px] text-fg-muted">
        {d.bloqueantes} bloqueantes · {d.advertencias} advertencias.{" "}
        {d.apto_para_auditoria ? "Apto para auditar." : "Corrija los bloqueantes en el modelo y vuelva a cargarlo."}
      </p>
    </section>
  );
}

// ─────────────────────────────── Nuevo proyecto ───────────────────────────

const TIPOS_ZONA = [
  ["residencial_unifamiliar", "Residencial unifamiliar"],
  ["residencial_multifamiliar", "Residencial multifamiliar"],
  ["comercial", "Comercial"],
  ["industrial", "Industrial"],
  ["publica", "Pública"],
] as const;

const DECLARADOS = [
  ["dotacion_neta", "Dotación neta (L/hab·día)"],
  ["altitud_msnm", "Altitud (m s. n. m.)"],
  ["k1", "K1"],
  ["k2", "K2"],
  ["perdidas_pct", "Pérdidas técnicas (%)"],
  ["diametro_hidrante_mm", "Diámetro de los hidrantes (mm, Art. 72)"],
  ["densidad_hab_ha", "Densidad residencial (hab/ha, Art. 72)"],
] as const;

function NuevoProyecto({ onCreado, onVolver }: { onCreado: (id: number) => void; onVolver: () => void }) {
  const { data: redes } = useRedes();
  const setRed = useAuditoriaMapa((s) => s.setRed);
  const setHallazgos = useAuditoriaMapa((s) => s.setHallazgos);
  const [nombre, setNombre] = useState("");
  const [tipo, setTipo] = useState<"diseno_nuevo" | "ampliacion">("diseno_nuevo");
  const [redId, setRedId] = useState("");
  const [poblacion, setPoblacion] = useState("");
  const [contratista, setContratista] = useState("");
  const [interventor, setInterventor] = useState("");
  const [zona, setZona] = useState("");
  const [tipoZona, setTipoZona] = useState("");
  const [distHidrantes, setDistHidrantes] = useState("");
  const [declarados, setDeclarados] = useState<Record<string, string>>({});
  const [crs, setCrs] = useState("");
  const [archivo, setArchivo] = useState<File | null>(null);
  const [errorForm, setErrorForm] = useState<string | null>(null);
  const diag = useDiagnosticar();
  const crear = useCrearProyecto();

  const errDiag = diag.error as unknown;
  const candidatos = esErrorAuditoria(errDiag) ? errDiag.crs_candidatos : undefined;

  const base = () => {
    const f = new FormData();
    f.append("tipo", tipo);
    if (crs) f.append("crs", crs);
    if (tipo === "ampliacion" && redId) f.append("red_objetivo_id", redId);
    f.append("file", archivo as File);
    return f;
  };

  const diagnosticar = () => {
    setErrorForm(null);
    if (!archivo) return setErrorForm("Seleccione el archivo .inp del proyecto.");
    if (tipo === "ampliacion" && !redId) return setErrorForm("Elija la red existente que se amplía.");
    diag.mutate(base(), {
      onSuccess: (d) => {
        setRed(d.geojson);
        setHallazgos([]);
      },
    });
  };

  const crearProyecto = () => {
    setErrorForm(null);
    const pob = Number(poblacion);
    if (nombre.trim().length < 3) return setErrorForm("Escriba el nombre del proyecto.");
    if (!Number.isInteger(pob) || pob <= 0) return setErrorForm("La población de diseño debe ser un entero positivo (Art. 61).");
    if (!zona) return setErrorForm("Indique si el proyecto está en zona urbana o rural (diámetro mínimo, Art. 63).");
    if (!tipoZona) return setErrorForm("Indique el tipo de zona (hidrantes, Arts. 70 y 71).");
    const residencial = tipoZona.startsWith("residencial");
    const dist = Number(distHidrantes.replace(",", "."));
    if (!residencial && !(dist > 0))
      return setErrorForm("Fuera de zona residencial, escriba la distancia entre hidrantes del cuerpo de bomberos o del prestador (Art. 71).");
    const f = base();
    f.append("nombre", nombre.trim());
    f.append("poblacion_diseno", String(pob));
    f.append("zona", zona);
    f.append("tipo_zona", tipoZona);
    if (!residencial) f.append("distancia_hidrantes_m", String(dist));
    for (const [k, v] of Object.entries(declarados)) if (v.trim()) f.append(k, v.trim().replace(",", "."));
    if (contratista.trim()) f.append("contratista", contratista.trim());
    if (interventor.trim()) f.append("interventor", interventor.trim());
    crear.mutate(f, { onSuccess: (r) => onCreado(r.id) });
  };

  const d = diag.data;
  return (
    <div className="flex flex-col gap-4">
      <button type="button" onClick={onVolver} className="flex items-center gap-1.5 self-start text-fg-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Proyectos
      </button>
      <p className="text-[13px] text-fg-muted">
        El proyecto se evalúa aislado: nunca modifica la red operativa. Una ampliación se acopla en memoria a una copia del
        modelo existente solo para simular.
      </p>

      <fieldset className="flex flex-col gap-2">
        <legend className={etiqueta}>Tipo de proyecto</legend>
        <div className="grid grid-cols-2 gap-1 rounded-md bg-surface-base p-1">
          {([["diseno_nuevo", "Diseño nuevo"], ["ampliacion", "Ampliación de red"]] as const).map(([v, t]) => (
            <button key={v} type="button" aria-pressed={tipo === v} onClick={() => setTipo(v)}
              className={`h-10 rounded-md font-semibold ${tipo === v ? "bg-surface-raised text-fg" : "text-fg-muted hover:text-fg"}`}>
              {t}
            </button>
          ))}
        </div>
      </fieldset>

      {tipo === "ampliacion" && (
        <div>
          <label htmlFor="aud-red" className={etiqueta}>Red existente que se amplía</label>
          <select id="aud-red" className={campo} value={redId} onChange={(e) => setRedId(e.target.value)}>
            <option value="">Elegir…</option>
            {(redes ?? []).map((r) => <option key={r.id} value={r.id}>{r.nombre}</option>)}
          </select>
        </div>
      )}

      <div>
        <label htmlFor="aud-archivo" className={etiqueta}>Modelo EPANET (.inp)</label>
        <input id="aud-archivo" type="file" accept=".inp" className={`${campo} pt-2`}
          onChange={(e) => { setArchivo(e.target.files?.[0] ?? null); diag.reset(); }} />
      </div>

      <div>
        <label htmlFor="aud-crs" className={etiqueta}>Sistema de coordenadas</label>
        <select id="aud-crs" className={campo} value={crs} onChange={(e) => setCrs(e.target.value)}>
          <option value="">Detectar automáticamente</option>
          <option value="EPSG:9377">EPSG:9377 · MAGNA-SIRGAS Origen Nacional</option>
          <option value="EPSG:3116">EPSG:3116 · MAGNA-SIRGAS Bogotá</option>
          <option value="EPSG:3115">EPSG:3115 · MAGNA-SIRGAS Oeste</option>
          <option value="EPSG:4326">EPSG:4326 · Grados (WGS84)</option>
        </select>
        {candidatos && candidatos.length > 0 && (
          <p className="mt-1 text-[13px] text-status-warning">▲ Coordenadas ambiguas: elija entre {candidatos.join(" o ")}.</p>
        )}
      </div>

      <button type="button" className={botonSecundario} onClick={diagnosticar} disabled={diag.isPending}>
        {diag.isPending ? <OcupadoEnLinea className="" /> : <ScanSearch className="h-4 w-4" aria-hidden />}
        Diagnosticar
      </button>

      {diag.error != null && (
        <>
          <Alerta>{mensajeError(diag.error)}</Alerta>
          {esErrorAuditoria(diag.error) && diag.error.diagnostico && <DiagnosticoVista d={diag.error.diagnostico} />}
        </>
      )}

      {d && (
        <>
          <DiagnosticoVista d={d.diagnostico} crs={d.crs} />
          {tipo === "ampliacion" && (
            <p className="text-[15px]">
              {d.empalmes.length} posibles empalmes con la red existente. Se confirman después de crear el proyecto.
              {(d.demanda_existente?.length ?? 0) > 0 && (
                <> Hay {d.demanda_existente?.length} nudos existentes con{" "}
                  {fmtNum(d.demanda_existente?.reduce((a, x) => a + x.demanda_lps, 0) ?? 0, 2)} L/s de demanda dentro del área
                  del proyecto: al confirmar los empalmes indique cuáles reemplaza el proyecto.</>
              )}
            </p>
          )}
          {d.diagnostico.apto_para_auditoria && (
            <div className="flex flex-col gap-3 border-t border-line pt-3">
              <div>
                <label htmlFor="aud-nombre" className={etiqueta}>Nombre del proyecto</label>
                <input id="aud-nombre" className={campo} value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="p. ej. Urbanización El Prado, etapa 1" />
              </div>
              <div>
                <label htmlFor="aud-poblacion" className={etiqueta}>Población de diseño (hab.)</label>
                <input id="aud-poblacion" inputMode="numeric" className={`${campo} metric-value`} value={poblacion}
                  onChange={(e) => setPoblacion(e.target.value.replace(/\D/g, ""))} placeholder="Define la presión mínima (Art. 61)" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="aud-zona" className={etiqueta}>Zona</label>
                  <select id="aud-zona" className={campo} value={zona} onChange={(e) => setZona(e.target.value)}>
                    <option value="">Elegir…</option>
                    <option value="urbana">Urbana</option>
                    <option value="rural">Rural</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="aud-tipo-zona" className={etiqueta}>Tipo de zona</label>
                  <select id="aud-tipo-zona" className={campo} value={tipoZona} onChange={(e) => setTipoZona(e.target.value)}>
                    <option value="">Elegir…</option>
                    {TIPOS_ZONA.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                  </select>
                </div>
              </div>
              {tipoZona && !tipoZona.startsWith("residencial") && (
                <div>
                  <label htmlFor="aud-dist-hidrantes" className={etiqueta}>Distancia entre hidrantes del cuerpo de bomberos o del prestador (m)</label>
                  <input id="aud-dist-hidrantes" inputMode="decimal" className={`${campo} metric-value`} value={distHidrantes}
                    onChange={(e) => setDistHidrantes(e.target.value)} placeholder="Art. 71: fuera de zona residencial" />
                </div>
              )}
              <details>
                <summary className="cursor-pointer text-[13px] font-semibold">Valores de diseño declarados (opcionales)</summary>
                <p className="mt-1 text-[13px] text-fg-muted">Sin ellos, las comprobaciones de dotación, K1, K2 y pérdidas quedan sin evaluar.</p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {DECLARADOS.map(([k, t]) => (
                    <div key={k}>
                      <label htmlFor={`aud-${k}`} className={etiqueta}>{t}</label>
                      <input id={`aud-${k}`} inputMode="decimal" className={`${campo} metric-value`} value={declarados[k] ?? ""}
                        onChange={(e) => setDeclarados((d) => ({ ...d, [k]: e.target.value }))} />
                    </div>
                  ))}
                </div>
              </details>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="aud-contratista" className={etiqueta}>Contratista</label>
                  <input id="aud-contratista" className={campo} value={contratista} onChange={(e) => setContratista(e.target.value)} />
                </div>
                <div>
                  <label htmlFor="aud-interventor" className={etiqueta}>Interventor</label>
                  <input id="aud-interventor" className={campo} value={interventor} onChange={(e) => setInterventor(e.target.value)} />
                </div>
              </div>
              <button type="button" className={botonPrimario} onClick={crearProyecto} disabled={crear.isPending}>
                {crear.isPending && <OcupadoEnLinea className="" />}
                Crear proyecto de auditoría
              </button>
              {crear.error != null && <Alerta>{mensajeError(crear.error)}</Alerta>}
            </div>
          )}
        </>
      )}
      {errorForm && <Alerta>{errorForm}</Alerta>}
    </div>
  );
}

// ─────────────────────────────── Proyecto ─────────────────────────────────

function ProyectoVista({ id, onVolver }: { id: number; onVolver: () => void }) {
  const proyecto = useProyectoAuditoria(id);
  const { data: p, error, isLoading } = proyecto;
  const run = p?.ultima_auditoria ?? null;
  const resultado = useResultadoAuditoria(id, run?.estado === "completado" ? run.id : null);
  const ejecutar = useEjecutarAuditoria(id);
  const confirmar = useConfirmarEmpalmes(id);
  const { setRed, setHallazgos, severidadesVisibles, toggleSeveridad, setHallazgoActivo } = useAuditoriaMapa();
  const [seleccion, setSeleccion] = useState<string[] | null>(null);
  const [seleccionDemanda, setSeleccionDemanda] = useState<string[] | null>(null);
  const [escenario, setEscenario] = useState<string>("");
  const [descarga, setDescarga] = useState<string | null>(null);
  const [errDescarga, setErrDescarga] = useState<string | null>(null);

  useEffect(() => { if (p) setRed(p.geojson_red); }, [p, setRed]);
  useEffect(() => { setHallazgos(resultado.data?.hallazgos ?? []); }, [resultado.data, setHallazgos]);

  const hallazgos = useMemo(
    () => (resultado.data?.hallazgos ?? []).filter(
      (h) => severidadesVisibles.includes(h.severidad) && (!escenario || h.escenario === escenario)),
    [resultado.data, severidadesVisibles, escenario]);

  if (isLoading) return <p className="text-fg-muted">Cargando proyecto…</p>;
  if (!p) {
    return (
      <ErrorConReintento
        titulo="No se pudo abrir el proyecto."
        detalle={error ? describirErrorEspera(error) : null}
        onReintentar={proyecto.reintentar}
      />
    );
  }

  const confirmados = seleccion ?? p.empalmes.filter((e) => e.confirmado).map((e) => e.nodo_proyecto);
  const demandaExistente = p.demanda_existente ?? [];
  const reemplazada = seleccionDemanda ?? demandaExistente.filter((d) => d.confirmado).map((d) => d.nodo);
  const totalReemplazado = demandaExistente.filter((d) => reemplazada.includes(d.nodo)).reduce((a, d) => a + d.demanda_lps, 0);
  const demandaProyecto = Number(p.diagnostico?.resumen?.demanda_proyecto_lps ?? NaN);
  const corriendo = run?.estado === "pendiente" || run?.estado === "ejecutando" || ejecutar.isPending;
  const sinEmpalme = p.tipo === "ampliacion" && !p.empalmes.some((e) => e.confirmado);
  const r = resultado.data;

  return (
    <div className="flex flex-col gap-4" data-testid="proyecto-auditoria">
      <button type="button" onClick={onVolver} className="flex items-center gap-1.5 self-start text-fg-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Proyectos
      </button>
      <div>
        <h3 className="text-[17px] font-bold">{p.nombre}</h3>
        <p className="text-[13px] text-fg-muted">
          {p.tipo === "ampliacion" ? `Ampliación de ${p.red_existente ?? "red existente"}` : "Diseño nuevo"} ·{" "}
          {fmtInt(p.poblacion_diseno)} hab. · {p.crs_origen} · <span className="font-mono">{p.archivo_nombre}</span>
        </p>
      </div>

      {p.tipo === "ampliacion" && (
        <section aria-label="Empalmes" className="flex flex-col gap-2">
          <h3 className="font-bold">Empalmes con la red existente</h3>
          <p className="text-[13px] text-fg-muted" data-testid="radio-empalme">
            Candidatos a {fmtNum(p.radio_empalme_m ?? 2, 1)} m o menos de un nodo existente. Revise la distancia de cada
            uno antes de confirmarlo.
          </p>
          {p.empalmes.length === 0 && <p className="text-fg-muted">No se detectaron nodos cercanos.</p>}
          {p.empalmes.map((e) => (
            <label key={e.nodo_proyecto} className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-md px-2 hover:bg-surface-raised">
              <input type="checkbox" className="h-4 w-4" checked={confirmados.includes(e.nodo_proyecto)}
                onChange={() => setSeleccion(confirmados.includes(e.nodo_proyecto)
                  ? confirmados.filter((x) => x !== e.nodo_proyecto) : [...confirmados, e.nodo_proyecto])} />
              <span className="font-mono">{e.nodo_proyecto}</span> ↔ <span className="font-mono">{e.nodo_existente}</span>
              <span className="ml-auto metric-value text-fg-muted">{fmtNum(e.distancia_m, 2)} m</span>
            </label>
          ))}
          {demandaExistente.length > 0 && (
            <div className="flex flex-col gap-1" data-testid="demanda-existente">
              <h4 className="font-bold">Demanda existente que atiende ahora el proyecto</h4>
              <p className="text-[13px] text-fg-muted">
                Nudos de la red existente con demanda dentro del área del proyecto. Marque los que el proyecto reemplaza:
                su demanda no se contará dos veces en la auditoría (la red activa no cambia). Seleccionados:{" "}
                {fmtNum(totalReemplazado, 2)} L/s
                {Number.isFinite(demandaProyecto) ? ` · demanda del proyecto: ${fmtNum(demandaProyecto, 2)} L/s` : ""}.
              </p>
              {demandaExistente.map((d) => (
                <label key={d.nodo} className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-md px-2 hover:bg-surface-raised">
                  <input type="checkbox" className="h-4 w-4" checked={reemplazada.includes(d.nodo)}
                    onChange={() => setSeleccionDemanda(reemplazada.includes(d.nodo)
                      ? reemplazada.filter((x) => x !== d.nodo) : [...reemplazada, d.nodo])} />
                  <span className="font-mono">{d.nodo}</span>
                  <span className="ml-auto metric-value text-fg-muted">{fmtNum(d.demanda_lps, 2)} L/s</span>
                </label>
              ))}
            </div>
          )}
          {p.empalmes.length > 0 && (
            <button type="button" className={botonSecundario} disabled={confirmar.isPending}
              onClick={() => confirmar.mutate(
                { confirmados, ...(demandaExistente.length > 0 ? { demanda_reemplazada: reemplazada } : {}) },
                { onSuccess: () => { setSeleccion(null); setSeleccionDemanda(null); } },
              )}>
              {demandaExistente.length > 0 ? "Confirmar empalmes y demanda reemplazada" : "Confirmar empalmes seleccionados"}
            </button>
          )}
          {confirmar.error != null && <Alerta>{describeApiError(confirmar.error)}</Alerta>}
        </section>
      )}

      <button type="button" className={botonPrimario} disabled={corriendo || sinEmpalme} onClick={() => ejecutar.mutate()}>
        {corriendo ? <OcupadoEnLinea className="" /> : <Play className="h-4 w-4" aria-hidden />}
        {corriendo ? "Auditando en el motor hidráulico…" : run ? "Volver a auditar" : "Ejecutar auditoría normativa"}
      </button>
      {sinEmpalme && <p className="text-[13px] text-fg-muted">Confirme al menos un empalme para auditar la ampliación.</p>}
      {ejecutar.error != null && <Alerta>{describeApiError(ejecutar.error)}</Alerta>}
      {run?.estado === "error" && <Alerta>La auditoría falló en el servidor: {run.error}</Alerta>}
      {proyecto.errorEspera && (
        <ErrorConReintento
          titulo="No se pudo seguir la auditoría."
          detalle={proyecto.errorEspera}
          onReintentar={proyecto.reintentar}
          textoBoton="Volver a consultar"
          pista="La auditoría puede seguir corriendo en el servidor; consultar de nuevo no la repite."
        />
      )}

      {r && run?.estado === "completado" && (
        <section aria-label="Resultado de la auditoría" data-testid="resultado-auditoria" className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <VeredictoBadge v={r.veredicto} />
            <span className="text-[13px] text-fg-muted">{fmtDateTime(r.completado_en)}</span>
          </div>
          <p className="text-[15px]">
            {r.resumen?.incumplimientos ?? 0} incumplimientos · {r.resumen?.advertencias ?? 0} advertencias ·{" "}
            {Object.keys(r.resumen?.reglas_no_evaluadas ?? {}).length} reglas no evaluadas ·{" "}
            {r.resumen?.reglas_pendientes.length ?? 0} parámetros por confirmar
          </p>

          {r.excepcion && <ExcepcionVista e={r.excepcion} />}
          {r.veredicto === "RECHAZADO" && r.resumen?.excepcion_posible && r.firma?.estado === "pendiente_firma" && (
            <FormularioExcepcion pid={id} run={r} />
          )}
          {r.escenarios?.empalme?.impacto_existentes && (
            <ImpactoExistentesVista imp={r.escenarios.empalme.impacto_existentes} />
          )}

          <table className="w-full text-left text-[13px]">
            <thead className="text-fg-muted">
              <tr><th className="py-1 font-semibold">Escenario</th><th className="py-1 font-semibold">Estado</th></tr>
            </thead>
            <tbody>
              {Object.entries(r.escenarios ?? {})
                .sort(([a], [b]) => ORDEN.indexOf(a) - ORDEN.indexOf(b))
                .map(([k, e]) => (
                <tr key={k} className="border-t border-line">
                  <td className="py-1.5">{ESCENARIOS[k] ?? k}</td>
                  <td className="py-1.5 text-fg-muted">{e.estado === "ejecutado" ? "Ejecutado" : e.estado === "no_aplica" ? "No aplica" : `${e.estado}: ${e.motivo ?? ""}`}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtrar hallazgos">
            {(["incumple", "advertencia"] as Severidad[]).map((s) => (
              <label key={s} className="flex h-9 cursor-pointer items-center gap-2 rounded-md border border-line-strong px-2 text-[13px]">
                <input type="checkbox" checked={severidadesVisibles.includes(s)} onChange={() => toggleSeveridad(s)} />
                {s === "incumple" ? "■ Incumple" : "▲ Advertencia"}
              </label>
            ))}
            <select aria-label="Escenario" className={`${campo} h-9 w-auto text-[13px]`} value={escenario} onChange={(e) => setEscenario(e.target.value)}>
              <option value="">Todos los escenarios</option>
              {Object.entries(ESCENARIOS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
          </div>

          {hallazgos.length === 0 ? (
            <p className="text-fg-muted">Sin hallazgos con estos filtros.</p>
          ) : (
            <ul className="max-h-72 overflow-y-auto rounded-md border border-line" data-testid="lista-hallazgos">
              {hallazgos.map((h, i) => (
                <li key={i}>
                  <button type="button" onClick={() => setHallazgoActivo(h)}
                    className="flex w-full gap-2 border-b border-line px-2 py-2 text-left text-[13px] hover:bg-surface-raised">
                    <span className={h.severidad === "incumple" ? "font-bold text-status-alarm" : "font-bold text-status-warning"}>
                      {h.severidad === "incumple" ? "■" : "▲"}
                    </span>
                    <span className="min-w-0">
                      <span className="font-mono font-semibold">{h.elemento_id}</span>{" "}
                      <span className="text-fg-subtle">
                        {ESCENARIOS[h.escenario] ?? h.escenario}{h.articulo ? ` · ${h.articulo}` : ""}
                        {h.tipo_fuente ? ` · ${TIPO_FUENTE_TXT[h.tipo_fuente]}` : ""}
                      </span>
                      <span className="block">{h.mensaje}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}

          <button type="button" className={botonSecundario} onClick={async () => {
            setErrDescarga(null);
            try { setDescarga(await descargarDictamen(id)); } catch (e) { setErrDescarga(describeApiError(e)); }
          }}>
            <FileDown className="h-4 w-4" aria-hidden /> Descargar dictamen técnico (PDF)
          </button>
          {errDescarga && <Alerta>{errDescarga}</Alerta>}
          {r.firma && (
            <p className="text-[13px]" data-testid="estado-firma-dictamen">
              {r.firma.estado === "firmado" && r.firma.firmante
                ? `Firmado por ${r.firma.firmante.nombre} (matrícula ${r.firma.firmante.matricula}).`
                : <>▲ <b>Pendiente de firma</b>: sin validez técnica hasta que lo firme un ingeniero con matrícula vigente. </>}
              {r.firma.estado !== "firmado" && <Link href="/signatures" className="font-semibold underline">Ir a firmar</Link>}
            </p>
          )}
          <p className="break-all text-[13px] text-fg-subtle" data-testid="huella">
            Huella SHA-256 del dictamen: <span className="font-mono">{r.huella_sha256}</span>
            {descarga && <> · PDF descargado (SHA-256 <span className="font-mono">{descarga.slice(0, 16)}…</span>)</>}
          </p>
        </section>
      )}

      <details>
        <summary className="cursor-pointer font-semibold">Diagnóstico topológico</summary>
        <div className="mt-2"><DiagnosticoVista d={p.diagnostico} /></div>
      </details>
    </div>
  );
}

// ─────────────────────────────── Reglas ───────────────────────────────────

function FilaRegla({ r, esAdmin }: { r: Regla; esAdmin: boolean }) {
  const actualizar = useActualizarRegla();
  const [justificacion, setJustificacion] = useState("");
  // F24c: un requisito normativo solo lo cambia el administrador, con su justificación (queda en la bitácora)
  const bloqueada = r.tipo_fuente === "normativa" && !esAdmin;
  const [min, setMin] = useState(r.valor_min?.toString() ?? "");
  const [max, setMax] = useState(r.valor_max?.toString() ?? "");
  const [estado, setEstado] = useState(r.estado_confirmacion);
  const num = (s: string) => (s.trim() === "" ? null : Number(s.replace(",", ".")));
  const cambiado = num(min) !== r.valor_min || num(max) !== r.valor_max || estado !== r.estado_confirmacion;
  return (
    <li className="flex flex-col gap-2 border-b border-line py-3" data-testid={`regla-${r.codigo}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">{r.nombre}</p>
          <p className="text-[13px] text-fg-subtle">
            <span className="font-mono">{r.codigo}</span> · {r.norma_referencia}{r.articulo ? ` ${r.articulo}` : ""} · v{r.version}
          </p>
          {r.tipo_fuente && (
            <p className="text-[13px]" data-testid={`tipo-${r.codigo}`}>
              <span className={r.tipo_fuente === "normativa" ? "font-semibold" : "text-fg-muted"}>{TIPO_FUENTE_TXT[r.tipo_fuente]}</span>
              {r.tipo_fuente === "normativa" ? " · puede rechazar" : " · solo observación"}
            </p>
          )}
        </div>
        {r.estado_confirmacion === "confirmado" ? (
          <span className="shrink-0 text-[13px] text-fg-muted">Confirmado</span>
        ) : (
          <span className="shrink-0 text-[13px] font-bold text-status-warning">▲ Pendiente</span>
        )}
      </div>
      <div className="grid grid-cols-[1fr_1fr_1.4fr] gap-2">
        <input aria-label={`${r.codigo} mínimo`} inputMode="decimal" className={`${campo} h-9 metric-value`} placeholder={`mín. ${r.unidad}`} disabled={bloqueada} value={min} onChange={(e) => setMin(e.target.value)} />
        <input aria-label={`${r.codigo} máximo`} inputMode="decimal" className={`${campo} h-9 metric-value`} placeholder={`máx. ${r.unidad}`} disabled={bloqueada} value={max} onChange={(e) => setMax(e.target.value)} />
        <select aria-label={`${r.codigo} estado`} disabled={bloqueada} className={`${campo} h-9 text-[13px]`} value={estado} onChange={(e) => setEstado(e.target.value as Regla["estado_confirmacion"])}>
          <option value="pendiente_revision_ingeniero">Pendiente</option>
          <option value="confirmado">Confirmado</option>
        </select>
      </div>
      {r.aviso_revision && (
        <p role="note" className="text-[13px] text-status-warning" data-testid={`aviso-${r.codigo}`}>
          <span aria-hidden>▲ </span><span className="font-bold">Revisar:</span> {r.aviso_revision}
        </p>
      )}
      {r.tipo_fuente === "normativa" && r.texto_citado && (
        <p className="text-[13px] text-fg-subtle">
          {r.texto_citado}
          {!r.texto_literal_cotejado && <span className="text-status-warning"> ▲ Sin cotejar con el texto literal de la norma.</span>}
        </p>
      )}
      {r.tipo_fuente !== "normativa" && r.justificacion && <p className="text-[13px] text-fg-subtle">{r.justificacion}</p>}
      {r.nota && <p className="text-[13px] text-fg-subtle">{r.nota}</p>}
      {bloqueada && (
        <p className="text-[13px] text-fg-subtle">Requisito normativo: solo el administrador lo cambia, como versión nueva con su justificación.</p>
      )}
      {cambiado && r.tipo_fuente === "normativa" && (
        <input aria-label={`${r.codigo} justificación del cambio`} className={`${campo} h-9 text-[13px]`}
          placeholder="Justificación del cambio (artículo fuente, otra norma u otro país)" value={justificacion}
          onChange={(e) => setJustificacion(e.target.value)} />
      )}
      {cambiado && (
        <button type="button" className={`${botonSecundario} h-9`}
          disabled={actualizar.isPending || (r.tipo_fuente === "normativa" && justificacion.trim().length < 10)}
          onClick={() => actualizar.mutate({
            codigo: r.codigo, valor_min: num(min), valor_max: num(max), estado_confirmacion: estado,
            ...(r.tipo_fuente === "normativa" ? { justificacion_cambio: justificacion } : {}),
          })}>
          Guardar
        </button>
      )}
      {actualizar.error != null && <Alerta>{describeApiError(actualizar.error)}</Alerta>}
    </li>
  );
}

function ReglasPanel() {
  const { data, error, isLoading } = useReglasAuditoria();
  const { data: usuario } = useUsuarioActual();
  const esAdmin = usuario?.rol_nombre === "admin";
  if (isLoading) return <p className="text-fg-muted">Cargando reglas…</p>;
  if (error) return <Alerta>{describeApiError(error)}</Alerta>;
  return (
    <div className="flex flex-col">
      <ResumenAval />
      <p className="text-[13px] text-fg-muted">
        Solo una regla <strong>normativa</strong> (Res. 0330 de 2017, con su artículo) puede rechazar un proyecto; los
        criterios técnicos y operativos producen observaciones. Una regla sin valor no se evalúa. Mientras esté
        <strong> pendiente</strong>, sus incumplimientos solo advierten y no producen rechazo. Confirme los valores con el
        ingeniero civil responsable contra el texto vigente. El ingeniero ajusta los criterios técnicos; los requisitos
        normativos solo los cambia el administrador, con su justificación, como versión nueva sin aval.
      </p>
      <ul data-testid="lista-reglas">{(data ?? []).map((r) => <FilaRegla key={`${r.codigo}-${r.version}`} r={r} esAdmin={esAdmin} />)}</ul>
    </div>
  );
}

// ─────────────────────────────── Panel ────────────────────────────────────

export default function AuditoriaPanel() {
  const [pestana, setPestana] = useState<"proyectos" | "reglas">("proyectos");
  const [vista, setVista] = useState<{ tipo: "lista" } | { tipo: "nuevo" } | { tipo: "proyecto"; id: number }>({ tipo: "lista" });
  const proyectos = useProyectosAuditoria();
  const limpiar = useAuditoriaMapa((s) => s.limpiar);

  useEffect(() => () => limpiar(), [limpiar]);
  const volver = () => { limpiar(); setVista({ tipo: "lista" }); };

  return (
    <ModulePanel title="Auditoría de proyectos" width={480}>
      <div className="flex flex-col gap-4 text-[15px]">
        <div role="tablist" className="grid grid-cols-2 gap-1 rounded-md bg-surface-base p-1">
          {([["proyectos", "Proyectos"], ["reglas", "Reglas normativas"]] as const).map(([k, t]) => (
            <button key={k} type="button" role="tab" aria-selected={pestana === k} onClick={() => setPestana(k)}
              className={`h-10 rounded-md font-semibold ${pestana === k ? "bg-surface-raised text-fg" : "text-fg-muted hover:text-fg"}`}>
              {t}
            </button>
          ))}
        </div>

        {pestana === "reglas" ? (
          <ReglasPanel />
        ) : vista.tipo === "nuevo" ? (
          <NuevoProyecto onVolver={volver} onCreado={(id) => setVista({ tipo: "proyecto", id })} />
        ) : vista.tipo === "proyecto" ? (
          <ProyectoVista id={vista.id} onVolver={volver} />
        ) : (
          <div className="flex flex-col gap-3">
            <button type="button" className={botonPrimario} onClick={() => setVista({ tipo: "nuevo" })}>
              <Plus className="h-4 w-4" aria-hidden /> Nuevo proyecto
            </button>
            {proyectos.error ? (
              <Alerta>{describeApiError(proyectos.error)}</Alerta>
            ) : proyectos.data?.length === 0 ? (
              <p className="text-fg-muted">
                Aún no hay proyectos. Cargue el .inp de un diseño nuevo o de una ampliación para evaluarlo contra la norma
                antes de aprobar o financiar su construcción.
              </p>
            ) : (
              <ul className="flex flex-col">
                {(proyectos.data ?? []).map((p) => (
                  <li key={p.id}>
                    <button type="button" onClick={() => setVista({ tipo: "proyecto", id: p.id })}
                      className="flex min-h-[56px] w-full items-center justify-between gap-3 border-b border-line px-2 text-left hover:bg-surface-raised">
                      <span className="min-w-0">
                        <span className="block truncate font-semibold">{p.nombre}</span>
                        <span className="text-[13px] text-fg-subtle">
                          {p.tipo === "ampliacion" ? `Ampliación · ${p.red_existente ?? ""}` : "Diseño nuevo"} · {fmtInt(p.n_nodos)} nodos
                        </span>
                      </span>
                      <VeredictoBadge v={p.veredicto} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </ModulePanel>
  );
}
