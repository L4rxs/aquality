# Reglas vigentes para agentes (Aquality)

La fuente de verdad es `docs/proximos-pasos/PLAN_MAESTRO.md` (secciones 1.1 a 1.5).
Este archivo solo conserva, de las reglas de agentes anteriores
(`docs/archive/agents/rules/`), las que siguen vigentes y no contradicen el plan.
Si algo de aquí choca con el plan, manda el plan.

## Frontend (`frontend/aquality-web`)
- TypeScript `strict`; sin `any` nuevo salvo justificado en un comentario.
- Mapas con MapLibre GL (nunca Mapbox GL) y teselas de Martin.
- Estado global con Zustand; datos del servidor con TanStack Query.
- Peticiones con el cliente común (`src/lib/api/client.ts`), con cookies httpOnly
  (`withCredentials`) y la configuración leída en ejecución (`/config.json`), nunca
  URLs escritas en el código.
- Sondeo de tareas de Celery adaptativo: se detiene cuando la tarea termina o falla.
- Toda operación que cambie el modelo o registre una orden pide confirmación explícita.
- Todo error de la API se muestra al usuario con un mensaje claro en español.
- Comentarios y textos en español de Colombia; formatos con `src/lib/format.ts`.
- Diseño: `DESIGN.md` (color solo en estados anormales, ■/▲, 44 px, tokens).

## Reglas retiradas (y por qué)
- "Backend intocable", "CI independiente" y "no tocar fuera del frontend": el plan
  maestro organiza el trabajo por fases que tocan todo el repositorio.
- "Diseño idéntico a epanet-js/Placemark" y el motor WASM: el producto tiene su propio
  diseño (`DESIGN.md`) y el cálculo hidráulico vive en el backend (plan §1.2).
- Prefijo `[BLUE360]` en los logs y la marca Blue360/BlueMetrics: la marca única es
  Aquality.
- Límites de imagen de 80 MB con nginx: el frontend usa Next.js `standalone`.
