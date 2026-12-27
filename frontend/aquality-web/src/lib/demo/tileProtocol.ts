// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Stand-in for the tiles of the API in the demo mode: registers the "demo://" protocol in MapLibre and generates
// vector tiles (MVT) in the browser from the synthetic network. This way the layers, filters and
// feature-state of the map do not change.
import maplibregl from "maplibre-gl";
import { GeoJSONVT } from "@maplibre/geojson-vt";
import { fromGeojsonVt } from "@maplibre/vt-pbf";
import { getAllDemoFeatures } from "./networkDemo";

let registered = false;

export function registerDemoTileProtocol() {
  if (registered) return;
  registered = true;

  const { nodes, pipes } = getAllDemoFeatures();
  const opts = { maxZoom: 16, indexMaxZoom: 10, extent: 4096, buffer: 128, tolerance: 1 };
  const indices: Record<string, GeoJSONVT> = {
    mvt_nodes: new GeoJSONVT(nodes, opts),
    mvt_pipes: new GeoJSONVT(pipes, opts),
  };

  maplibregl.addProtocol("demo", async (params) => {
    const m = params.url.match(/^demo:\/\/(\w+)\/(\d+)\/(\d+)\/(\d+)/);
    const index = m ? indices[m[1]] : undefined;
    const tile = index ? index.getTile(Number(m![2]), Number(m![3]), Number(m![4])) : null;
    if (!tile) return { data: new ArrayBuffer(0) };

    const pbf = fromGeojsonVt({ [m![1]]: tile } as unknown as Parameters<typeof fromGeojsonVt>[0], { version: 2, extent: 4096 });
    return { data: pbf.buffer.slice(pbf.byteOffset, pbf.byteOffset + pbf.byteLength) as ArrayBuffer };
  });

  console.info("[AQUALITY] Modo demo: red sintética servida vía protocolo demo:// (sin la API).");
}
