# Lanzador de módulos: íconos y propuestas de diseño

Propuestas visuales para reemplazar los íconos genéricos (Lucide) del lanzador de módulos (`frontend/aquality-web/src/components/layout/ModuleLauncher.tsx`, catálogo en `modules.ts`). Son maquetas HTML autocontenidas: se abren directamente en el navegador. **Elegida: la propuesta 4 (Tablero de turno)**, ya implementada con un reparto que llena la pantalla (`ModuleLauncher.tsx` y `components/icons/moduleIcons.tsx`). Estas maquetas quedan como referencia.

| Archivo | Contenido |
|---|---|
| [`iconos-y-propuestas-a-b.html`](iconos-y-propuestas-a-b.html) | Sistema de íconos propio de los 17 módulos y el Centro de operaciones: rejilla de 24 px, trazo de 1,5 px, dibujados con tuberías, nodos, válvulas, hidrantes y la gota de la marca. Incluye escalas, estados y la comparación antes/después. También trae la **Propuesta A (Panel por dominio)** y la **Propuesta B (Ciclo operativo)**. |
| [`propuestas-4-5-sala-de-control.html`](propuestas-4-5-sala-de-control.html) | Los mismos íconos aplicados al sistema "Sala de Control" de `DESIGN.md`. Incluye la **Propuesta 4 (Tablero de turno)** y la **Propuesta 5 (Esquema de la red)**. Funciona en tema oscuro y claro. |

## Íconos

- Se acepta el dibujo de los íconos tal como está.
- La estructura del ícono va en el color del texto. Un único elemento de acento muestra qué hace el módulo, por ejemplo la válvula cerrada en Cierres o la rama de pérdidas en Balance.
- En la plataforma, ese acento también indica el estado del módulo: queda neutro en reposo y pasa a ▲ ámbar o ■ rojo cuando hay una novedad. El módulo activo usa el azul de `--modulo-activo-*`.

## Propuestas no elegidas y reglas

- **Propuestas A y B.** Usan un color por grupo y un acento cian, lo que contradice `DESIGN.md` (prohíbe el color por grupo y el cian neón). Se conservan como referencia de composición. Si se elige alguna, hay que adaptarla a los tokens de "Sala de Control", como se hizo con la 4 y la 5.
- **Propuestas 4 y 5.** Cumplen los tokens y las reglas de `DESIGN.md`.
- **Datos de las maquetas.** Los estados ▲/■ son ilustrativos y no traen cifras. En producción salen del backend y, sin dato, muestran "Sin datos".
