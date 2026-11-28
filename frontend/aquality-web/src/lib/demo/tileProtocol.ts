// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Sustituto de Martin para el modo demo: registra el protocolo "demo://" en
// MapLibre y genera teselas vectoriales (MVT) en el navegador a partir de la
// red sintética. Así las capas, filtros y feature-state del mapa no cambian.
import maplibregl from "maplibre-gl";
import { GeoJSONVT } from "@maplibre/geojson-vt";
import { fromGeojsonVt } from "@maplibre/vt-pbf";
import { getAllDemoFeatures } from "./networkDemo";

let registered = false;

export function registerDemoTileProtocol() {
  if (registered) return;
  registered = true;

  const { nodos, tuberias } = getAllDemoFeatures();
  const opts = { maxZoom: 16, indexMaxZoom: 10, extent: 4096, buffer: 128, tolerance: 1 };
  const indices: Record<string, GeoJSONVT> = {
    mvt_nodos: new GeoJSONVT(nodos, opts),
    mvt_tuberias: new GeoJSONVT(tuberias, opts),
  };

  maplibregl.addProtocol("demo", async (params) => {
    const m = params.url.match(/^demo:\/\/(\w+)\/(\d+)\/(\d+)\/(\d+)/);
    const index = m ? indices[m[1]] : undefined;
    const tile = index ? index.getTile(Number(m![2]), Number(m![3]), Number(m![4])) : null;
    if (!tile) return { data: new ArrayBuffer(0) };

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const pbf = fromGeojsonVt({ [m![1]]: tile } as any, { version: 2, extent: 4096 });
    return { data: pbf.buffer.slice(pbf.byteOffset, pbf.byteOffset + pbf.byteLength) as ArrayBuffer };
  });

  console.info("[AQUALITY] Modo demo: red sintética servida vía protocolo demo:// (sin Martin).");
}
