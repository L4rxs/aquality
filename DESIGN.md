<!-- impeccable:design-schema 1 -->

# AQUALITY Design System — "Sala de Control"

## Visual World Thesis
AQUALITY hereda la tradición de las **interfaces de sala de control de alto rendimiento** (criterio ISA-101): superficies neutras y tranquilas donde lo normal no llama la atención y lo anormal es lo único que tiene color. El operador mira la pantalla y en dos segundos sabe qué atender.

**Rut rechazado**: el dashboard oscuro de plantilla (azul marino casi negro, cian neón con brillo, acento morado, paneles de vidrio, etiquetas en mayúsculas de 9 px) y el calco del cromo de mapa de otros productos del sector.

## Mode
**Operate** — El usuario completa tareas. Mandan la legibilidad, la consistencia y la escena real de uso.

---

## Color Strategy: Restrained, sin acento decorativo

### Principio
Grafito neutro en toda la interfaz. **El color solo aparece cuando algo está fuera de lo normal** (advertencia, alarma, sin conexión) y en el logo al interactuar. Un valor normal no se pinta de verde: se deja en el color de texto.

Todos los colores se usan por token (`src/styles/globals.css`). No se escriben hex en componentes.

### Superficies y texto
| Token (utilidad Tailwind) | Oscuro | Claro | Uso |
|---|---|---|---|
| `surface-base` | `#141618` | `#E6E8EA` | Fondo de la aplicación y del mapa |
| `surface-card` | `#1B1E21` | `#F2F3F4` | Paneles, barra superior |
| `surface-raised` | `#23272B` | `#FFFFFF` | Menús, controles, estados hover |
| `line` | `#32373D` | `#C9CDD2` | Divisores |
| `line-strong` | `#4A5159` | `#A3A9B0` | Bordes de controles, banda normal de indicadores |
| `fg` | `#E8EAEC` | `#16181B` | Texto principal; fondo del botón primario |
| `fg-muted` | `#A8AFB7` | `#4A5159` | Texto secundario |
| `fg-subtle` | `#868E97` | `#5C646C` | Texto terciario (mínimo 4.5:1; F24b: el claro bajó de `#646C75`, que daba 4,33:1 sobre `surface-base`) |

### Interacción y semáforo
| Token | Oscuro | Claro | Uso exclusivo |
|---|---|---|---|
| `steel` | `#8FB8DE` | `#1E5F99` | Foco de teclado, enlaces, selección |
| `status-warning` | `#F2B233` | `#8A5A00` | Advertencia. Forma: triángulo ▲, contorno |
| `status-alarm` | `#FF4D4D` | `#C81E1E` | Alarma. Forma: cuadrado ■, relleno |
| `status-info` | `#8FB8DE` | `#1E5F99` | Informativo |
| `data-alt` | `#C6CBD1` | `#4A5159` | Segunda serie neutra en gráficas |

Reglas del semáforo:
- **Doble codificación siempre**: color más forma (■ alarma, ▲ advertencia) y, si cabe, el valor.
- La alarma usa bloque relleno con texto oscuro encima; la advertencia, contorno.
- Solo parpadea una alarma sin reconocer, con parpadeo por pasos (no desvanecido).
- El botón primario es claro (`bg-fg text-surface-base`), nunca de color.

### Marca
| Token | Oscuro | Claro | Uso |
|---|---|---|---|
| `brand-rest` | `#B4BAC1` | `#4A5159` | Logo en reposo: siempre gris |
| `brand-a` | `#3B8FE8` | `#1E6FC4` | La A, solo al pasar el cursor, pulsar o recibir foco |
| `brand-drop` | `#8EE3FF` | `#12A4EE` | La gota en ese mismo estado, más clara, con resplandor suave en oscuro |

El logo se usa siempre con el componente `components/brand/AqualityLogo.tsx`; no se redibuja ni se recolorea.

**Excepción del azul (F24b):** el indicador del módulo activo es el único uso del azul además del logo; el azul nunca indica un estado de la red. Es la pastilla del lanzador de módulos de la barra superior (utilidad `pastilla-modulo`): en claro, fondo `brand-a` con texto blanco (5,1:1); en oscuro, como el blanco sobre `brand-a` no llega a AA (3,3:1), fondo `brand-a` al 22 %, borde `brand-a` (5,0:1) y texto `fg` (10,1:1).

### Mapa
Los valores viven en `MAP_COLORS` (`src/lib/maplibre/styles.ts`), porque MapLibre no lee variables CSS. El lenguaje completo del mapa está en **Cartografía de la red**, más abajo.

