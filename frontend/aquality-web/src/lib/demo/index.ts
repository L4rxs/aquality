// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Modo demo: permite levantar el hub sin backend (API, Martin, Postgres) usando
// datos SIMULADOS. Se activa con NEXT_PUBLIC_DEMO_MODE=true en .env.local.
// Apagado por defecto: sin la bandera, el hub se comporta exactamente igual que antes.
export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
