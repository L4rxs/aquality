// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Demo mode: lets the hub run without a backend (API, Martin, Postgres) using SIMULATED data. It is
// turned on with NEXT_PUBLIC_DEMO_MODE=true in .env.local. Off by default: without the flag, the
// hub behaves exactly as before.
export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
