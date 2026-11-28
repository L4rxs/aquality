// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// GET /config.json — URLs del despliegue leídas del entorno del contenedor en
// cada petición (no al compilar). Ver src/lib/config/runtime.ts.
//
//   AQUALITY_API_URL     origen del API sin /api/v1 ("" = mismo origen)
//   AQUALITY_MARTIN_URL  base de las teselas ("/tiles" detrás de Caddy)
//
// Si no están definidas se usan las NEXT_PUBLIC_* de desarrollo o los
// valores locales por defecto.
import { NextResponse } from "next/server";

import { CONFIG_POR_DEFECTO } from "@/lib/config/runtime";

export const dynamic = "force-dynamic";

export function GET() {
  const env = process.env;
  return NextResponse.json(
    {
      apiUrl: env.AQUALITY_API_URL ?? env.NEXT_PUBLIC_API_URL ?? CONFIG_POR_DEFECTO.apiUrl,
      martinUrl: env.AQUALITY_MARTIN_URL || env.NEXT_PUBLIC_MARTIN_URL || CONFIG_POR_DEFECTO.martinUrl,
    },
    { headers: { "Cache-Control": "no-store" } },
  );
}
