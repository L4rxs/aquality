# Guía de marca y logo de Aquality

> F24b. Esta guía resume, para piezas comerciales, documentos y la landing, las reglas que
> ya rigen la plataforma en [`DESIGN.md`](../../DESIGN.md). Si una regla de aquí y una de
> `DESIGN.md` no coinciden, manda `DESIGN.md` y esta guía se corrige.

## 1. Qué comunica la marca

Aquality es un **instrumento de ingeniería**, no un tablero de demostración. La marca debe
sentirse sobria, precisa y honesta:

- **Gris en reposo, color con sentido.** En la plataforma el color es información: rojo
  para alarma (■ relleno) y ámbar para advertencia (▲ contorno). El azul de la marca no
  indica nunca un estado de la red.
- **Sin promesas que el producto no cumple.** Nada de "IA que lo predice todo", "sin
  sensores" o "latencia cero". Las cifras de las piezas comerciales salen de la plataforma
  o del plan de trabajo, con su fuente.
- **Datos ficticios rotulados.** Toda captura usa la red de demostración (sintética, con
  información pública) o datos de prueba, y lo dice.
- **Ningún logo ni nombre de terceros como si fueran clientes.** Sin franjas de
  "confían en nosotros" ni testimonios sin un acuerdo firmado que lo permita.

## 2. El logo

El símbolo es **una A de dos planos plegados con una gota tallada dentro**. El nombre
(*wordmark*) es `AQUALITY` en Atkinson Hyperlegible Next, negrita, con un espaciado de
letras de 0,06 em, a la derecha del símbolo y separado por un 40 % del ancho del símbolo.

La geometría vive en un solo lugar,
[`AqualityLogo.tsx`](../../frontend/aquality-web/src/components/brand/AqualityLogo.tsx). En la
plataforma se usa siempre ese componente. Fuera de ella (documentos, landing, presentaciones)
se usan los archivos de esta carpeta, que copian esa geometría. **El logo no se redibuja.**

### Versiones

| Archivo | Uso |
|---|---|
| [`simbolo-reposo-sobre-oscuro.svg`](simbolo-reposo-sobre-oscuro.svg) | Gris `#B4BAC1`. Es la versión normal en fondos oscuros (contraste 9,3:1 sobre `#141618`). |
| [`simbolo-reposo-sobre-claro.svg`](simbolo-reposo-sobre-claro.svg) | Gris `#4A5159`. Es la versión normal en fondos claros (6,5:1 sobre `#E6E8EA`). |
| [`simbolo-color-sobre-oscuro.svg`](simbolo-color-sobre-oscuro.svg) | A en `#3B8FE8` (5,4:1) y gota en `#8EE3FF`. Para portadas, la landing y el ícono de la aplicación. |
| [`simbolo-color-sobre-claro.svg`](simbolo-color-sobre-claro.svg) | A en `#1E6FC4` (5,1:1 sobre blanco) y gota en `#12A4EE`. Es la misma del README ([`aquality-logo.svg`](../assets/aquality-logo.svg)). |

Dentro de la plataforma el símbolo está **gris en reposo**. Solo al pasar el cursor, pulsar
o recibir el foco, la A toma el azul y la gota el celeste, con un resplandor suave en el tema
oscuro. Las piezas comerciales pueden usar la versión en color.

En la versión en color sobre fondo claro, la gota (`#12A4EE`) queda por debajo de 3:1. Es
un detalle dentro de la A, que sí cumple: el símbolo se reconoce por la A.

### Área de respeto y tamaño mínimo

- **Área de respeto:** alrededor del símbolo, un margen libre igual a la altura de la gota
  (la mitad del ancho del símbolo). Ningún texto, borde ni imagen entra en ese margen.
- **Tamaño mínimo:** símbolo de 20 px de ancho en pantalla (el de la barra superior mide
  28 px) y de 8 mm impreso. Por debajo se pierden las facetas de la gota.
- **Proporción:** 120:124 (ancho:alto). No se estira.

### Usos prohibidos

- Recolorearlo con otros colores, degradados, sombras de color o contornos.
- Rotarlo, inclinarlo, deformarlo o quitar facetas de la gota.
- Ponerlo sobre fotos o fondos con poco contraste (menos de 3:1 contra el gris o el azul).
- Usar la gota sola como logo, o el azul de la marca para decir "normal" o "bien".
- Escribir el nombre con otra tipografía o como "AquaLity", "AQUALITY™" o "Aquality App".
  En texto corrido se escribe **Aquality**; en el *wordmark*, **AQUALITY**.

