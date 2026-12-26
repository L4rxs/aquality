// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Generador determinista de redes hidráulicas SINTÉTICAS para el modo demo.
// No representa la red real de ninguna red: es una malla tipo "manzanas"
// con troncales, un tanque, un embalse, una bomba y algunas válvulas.

export type DemoNetworkInfo = {
  id: number;
  code: string;
  name: string;
  center: [number, number];
};

// Mismos centros que NETWORK_CONFIGS en store/mapStore.ts
export const DEMO_NETWORKS: DemoNetworkInfo[] = [
  { id: 1, code: "23162", name: "Cereté", center: [-75.7924, 8.8842] },
  { id: 2, code: "23189", name: "Ciénaga de Oro", center: [-75.6214, 8.8756] },
  { id: 3, code: "23660", name: "Sahagún", center: [-75.4497, 8.9463] },
  { id: 4, code: "23678", name: "San Carlos", center: [-75.7831, 8.7997] },
];

type FC = GeoJSON.FeatureCollection;

export type DemoNetwork = {
  nodes: FC;
  pipes: FC;
  stats: {
    nodes: number;
    pipes: number;
    tanks: number;
    pumps: number;
    averagePressure: number;
    minPressure: number;
    maxPressure: number;
    bbox: [number, number, number, number];
  };
};

// PRNG determinista (mulberry32): la red es idéntica en cada recarga
function prng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const round = (v: number, d = 2) => Number(v.toFixed(d));
const MATERIALS = ["PVC", "PVC", "PVC", "PEAD", "Asbesto-cemento", "Hierro dúctil"];

