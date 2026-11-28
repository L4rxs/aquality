# Guía de Uso — Blue360 Platform

## 1. Introducción a Blue360 Platform

**Blue360 Platform** es un gemelo digital puro de instrumentación y simulación hidráulica en tiempo real, diseñado específicamente para la red de distribución de agua potable del municipio de **Cereté, Córdoba, Colombia**. La plataforma integra datos geográficos (GIS), telemetría de activos y modelos analíticos predictivos basados en redes neuronales, ofreciendo un cockpit operacional centralizado e inmersivo.

La plataforma permite a ingenieros, operadores y directivos de servicios públicos supervisar presiones, analizar fallos de tuberías, proyectar demandas horarias y generar reportes oficiales de cumplimiento regulatorio con destino a la **Superintendencia de Servicios Públicos Domiciliarios (SSPD)**.

---

## 2. Guía de Instalación

### Requisitos del Sistema
- **Node.js**: Versión `20.x` o superior.
- **npm**: Versión `10.x` o superior.
- **Docker** y **Docker Compose**: Para levantar el backend multi-contenedor de BlueMetrics.

### Configuración del Entorno de Desarrollo

1. **Clonar e instalar dependencias:**
   ```bash
   cd frontend/blue360platform
   npm install
   ```

2. **Configurar variables de entorno (`.env.local`):**
   Cree un archivo `.env.local` en la raíz de `frontend/blue360platform/` con el siguiente contenido:
   ```env
   NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
   NEXT_PUBLIC_MARTIN_URL=http://localhost:3001
   ```