## 3. Color

### Neutros (todo lo que no es un estado)

| Token | Oscuro | Claro | Uso |
|---|---|---|---|
| `surface-base` | `#141618` | `#E6E8EA` | Fondo |
| `surface-card` | `#1B1E21` | `#F2F3F4` | Paneles y barra superior |
| `surface-raised` | `#23272B` | `#FFFFFF` | Menús y controles |
| `fg` | `#E8EAEC` | `#16181B` | Texto principal |
| `fg-muted` | `#A8AFB7` | `#4A5159` | Texto secundario |
| `fg-subtle` | `#868E97` | `#5C646C` | Texto terciario (mínimo 4,5:1) |

### Estados (el único color de la interfaz)

| Estado | Oscuro | Claro | Forma |
|---|---|---|---|
| Alarma | `#FF4D4D` | `#C81E1E` | ■ cuadrado relleno |
| Advertencia | `#F2B233` | `#8A5A00` | ▲ triángulo de contorno |

El color nunca va solo: siempre lo acompañan la forma (■/▲) y el texto. Cerrar una válvula,
elegir una opción o un dato "bueno" **no** son estados y van en neutros.

### Azul de la marca

`brand-a` (`#3B8FE8` oscuro, `#1E6FC4` claro) y `brand-drop` (`#8EE3FF`, `#12A4EE`) solo
aparecen en el logo y en **el indicador del módulo activo** de la barra superior (la
pastilla del lanzador). En piezas comerciales se pueden usar en el logo, en un enlace o en
el botón principal, nunca como fondo de grandes superficies ni con degradados o brillos.

## 4. Tipografía

- **Atkinson Hyperlegible Next** para todo (es legible a distancia y en pantallas de
  control). Pesos 400 a 700.
- **Atkinson Hyperlegible Mono** solo para identificadores de activos (`BQ_LA_ESPERANZA_1`,
  `P-0412`), coordenadas y código; nunca como adorno "técnico".
- Mínimo 12 px en pantalla; cifras tabulares; números en formato colombiano (`6,4 mca`).
- Títulos en minúscula normal (no en mayúsculas espaciadas), con espaciado de −0,01 a −0,02 em.

## 5. Iconografía, imágenes y movimiento

- Íconos de interfaz: [Lucide](https://lucide.dev), trazo de 1,5–2 px, en `fg-muted`.
  Íconos hidráulicos propios (tanque, embalse, válvula, bomba, hidrante, sensor) en
  `src/lib/maplibre/iconosHidraulicos.ts`.
- Capturas: siempre de la plataforma real con la red de demostración o datos de prueba,
  tema oscuro por defecto, sin retoques de color. Se guardan en
  [`docs/assets/capturas/`](../assets/capturas/).
- Movimiento: corto, con propósito y con los tokens de `DESIGN.md` (`--duration-*`,
  curva de salida exponencial). Con `prefers-reduced-motion` todo es instantáneo. Sin
  rebotes, parpadeos ni brillos que pulsan.

## 6. Voz y tono

- Español de Colombia, de **usted**, claro y concreto: "Elija una tubería", "Sin datos de
  sensores", "La red no tiene lecturas en las últimas 24 horas".
- Se nombra lo que pasa y lo que la persona puede hacer, sin jerga de marketing ni
  exclamaciones.
- Se dice lo que el producto no hace o no sabe ("Sin datos", "Orden registrada, no
  ejecutada"), aunque suene menos vendedor.
- La normativa se cita literal y con su artículo (Res. 0330 de 2017, Res. 0799 de 2021).

## 7. Dónde se aplica

| Pieza | Estado |
|---|---|
| Plataforma (`frontend/aquality-web`) | Aplicada (F13, F24a y F24b). |
| Landing (`frontend/aquality-landing`) | **Legado desechable** por decisión del usuario del 8-dic-2026: no se corrige ni se publica. La web comercial nueva se construye desde cero (sección 44 de [`PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`](../proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md)) y debe seguir esta guía. |
| README y documentación | Logo en color sobre claro y capturas de `docs/assets/capturas/`. |
| Video de demostración | Guion y grabación en [`docs/marca/video-demo/`](video-demo/README.md); se graba en el PC del usuario. |