function buildNetwork(network: DemoNetworkInfo): DemoNetwork {
  const rand = prng(1000 + network.id * 7919);
  const [lon0, lat0] = network.center;
  const mLat = 110540;
  const mLon = 111320 * Math.cos((lat0 * Math.PI) / 180);

  const cols = 16 + (network.id % 3) * 2;
  const rows = 12 + (network.id % 2) * 2;
  const step = 95; // metros entre cruces
  const rot = ((12 + network.id * 9) * Math.PI) / 180;
  const pref = `M${network.id}`;

  // metros locales (x este, y norte) -> lon/lat
  const toLngLat = (x: number, y: number): [number, number] => {
    const xr = x * Math.cos(rot) - y * Math.sin(rot);
    const yr = x * Math.sin(rot) + y * Math.cos(rot);
    return [round(lon0 + xr / mLon, 6), round(lat0 + yr / mLat, 6)];
  };

  type N = { id: string; x: number; y: number; type: string; props: Record<string, unknown> };
  const grid: (N | null)[][] = [];
  const nodes: N[] = [];
  let seq = 100;

  for (let r = 0; r < rows; r++) {
    grid.push([]);
    for (let c = 0; c < cols; c++) {
      const gx = (c - (cols - 1) / 2) / (cols / 2);
      const gy = (r - (rows - 1) / 2) / (rows / 2);
      // Contorno orgánico: elipse con borde ruidoso
      const inside = gx * gx + gy * gy < 0.82 + rand() * 0.3;
      if (!inside) {
        grid[r].push(null);
        continue;
      }
      const n: N = {
        id: `${pref}-J${seq++}`,
        x: (c - (cols - 1) / 2) * step + (rand() - 0.5) * 26,
        y: (r - (rows - 1) / 2) * step + (rand() - 0.5) * 26,
        type: "junction",
        props: {},
      };
      grid[r].push(n);
      nodes.push(n);
    }
  }

  // Tanque elevado al occidente, alimentado por embalse + bomba
  const row = grid[Math.floor(rows / 2)];
  const input = row.find((n) => n !== null) as N;
  const tank: N = { id: `${pref}-T1`, x: input.x - 170, y: input.y + 40, type: "tank", props: {} };
  const pump: N = { id: `${pref}-B1`, x: tank.x - 190, y: tank.y - 60, type: "pump", props: {} };
  const reservoir: N = { id: `${pref}-R1`, x: pump.x - 240, y: pump.y - 110, type: "reservoir", props: {} };

  // Algunas válvulas sobre cruces interiores
  const junctions = nodes.slice();
  for (let i = 0; i < 6; i++) {
    const n = junctions[Math.floor(rand() * junctions.length)];
    if (n.type === "junction") n.type = "valve";
  }

  nodes.push(tank, pump, reservoir);

  // Hidráulica simulada: la presión cae con la distancia al tanque
  const pressures: number[] = [];
  for (const n of nodes) {
    const dKm = Math.hypot(n.x - tank.x, n.y - tank.y) / 1000;
    let p = 39 - dKm * 17 + (rand() - 0.5) * 7;
    if (n.type === "tank") p = 24;
    if (n.type === "reservoir") p = 0;
    if (n.type === "pump") p = 42;
    p = Math.max(4.5, Math.min(46, p));
    if (n.type === "reservoir") p = 0;
    const isJunction = n.type === "junction" || n.type === "valve";
    if (isJunction) pressures.push(p);
    n.props = {
      id: n.id,
      network_id: network.id,
      type: n.type,
      elevation: round(14 + rand() * 9 + (n.type === "tank" ? 22 : 0)),
      base_demand: isJunction ? round(0.15 + rand() * 0.9) : 0,
      current_pressure: round(p),
      avg_pressure: round(p + (rand() - 0.5) * 1.6),
    };
  }

  // Tuberías
  const pipes: GeoJSON.Feature[] = [];
  let pseq = 1;
  const addPipe = (a: N, b: N, diameter: number) => {
    const length = Math.hypot(a.x - b.x, a.y - b.y);
    const old = rand() < 0.3;
    pipes.push({
      type: "Feature",
      geometry: { type: "LineString", coordinates: [toLngLat(a.x, a.y), toLngLat(b.x, b.y)] },
      properties: {
        id: `${pref}-P${pseq++}`,
        network_id: network.id,
        type: "pipe",
        start_node: a.id,
        end_node: b.id,
        diameter_mm: diameter,
        length_m: round(length, 1),
        material: diameter >= 250 ? "Hierro dúctil" : MATERIALS[Math.floor(rand() * MATERIALS.length)],
        installation_year: old ? 1984 + Math.floor(rand() * 16) : 2004 + Math.floor(rand() * 20),
        past_breaks: old ? Math.floor(rand() * 5) : rand() < 0.15 ? 1 : 0,
        avg_pressure: round(
          (Number(a.props.current_pressure) + Number(b.props.current_pressure)) / 2
        ),
      },
    });
  };

  const rowTrunk = Math.floor(rows / 2);
  const colTrunk = Math.floor(cols / 2);
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const a = grid[r][c];
      if (!a) continue;
      const der = c + 1 < cols ? grid[r][c + 1] : null;
      const arr = r + 1 < rows ? grid[r + 1][c] : null;
      const onTrunkH = r === rowTrunk;
      const onTrunkV = c === colTrunk;
      if (der && (onTrunkH || rand() > 0.1)) {
        addPipe(a, der, onTrunkH ? 300 : r % 4 === 0 ? 160 : rand() < 0.5 ? 110 : 75);
      }
      if (arr && (onTrunkV || rand() > 0.1)) {
        addPipe(a, arr, onTrunkV ? 250 : c % 4 === 0 ? 160 : rand() < 0.5 ? 110 : 75);
      }
    }
  }
  addPipe(reservoir, pump, 400);
  addPipe(pump, tank, 400);
  addPipe(tank, input, 350);

  const nodesFC: FC = {
    type: "FeatureCollection",
    features: nodes.map((n) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: toLngLat(n.x, n.y) },
      properties: n.props,
    })),
  };

  const lons = nodesFC.features.map((f) => (f.geometry as GeoJSON.Point).coordinates[0]);
  const lats = nodesFC.features.map((f) => (f.geometry as GeoJSON.Point).coordinates[1]);

  return {
    nodes: nodesFC,
    pipes: { type: "FeatureCollection", features: pipes },
    stats: {
      nodes: nodes.length,
      pipes: pipes.length,
      tanks: 1,
      pumps: 1,
      averagePressure: round(pressures.reduce((s, p) => s + p, 0) / pressures.length, 1),
      minPressure: round(Math.min(...pressures), 1),
      maxPressure: round(Math.max(...pressures), 1),
      bbox: [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)],
    },
  };
}

const cache = new Map<number, DemoNetwork>();

export function getDemoNetwork(networkId: number): DemoNetwork {
  const network = DEMO_NETWORKS.find((r) => r.id === networkId) ?? DEMO_NETWORKS[0];
  let net = cache.get(network.id);
  if (!net) {
    net = buildNetwork(network);
    cache.set(network.id, net);
  }
  return net;
}

/** Todas las redes demo unidas (el mapa filtra por red_id). */
export function getAllDemoFeatures(): { nodes: FC; pipes: FC } {
  const nets = DEMO_NETWORKS.map((r) => getDemoNetwork(r.id));
  return {
    nodes: { type: "FeatureCollection", features: nets.flatMap((n) => n.nodes.features) },
    pipes: { type: "FeatureCollection", features: nets.flatMap((n) => n.pipes.features) },
  };
}