3. **Iniciar el servidor de desarrollo:**
   ```bash
   npm run dev -- -p 3002
   ```
   Abra [http://localhost:3002](http://localhost:3002) en su navegador Chrome.

---

## 3. Guía de Usuario por Módulo (10 Módulos Operacionales)

### 3.0. Gestión de Redes (Carga de Archivos .inp)
- **Propósito**: Facilitar la carga de nuevas topologías hidráulicas (o reemplazo de las existentes) en la plataforma mediante la interfaz drag-and-drop.
- **Operación**:
  - **Subir Archivo**: En el menú correspondiente, el administrador puede arrastrar un archivo `.inp` de EPANET.
  - **Nombre y Código**: Se define un nombre visible para la red. El sistema creará de forma segura y unificada la carpeta en la base de datos y sistema de archivos.
  - **Reemplazo Seguro**: Si la red ya existe, el sistema pedirá confirmación. Al aceptar, crea automáticamente un archivo de backup de la topología anterior.
  - **Simulación Inicial Automática**: Tras subir el archivo y validar la importación, el sistema ejecuta de forma silenciosa la simulación inicial para asegurar su correctitud y levantar KPI base.

### 3.1. Mapa Hidráulico (GIS Centralizado)
- **Propósito**: Cockpit GIS de pantalla completa que renderiza en tiempo real los nodos y tuberías de la red de Cereté.
- **Operación**:
  - **Navegación**: Arrastrar para desplazar, rueda de mouse para zoom. Las coordenadas geográficas y escala se interpolan al instante en la **StatusBar** inferior.
  - **Capas MVT**: Los elementos se pintan según data-driven styling (diámetro y presión actual).
  - **Toolbar**: Ubicada en el centro superior. Permite conmutar visibilidad de capas, activar herramientas de medición geodésica o exportar el lienzo GIS actual a formato PNG.
  - **PropertiesPanel**: Al hacer clic en un nodo o tubería, se despliega una ficha lateral derecha con su elevación, demanda base, diámetro, longitud, material y presión medida.

### 3.2. Dashboard STUMPY (Anomalías Transitorias)
- **Propósito**: Detección y localización de transitorios hidráulicos severos y roturas probables empleando perfiles de matriz de similitud (Matrix Profiles).
- **Operación**:
  - **Buscador y Severidad**: Filtre las anomalías listadas por severidad (Crítica, Media, Baja) o ID de activo.
  - **Tabla Virtualizada**: Muestra el listado de anomalías ordenado por el score de discordancia.
  - **Foco GIS**: Al hacer clic en el botón "Foco", el mapa base realiza un `flyTo` suave hacia las coordenadas geográficas de la anomalía y dibuja un marcador de aura neón pulsante por 5 segundos.
  - **Gráfico Matrix Profile**: Renderizado en Canvas acelerado por GPU, muestra las 24 horas de la serie temporal coloreada por severidad según los umbrales de advertencia y alarma.

### 3.3. Predicción N-HiTS (Demanda de Agua)
- **Propósito**: Pronóstico neuronal de demanda volumétrica de agua a 24 horas de horizonte para la optimización de bombeos.
- **Operación**:
  - **Selector de Nodo**: Utilice la barra de autocompletado para buscar y elegir un nodo específico.
  - **Gráfico Forecast**: Muestra el histórico sinusoidal (últimos 7 días) y la curva proyectada por N-HiTS junto con sus **bandas de confianza del 95%** ensanchándose progresivamente.
  - **KPIs de Calidad**: Evalúa en vivo el MAE, RMSE y la cobertura del intervalo estadístico de la predicción en Sparklines interactivos.

### 3.4. Escenarios What-If (Simulación Virtual)
- **Propósito**: Modelar modificaciones en la red física (apertura de válvulas, aumento de demandas, rotura de tuberías) y evaluar el impacto delta de presiones sin afectar la operación real.
- **Operación**:
  - **Formulación**: Agregue modificaciones de estado, diámetro, demanda, nivel de tanque o velocidad en `ModificationForm`.
  - **Crear Escenario**: Guarde en borrador. Requiere asignarle un nombre identificativo.
  - **Simular**: Requiere doble confirmación (`window.confirm`). Encola la tarea asíncrona en Celery y pollea el estado hasta completarse.
  - **Comparación y Capa Delta**: Abre un histograma ECharts comparando nodos estables, mejorados, o degradados. Activar la "Capa Delta" dibuja auras neón geográficas coloreadas según el impacto sobre el plano GIS.

### 3.5. Watermain Shutdown (Análisis de Cierres)
- **Propósito**: Determinar qué válvulas virtuales se deben maniobrar para aislar un tramo por avería y evaluar el impacto de corte del servicio a los abonados.
- **Operación**:
  - **Selector de Tubería**: Elija el tramo averiado (ej. `P-142`). El mapa enfocará la tubería.
  - **Válvulas de Aislamiento**: Muestra la lista de válvulas en los extremos que se deben cerrar, con checkboxes interactivos para su confirmación física.
  - **Nodos Afectados**: Tabla que lista detalladamente cada nodo que queda "Sin Servicio" (<0.1 mca) o en estado "Crítico" (<10 mca) con presiones pre y post corte.
  - **Orden de Trabajo**: Botón para generar e imprimir en un formato PDF premium la orden de trabajo oficial de cuadrilla.

### 3.6. Tele-Control Virtual
- **Propósito**: Centro de maniobra virtual directo de bombas y válvulas de red, evaluando el riesgo del cambio antes de autorizar su ejecución.
- **Operación**:
  - **DeviceList**: Bitácora de telemetría de activos con filtros por tipo (Válvula, Bomba).
  - **ValveControl**: Switch interactivo. Conmutar el switch dispara automáticamente una simulación de impacto instantánea en el motor local WASM.
  - **Verificación de Riesgo**: Muestra el delta de presión y el riesgo del cambio (Bajo, Medio, Alto). Si el riesgo es **alto** (caídas severas de presión), el sistema **bloquea físicamente** la confirmación por seguridad.

### 3.7. Balance Hídrico (IANC Sectorial)
- **Propósito**: Evaluación y desglose de las pérdidas de agua e índice de Agua No Contabilizada (IANC) corporativo.
- **Operación**:
  - **Polígonos de Sectores**: El mapa inyecta dinámicamente los contornos de los 4 sectores de Cereté (Centro, Norte, Sur, Oriente) pintados de forma semitransparente según su pérdida volumétrica.
  - **Contadores de Caudal**: Muestra el volumen de agua de entrada, facturado y perdido.
  - **Bitácora SSPD**: Tabla y gráfica que desglosa el IANC por sector, emitiendo una alarma de color rojo para el sector Norte (42.3% de pérdida).

### 3.8. Calidad del Agua (Perfiles de Potabilidad)
- **Propósito**: Monitoreo dinámico del cloro residual libre y edad promedio del agua en los nodos de consumo.
- **Operación**:
  - **Capas GIS de Auras**: Los nodos activos brillan con auras neón pulsantes (Rojo para cloro crítico <0.2 mg/L, Verde apto 0.2-2.0 mg/L, Púrpura cloro excedido).
  - **Scatter Plot Cruzado**: Dibuja en Canvas un gráfico de dispersión de Cloro vs Edad del agua. Hacer clic en cualquier círculo del gráfico vuela geográficamente al nodo físico del mapa base.

### 3.9. Reportes Regulatorios SSPD
- **Propósito**: Generación, consulta e historial de informes PDF oficiales listos para ser transmitidos a los entes de control colombianos.
- **Operación**:
  - **Generador**: Seleccione el tipo de reporte (semanal, mensual, trimestral, anual) y el rango de fechas. Requiere confirmación `window.confirm` para evitar sobrecostos de procesamiento en base de datos.
  - **Cola asíncrona**: Barra de marquesina dinámica que pollea a Celery cada 2 segundos.
  - **Preview con Iframe**: Despliega un visor `FloatingPanel` premium que renderiza el PDF inline o levanta la versión HTML de alta fidelidad firmada digitalmente si hay contingencia offline.

---

## 4. FAQ e Hilos de Resolución de Incidencias (Troubleshooting)

**P1: Al ingresar a la plataforma, el mapa base GIS se muestra en negro y no carga las calles. ¿Qué sucede?**  
*R*: El mapa base CartoDB Dark Matter requiere conexión a internet para descargar las teselas cartográficas. Verifique su conexión de red. Si posee internet, compruebe que no haya bloqueos de CORS en su red corporativa para con `cartocdn.com`.

**P2: Intento simular un escenario What-If pero el botón de "Simular Escenario" está deshabilitado. ¿Cómo procedo?**  
*R*: Para habilitar la simulación, primero debe completar el formulario `ModificationForm` añadiendo al menos una modificación virtual al borrador de la hipótesis y hacer clic en el botón "Crear Escenario (Borrador)". Una vez que el ID del escenario es retornado por la base de datos, el botón de simulación se activará.

**P3: La simulación en Celery entra en estado de carga infinito y nunca completa. ¿Cómo lo soluciono?**  
*R*: Verifique en su terminal que el worker de Celery esté levantado (`celery -A app.celery worker --loglevel=info`) y que Redis esté corriendo como broker de mensajería. Si está en modo de contingencia local, el sistema emulará el polling completándolo automáticamente en 6 segundos.

**P4: En el módulo de Tele-control virtual, el switch de una válvula se devuelve solo y no me permite confirmar el cambio. ¿Por qué?**  
*R*: Esto sucede por la protección preventiva contra riesgos críticos implementada en la plataforma. Al accionar el switch, el simulador WASM evalúa el impacto hidráulico. Si la maniobra genera un riesgo **alto** (ej. presiones <0.1 mca o cortes masivos de suministro), el botón de "Confirmar Cambio" se bloquea y el switch se restaura a su posición segura para proteger físicamente la tubería.

**P5: Al previsualizar un reporte SSPD en internet de contingencia local, ¿por qué no descarga el archivo directamente y abre un visor?**  
*R*: Para prevenir memory leaks y optimizar la experiencia de usuario, implementamos previsualizaciones PDF en Object URLs de tipo Blob. Esto le permite leer el reporte oficial directamente en el navegador antes de decidir guardarlo en disco mediante el botón "Descargar PDF", el cual revoca la memoria temporal al instante una vez ejecutado.

**P6: ¿Cómo se calculan las bandas de confianza del 95% en el dashboard de predicciones horarias?**  
*R*: La red neuronal N-HiTS estima el pronóstico de consumo volumétrico y calcula de forma paralela la desviación estándar del error del modelo en base al histórico. La sombra ámbar representa la dispersión probabilística de la demanda esperada, la cual se ensancha progresivamente a mayor horizonte futuro reflejando la incertidumbre predictiva.

**P7: En Watermain Shutdown, ¿se puede seleccionar más de una tubería a la vez para realizar análisis de cierres simultáneos?**  
*R*: La plataforma evalúa aislamientos de tramos de forma secuencial y unitaria para generar Órdenes de Trabajo atómicas de reparación. Si desea simular múltiples tuberías cerradas al mismo tiempo, utilice el módulo de **Escenarios What-If** agregando múltiples modificaciones de tipo `PIPE_STATUS` a un solo escenario global.

**P8: Los reportes e historial muestran tamaños en KB muy fijos. ¿Son datos reales?**  
*R*: Sí, en el backend de producción, la biblioteca ReportLab de Python compila PDFs optimizados y ligeros de alta definición regulatoria que oscilan entre 180 KB y 380 KB según la cantidad de registros consolidados, permitiendo una transmisión ágil al sistema central de la SSPD.

**P9: ¿Qué norma rige el semáforo de colores neon de calidad de agua?**  
*R*: Se rige estrictamente bajo la normativa colombiana de potabilidad (Resolución 2115 de 2007). El cloro residual libre debe mantenerse entre 0.3 y 2.0 mg/L en cualquier punto de la red. Valores <0.2 mg/L disparan alarmas visuales críticas (resplandor de neón rojo) debido al riesgo inminente de contaminación biológica del agua.

**P10: La consola reporta un error de tipo "CONEXION" en color rojo en la barra StatusBar. ¿Qué debo revisar?**  
*R*: Esto significa que el frontend no puede conectarse con la API del backend de BlueMetrics (`http://localhost:8000`). Verifique que sus contenedores de Docker estén activos (`docker compose ps`) y que las variables del archivo `.env.local` coincidan exactamente con la URL de exposición del backend. El frontend seguirá operando con total normalidad en modo de contingencia resiliente.
