// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Generador determinista de redes hidráulicas SINTÉTICAS para el modo demo.
// No representa la red real de ningún municipio: es una malla tipo "manzanas"
// con troncales, un tanque, un embalse, una bomba y algunas válvulas.

export type DemoRed = {
  id: number;
  codigo: string;
  nombre: string;
  centro: [number, number];
};

// Mismos centros que NETWORK_CONFIGS en store/mapStore.ts
export const DEMO_REDES: DemoRed[] = [
  { id: 1, codigo: "23162", nombre: "Cereté", centro: [-75.7924, 8.8842] },
  { id: 2, codigo: "23189", nombre: "Ciénaga de Oro", centro: [-75.6214, 8.8756] },
  { id: 3, codigo: "23660", nombre: "Sahagún", centro: [-75.4497, 8.9463] },
  { id: 4, codigo: "23678", nombre: "San Carlos", centro: [-75.7831, 8.7997] },
];

type FC = GeoJSON.FeatureCollection;

export type DemoNetwork = {
  nodos: FC;
  tuberias: FC;
  stats: {
    nodos: number;
    tuberias: number;
    tanques: number;
    bombas: number;
    presionMedia: number;
    presionMin: number;
    presionMax: number;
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
const MATERIALES = ["PVC", "PVC", "PVC", "PEAD", "Asbesto-cemento", "Hierro dúctil"];

function buildNetwork(red: DemoRed): DemoNetwork {
  const rand = prng(1000 + red.id * 7919);
  const [lon0, lat0] = red.centro;
  const mLat = 110540;
  const mLon = 111320 * Math.cos((lat0 * Math.PI) / 180);

  const cols = 16 + (red.id % 3) * 2;
  const rows = 12 + (red.id % 2) * 2;
  const paso = 95; // metros entre cruces
  const rot = ((12 + red.id * 9) * Math.PI) / 180;
  const pref = `M${red.id}`;

  // metros locales (x este, y norte) -> lon/lat
  const toLngLat = (x: number, y: number): [number, number] => {
    const xr = x * Math.cos(rot) - y * Math.sin(rot);
    const yr = x * Math.sin(rot) + y * Math.cos(rot);
    return [round(lon0 + xr / mLon, 6), round(lat0 + yr / mLat, 6)];
  };

  type N = { id: string; x: number; y: number; tipo: string; props: Record<string, unknown> };
  const grid: (N | null)[][] = [];
  const nodes: N[] = [];
  let seq = 100;

  for (let r = 0; r < rows; r++) {
    grid.push([]);
    for (let c = 0; c < cols; c++) {
      const gx = (c - (cols - 1) / 2) / (cols / 2);
      const gy = (r - (rows - 1) / 2) / (rows / 2);
      // Contorno orgánico: elipse con borde ruidoso
      const dentro = gx * gx + gy * gy < 0.82 + rand() * 0.3;
      if (!dentro) {
        grid[r].push(null);
        continue;
      }
      const n: N = {
        id: `${pref}-J${seq++}`,
        x: (c - (cols - 1) / 2) * paso + (rand() - 0.5) * 26,
        y: (r - (rows - 1) / 2) * paso + (rand() - 0.5) * 26,
        tipo: "junction",
        props: {},
      };
      grid[r].push(n);
      nodes.push(n);
    }
  }

  // Tanque elevado al occidente, alimentado por embalse + bomba
  const fila = grid[Math.floor(rows / 2)];
  const entrada = fila.find((n) => n !== null) as N;
  const tanque: N = { id: `${pref}-T1`, x: entrada.x - 170, y: entrada.y + 40, tipo: "tank", props: {} };
  const bomba: N = { id: `${pref}-B1`, x: tanque.x - 190, y: tanque.y - 60, tipo: "pump", props: {} };
  const embalse: N = { id: `${pref}-R1`, x: bomba.x - 240, y: bomba.y - 110, tipo: "reservoir", props: {} };

  // Algunas válvulas sobre cruces interiores
  const juntas = nodes.slice();
  for (let i = 0; i < 6; i++) {
    const n = juntas[Math.floor(rand() * juntas.length)];
    if (n.tipo === "junction") n.tipo = "valve";
  }

  nodes.push(tanque, bomba, embalse);

  // Hidráulica simulada: la presión cae con la distancia al tanque
  const presiones: number[] = [];
  for (const n of nodes) {
    const dKm = Math.hypot(n.x - tanque.x, n.y - tanque.y) / 1000;
    let p = 39 - dKm * 17 + (rand() - 0.5) * 7;
    if (n.tipo === "tank") p = 24;
    if (n.tipo === "reservoir") p = 0;
    if (n.tipo === "pump") p = 42;
    p = Math.max(4.5, Math.min(46, p));
    if (n.tipo === "reservoir") p = 0;
    const esJunta = n.tipo === "junction" || n.tipo === "valve";
    if (esJunta) presiones.push(p);
    n.props = {
      id: n.id,
      municipio_id: red.id,
      tipo: n.tipo,
      elevacion: round(14 + rand() * 9 + (n.tipo === "tank" ? 22 : 0)),
      demanda_base: esJunta ? round(0.15 + rand() * 0.9) : 0,
      presion_actual: round(p),
      presion_prom: round(p + (rand() - 0.5) * 1.6),
    };
  }

  // Tuberías
  const tuberias: GeoJSON.Feature[] = [];
  let pseq = 1;
  const addPipe = (a: N, b: N, diametro: number) => {
    const largo = Math.hypot(a.x - b.x, a.y - b.y);
    const antigua = rand() < 0.3;
    tuberias.push({
      type: "Feature",
      geometry: { type: "LineString", coordinates: [toLngLat(a.x, a.y), toLngLat(b.x, b.y)] },
      properties: {
        id: `${pref}-P${pseq++}`,
        municipio_id: red.id,
        tipo: "pipe",
        nodo_inicio: a.id,
        nodo_fin: b.id,
        diametro_mm: diametro,
        longitud_m: round(largo, 1),
        material: diametro >= 250 ? "Hierro dúctil" : MATERIALES[Math.floor(rand() * MATERIALES.length)],
        ano_instalacion: antigua ? 1984 + Math.floor(rand() * 16) : 2004 + Math.floor(rand() * 20),
        roturas_historicas: antigua ? Math.floor(rand() * 5) : rand() < 0.15 ? 1 : 0,
        presion_prom: round(
          (Number(a.props.presion_actual) + Number(b.props.presion_actual)) / 2
        ),
      },
    });
  };

  const troncalFila = Math.floor(rows / 2);
  const troncalCol = Math.floor(cols / 2);
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const a = grid[r][c];
      if (!a) continue;
      const der = c + 1 < cols ? grid[r][c + 1] : null;
      const arr = r + 1 < rows ? grid[r + 1][c] : null;
      const enTroncalH = r === troncalFila;
      const enTroncalV = c === troncalCol;
      if (der && (enTroncalH || rand() > 0.1)) {
        addPipe(a, der, enTroncalH ? 300 : r % 4 === 0 ? 160 : rand() < 0.5 ? 110 : 75);
      }
      if (arr && (enTroncalV || rand() > 0.1)) {
        addPipe(a, arr, enTroncalV ? 250 : c % 4 === 0 ? 160 : rand() < 0.5 ? 110 : 75);
      }
    }
  }
  addPipe(embalse, bomba, 400);
  addPipe(bomba, tanque, 400);
  addPipe(tanque, entrada, 350);

  const nodosFC: FC = {
    type: "FeatureCollection",
    features: nodes.map((n) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: toLngLat(n.x, n.y) },
      properties: n.props,
    })),
  };

  const lons = nodosFC.features.map((f) => (f.geometry as GeoJSON.Point).coordinates[0]);
  const lats = nodosFC.features.map((f) => (f.geometry as GeoJSON.Point).coordinates[1]);

  return {
    nodos: nodosFC,
    tuberias: { type: "FeatureCollection", features: tuberias },
    stats: {
      nodos: nodes.length,
      tuberias: tuberias.length,
      tanques: 1,
      bombas: 1,
      presionMedia: round(presiones.reduce((s, p) => s + p, 0) / presiones.length, 1),
      presionMin: round(Math.min(...presiones), 1),
      presionMax: round(Math.max(...presiones), 1),
      bbox: [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)],
    },
  };
}

const cache = new Map<number, DemoNetwork>();

export function getDemoNetwork(municipioId: number): DemoNetwork {
  const red = DEMO_REDES.find((r) => r.id === municipioId) ?? DEMO_REDES[0];
  let net = cache.get(red.id);
  if (!net) {
    net = buildNetwork(red);
    cache.set(red.id, net);
  }
  return net;
}

/** Todas las redes demo unidas (el mapa filtra por municipio_id). */
export function getAllDemoFeatures(): { nodos: FC; tuberias: FC } {
  const nets = DEMO_REDES.map((r) => getDemoNetwork(r.id));
  return {
    nodos: { type: "FeatureCollection", features: nets.flatMap((n) => n.nodos.features) },
    tuberias: { type: "FeatureCollection", features: nets.flatMap((n) => n.tuberias.features) },
  };
}