---

## Typography

Una sola familia: **Atkinson Hyperlegible Next**, diseñada para legibilidad a distancia. **Atkinson Hyperlegible Mono** solo para identificadores de activos (`BQ_LA_ESPERANZA_1`, `P-0412`) y coordenadas; nunca como adorno "técnico". Ambas se cargan con `next/font` en `app/layout.tsx`.

| Uso | Tamaño | Peso |
|---|---|---|
| Texto secundario mínimo | 13 px | 400–500 |
| Cuerpo y controles | 15–16 px | 400–600 |
| Título de panel | 17–18 px | 700 |
| Título de página | 28–30 px | 700 |
| Cifra principal | 26–32 px | 700 |
| Titular de inicio de sesión | 36–46 px | 700 |

- **Piso de 12 px**. Nada por debajo (el código anterior tenía 255 usos entre 7 y 10 px; se corrigen al migrar cada módulo).
- Cifras con `tabular-nums` (clase `metric-value`).
- Etiquetas en minúscula normal. Sin mayúsculas espaciadas como rótulo de sección.
- Tracking de títulos entre `-0.01em` y `-0.02em`.
- Números en formato es-CO: coma decimal, unidad separada (`6,4 mca`).

---

## Spatial System

- Rejilla de 4 px; 8 px como unidad de composición.
- Radios: 6 px en controles, 8 px en paneles, círculo solo en avatar. Sin píldoras grandes.
- Elevación: los paneles se distinguen por superficie (`surface-card` sobre `surface-base`), sin sombra ni borde. Los paneles acoplados al mapa llevan un borde de 1 px en el lado que toca el mapa.
- Objetivos táctiles de 44 px o más en acciones; 36–40 px en chips de la barra superior.
- Los paneles de módulo se acoplan a un lado del mapa; no flotan sobre él ni lo tapan.
- Sin `backdrop-blur` decorativo.

### Elevación y orden de capas
No hay sombras: la profundidad se lee por superficie (`surface-base` < `surface-card` < `surface-raised`). El orden en el eje z es fijo:

| Nivel | `z-index` | Qué va ahí |
|---|---|---|
| Mapa | `z-0` | Lienzo de MapLibre |
| Superposiciones del mapa | `z-[5]`–`z-10` | Lectura de coordenadas, leyenda, controles del mapa |
| Paneles acoplados | `z-30` | `ModulePanel` y el inspector |
| Cromo global | `z-50` | Barra superior y atribución del mapa base (nunca se tapa) |
| Menús, diálogos, avisos | portal | `components/ui` (por encima de todo) |

Dentro del mapa, los grupos de capas de `lib/maplibre/capas.ts` siguen el orden red → resultados → símbolos: un ■/▲ nunca queda debajo de una tubería o de una zona.

---

## Component Affordances

- Estados obligatorios: reposo, hover, foco (anillo de 2 px `steel`), activo, deshabilitado, cargando, error.

| Estado | Cómo se ve | Texto |
|---|---|---|
| Carga | Texto de estado más barra indeterminada fina o `Skeleton`. Sin spinners centrados. En el mapa, la leyenda y las capas aparecen cuando llegan sus teselas; no se tapa el mapa. | Dice qué se está cargando ("Cargando la red…"). |
| Vacío | Texto neutro (`fg-muted`), sin ilustración. | Explica qué falta y cuál es el siguiente paso ("Esta red no tiene sectores en [TAGS]"). |
| Error | Bloque de alarma con ■ (`status-alarm`). | Qué pasó y qué hacer, sin código técnico. |
| Éxito | Confirmación breve en texto (aviso `sonner` neutro, icono de visto en `fg`). **Sin verde.** | Qué quedó hecho ("Análisis guardado"). |
| Advertencia | Contorno ámbar con ▲ (`status-warning`). | Qué revisar; no bloquea. |
- **Indicador con banda normal**: barra con la banda normal en `line-strong` y un puntero; el puntero y la cifra solo toman color si el valor sale de la banda.
- **Barra superior** (`components/layout/TopBar.tsx`): logo, red activa, módulos como pestañas, chips de alarma, hora. Es el único cromo global.
- Menús y popovers por portal (componentes de `components/ui`).
- Textos de interfaz en español de Colombia; los controles nombran su acción ("Ingresar", "Reconocer", "Ir al activo").

---

## Motion

Mínimo y con función. Lo que se mueve es porque cambió de estado.

