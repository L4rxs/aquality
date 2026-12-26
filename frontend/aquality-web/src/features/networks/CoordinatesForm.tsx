// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { MapPinned, Plus, Trash2 } from "lucide-react";
import type { Decision, PreliminaryReport, ControlPoint, CoordinateSystem } from "@/hooks/useNetworkImport";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Props = {
  report: PreliminaryReport;
  decision: Decision;
  systems: CoordinateSystem[];
  change: (partial: Partial<Decision>) => void;
};

const selectCls =
  "w-full rounded-md bg-surface-base/20 border border-fg/10 px-3 py-2 text-sm text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-steel";

/**
 * Coordinate system: confirm the detected one, choose among candidates or georeference local
 * coordinates.
 */
export default function CoordinateForm({ report, decision, systems, change }: Props) {
  const { coordinates } = report;
  const [node, setNode] = useState(coordinates.reference_nodes[0]?.id ?? "");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");

  const addPoint = () => {
    const p: ControlPoint = { node: node.trim(), lat: Number(lat), lon: Number(lon) };
    if (!p.node || !Number.isFinite(p.lat) || !Number.isFinite(p.lon) || lat === "" || lon === "") return;
    change({ controlPoints: [...decision.controlPoints.filter((x) => x.node !== p.node), p] });
    setLat("");
    setLon("");
  };

  return (
    <section className="p-3 rounded-lg border border-fg/10 bg-surface-base/20 space-y-3" data-testid="coordenadas">
      <h4 className="text-sm font-semibold text-fg flex items-center gap-1.5">
        <MapPinned className="h-4 w-4" /> Coordenadas
      </h4>
      {/* F24c (D-M2-8): with the system detected, the message of the report repeats the line below */}
      {coordinates.status !== "detectado" && <p className="text-sm text-fg-muted">{coordinates.message}</p>}

      {coordinates.status === "detectado" && (
        <p className="text-sm text-fg">
          Sistema detectado: <strong>{coordinates.detected_crs}</strong>
          {coordinates.candidates[0] ? ` (${coordinates.candidates[0].name})` : ""}
        </p>
      )}

      {coordinates.status === "ambiguo" && !decision.noMap && (
        <div className="space-y-2">
          <Label htmlFor="crs" className="text-fg-muted">
            Sistema de coordenadas del modelo *
          </Label>
          <select id="crs" className={selectCls} value={decision.crs} onChange={(e) => change({ crs: e.target.value })}>
            <option value="">Elija uno…</option>
            {coordinates.candidates.map((c) => (
              <option key={c.code} value={c.code}>
                {c.code} · {c.name} — la red quedaría en {c.center.lat.toFixed(4)}, {c.center.lon.toFixed(4)}
              </option>
            ))}
            <optgroup label="Otros sistemas del catálogo">
              {systems
                .filter((s) => !coordinates.candidates.some((c) => c.code === s.code))
                .map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.code} · {s.name}
                  </option>
                ))}
            </optgroup>
          </select>
        </div>
      )}

      {coordinates.status === "locales" && !decision.noMap && (
        <div className="space-y-2">
          <p className="text-xs text-fg-muted">
            Puntos de control: elija nodos del modelo que pueda ubicar en el terreno o en un mapa y escriba su latitud y
            longitud WGS84. Con dos o más se calcula una transformación de semejanza (escala, giro y traslación).
          </p>
          <div className="grid grid-cols-[1fr_1fr_1fr_auto] gap-2 items-end">
            <div className="space-y-1">
              <Label htmlFor="pc-nodo" className="text-xs text-fg-muted">
                Nodo
              </Label>
              <Input id="pc-nodo" list="pc-nodos" value={node} onChange={(e) => setNode(e.target.value)} />
              <datalist id="pc-nodos">
                {coordinates.reference_nodes.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.type} ({n.x}, {n.y})
                  </option>
                ))}
              </datalist>
            </div>
            <div className="space-y-1">
              <Label htmlFor="pc-lat" className="text-xs text-fg-muted">
                Latitud
              </Label>
              <Input id="pc-lat" inputMode="decimal" value={lat} onChange={(e) => setLat(e.target.value)} placeholder="8.88" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="pc-lon" className="text-xs text-fg-muted">
                Longitud
              </Label>
              <Input id="pc-lon" inputMode="decimal" value={lon} onChange={(e) => setLon(e.target.value)} placeholder="-75.79" />
            </div>
            <Button type="button" variant="outline" size="sm" onClick={addPoint} aria-label="Agregar punto de control">
              <Plus className="h-4 w-4" />
            </Button>
          </div>
          {decision.controlPoints.length > 0 && (
            <ul className="text-xs text-fg space-y-1">
              {decision.controlPoints.map((p) => (
                <li key={p.node} className="flex items-center justify-between">
                  <span>
                    {p.node} → {p.lat}, {p.lon}
                  </span>
                  <button
                    type="button"
                    className="text-status-alarm cursor-pointer"
                    aria-label={`Quitar ${p.node}`}
                    onClick={() => change({ controlPoints: decision.controlPoints.filter((x) => x.node !== p.node) })}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {coordinates.status !== "detectado" && coordinates.status !== "sin_coordenadas" && (
        <label className="flex items-center gap-2 text-sm text-fg-muted cursor-pointer">
          <input type="checkbox" checked={decision.noMap} onChange={(e) => change({ noMap: e.target.checked })} />
          Importar sin mapa (la red se simula pero no se dibuja)
        </label>
      )}
    </section>
  );
}
