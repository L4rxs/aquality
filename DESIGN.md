<!-- impeccable:design-schema 1 -->

# Blue360 Design System — "Calm Engineering"

## Visual World Thesis
Blue360 hereda la tradición visual de la **instrumentación hidráulica de precisión**: manómetros industriales, diagramas P&ID (Piping & Instrumentation), planos de red de acueducto impresos en papel bond azul (blueprints), y las consolas SCADA de salas de control modernas. La superficie desaparece en la tarea. El mapa habla; el chrome calla.

**Rut rechazado**: El dashboard SaaS genérico de cards idénticas con gradientes púrpura-a-cyan, glassmorphism decorativo, y tipografía Inter/Outfit que grita "hecho por IA".

## Mode
**Operate** — El usuario completa tareas. Escaneabilidad, consistencia, affordances nativos, y la escena real de uso mandan sobre la expresión.

---

## Color Strategy: Restrained

### Principio
Neutrales + 1 acento primario (Teal hidráulico). Color semántico estricto para estados operacionales. Nunca decorativo.

### Surface Tokens
| Token | Light | Dark | Uso |
|---|---|---|---|
| `--surface-base` | `#F8FAFB` | `#0F1419` | Fondo del canvas/mapa |
| `--surface-card` | `#FFFFFF` | `#1A2028` | Paneles flotantes, sidebars |
| `--surface-elevated` | `#FFFFFF` | `#222A33` | Popovers, tooltips, dropdowns |
| `--surface-sunken` | `#F0F3F5` | `#0B0F14` | Áreas hundidas, wells |

### Border Tokens
| Token | Light | Dark |
|---|---|---|
| `--border-subtle` | `hsla(210, 15%, 80%, 0.5)` | `hsla(210, 15%, 30%, 0.3)` |
| `--border-default` | `hsla(210, 15%, 75%, 0.7)` | `hsla(210, 15%, 35%, 0.5)` |

### Text Tokens
| Token | Light | Dark | Ratio min |
|---|---|---|---|
| `--text-primary` | `#1A2028` | `#E8EBED` | 15:1+ |
| `--text-secondary` | `#4A5568` | `#8B95A2` | 4.5:1+ |
| `--text-tertiary` | `#718096` | `#5F6B7A` | 3:1+ (solo large text) |

### Accent & Semantic Tokens
| Token | Value | Uso exclusivo |
|---|---|---|
| `--accent-primary` | `#0891B2` (Teal 600) | Acciones primarias, selección activa, indicadores de estado activo |
| `--accent-primary-hover` | `#0E7490` (Teal 700) | Hover de acciones primarias |
| `--status-nominal` | `#059669` (Emerald 600) | Operación normal, sensores online, presión en rango |
| `--status-warning` | `#D97706` (Amber 600) | Alertas moderadas, umbrales cercanos |
| `--status-alarm` | `#DC2626` (Red 600) | Alarmas críticas, rotura de tubería, sensor offline |
| `--status-info` | `#2563EB` (Blue 600) | Información contextual, tooltips |

### Escalas de Mapa (Hydraulic Visualization)
| Variable | Rango bajo | Rango medio | Rango alto |
|---|---|---|---|
| Presión (mca) | `#DC2626` (<15) | `#059669` (15-60) | `#7C3AED` (>60) |
| Velocidad (m/s) | `#3B82F6` (<0.3) | `#059669` (0.3-2.0) | `#DC2626` (>2.0) |
| Edad del agua (h) | `#059669` (<24) | `#D97706` (24-72) | `#DC2626` (>72) |
| Cloro (mg/L) | `#DC2626` (<0.2) | `#059669` (0.2-2.0) | `#D97706` (>2.0) |

> Todas las escalas son deuteranopia-safe. Usar doble codificación (color + grosor/patrón) cuando sea posible.

---

## Typography

### Principio
Una sola familia sans-serif para toda la interfaz de producto. Escala fija rem, sin clamp fluido. Ratio 1.15 entre pasos.

### Font Stack
- **UI Primary**: `"General Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif`
- **Numeric/Telemetry**: Misma familia con `font-variant-numeric: tabular-nums; font-feature-settings: "tnum";`
- **Code/Data IDs**: `"JetBrains Mono", ui-monospace, "SF Mono", "Cascadia Code", monospace` — **solo** para código fuente, IDs de activos (T-001, P-1234), y coordenadas. Nunca como decoración.

### Scale (rem, base 16px)
| Step | Size | Weight | Uso |
|---|---|---|---|
| `--text-xs` | 0.6875rem (11px) | 400–500 | Badges, timestamps, coordenadas mapa |
| `--text-sm` | 0.8125rem (13px) | 400–500 | Labels secundarios, metadata |
| `--text-base` | 0.875rem (14px) | 400 | Cuerpo principal, formularios |
| `--text-md` | 1rem (16px) | 500 | Subtítulos de sección, nombres de activos |
| `--text-lg` | 1.125rem (18px) | 600 | Títulos de panel, encabezados de card |
| `--text-xl` | 1.3125rem (21px) | 600 | Títulos de página, encabezados de módulo |
| `--text-2xl` | 1.5rem (24px) | 700 | KPIs grandes, métricas hero |
| `--text-3xl` | 1.75rem (28px) | 700 | Solo Overview hero metrics |