| Token | Valor | Uso |
|---|---|---|
| `--duration-fast` | 100 ms | Hover |
| `--duration-normal` | 150 ms | Cambios de color, logo |
| `--duration-slow` | 300 ms | Entrada de paneles |
| `--ease-out-expo` | `cubic-bezier(0.16, 1, 0.3, 1)` | Elementos que aparecen |

- **Lanzador de módulos (F24b)**: la barra se expande con `--duration-slow` y `--ease-out-expo`; los módulos entran escalonados 25 ms; la pastilla y el módulo elegido comparten `layoutId` de framer-motion (transición de elemento compartido); reloj y cuenta se desvanecen con `--duration-normal`; las alarmas no se ocultan nunca. Con movimiento reducido todo es instantáneo.
- **Lanzador, navegación lenta (F24b)**: si Next tarda en cargar la pantalla elegida, la pastilla ya dice el módulo nuevo, la barra lleva `aria-busy` y una línea indeterminada fina hasta que la ruta cambia; no hay salto ni pantalla en blanco. El atajo `Ctrl K` se muestra discreto en el pie del lanzador abierto ("abre y cierra · flechas · Esc"), nunca en la pastilla.
- **Utilidades de movimiento (F24b, `globals.css`)**: `.esqueleto` (respiración lenta de opacidad, sin barrido), `.barra-indeterminada`, `.entrada-suave` (opacidad y 4 px con `--duration-slow`), `.faceta-carga` (las facetas de la gota aparecen una vez en la carga inicial), `.visto-trazo` (el visto de una confirmación se traza una vez), `.pulsable` (se hunde 1 px al pulsar) y `.tarjeta-interactiva` (sube un nivel de superficie). Todas quedan instantáneas con movimiento reducido.
- **Actividad sin girador (F24b)**: `components/estado/Ocupado.tsx`: `OcupadoEnLinea` dentro de un botón y `OcupadoBloque` con texto (`role="status"`). No se usan giradores.
- Permitido: transición de color del logo, parpadeo por pasos de la alarma sin reconocer, barra de carga indeterminada, vuelo del mapa al ir a un activo.
- Prohibido: rebote, brillo pulsante, escalado al pasar el cursor, coreografías de entrada, `animate-bounce`, `animate-ping` decorativo.
- **Cámara del mapa**: `fitBounds`/`flyTo` de 900–1200 ms y `maxZoom` 16–17 al ir a un activo o a una zona. El encuadre espera a que el panel derecho fije los márgenes (`encuadrarTrasMargenes`, `lib/maplibre/capas.ts`), para que lo encuadrado quede centrado en el área visible y no tapado.
- **Flujo animado**: ver Cartografía. Es la única animación continua permitida y se apaga sola con movimiento reducido o equipo lento.
- `prefers-reduced-motion`: `MotionProvider` aplica `reducedMotion="user"` a framer-motion y `globals.css` anula animaciones y transiciones CSS.

---

## Visualización de datos (gráficas)

Las gráficas siguen la misma regla que la interfaz: neutras por defecto y color solo en lo anormal.

| Papel | Token | Uso |
|---|---|---|
| Serie principal | `fg` | La medida o el escenario actual |
| Serie secundaria | `data-alt` | La comparación (simulado frente a medido, escenario base) |
| Banda normal / referencias | `line-strong` | Bandas, rejilla tenue, umbrales normales |
| Mejora | `steel` | Diferencia favorable en una comparación |
| Fuera de rango | `status-warning` ▲ / `status-alarm` ■ | Solo los puntos o tramos que salen de la banda, con la forma además del color |

- Máximo dos series neutras por gráfica; si hacen falta más, se divide en gráficas pequeñas.
- Ejes y rótulos con la letra de la interfaz, 12 px o más, cifras en es-CO con unidad.
- Leyenda directa sobre la serie cuando cabe; sin degradados ni áreas de color decorativas.
- Los colores de las gráficas (ECharts y los minigráficos) salen de los tokens del tema activo con `useColoresTema()` (`lib/coloresTema.ts`), nunca de hex escritos a mano: así cambian con el tema claro.
- **Telemetría (F24b)**: una tarjeta por sensor con su serie de 24 h en `fg`, la banda normal en `line-strong` y, fuera de banda, el tramo y la cifra con ■/▲ y texto ("bajo la banda", "sin conexión"). Una red sin lecturas dice **"Sin datos de sensores"** y no dibuja ninguna serie; jamás se dibuja una serie simulada como medición.

