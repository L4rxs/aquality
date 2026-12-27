<!-- impeccable:product-schema 1 -->

# Aquality — Gemelo digital hidráulico

> Descripción del producto real después de las fases F1–F12 y F9 (plan maestro,
> `docs/proximos-pasos/PLAN_MAESTRO.md`). Reemplaza la versión anterior, que
> describía un motor WASM en el navegador, "latencia cero" e IA activa sobre datos
> simulados: nada de eso es el producto.

## Platform
`web` (escritorio para la oficina y la sala de control; vista de celular solo para la
página pública de la visita de campo). Se instala en servidores del operador o en una
nube pública con el mismo código (plan §1.2).

## Users
**Primarios:** ingenieros hidráulicos y operadores de acueducto de operadores de
servicios públicos colombianos (ESP) y de alcaldías: preparan visitas de campo,
analizan cierres, calibran el modelo y auditan proyectos de ampliación.

**Secundarios:** gerencia (indicadores, reportes regulatorios) y la cuadrilla de campo,
que consulta el plan de visita en el celular por un enlace de solo lectura y registra
lecturas en `/field` (rol `operador`).

Roles: `admin`, `gerencia`, `ingeniero` y `operador`.

## Product Purpose
Mantener un modelo hidráulico (EPANET 2.2) **confiable y aprobado por una persona** de
cada red, y usarlo para decisiones de operación con su nivel de confianza a la vista:

- simular la red cada hora y alertar contra la norma vigente (`audit_rules`, Resolución
  0330 de 2017);
- analizar el cierre de una tubería sobre la red completa;
- preparar la visita de campo desde la oficina, con presión esperada y su banda;
- calibrar con facturación y lecturas de campo, y aprobar el candidato de forma
  explícita y registrada;
- auditar diseños nuevos y ampliaciones con un dictamen PDF con huella SHA-256 y
  verificación pública.

## Positioning
Gemelo digital hidráulico para el **mercado colombiano**: normativa RAS / Resolución
0330 integrada como reglas editables, dictámenes verificables, "sin datos" honesto en
vez de cifras de ejemplo y aprobación humana de todo cambio del modelo. Pensado para
operadores medianos y alcaldías, que no pueden sostener software de escritorio costoso
ni una nube atada a un proveedor.

## Operating Context
- **Oficina de ingeniería:** escritorio, pantallas de 1366–1920 px; prepara visitas,
  cierres, calibraciones y auditorías.
- **Sala de control:** monitores grandes; revisa alertas agrupadas, presión de la red y
  telecontrol (hoy un registro de órdenes, no una actuación física).
- **Campo:** la cuadrilla sale sabiendo qué medir y dónde; consulta el plan en el
  celular (en línea) y registra la lectura en `/field` o la transcribe la oficina. **No
  hay modo sin conexión** (decisión de producto, plan §1.2).

## Capabilities & Constraints
### Módulos
1. **Resumen** (`/overview`): estado de la plataforma y de las redes.
2. **Mapa** (`/map`): red con teselas vectoriales, presión y confianza N0–N3 por nodo,
   alertas de presión de la misma fuente que el panel.
3. **Análisis de cierre** (`/watermain`): válvulas de aislamiento en la topología real,
   simulación base y con el cierre en el backend (WNTR) sobre todos los nodos.
4. **Escenarios** (`/scenarios`): modificaciones virtuales y comparación de presiones.
5. **Telecontrol** (`/remote-control`): orden con simulación previa y rechazo por riesgo;
   en la interfaz dice "Orden registrada".
6. **Visitas de campo** (`/visits`, `/visit`): sugerencias con su porqué, presión
   esperada a la hora de la visita, PDF con QR y enlace público de solo lectura.
7. **Campo** (`/field`): lecturas de manómetro y *data logger*, medido contra simulado.
8. **Calibración** (`/calibrations`): CSV de facturación, comparación con el modelo
   activo y aprobación con confirmación explícita; versiones del modelo.
9. **Auditoría normativa** (`/audits`): diseños nuevos y ampliaciones, cinco
   escenarios, dictamen PDF con huella y verificación pública.
10. **Balance y calidad** (`/water-balance`, `/quality`): IANC y calidad del agua.
11. **Reportes regulatorios** (`/reports`): PDF semanal bloqueado con SHA-256.
12. **IA** (`/stumpy`, `/nhits`): detección de anomalías y pronóstico **solo sobre
    telemetría real**; sin sensores dicen "Sin datos de sensores".
13. **Añadir red** (`/add-network`) y **accesos** (`/access-logs`, solo `admin`).

### Restricciones técnicas
- Todo cálculo hidráulico en el backend (WNTR/EPANET 2.2, tareas Celery con colas
  separadas). El navegador no simula.
- PostgreSQL + PostGIS, esquema solo por Alembic; teselas MVT servidas por la API
  con la sesión y la RLS del usuario (ADR 0019).
- `red_activa.inp` solo cambia por una aprobación humana registrada.
- Sin datos se muestra "Sin datos", nunca 0 ni un valor de ejemplo; una estimación se
  rotula como estimación.

## Brand Commitments
- **Nombre:** Aquality (marca única desde F10a).
- **Voz:** técnica, precisa y honesta; el lenguaje de la ingeniería hidráulica
  colombiana. Sin jerga de marketing.
- **Idioma:** español de Colombia; formatos `es-CO` y hora de Colombia.
- **Logo:** A de dos planos con una gota tallada
  (`frontend/aquality-web/src/components/brand/AqualityLogo.tsx`); gris en reposo, azul
  solo al pasar el cursor o pulsar.
- **Diseño:** `DESIGN.md` (el color solo marca estados anormales, ■ alarma y ▲
  advertencia, objetivos táctiles de 44 px, *tokens*).

## Evidence on Hand
- Cinco modelos EPANET de redes reales de Córdoba (Cereté, Ciénaga de Oro, Sahagún,
  San Carlos y la red profesional de Cereté v9, 1.592 nodos).
- Reglas de `audit_rules` con su artículo; algunas operativas aún pendientes de revisión
  del ingeniero civil.
- **Aún no hay** telemetría real ni una calibración aprobada con campaña de campo: la
  validación con datos reales es la fase F17.

## Product Principles
1. **El modelo manda solo si se aprobó.** Ningún cambio del modelo sin aprobación humana
   registrada.
2. **Honestidad antes que apariencia.** "Sin datos" en vez de cifras inventadas; la
   confianza de cada nodo a la vista.
3. **Norma colombiana como dato.** Umbrales en `audit_rules`, editables y con su
   artículo; nunca fijos en el código.
4. **El mapa es el centro.** Los módulos son paneles y capas sobre el mapa.
5. **Mismo código en servidores propios y en la nube.**

## Accessibility & Inclusion
- WCAG 2.1 AA (verificación con axe en los E2E: F22).
- Doble codificación con forma (■/▲), no solo color.
- Objetivos táctiles de 44 px; textos legibles a distancia en la sala de control.