### Tracking
- `-0.02em` en `text-lg` y superiores
- `0` en `text-base` y menores
- Nunca exceder `-0.04em`

### Measure
- Prosa: 65–75ch
- Data tables: sin límite (120ch+)
- Tooltips: max 40ch

---

## Spatial System

### Grid Base: 4px
Todo padding, margin, gap, y dimensión es múltiplo de 4px. Preferir 8px como unidad base de composición.

| Token | Value | Uso |
|---|---|---|
| `--space-1` | 4px | Padding interno mínimo, gaps en badges |
| `--space-2` | 8px | Gap entre elementos relacionados |
| `--space-3` | 12px | Padding interno de controles |
| `--space-4` | 16px | Padding interno de cards |
| `--space-5` | 20px | Separación entre grupos |
| `--space-6` | 24px | Padding de paneles |
| `--space-8` | 32px | Separación entre secciones |
| `--space-10` | 40px | Margen mayor |
| `--space-12` | 48px | Separación de secciones grandes |

### Regla de headings
Siempre más espacio ARRIBA de un heading que debajo de él.

### Elevation (una sola declaración: border O shadow, nunca ambos)
| Level | Dark | Light |
|---|---|---|
| `--elevation-0` | `border: 1px solid var(--border-subtle)` | `border: 1px solid var(--border-subtle)` |
| `--elevation-1` | `box-shadow: 0 2px 8px rgba(0,0,0,0.3)` | `box-shadow: 0 2px 8px rgba(0,0,0,0.08)` |
| `--elevation-2` | `box-shadow: 0 4px 16px rgba(0,0,0,0.4)` | `box-shadow: 0 4px 16px rgba(0,0,0,0.12)` |

### Border Radius
- Cards y paneles: `12px`
- Botones y controles: `8px`
- Badges y pills: `9999px`
- Inputs: `8px`
- Nunca exceder `16px` en cards

---

## Component Affordances

### States (obligatorios en todo control interactivo)
1. Default
2. Hover
3. Focus (visible keyboard ring: `2px solid var(--accent-primary)`, offset `2px`)
4. Active/Pressed
5. Disabled (opacity: 0.4, cursor: not-allowed)
6. Loading (skeleton shimmer, no spinner centrado)
7. Error (border `var(--status-alarm)`, mensaje inline)

### Empty States
Deben enseñar la interfaz y guiar la siguiente acción. Nunca solo "No hay datos".

### Loading
Skeleton states con shimmer animation. Nunca spinners centrados en áreas de contenido.

### Overlays
Popovers, dropdowns, y tooltips DEBEN escapar `overflow: hidden` usando `<dialog>`, Popover API, `position: fixed`, o React portals.

---

## Motion

### Principio
Motion comunica estado, no decora. 150–250ms en la mayoría de transiciones. Sin coreografía de carga de página.

### Durations
| Token | Value | Uso |
|---|---|---|
| `--duration-fast` | 100ms | Tooltips, hover states |
| `--duration-normal` | 200ms | Panel transitions, accordions |
| `--duration-slow` | 350ms | Side panel slide, modal entry |

### Easing
- `--ease-out`: `cubic-bezier(0.16, 1, 0.3, 1)` — Para elementos que aparecen
- `--ease-in`: `cubic-bezier(0.7, 0, 0.84, 0)` — Para elementos que salen
- **Prohibido**: `bounce`, `elastic`, `spring` con overshoot visible

### Signature Moment (uno solo)
Animación de flechas de flujo direccional en las tuberías del mapa: chevrones/puntos que se mueven a lo largo de los vectores de tubería indicando dirección del flujo. Velocidad de animación proporcional a la velocidad del flujo hidráulico.

---

## Anti-Patterns (Prohibidos)

### Estructura
- ❌ Grid de cards idénticas (icon + heading + text) como estructura de página
- ❌ Cards anidadas dentro de cards
- ❌ Template hero-metric (número grande + label pequeño + accent)
- ❌ Uppercase eyebrows trackeados en cada sección
- ❌ Números de sección decorativos (01 / 02 / 03)
- ❌ Modales como primera opción (agotar inline/progresivo primero)

### Superficie
- ❌ Texto con gradiente
- ❌ Glass/blur decorativo sin función de overlay
- ❌ `border-left` coloreado >1px en cards/alerts
- ❌ Sparklines/progress rings placeholder sin datos reales
- ❌ Monospace como disfraz de "técnico"
- ❌ Ghost cards (border + shadow simultáneo)
- ❌ Border-radius >16px en cards
- ❌ SVGs estilo sketch/doodle
- ❌ Grid/stripe backgrounds sin un canvas/mapa/blueprint real debajo
- ❌ Neon glowing borders como decoración

### Tipografía prohibida
- ❌ Fraunces, Playfair Display, Cormorant, Lora, Crimson, Newsreader, Syne, DM Serif
- ❌ Space Grotesk, Space Mono, IBM Plex, Inter-as-display, DM Sans, Outfit, Plus Jakarta Sans, Instrument Sans
- ❌ Fuentes display en labels de UI, botones, o datos

---

## Dark/Light Decision
**Dark como default** — justificado por la escena de uso principal: salas de control SCADA con luz artificial constante, monitores de 27"+ encendidos 24/7. Reducir fatiga visual es prioritario. Light mode disponible para uso en campo con luz solar directa.
