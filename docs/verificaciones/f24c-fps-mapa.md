# F24c (D-M2-12): fps del mapa con y sin flujo animado

Medido el 12-dic-2026 en la nube, con Chromium sin interfaz y **GL por software (SwiftShader, 4 núcleos, sin GPU)**: los números absolutos son bajos para cualquier modo y **no sustituyen la medición en el PC con GPU**. Sirven para comparar modos entre sí.

- Script: `/mapa` a 1440×900, se acerca en 6 pasos de rueda, mide los cuadros de `requestAnimationFrame` 5 s en reposo y 5 s arrastrando y haciendo zoom. "Vigilante" es lo que mide el propio `useFlujoAnimado` (modo medición, ver abajo).
- Redes: v9 (1.592 nudos) y la sintética de 5.000 (4.806 nudos, 4.800 bajo la presión mínima, es decir, 4.800 ■).
- "Sin nodos" = la capa de nodos apagada (sin símbolos ■).

| Red | Modo | Reposo antes | Movimiento antes | Reposo después | Movimiento después | Vigilante después |
|---|---|---|---|---|---|---|
| v9 | flujo animado | 14,4 | 14,8 | 14,8 | 14,3 | 18,7 |
| v9 | flechas fijas | 60,3 | 15,5 | 60,4 | 16,1 | — |
| v9 | animado sin nodos | — | — | 16,2 | 15,8 | 17,2 |
| v9 | flechas sin nodos | — | — | 60,3 | 15,6 | — |
| 5.000 | flujo animado | 11,3 | 11,0 | 9,5 | 9,2 | 18,3 |
| 5.000 | flechas fijas | 59,3 | 11,1 | 60,4 | 9,5 | — |
| 5.000 | animado sin nodos | — | — | 13,3 | 12,7 | 19,7 |
| 5.000 | flechas sin nodos | — | — | 60,3 | 13,8 | — |

## Lectura

1. **El costo es redibujar el mapa, no la animación en sí.** Con flechas fijas el mapa quieto va a 60 fps porque no dibuja nada; en cuanto dibuja (arrastre, zoom o un paso del flujo) cada cuadro cuesta 60–100 ms con GL por software, en cualquier modo.
2. **Los ■ pesan poco en v9 y cerca de un 30 % en la red de 5.000** (9,5 → 13,8 fps al arrastrar sin nodos). Se probaron dos optimizaciones y **se descartaron por no mostrar mejora medible**: `fadeDuration: 0` (14,5/13,5 en v9) y sacar los nudos del índice de colisiones (`icon-ignore-placement`, 10,6 al arrastrar en la de 5.000, dentro del ruido, y cambiaba qué etiquetas tapan los nudos). Con GL por software no se puede decidir más: depende del rasterizado de la GPU.
3. **Referencia del PC (`DEFECTOS.md` de la verificación previa a M2):** en WSL sin GPU las flechas fijas daban 52–61 fps y el flujo animado 4–8 fps. Ahí sí el problema era la animación: el mapa se redibujaba entero unas 26 veces por segundo (tres clases de velocidad a 4, 8 y 14 fases/s, desfasadas).

## Cambio

- `useFlujoAnimado`: el flujo avanza a **pasos fijos de 100 ms** y todas las clases cambian en el mismo paso (2, 5 y 10 fases/s): el mapa se redibuja **como mucho 10 veces por segundo** en lugar de unas 26, y solo cuando cambia el paso. La degradación automática a flechas fijas se conserva (dos ventanas de 2 s bajo 50 fps).
- **Modo medición:** `localStorage.setItem("aq-flujo-medir", "1")` y recargar: el flujo sigue animado aunque vaya lento y el vigilante publica los fps de cada ventana en `document.documentElement.dataset.aqFlujoFps`. `localStorage.removeItem("aq-flujo-medir")` lo quita.

## Pendiente en el PC

En Chrome de Windows con GPU, `/mapa` con v9 y con la red de 5.000, un minuto de uso:
- `document.documentElement.dataset.aqFlujo` debe decir `animado`;
- con el modo medición, anotar `dataset.aqFlujoFps` en reposo; y con la capa de nodos apagada, para saber si hace falta aligerar los ■.
Si sigue en `flechas-equipo-lento`, queda la alternativa ya aprobada en F24a: flechas fijas para todos.
