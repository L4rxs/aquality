// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import {
  AccessIcon,
  AnomaliesIcon,
  AuditIcon,
  CalibrationIcon,
  ContingencyIcon,
  FieldWorkIcon,
  ForecastIcon,
  MapIcon,
  OperationsCenterIcon,
  RemoteControlIcon,
  ReportsIcon,
  ScenariosIcon,
  ShutdownsIcon,
  SignatureIcon,
  TelemetryIcon,
  ToolsIcon,
  UsersIcon,
  VisitsIcon,
  WaterBalanceIcon,
  WaterQualityIcon,
  type ModuleIcon,
} from "@/components/icons/moduleIcons";

export type Module = {
  path: string;
  name: string;
  /** What the module is for; the search also looks here. */
  description: string;
  icon: ModuleIcon;
};
export type ModuleGroup = { id: string; label: string; modules: Module[] };

/** Launcher catalogue, in reading order: what an operator uses most comes first. */
const GROUPS: ModuleGroup[] = [
  {
    id: "operations",
    label: "Operación",
    modules: [
      { path: "/overview", name: "Centro de operaciones", description: "Estado general", icon: OperationsCenterIcon },
      { path: "/map", name: "Mapa", description: "Red, presiones y alertas", icon: MapIcon },
      { path: "/telemetry", name: "Telemetría", description: "Sensores y señales", icon: TelemetryIcon },
      { path: "/stumpy", name: "Anomalías", description: "Patrones raros en las series", icon: AnomaliesIcon },
      { path: "/nhits", name: "Pronóstico", description: "Demanda esperada", icon: ForecastIcon },
      { path: "/scenarios", name: "Escenarios", description: "Simular ¿y si…?", icon: ScenariosIcon },
      { path: "/watermain", name: "Cierres", description: "Cortes y zonas afectadas", icon: ShutdownsIcon },
      { path: "/contingency", name: "Contingencias", description: "Si falla una bomba o la captación", icon: ContingencyIcon },
      { path: "/remote-control", name: "Telecontrol", description: "Órdenes de válvulas", icon: RemoteControlIcon },
    ],
  },
  {
    id: "field",
    label: "Campo",
    modules: [
      { path: "/visits", name: "Visitas", description: "Planes de medición", icon: VisitsIcon },
      { path: "/field", name: "Campo", description: "Lecturas en terreno", icon: FieldWorkIcon },
    ],
  },
  {
    id: "management",
    label: "Gestión",
    modules: [
      { path: "/water-balance", name: "Balance", description: "Agua que se pierde", icon: WaterBalanceIcon },
      { path: "/quality", name: "Calidad", description: "Cloro y edad del agua", icon: WaterQualityIcon },
      { path: "/reports", name: "Reportes", description: "Informes en PDF", icon: ReportsIcon },
    ],
  },
  {
    id: "model",
    label: "Modelo",
    modules: [
      { path: "/calibrations", name: "Calibración", description: "Modelo y mediciones", icon: CalibrationIcon },
      { path: "/audits", name: "Auditoría", description: "Diseños y norma", icon: AuditIcon },
    ],
  },
];

/** Groups a role can see. Administration only shows up if the role has something in it. */
export function groupsForRole(role: string | undefined): ModuleGroup[] {
  const canSeeTools = role === "admin" || role === "ingeniero";
  const baseGroups = canSeeTools
    ? GROUPS.map((g) =>
        g.id === "operations"
          ? {
              ...g,
              modules: [
                ...g.modules,
                { path: "/tools", name: "Herramientas", description: "Catálogo MCP y registro", icon: ToolsIcon },
              ],
            }
          : g
      )
    : GROUPS;

  const administration: Module[] = [];
  if (role === "admin" || role === "ingeniero") {
    administration.push({ path: "/signatures", name: "Firma", description: "Firma de documentos", icon: SignatureIcon });
  }
  if (role === "admin") {
    administration.push({ path: "/users", name: "Usuarios", description: "Personas y roles", icon: UsersIcon });
    administration.push({ path: "/access-logs", name: "Accesos", description: "Ingresos y bloqueos", icon: AccessIcon });
  }
  return administration.length
    ? [...baseGroups, { id: "administration", label: "Administración", modules: administration }]
    : baseGroups;
}

/** Module of the current route ("/" is the map). */
export function moduleForPath(pathname: string, groups: ModuleGroup[]): Module | null {
  const path = pathname === "/" ? "/map" : pathname;
  for (const g of groups) {
    const m = g.modules.find((x) => path === x.path || path.startsWith(`${x.path}/`));
    if (m) return m;
  }
  return null;
}

const normalize = (s: string) =>
  s
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim();

/** Groups with only the modules that match the search, ignoring accents and case. */
export function filterGroups(groups: ModuleGroup[], query: string): ModuleGroup[] {
  const q = normalize(query);
  if (!q) return groups;
  return groups
    .map((g) => ({ ...g, modules: g.modules.filter((m) => normalize(`${m.name} ${m.description}`).includes(q)) }))
    .filter((g) => g.modules.length > 0);
}