---

## Catálogo de componentes

| Componente | Dónde | Notas |
|---|---|---|
| Botón primario / secundario | `components/ui/button.tsx` | Primario claro (`bg-fg text-surface-base`); secundario sobre `surface-raised`. 44 px de alto en acciones. |
| Menú, selector, diálogo, hoja | `components/ui/*` | Siempre por portal; foco atrapado en diálogos. |
| Panel de módulo | `components/layout/ModulePanel.tsx` | Acoplado a la izquierda, `z-30`, borde de 1 px hacia el mapa. |
| Barra superior | `components/layout/TopBar.tsx` | Único cromo global. |
| Atribución del mapa | `components/layout/AtribucionMapa.tsx` | "© OpenStreetMap © CARTO", 12 px, `z-50`, en toda pantalla con mapa. |
| Leyenda del mapa | `features/mapa/LeyendaMapa.tsx` | Automática, abajo a la derecha, ≤ 8 líneas (ver Cartografía). |
| Iconos hidráulicos | `lib/maplibre/iconosHidraulicos.ts`, `components/mapa/IconoHidraulico.tsx` | SDF para el mapa y gemelo SVG para la interfaz: el mismo dibujo en ambos lados. |
| Indicador con banda | módulos | Banda en `line-strong`, puntero y cifra con color solo fuera de banda. |
| Logo | `components/brand/AqualityLogo.tsx` | No se redibuja ni se recolorea. Fuera de la plataforma: [`docs/marca/GUIA_DE_MARCA.md`](docs/marca/GUIA_DE_MARCA.md). |
| Lanzador de módulos ("Tablero de turno") | `components/layout/ModuleLauncher.tsx`, `AttentionPanel.tsx`, catálogo en `modules.ts` | Pantalla completa. Cuatro columnas del mismo ancho a la izquierda (Operación ocupa dos) y "Requiere atención" a la derecha: una tarjeta breve por módulo, lo más grave primero, que se despliega para ver cada alerta. En la ficha azul activa la marca va en el color del texto. `dialog` con un `menu` por grupos, buscador, flechas, foco atrapado y `Esc`. |
| Íconos de módulo | `components/icons/moduleIcons.tsx` | Rejilla de 24 px y trazo de 1,5 px. Un solo acento por ícono: neutro en reposo; `status-warning` o `status-alarm` si el módulo tiene una novedad. |
| Ocupado | `components/estado/Ocupado.tsx` | Barra indeterminada en línea o en bloque; sustituye los giradores. |
| Lista con desplazamiento | módulos | Si se desplaza, lleva `tabIndex={0}`, `role="region"` y `aria-label` (axe: `scrollable-region-focusable`). |

---

## Cartografía de la red (F24a)

El mapa es una vista de planta de la red, en grises, donde solo lo anormal tiene color. Fuente: teselas MVT propias (`mvt_red_nodos`, `mvt_red_tuberias`), mapa base CARTO Dark Matter con los glifos propios de Atkinson (`public/mapa/glifos`).

### Tuberías
- Gris `pipe` con **grosor continuo por diámetro** (50 mm → 0,6; 100 → 0,9; 200 → 1,4; 400 → 2,2; 800 → 3,2, multiplicado por la escala del zoom). Sin diámetro en el modelo: trazo fino fijo; no se inventa un diámetro.
- Cerrada en `[STATUS]`: trazo interrumpido sobre el tubo.
- Selección: trazo claro con contorno `steel`; hover: `pipeHover`.

### Elementos e iconos
Ficha clara neutra con icono oscuro, nunca coloreada por presión: unión (punto), tanque, embalse, bomba, hidrante, sensor, medidor y válvulas por tipo (cierre, PRV, PSV, PBV, FCV, TCV, GPV, genérica; cada una con variante cerrada, con el corbatín relleno). El tipo sale del modelo; sin dato, el símbolo genérico.

| Zoom mínimo | Qué aparece |
|---|---|
| siempre | Tanques y embalses; troncales (≥ 300 mm por debajo de z11, ≥ 150 mm desde z11) |
| 13 | Toda la red, uniones, nombres de activos |
| 14 | Flujo |
| 15 | Bombas y válvulas de regulación (PRV, PSV, PBV, FCV, GPV y TCV con consigna > 0) |
| 16 | Etiquetas de enlaces (válvulas de regulación y bombas) |
| 17 | Válvulas de cierre (TCV con consigna 0) y diámetros |
| 17,5 | Nombres de uniones |

