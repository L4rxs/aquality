// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// GET /config.json — deployment URLs read from the container environment on every request (not at
// build time). See src/lib/config/runtime.ts.
//
//   AQUALITY_API_URL     origin of the API without /api/v1 ("" = same origin)
//   AQUALITY_MARTIN_URL  base of the tiles ("/tiles" behind Caddy)
//
// If they are not defined, the development NEXT_PUBLIC_* or the default local values are used.
import { NextResponse } from "next/server";

import { DEFAULT_CONFIG } from "@/lib/config/runtime";

export const dynamic = "force-dynamic";

export function GET() {
  const env = process.env;
  return NextResponse.json(
    {
      apiUrl: env.AQUALITY_API_URL ?? env.NEXT_PUBLIC_API_URL ?? DEFAULT_CONFIG.apiUrl,
      martinUrl: env.AQUALITY_MARTIN_URL || env.NEXT_PUBLIC_MARTIN_URL || DEFAULT_CONFIG.martinUrl,
    },
    { headers: { "Cache-Control": "no-store" } },
  );
}
