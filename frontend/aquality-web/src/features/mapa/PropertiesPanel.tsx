// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect } from "react";
import dynamic from "next/dynamic";
import { usePathname, useRouter } from "next/navigation";
import { X } from "lucide-react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useAlarmAckStore } from "@/store/alarmAckStore";
import { useAnomalias } from "@/hooks/useAnomalias";
import RangeIndicator from "@/components/scada/RangeIndicator";
import NodoConfianza from "@/features/confianza/NodoConfianza";
import { estadoDePresion } from "@/lib/maplibre/styles";
import { useUmbralesPresion } from "@/hooks/useUmbralesPresion";
import { fmtHour, fmtNum, timeAgo } from "@/lib/format";
import { nombreTipoAlerta } from "@/hooks/useAlertasActivas";

const NodeChartsCarousel = dynamic(() => import("./NodeChartsCarousel"), { ssr: false });

export const INSPECTOR_WIDTH = 340;

const TIPO_NODO: Record<string, string> = {
  junction: "Nodo de consumo",
  tank: "Tanque",
  reservoir: "Captación",
  pump: "Estación de bombeo",
  valve: "Válvula",
};

const TIPO_ANOMALIA: Record<string, string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
};

/** Número de una propiedad del activo, o null si falta o no es numérico. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function num(value: any): number | null {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

// Fila de dato: si falta el valor se dice, nunca se rellena con un número inventado.
function DataRow({ label, value }: { label: string; value: string | null }) {
  return (
    <>
      <dt className="border-b border-surface-raised py-1.5 text-fg-muted">{label}</dt>
      <dd className={`metric-value border-b border-surface-raised py-1.5 text-right ${value === null ? "text-fg-subtle" : ""}`}>
        {value ?? "Sin dato"}
      </dd>
    </>
  );
}

/**
 * Inspector del activo seleccionado, acoplado al borde derecho.
 * No es modal: el mapa sigue visible y se puede seleccionar otro activo sin cerrarlo.
 */