### Estado (■ / ▲)
- Nodo bajo el mínimo de presión o sin servicio: ■ rojo; advertencia: ▲ ámbar. Un ■ manda sobre el símbolo del elemento (un hidrante sin presión se ve como ■).
- Tamaño por zoom con `TAMANO_ESTADO` (0,30 en z10 → 1,0 en z18) y halo `HALO_SIMBOLO` del color del fondo: a zoom bajo no se satura el mapa, pero **nunca se ocultan**. Todas las capas de estado (presión, confianza, hallazgos, calibración, cierre) usan esos dos valores.

### Flujo
- Raya clara que avanza en el sentido del caudal medio de la última simulación (signo respecto al dibujo de la tubería), desde z14. Tres velocidades: menos de 0,3 m/s; 0,3 a 1; 1 m/s o más (más fases por segundo). Por debajo de 0,01 L/s no se anima.
- Técnica: 6 fases de `line-dasharray` en capas que comparten geometría; se alterna `line-opacity` (cambiar el dasharray recarga las teselas en MapLibre 5).
- **Flechas fijas** en lugar de animación con `prefers-reduced-motion` o si el equipo no sostiene 50 fps (dos ventanas seguidas de 2 s). El estado queda en `document.documentElement.dataset.aqFlujo` (`animado`, `flechas-movimiento-reducido`, `flechas-equipo-lento`).

### Sectores y zona de cierre
- Sectores de `[TAGS]`: contorno discontinuo `fg-subtle`, sin relleno, nombre completo a lo largo del contorno (13 px).
- Zona de cierre (`/watermain`): con nodos sin servicio, trama diagonal roja con contorno continuo y rótulo "■ Zona de cierre · N sin servicio"; si no, contorno ámbar discontinuo ▲ sin relleno. El encuadre la centra en el área visible.

### Leyenda
- Automática: explica solo lo que hay en pantalla, con los umbrales reales de la red. Abajo a la derecha, plegable.
- **Máximo 8 líneas**: las familias (válvulas, flujo, elementos) se pliegan en una entrada desplegable ("Válvulas (7)").

### Atribución
"© OpenStreetMap © CARTO" visible en toda pantalla con mapa (`AtribucionMapa`, prueba E2E 19d).

---

## Anti-Patterns (Prohibidos)

- Hex escritos a mano en componentes; colores por defecto de Tailwind (`text-red-500`, `gray-400`).
- Verde para "todo bien". Lo normal no lleva color.
- Cian neón, sombras de color, texto con degradado, acento morado.
- Vidrio o desenfoque como decoración.
- Tarjetas idénticas de icono en círculo más cifra; tarjetas dentro de tarjetas.
- Paneles flotantes de tamaño fijo que tapan el mapa; paneles modales para inspeccionar un activo.
- Texto por debajo de 12 px; monoespaciada fuera de identificadores y coordenadas.
- Valores de relleno mostrados como reales cuando falta el dato.

---

## Dark/Light Decision
**Oscuro por defecto**: salas de control con luz artificial constante y monitores encendidos 24/7. El tema claro (gris claro, no blanco puro, también en la tradición ISA-101) está definido por tokens para uso en campo con luz directa; se habilita cuando todos los módulos usen tokens.

## Estado de la migración
- Hecho: tokens, tipografía, logo, barra superior, inicio de sesión, hub, mapa y paneles de módulo acoplados (`components/layout/ModulePanel.tsx`).
- Hecho de forma mecánica en los módulos: colores por token, piso de 12 px, sin mayúsculas espaciadas, sin desenfoque ni sombras de color, letra de la interfaz en las gráficas.
- Hecho: lo normal ya no lleva verde en ningún módulo ni gráfica (el token `status-normal` se eliminó); en la comparación de escenarios la mejora va en `steel` y el empeoramiento en rojo.
- Hecho (F24a): cartografía de la red (iconos, grosor por diámetro, flujo, leyenda automática, sectores, zona de cierre) y capas de estado unificadas.
- Hecho (F24b): módulos sin pantallas de solo texto (Telemetría nueva, "Sin datos de sensores" sin series simuladas), lanzador de módulos, utilidades de movimiento, axe WCAG 2.2 AA sin violaciones en todas las pantallas en los dos temas y regresión visual en el CI.
- Pendiente: rediseñar por dentro cada módulo, colores de gráficas y mapa por token para habilitar el tema claro, series reales en el inspector, estilo del mapa por material, edad o estado, resaltado de rutas.
