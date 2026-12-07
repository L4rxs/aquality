// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import {
  Activity,
  ClipboardList,
  Construction,
  FileText,
  FlaskConical,
  Gauge,
  GitBranch,
  HardHat,
  KeyRound,
  LayoutDashboard,
  Map as MapIcon,
  PenLine,
  Scale,
  ScanLine,
  ScanSearch,
  SlidersHorizontal,
  TrendingUp,
  Users,
  type LucideIcon,
} from "lucide-react";

export type Modulo = { path: string; name: string; icono: LucideIcon };
export type GrupoModulos = { id: string; rotulo: string; modulos: Modulo[] };

/** Catálogo de módulos del lanzador (F24b), por grupo y en el orden de uso del operador. */
const GRUPOS: GrupoModulos[] = [
  {
    id: "operacion",
    rotulo: "Operación",
    modulos: [
      { path: "/mapa", name: "Mapa", icono: MapIcon },
      { path: "/telemetria", name: "Telemetría", icono: Activity },
      { path: "/stumpy", name: "Anomalías", icono: ScanLine },
      { path: "/nhits", name: "Pronóstico", icono: TrendingUp },
      { path: "/escenarios", name: "Escenarios", icono: GitBranch },
      { path: "/watermain", name: "Cierres", icono: Construction },
      { path: "/telecontrol", name: "Telecontrol", icono: SlidersHorizontal },
    ],
  },
  {
    id: "campo",
    rotulo: "Campo",
    modulos: [
      { path: "/visitas", name: "Visitas", icono: ClipboardList },
      { path: "/campo", name: "Campo", icono: HardHat },
    ],
  },
  {
    id: "modelo",
    rotulo: "Modelo",
    modulos: [
      { path: "/calibracion", name: "Calibración", icono: Gauge },
      { path: "/auditoria", name: "Auditoría", icono: ScanSearch },
    ],
  },
  {
    id: "gestion",
    rotulo: "Gestión",
    modulos: [
      { path: "/balance", name: "Balance", icono: Scale },
      { path: "/calidad", name: "Calidad", icono: FlaskConical },
      { path: "/reportes", name: "Reportes", icono: FileText },
    ],
  },
];

/** El centro de operaciones no está en la rejilla (se llega por el logo), pero sí puede ser el módulo actual. */
export const CENTRO_OPERACIONES: Modulo = { path: "/overview", name: "Centro de operaciones", icono: LayoutDashboard };

/** Grupos visibles para un rol. Administración solo aparece si el rol tiene algo en ella. */
export function gruposPorRol(rol: string | undefined): GrupoModulos[] {
  const administracion: Modulo[] = [];
  if (rol === "admin" || rol === "ingeniero") administracion.push({ path: "/firma", name: "Firma", icono: PenLine });
  if (rol === "admin") {
    administracion.push({ path: "/usuarios", name: "Usuarios", icono: Users });
    administracion.push({ path: "/accesos", name: "Accesos", icono: KeyRound });
  }
  return administracion.length
    ? [...GRUPOS, { id: "administracion", rotulo: "Administración", modulos: administracion }]
    : GRUPOS;
}

/** Módulo que corresponde a la ruta actual ("/" es el mapa). */
export function moduloDeRuta(pathname: string, grupos: GrupoModulos[]): Modulo | null {
  if (pathname === "/overview") return CENTRO_OPERACIONES;
  const ruta = pathname === "/" ? "/mapa" : pathname;
  for (const g of grupos) {
    const m = g.modulos.find((x) => ruta === x.path || ruta.startsWith(`${x.path}/`));
    if (m) return m;
  }
  return null;
}