export default function PropertiesPanel() {
  const { selectedElement, selectElement, selectedNetworkId } = useMapStore();
  const mapInstance = useMapInstanceStore((s) => s.mapInstance);
  const acks = useAlarmAckStore((s) => s.acks);
  const acknowledge = useAlarmAckStore((s) => s.acknowledge);
  const { data: anomalias } = useAnomalias(selectedNetworkId || 1);
  const { umbrales } = useUmbralesPresion(selectedNetworkId ?? 1);
  const router = useRouter();
  const pathname = usePathname();

  const isOpen = selectedElement !== null;

  // El mapa cede el ancho del inspector para que el activo no quede tapado
  useEffect(() => {
    if (!mapInstance) return;
    mapInstance.easeTo({ padding: { right: isOpen ? INSPECTOR_WIDTH : 0 }, duration: 300 });
  }, [isOpen, mapInstance]);

  // Escape cierra el inspector
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") selectElement(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, selectElement]);

  if (!selectedElement) return null;

  const { id, type, properties } = selectedElement;
  const esNodo = type === "nodo";
  const tipoRaw = String(properties.tipo ?? properties.type ?? "junction").toLowerCase();
  const esConsumo = esNodo && tipoRaw === "junction";
  const subtitulo = esNodo ? TIPO_NODO[tipoRaw] ?? "Nodo de red" : "Tubería de distribución";

  const presion = num(esNodo ? properties.presion_actual ?? properties.presion_prom : properties.presion_prom);
  const anomalia = esNodo ? anomalias?.find((a) => a.nodo_id === id) : undefined;
  const ackAt = anomalia ? acks[anomalia.id] : undefined;

  // Sobre la línea de tiempo en la vista de mapa; hasta el borde en los demás módulos
  const bottom = pathname === "/mapa" ? 96 : 0;

  return (
    <aside
      data-testid="properties-panel"
      aria-label={`${subtitulo} ${id}`}
      className="absolute top-14 right-0 z-40 flex flex-col border-l border-line bg-surface-card text-[15px] text-fg"
      style={{ width: INSPECTOR_WIDTH, bottom }}
    >
      <header className="flex items-start justify-between gap-2 border-b border-line py-3 pr-2 pl-4">
        <div className="min-w-0">
          <div className="text-sm text-fg-muted">{subtitulo}</div>
          <h2 className="truncate font-mono text-lg font-semibold select-text">{id}</h2>
        </div>
        <button
          type="button"
          onClick={() => selectElement(null)}
          aria-label="Cerrar inspector"
          className="grid h-11 w-11 shrink-0 place-items-center rounded-md text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </header>

      {anomalia && (
        <div
          className={`flex items-center gap-3 px-4 py-2.5 ${
            anomalia.severidad === "critical"
              ? "bg-status-alarm text-surface-base"
              : "border-b border-status-warning text-status-warning"
          }`}
        >
          <div className="min-w-0 flex-1">
            <div className="font-bold">
              <span aria-hidden>{anomalia.severidad === "critical" ? "■ " : "▲ "}</span>
              {TIPO_ANOMALIA[anomalia.tipo] ?? nombreTipoAlerta(anomalia.tipo)}
              {ackAt ? ` · reconocida ${fmtHour(ackAt)}` : " · sin reconocer"}
            </div>
            <div className="text-sm">Desde las {fmtHour(anomalia.creada_en)} · {timeAgo(anomalia.creada_en)}</div>
          </div>
          {!ackAt && (
            <button
              type="button"
              onClick={() => acknowledge(anomalia.id)}
              className="h-11 shrink-0 rounded-md bg-surface-base px-3.5 font-bold text-fg"
            >
              Reconocer
            </button>
          )}
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-4 py-3.5 select-text">
        {anomalia && <p className="mb-4 text-fg-muted">{anomalia.descripcion}</p>}

        {esConsumo && presion !== null ? (
          <RangeIndicator
            label="Presión actual"
            display={fmtNum(presion)}
            unit="mca"
            value={presion}
            min={0}
            max={Math.max(60, umbrales.maxima ?? 0, presion)}
            // Banda normal = reglas de la red (auditoria_reglas); sin regla no hay banda
            bandFrom={umbrales.minima ?? Number.NEGATIVE_INFINITY}
            bandTo={umbrales.maxima ?? Number.POSITIVE_INFINITY}
            outOfBand={estadoDePresion(presion, umbrales) === "alarma" ? "alarm" : "warning"}
            outLabel={estadoDePresion(presion, umbrales) === "alarma" ? "baja" : "alta"}
            caption={
              umbrales.minima == null && umbrales.maxima == null
                ? "sin regla de presión para esta red"
                : `normal ${umbrales.minima != null ? `desde ${umbrales.minima} mca` : ""}${
                    umbrales.minima != null && umbrales.maxima != null ? " " : ""
                  }${umbrales.maxima != null ? `hasta ${umbrales.maxima} mca` : ""} · Res. 0330`
            }
          />
        ) : esConsumo ? (
          <p className="text-fg-muted">Este nodo no tiene lectura de presión.</p>
        ) : null}

        {esNodo && <NodoConfianza nodoId={id} />}
        <h3 className="mt-4 mb-1 font-bold">{esNodo ? "Datos del nodo" : "Datos de la tubería"}</h3>
        <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4">
          {esNodo ? (
            <>
              <DataRow label="Elevación" value={num(properties.elevacion) !== null ? `${fmtNum(num(properties.elevacion)!, 2)} m` : null} />
              <DataRow label="Demanda base" value={num(properties.demanda_base) !== null ? `${fmtNum(num(properties.demanda_base)!, 2)} L/s` : null} />
              {!esConsumo && (
                <DataRow label="Presión" value={presion !== null ? `${fmtNum(presion)} mca` : null} />
              )}
            </>
          ) : (
            <>
              <DataRow label="Diámetro" value={num(properties.diametro_mm) !== null ? `${fmtNum(num(properties.diametro_mm)!, 0)} mm` : null} />
              <DataRow
                label="Longitud"
                value={num(properties.longitud_m ?? properties.length) !== null ? `${fmtNum(num(properties.longitud_m ?? properties.length)!)} m` : null}
              />
              <DataRow label="Material" value={properties.material ? String(properties.material) : null} />
              <DataRow label="Año de instalación" value={properties.ano_instalacion ? String(properties.ano_instalacion) : null} />
              <DataRow
                label="Roturas históricas"
                value={num(properties.roturas_historicas) !== null ? fmtNum(num(properties.roturas_historicas)!, 0) : null}
              />
              <DataRow label="Presión promedio" value={presion !== null ? `${fmtNum(presion)} mca` : null} />
            </>
          )}
        </dl>

        {esConsumo && (
          <div className="mt-4 select-none">
            <h3 className="mb-1 font-bold">Series del nodo</h3>
            <NodeChartsCarousel nodeId={id} properties={properties} />
          </div>
        )}
      </div>

      <footer className="flex flex-col gap-2 border-t border-line px-4 py-3">
        {esNodo ? (
          <button
            type="button"
            onClick={() => router.push(`/escenarios?elementId=${id}&type=${type}`)}
            className="h-12 rounded-md bg-fg font-bold text-surface-base transition-colors hover:bg-fg/90"
          >
            Crear escenario con este nodo
          </button>
        ) : (
          <>
            <button
              type="button"
              onClick={() => router.push(`/watermain?pipeId=${id}`)}
              className="h-12 rounded-md bg-fg font-bold text-surface-base transition-colors hover:bg-fg/90"
            >
              Analizar el cierre de esta tubería
            </button>
            <button
              type="button"
              onClick={() => router.push(`/escenarios?elementId=${id}&type=${type}`)}
              className="h-11 rounded-md border border-line-strong font-semibold transition-colors hover:border-fg-subtle"
            >
              Crear escenario
            </button>
          </>
        )}
      </footer>
    </aside>
  );
}
