// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { MapPinned, Plus, Trash2 } from "lucide-react";
import type { Decision, InformePrevio, PuntoControl, SistemaCoordenadas } from "@/hooks/useImportacionRed";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Props = {
  informe: InformePrevio;
  decision: Decision;
  sistemas: SistemaCoordenadas[];
  cambiar: (parcial: Partial<Decision>) => void;
};

const selectCls =
  "w-full rounded-md bg-surface-base/20 border border-fg/10 px-3 py-2 text-sm text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-steel";

/** Sistema de coordenadas: confirmar el detectado, elegir entre candidatos o georreferenciar coordenadas locales. */
export default function CoordenadasForm({ informe, decision, sistemas, cambiar }: Props) {
  const { coordenadas } = informe;
  const [nodo, setNodo] = useState(coordenadas.nodos_referencia[0]?.id ?? "");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");

  const agregarPunto = () => {
    const p: PuntoControl = { nodo: nodo.trim(), lat: Number(lat), lon: Number(lon) };
    if (!p.nodo || !Number.isFinite(p.lat) || !Number.isFinite(p.lon) || lat === "" || lon === "") return;
    cambiar({ puntosControl: [...decision.puntosControl.filter((x) => x.nodo !== p.nodo), p] });
    setLat("");
    setLon("");
  };

  return (
    <section className="p-3 rounded-lg border border-fg/10 bg-surface-base/20 space-y-3" data-testid="coordenadas">
      <h4 className="text-sm font-semibold text-fg flex items-center gap-1.5">
        <MapPinned className="h-4 w-4" /> Coordenadas
      </h4>
      {/* F24c (D-M2-8): con el sistema detectado, el mensaje del informe repite la línea de abajo */}
      {coordenadas.estado !== "detectado" && <p className="text-sm text-fg-muted">{coordenadas.mensaje}</p>}

      {coordenadas.estado === "detectado" && (
        <p className="text-sm text-fg">
          Sistema detectado: <strong>{coordenadas.crs_detectado}</strong>
          {coordenadas.candidatos[0] ? ` (${coordenadas.candidatos[0].nombre})` : ""}
        </p>
      )}

      {coordenadas.estado === "ambiguo" && !decision.sinMapa && (
        <div className="space-y-2">
          <Label htmlFor="crs" className="text-fg-muted">
            Sistema de coordenadas del modelo *
          </Label>
          <select id="crs" className={selectCls} value={decision.crs} onChange={(e) => cambiar({ crs: e.target.value })}>
            <option value="">Elija uno…</option>
            {coordenadas.candidatos.map((c) => (
              <option key={c.codigo} value={c.codigo}>
                {c.codigo} · {c.nombre} — la red quedaría en {c.centro.lat.toFixed(4)}, {c.centro.lon.toFixed(4)}
              </option>
            ))}
            <optgroup label="Otros sistemas del catálogo">
              {sistemas
                .filter((s) => !coordenadas.candidatos.some((c) => c.codigo === s.codigo))
                .map((s) => (
                  <option key={s.codigo} value={s.codigo}>
                    {s.codigo} · {s.nombre}
                  </option>
                ))}
            </optgroup>
          </select>
        </div>
      )}

      {coordenadas.estado === "locales" && !decision.sinMapa && (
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
              <Input id="pc-nodo" list="pc-nodos" value={nodo} onChange={(e) => setNodo(e.target.value)} />
              <datalist id="pc-nodos">
                {coordenadas.nodos_referencia.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.tipo} ({n.x}, {n.y})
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
            <Button type="button" variant="outline" size="sm" onClick={agregarPunto} aria-label="Agregar punto de control">
              <Plus className="h-4 w-4" />
            </Button>
          </div>
          {decision.puntosControl.length > 0 && (
            <ul className="text-xs text-fg space-y-1">
              {decision.puntosControl.map((p) => (
                <li key={p.nodo} className="flex items-center justify-between">
                  <span>
                    {p.nodo} → {p.lat}, {p.lon}
                  </span>
                  <button
                    type="button"
                    className="text-status-alarm cursor-pointer"
                    aria-label={`Quitar ${p.nodo}`}
                    onClick={() => cambiar({ puntosControl: decision.puntosControl.filter((x) => x.nodo !== p.nodo) })}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {coordenadas.estado !== "detectado" && coordenadas.estado !== "sin_coordenadas" && (
        <label className="flex items-center gap-2 text-sm text-fg-muted cursor-pointer">
          <input type="checkbox" checked={decision.sinMapa} onChange={(e) => cambiar({ sinMapa: e.target.checked })} />
          Importar sin mapa (la red se simula pero no se dibuja)
        </label>
      )}
    </section>
  );
}
