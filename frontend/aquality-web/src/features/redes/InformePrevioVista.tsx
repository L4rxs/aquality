// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import type { InformePrevio } from "@/hooks/useImportacionRed";

const ETIQUETAS_ELEMENTOS: Record<string, string> = {
  nudos: "Nudos",
  embalses: "Embalses",
  tanques: "Tanques",
  tuberias: "Tuberías",
  valvulas: "Válvulas",
  bombas: "Bombas",
  emisores: "Emisores",
  controles: "Controles",
  reglas: "Reglas",
  patrones: "Patrones",
  curvas: "Curvas",
};

const fmt = (n: number) => n.toLocaleString("es-CO");

function Fila({ etiqueta, valor }: { etiqueta: string; valor: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-3 text-sm">
      <span className="text-fg-muted">{etiqueta}</span>
      <span className="text-fg text-right">{valor}</span>
    </div>
  );
}

/** Informe previo de una importación: qué trae el archivo y qué hará la plataforma con él. */
export default function InformePrevioVista({ informe }: { informe: InformePrevio }) {
  const { archivo, modelo, elementos, diagnostico, simulacion_prueba: prueba } = informe;
  const tiposValvula = (elementos.valvulas_por_tipo ?? {}) as Record<string, number>;

  return (
    <div className="space-y-4" data-testid="informe-previo">
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="space-y-1.5 p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1">Archivo</h4>
          <Fila etiqueta="Nombre" valor={archivo.nombre} />
          <Fila etiqueta="Tamaño" valor={`${(archivo.bytes / 1024).toFixed(0)} KB · ${fmt(archivo.lineas)} líneas`} />
          <Fila etiqueta="Codificación" valor={<span title={archivo.codificacion_detalle}>{archivo.codificacion}</span>} />
          <Fila etiqueta="Unidades de caudal" valor={modelo.unidades_caudal} />
          <Fila etiqueta="Fórmula de pérdidas" valor={modelo.formula_nombre} />
          <Fila etiqueta="Duración / paso" valor={`${modelo.tiempos.duracion} h / ${modelo.tiempos.paso_hidraulico} h`} />
          <Fila etiqueta="Calidad" valor={modelo.calidad.parametro} />
        </div>
        <div className="space-y-1.5 p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1">Elementos</h4>
          {Object.entries(ETIQUETAS_ELEMENTOS).map(([clave, etiqueta]) =>
            typeof elementos[clave] === "number" && (elementos[clave] as number) > 0 ? (
              <Fila key={clave} etiqueta={etiqueta} valor={fmt(elementos[clave] as number)} />
            ) : null
          )}
          {Object.keys(tiposValvula).length > 0 && (
            <Fila
              etiqueta="Tipos de válvula"
              valor={Object.entries(tiposValvula)
                .map(([t, n]) => `${t} ${n}`)
                .join(" · ")}
            />
          )}
          <Fila
            etiqueta="Sectores ([TAGS])"
            valor={
              <span data-testid="sectores-detectados" title={informe.sectores?.criterio}>
                {informe.sectores ? (informe.sectores.detectados > 0 ? `${informe.sectores.detectados} · ${informe.sectores.codigos.slice(0, 8).join(", ")}` : "No declara") : "Sin datos"}
              </span>
            }
          />
        </div>
        {informe.sectores && Object.keys(informe.sectores.etiquetas_descartadas ?? {}).length > 0 && (
          <details className="mt-2 text-xs text-fg-muted" data-testid="etiquetas-descartadas">
            <summary className="cursor-pointer">
              {Object.keys(informe.sectores.etiquetas_descartadas ?? {}).length} etiquetas de [TAGS] no se toman como sector
            </summary>
            <p className="mt-1">{informe.sectores.criterio}</p>
            <ul className="mt-1 space-y-0.5">
              {Object.entries(informe.sectores.etiquetas_descartadas ?? {}).map(([t, motivo]) => (
                <li key={t}><span className="font-mono text-fg">{t}</span>: {motivo}</li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <section className="p-3 rounded-lg border border-fg/10 bg-surface-base/20 space-y-2">
        <h4 className="text-sm font-semibold text-fg">Diagnóstico topológico</h4>
        <p className={`flex items-center gap-2 text-sm ${prueba.ok ? "text-fg" : "text-status-alarm"}`}>
          {prueba.ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
          Simulación de prueba: {prueba.mensaje}
        </p>
        {diagnostico.problemas.length === 0 ? (
          <p className="text-sm text-fg-muted">Sin problemas de topología.</p>
        ) : (
          <ul className="space-y-1">
            {diagnostico.problemas.map((p) => (
              <li
                key={p.codigo}
                className={`flex items-start gap-2 text-sm ${
                  p.severidad === "bloqueante" ? "text-status-alarm" : "text-fg-muted"
                }`}
              >
                {p.severidad === "bloqueante" ? (
                  <XCircle className="h-4 w-4 mt-0.5 shrink-0" />
                ) : (
                  <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
                )}
                <span>
                  {p.mensaje} ({fmt(p.total)}
                  {p.ejemplos.length > 0 ? `: ${p.ejemplos.join(", ")}${p.total > p.ejemplos.length ? "…" : ""}` : ""})
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1">Se respeta</h4>
          <ul className="list-disc pl-5 space-y-1 text-xs text-fg-muted">
            {informe.respetado.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
        <div className="p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1 flex items-center gap-1.5">
            <Info className="h-4 w-4" /> No se usa o se aproxima
          </h4>
          {informe.no_soportado.length === 0 ? (
            <p className="text-xs text-fg-muted">Todo el contenido del archivo se usa.</p>
          ) : (
            <ul className="space-y-1 text-xs text-fg-muted">
              {informe.no_soportado.map((n) => (
                <li key={n.elemento + n.detalle}>
                  <span className="font-semibold text-fg">{n.elemento}</span>: {n.detalle} {n.efecto}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
