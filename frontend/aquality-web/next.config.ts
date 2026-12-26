import type { NextConfig } from "next";

/**
 * Pages that had a Spanish address until E0i4: bookmarks and links already sent keep working.
 * `/visita#t=…` is in the links given to field crews: the browser keeps what follows the `#`
 * across the redirect, so the server never sees the token.
 */
const OLD_PAGES: Record<string, string> = {
  accesos: "access-logs",
  "anadir-red": "add-network",
  auditoria: "audits",
  balance: "water-balance",
  calibracion: "calibrations",
  calidad: "quality",
  campo: "field",
  escenarios: "scenarios",
  firma: "signatures",
  mapa: "map",
  reportes: "reports",
  telecontrol: "remote-control",
  telemetria: "telemetry",
  usuarios: "users",
  visita: "visit",
  visitas: "visits",
};

const nextConfig: NextConfig = {
  output: "standalone",
  redirects: async () =>
    Object.entries(OLD_PAGES).map(([old, page]) => ({ source: `/${old}`, destination: `/${page}`, permanent: true })),
};

export default nextConfig;
