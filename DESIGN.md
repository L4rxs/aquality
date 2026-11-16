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
| `fg-subtle` | `#868E97` | `#646C75` | Texto terciario (mínimo 4.5:1) |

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

El logo es el único elemento con azul. Se usa siempre el componente `components/brand/AqualityLogo.tsx`; no se redibuja ni se recolorea.

### Mapa
Los valores viven en `MAP_COLORS` (`src/lib/maplibre/styles.ts`), porque MapLibre no lee variables CSS.
- Tuberías en gris `#7A828B`, con grosor por diámetro (matrices más gruesas). Seleccionada: trazo claro con contorno `steel`.
- Nodos de consumo por presión: punto gris pequeño (normal, 20 mca o más), triángulo ámbar (de 10 a 20), cuadrado rojo (menos de 10). Un nodo con anomalía activa toma la forma de su severidad.
- Tanques, bombas, válvulas y captaciones: ficha clara neutra con icono oscuro; no se colorean por presión.
- Selección: anillo claro. Vista en planta por defecto; el 3D es opcional.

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

---

## Component Affordances

- Estados obligatorios: reposo, hover, foco (anillo de 2 px `steel`), activo, deshabilitado, cargando, error.
- **Carga**: texto de estado más barra indeterminada fina o skeleton. Sin spinners centrados.
- **Vacío**: explica qué falta y cuál es el siguiente paso.
- **Error**: bloque de alarma con ■ y un texto que dice qué pasó y qué hacer.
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

- Permitido: transición de color del logo, parpadeo por pasos de la alarma sin reconocer, barra de carga indeterminada, vuelo del mapa al ir a un activo.
- Prohibido: rebote, brillo pulsante, escalado al pasar el cursor, coreografías de entrada, `animate-bounce`, `animate-ping` decorativo.
- `prefers-reduced-motion`: `MotionProvider` aplica `reducedMotion="user"` a framer-motion y `globals.css` anula animaciones y transiciones CSS.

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
- Pendiente: rediseñar por dentro cada módulo, colores de gráficas y mapa por token para habilitar el tema claro, series reales en el inspector, flujo en tuberías.
