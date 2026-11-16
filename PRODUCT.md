<!-- impeccable:product-schema 1 -->

# Blue360 — Gemelo Digital Hidráulico

## Platform
`web` (responsive, control-room optimized)

## Users
**Primary:** Ingenieros hidráulicos y operadores de acueducto en empresas de servicios públicos colombianas (ESP). Trabajan en salas de control SCADA 24/7, en oficinas de ingeniería, y en campo con tablets. Necesitan tomar decisiones operacionales en tiempo real sobre redes de distribución de agua potable con 5,000–200,000+ nodos.

**Secondary:** Directores de operaciones y gerentes de pérdidas (agua no contabilizada / IANC) que revisan KPIs ejecutivos, cumplen regulación SSPD, y autorizan maniobras de aislamiento.

## Product Purpose
Plataforma SaaS de gemelo digital hidráulico que permite a empresas de acueducto simular, monitorear y optimizar sus redes de distribución de agua en tiempo real. Elimina la dependencia de software desktop legacy (WaterGEMS, EPANET standalone) al ofrecer simulación hidráulica en el navegador (EPANET-WASM), pronóstico de demanda con IA (N-HiTS), detección de anomalías (STUMPY), análisis de aislamiento de tuberías, y monitoreo de calidad de agua — todo sobre un mapa GIS interactivo persistente.

## Positioning
Blue360 es el único gemelo digital hidráulico cloud-native latinoamericano que ejecuta simulaciones EPANET directamente en WebAssembly del navegador con latencia cero, combinado con machine learning para pronóstico de demanda y detección de transitorios. A diferencia de Qatium (enfocado en utilities europeas/norteamericanas) o WaterGEMS/InfoWorks (desktop legacy), Blue360 está diseñado para el contexto regulatorio colombiano (SSPD, RAS) y las realidades operativas de ESP medianas y grandes.

## Operating Context
- **Sala de control SCADA**: Monitores grandes (27"–55"), luz artificial constante, turnos 24/7, múltiples pantallas simultáneas. El operador necesita glancear la red y detectar anomalías en <2 segundos.
- **Oficina de ingeniería**: Escritorio estándar, simulaciones what-if, análisis de escenarios, reportes regulatorios.
- **Campo**: Tablet/laptop en exteriores, sol directo, conectividad intermitente. Consulta de maniobras de aislamiento y órdenes de trabajo.

## Capabilities & Constraints
### Módulos activos:
1. **Overview (Hub ejecutivo)**: KPIs de salud del sistema, actividad reciente
2. **Mapa GIS Hidráulico**: MapLibre GL con tiles vectoriales, simulación 24h, inspección de activos
3. **Balance Hídrico**: IANC por DMA, pérdidas por sector
4. **Calidad de Agua**: Cloro residual, edad del agua
5. **Escenarios What-If**: Modificación virtual de la red, comparación de deltas
6. **N-HiTS Forecast**: Pronóstico de demanda 24h con deep learning
7. **STUMPY Anomalías**: Detección de transitorios con Matrix Profiles
8. **Telecontrol Virtual**: Maniobras de válvulas/bombas con pre-simulación
9. **Watermain Isolation**: Análisis de corte y afectación
10. **Reportes SSPD**: Generación de reportes regulatorios PDF
11. **Añadir Red**: Upload y gestión de modelos .inp

### Constraints técnicos:
- MapLibre GL canvas WebGL siempre montado (nunca se desmonta entre rutas)
- EPANET-WASM para simulación local sin round-trip al servidor
- Martin vector tile server para tiles MVT
- Backend FastAPI + Celery para tareas pesadas

## Brand Commitments
- **Voz**: Técnica, precisa, confiable. Sin jerga de marketing. El lenguaje es el de la ingeniería hidráulica colombiana.
- **Idioma**: Español (Colombia) como idioma principal de la interfaz.
- **Nombre**: Blue360 / BlueMetrics
- **Logo**: A de dos planos con gota tallada (`frontend/blue360platform/src/components/brand/AqualityLogo.tsx`). Gris en reposo; azul solo al pasar el cursor o pulsar. Sustituye al logo anterior de dos arcos.

## Evidence on Hand
- Modelos EPANET reales de redes colombianas (5,000–50,000 nodos)
- Datos SCADA históricos de presión y caudal
- Resultados de pronósticos N-HiTS con métricas MAE/RMSE
- Detecciones de anomalías STUMPY validadas en campo

## Product Principles
1. **El mapa es el centro de gravedad** — Toda interacción orbita alrededor del mapa GIS persistente. Los módulos son capas y paneles, no páginas separadas.
2. **Simulación instantánea** — El operador nunca espera. WASM local para resultados sub-segundo.
3. **Contexto regulatorio nativo** — Cumplimiento SSPD/RAS integrado, no como afterthought.
4. **Progresiva complejidad** — Un operador nuevo ve lo esencial; un ingeniero senior accede a la profundidad.
5. **Confianza visual** — Los datos son sagrados. Nunca decorar a costa de la legibilidad de métricas críticas.

## Accessibility & Inclusion
- WCAG 2.1 AA mínimo
- Soporte para daltonismo en escalas de color de mapa (deuteranopia-safe)
- Tamaños de texto legibles en monitores de sala de control a distancia
- Touch targets ≥44px para uso en campo con tablets
