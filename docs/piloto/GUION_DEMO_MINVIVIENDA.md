# Guion de demostración en vivo — Piloto MinVivienda

Guion de 8 pasos para presentar Aquality a los ingenieros del Ministerio de Vivienda. Duración objetivo: **38 minutos** más preguntas.

El hilo conductor es uno solo: **cada cifra en pantalla sale de un dato real o de un cálculo que se puede auditar, y la plataforma dice "sin datos" antes que inventar uno.**

| Paso | Tema | Vista | Tiempo |
|---|---|---|---|
| 1 | Inicio de sesión y roles | `/login` | 2 min |
| 2 | Red operativa y confianza N0–N3 | `/mapa` | 5 min |
| 3 | Plan de visita desde la oficina y lectura de manómetro → N3 | `/visitas` → `/campo` | 8 min |
| 4 | Calibración protegida por aprobación | `/calibracion` | 4 min |
| 5 | Auditoría normativa de un diseño nuevo | `/auditoria` | 8 min |
| 5b | Firma del dictamen por el ingeniero y aval de reglas | `/firma` | 5 min |
| 6 | Reporte regulatorio | `/reportes` | 4 min |
| 7 | Proyecto rechazado y verificación del dictamen | `/auditoria` + QR | 4 min |
| 8 | Prueba de honestidad: motor caído | cualquier vista | 3 min |

---

## Preparación (el día anterior y 1 hora antes)

**Infraestructura** (detalle en `docs/horizonte/ROADMAP_EVOLUCION.md`, sección "Lista de verificación de despliegue"):

- [ ] Contenedores arriba: API, Postgres/PostGIS, Redis, Martin, frontend y los workers Celery de las colas `simulacion_interactiva`, `general` y `auditoria`.
- [ ] Migraciones hasta la `022_confirmar_reglas_auditoria.sql` aplicadas. En la pestaña "Reglas normativas" de `/auditoria`, todas las reglas deben aparecer como **Confirmado**.
- [ ] Simulación de las últimas 24 h ejecutada para la red de la demo (la del *beat* horario basta) y confianza recalculada: `POST /api/v1/red/confianza/recalcular?red_id=…` (desde F13 el parámetro es `red_id`; `municipio_id` todavía se acepta como alias obsoleto).
- [ ] **Organización (desde F13):** todo lo de la instalación pertenece a una organización (la inicial, con el nombre de `ORGANIZACION_INICIAL_NOMBRE` del `.env`). Las cuentas de la demo son de esa organización y solo ven sus redes, documentos y teselas. Revisar que ese nombre sea el del prestador o el de la demo (`GET /api/v1/auth/me` lo devuelve en `organizacion_nombre`).
- [ ] **Nombres de red (desde F13):** cada red tiene un nombre visible único en la organización. Si al actualizar había dos redes con el mismo nombre, la segunda pasó a llamarse "… (2)": revisar el selector **Red / Proyecto** antes de la reunión.
- [ ] El mapa base carga en la sala (probar la conexión del recinto; ver el riesgo "El mapa no carga sin internet" del ROADMAP).

**Cuentas** (desde F27b se crean en la plataforma, sin SQL; nunca compartir contraseñas en las diapositivas):

- [ ] Una cuenta con rol `admin` para el paso 1 (la primera la crea el `init` con `ADMIN_INICIAL_USUARIO`/`ADMIN_INICIAL_PASSWORD` del `.env`).
- [ ] Una cuenta con rol `ingeniero` para conducir la demo: el `admin` entra a **Usuarios** (enlace de la barra superior, solo para `admin`), llena **Crear usuario** (usuario, correo, nombre, rol y una contraseña inicial de al menos 10 caracteres) y se la entrega a la persona por un canal aparte. Al entrar por primera vez, la plataforma le pide cambiarla antes de mostrar cualquier dato. Desde la misma pantalla el `admin` puede desactivar una cuenta (su sesión se cierra en el acto), reactivarla o poner una contraseña temporal.
- [ ] **Firma (paso 5b):** el perfil profesional del ingeniero que conduce la demo, cargado en `/firma` (matrícula, certificado de vigencia vigente y firma escaneada) y **validado por el `admin`** con anticipación. En una demo con datos ficticios, la matrícula y el certificado deben decir que son de prueba. Si se quiere mostrar el aval, dejarlo para hacerlo en vivo (paso 5b); si no, avalar la versión vigente de las reglas antes de la reunión. **Desde F27b la versión vigente es nueva** (revisión `0013`: separación entre hidrantes del art. 71, proyectos acoplados y tolerancias en usuarios existentes) y queda **sin aval** aunque la anterior estuviera avalada: los dictámenes nuevos lo dicen hasta que un ingeniero la avale. Los documentos ya firmados no cambian (mismo SHA-256 y misma verificación pública). Un aval se puede revocar con motivo desde `/firma`.

**Archivos en el portátil** (copiar de `epanet/ejemplos/`):

- [ ] `proyecto_nuevo_epsg9377.inp`: diseño limpio, sale **APROBADO** (desde el cotejo con el texto literal de F27 no queda ninguna regla pendiente) si se declaran los valores de diseño, incluido el diámetro de los hidrantes (75 mm, art. 72). **Geometría cambiada en F27b:** el art. 71 se comprueba ahora como separación entre hidrantes consecutivos por la red (máximo 300 m), y el tramo J2–J3 medía 325 m. El nudo J3 se movió a (4 691 730; 2 541 246): T3 mide ahora 274,49 m y T4 202,24 m. Quien tenga una copia anterior del archivo en el portátil debe reemplazarla; con la vieja, la separación J2–J3 (325 m) supera los 300 m del art. 71 y el limpio ya no sale aprobado.
- [ ] `proyecto_rechazado_epsg9377.inp`: mismo diseño (con la misma geometría nueva) y una falla controlada (tramo T4 de 50 mm), sale **RECHAZADO**.
- [ ] Un CSV de facturación real de la red de la demo (paso 4).

**Lectura de campo:** un manómetro y un nodo accesible de la red. Si no hay visita a campo, el ingeniero del prestador trae una lectura reciente **real** con su fecha y hora. No se inventa una lectura para la demo.

**Ensayo:** correr el guion completo tres veces, cronometrado. Uno de los ensayos se hace con el backend apagado (paso 8).

---

## Paso 1 — Inicio de sesión con roles (2 min)

1. Abrir la plataforma: redirige a `/login`. Sin sesión no se ve ningún dato.
2. Entrar con la cuenta `admin` y mostrar el avatar con el rol.
3. Salir y entrar con la cuenta `ingeniero`, que conduce el resto de la demo.

**Mensaje:** el acceso es por roles (`admin`, `gerencia`, `ingeniero`, `operador`). Cada endpoint del backend exige su rol (`require_role`): por ejemplo, gerencia puede leer las reglas normativas pero no editarlas, y un operador de campo no puede generar reportes. **Desde F13**, además, cada usuario pertenece a una organización y la base de datos (Row-Level Security de PostgreSQL) solo le deja ver las redes, documentos, teselas y archivos de la suya: el mismo código sirve para una instalación propia (una organización) y para la nube (varias).

## Paso 2 — Red operativa y niveles de confianza (5 min)

1. En `/mapa`, abrir el selector **Red / Proyecto** de la barra superior: las redes salen de la API, no de una lista fija.
2. Elegir la red de la demo.
3. Activar **Capas → Confianza del modelo** y abrir la leyenda:
   - **N0 · Topología:** el nodo está importado, pero no tiene simulación reciente.
   - **N1 · Simulado:** tiene resultados de simulación recientes.
   - **N2 · Calibrado:** fue ajustado en una calibración **aprobada** por un ingeniero.
   - **N3 · Validado en campo:** una medición física se comparó con la simulación de esa misma hora.
4. Hacer clic en un nodo y mostrar su banda de incertidumbre.

**Mensaje:** la banda es el intervalo p05–p95 de un Monte Carlo que perturba la rugosidad y la demanda. Es la sensibilidad del modelo, **no una medición**, y la plataforma lo dice. La mayoría de nodos en N1 es lo esperado antes de la campaña de campo: es la forma honesta de mostrar cuánto falta por validar.

## Paso 3 — Plan de visita en `/visitas` y lectura de manómetro en `/campo` → N3 (8 min)

No hay app offline: **la oficina prepara la visita y la cuadrilla solo ejecuta.**

### 3.1 Preparar la visita en `/visitas` (3 min, con usuario `ingeniero`)

1. En `/visitas`, pulsar **Nuevo plan**, escribir un nombre y la fecha y hora previstas (hora de Colombia).
2. Mostrar las sugerencias y **por qué** se sugiere cada punto: confianza N0/N1 y ancho de la banda Monte Carlo, hallazgos de auditoría sobre la red, alertas vigentes y nodos afectados en cierres recientes. Quitar uno y agregar otro a mano.
3. **Crear plan**. La presión esperada de cada punto es la simulación del modelo activo **a la hora de la visita** con su banda p05–p95; mientras se calcula, o si no se puede, dice "Sin simulación para esa hora" (no estima).
4. **Imprimir hoja (PDF)**: tabla con coordenadas, presión esperada y banda, instrumento, casillas para la lectura y la hora, croquis de la red sin mapa de fondo y un QR.
5. Abrir el enlace del QR en un celular (o copiarlo): el plan se ve **sin iniciar sesión, solo lectura** y sin acceso a otras pantallas. Mencionar que vence, que se puede revocar y que cada apertura queda en la bitácora de accesos.

**Mensaje:** quien sabe qué medir es la oficina; el sistema dice dónde el modelo es menos confiable y por qué.

### 3.2 Registrar la lectura en `/campo` contra el plan (5 min)

1. Desde el plan, **Registrar lecturas en /campo** (o abrir `/campo` y elegir el plan). Elegir el punto pendiente: se ve su presión esperada. Sin plan, buscar el nodo directamente.
2. Escribir la presión leída, la fecha y la hora reales y el código del instrumento (la cuadrilla con usuario `operador`, o la oficina transcribiendo la hoja).
3. Pulsar **Registrar y comparar**. La tarjeta muestra lo siguiente:
   - medido frente a simulado a esa hora y Δ en mca;
   - la transición de confianza, por ejemplo "N1 · Simulado → N3 · Validado en campo".
4. Volver a `/mapa`: el nodo aparece en N3. Si |Δ| es alto, se marca con **▲** o **■** según los umbrales `VALIDACION_DELTA_ADVERTENCIA` y `VALIDACION_DELTA_ALARMA` de "Reglas normativas" (2 y 5 mca heredados, pendientes de confirmar por el ingeniero civil). La forma acompaña al color, según `DESIGN.md`.
5. Volver a `/visitas`: el punto aparece cubierto. Con las lecturas hechas, **Cerrar plan** muestra lo cubierto, lo pendiente y cuántos nodos pasaron a N3.

**Qué esperar:** el nodo sube a N3 solo si existe una simulación guardada **a la hora de la lectura**. Si no la hay, la tarjeta dice "Guardada sin comparar" y el nodo no cambia de nivel: eso también es una respuesta honesta, no un error. Un Δ grande **no se oculta**: es justamente el hallazgo que motiva calibrar.

## Paso 4 — Calibración que protege `red_activa.inp` en `/calibracion` (4 min)

1. Hacer clic en **Calibración** en la barra superior. La barra muestra la red de la demo (no "Todas las redes"), y el panel la repite.
2. En **Nueva calibración**, elegir el CSV de facturación real y pulsar **Subir y calibrar**. La tarea corre en Celery y el panel la sigue hasta que termina ("Calibrando en el worker…").
3. En **Candidato frente al modelo activo** mostrar:
   - el estado: **▲ Solo facturación, sin validar** (no hay mediciones de campo que lo respalden) o **Pendiente de aprobación** (se validó contra mediciones: MAE menor que 5 mca y no empeora el modelo);
   - MAE del modelo activo y del candidato: sin mediciones dice **"Sin datos"**, nunca 0;
   - los nodos ajustados, el rango de factores y cuántos se **limitaron** al rango 0,3–3,0 (▲), en la tabla y en el mapa (anillo claro; ▲ si se limitó).
4. Explicar que el modelo operativo **no cambió**: en **Versiones del modelo activo** la huella sigue siendo la misma; el candidato vive aparte.
5. Pulsar **Aprobar candidato…**:
   - solo los roles `admin` e `ingeniero` ven el botón (el backend lo exige igual);
   - el panel explica qué se reemplaza y que el modelo anterior queda respaldado;
   - si el candidato solo tiene facturación, hay que escribir la frase **"Apruebo sin validación de campo"**; sin ella el botón no se habilita;
   - al confirmar, el candidato pasa a ser el modelo activo, los nodos ajustados pasan a N2, la red se vuelve a simular y la aprobación queda en la bitácora con el usuario y la frase. **Versiones del modelo activo** muestra la nueva huella y de qué calibración viene.

> En la demo se puede llegar hasta la confirmación y pulsar **Cancelar** si no se quiere cambiar el modelo de la red. La documentación interactiva de la API ya no es pública: solo la abre el rol `admin`, y este paso ya no la necesita.

**Mensaje:** ninguna calibración automática reemplaza el modelo con el que se opera sin una decisión humana registrada.

## Paso 5 — Auditoría normativa de un diseño nuevo (8 min)

1. En `/auditoria`, pulsar **Nuevo proyecto → Diseño nuevo** y cargar `proyecto_nuevo_epsg9377.inp`.
2. Pulsar **Diagnosticar**:
   - el sistema de coordenadas se detecta solo: **EPSG:9377 (MAGNA-SIRGAS Origen Nacional)**;
   - la red se reproyecta a WGS84 y aparece sobre el mapa con sus vértices reales (el tramo T3 es curvo);
   - el diagnóstico topológico da **0 bloqueantes y 0 advertencias**: sin nudos huérfanos, componentes sin fuente, longitudes o diámetros inválidos ni cotas en cero.
3. Escribir el nombre, **población de diseño 2 900 hab.** (define 10 mca por el Art. 61 y el caudal de incendio del Art. 70), **zona urbana**, **tipo de zona residencial unifamiliar** (diámetro mínimo y reglas de hidrantes), contratista e interventor. En **Valores de diseño declarados** escribir los del ejemplo: dotación neta 120 L/hab·día, altitud 15 m s. n. m., K1 1,3, K2 1,6, pérdidas 20 %, diámetro de los hidrantes 75 mm y densidad residencial 120 hab/ha (art. 72; sin ellos, esas comprobaciones quedan "no evaluadas"). Pulsar **Crear proyecto de auditoría**.
4. Pulsar **Ejecutar auditoría normativa**. Corre en la cola Celery aislada `auditoria`, en unos segundos.
5. Resultado esperado: **Aprobado**, con "0 incumplimientos · 0 advertencias · 0 reglas no evaluadas · 0 parámetros por confirmar": desde el cotejo con el texto literal (revisión 0008) todas las reglas normativas están confirmadas. Si se deja en blanco el diámetro de los hidrantes, el veredicto es **Con observaciones** por esa regla sin evaluar. Los escenarios quedan así:

   | Escenario | Qué verifica | Resultado del ejemplo |
   |---|---|---|
   | Estático | Presión máx. 50 mca, con tolerancias por área (Art. 62) | 46 mca |
   | Hora de máximo consumo | Presión mín. 10 mca, con tolerancias por área (Art. 61); diámetro ≥ 75 mm en zona urbana (Art. 63); velocidad 0,5–3,0 m/s (criterio técnico) | Ejecutado sin hallazgos |
   | Extendida 72 h | Ningún nodo sin servicio; edad del agua ≤ 72 h (criterios técnicos) | Ejecutado sin hallazgos |
   | Incendio | 5 L/s por hidrante y 1 hidrante a la vez con menos de 12 500 hab. (Art. 70); residual ≥ 10 mca (criterio técnico) | Ejecutado, residual mín. ≈ 18,6 mca |
   | Empalme | Caída ≤ 2 mca en usuarios existentes | No aplica (diseño nuevo) |
   | Valores de diseño declarados | Dotación (Art. 43), K1 y K2 (Art. 47 par. 2), pérdidas (Art. 44) | Dentro de los máximos |
   | Capacidad de lavado | La red puede alcanzar 1,8 m/s en cada hidrante (Art. 92A, regla de operación) | Ejecutado, sin puntos sin capacidad |

6. Abrir **Reglas normativas** y mostrar que cada umbral tiene su **tipo de fuente** (normativa con artículo, o criterio técnico u operativo con su justificación), versión y estado. Solo una regla normativa puede rechazar; los criterios solo producen observaciones. Las reglas normativas indican si su cifra ya se cotejó con el texto literal de la norma. Los editan solo los roles admin e ingeniero, y cada cambio sube la versión.
7. Pulsar **Descargar dictamen técnico (PDF)** y recorrerlo:
   - encabezado y datos del proyecto;
   - si las reglas no tienen aval, el recuadro **▲ REGLAS SIN AVAL PROFESIONAL** debajo del veredicto;
   - tabla de reglas aplicadas;
   - resumen por escenario y veredicto;
   - huella SHA-256 y código QR;
   - al final, el recuadro **▲ PENDIENTE DE FIRMA** con el texto de responsabilidad: el dictamen no tiene validez técnica hasta que lo firme el ingeniero (paso 5b).

**Mensaje:** el proyecto se audita **aislado**. Nunca toca la red operativa ni `epanet/modelos/`. Una ampliación se acopla a una copia en memoria solo para simular.

## Paso 5b — Firma del dictamen por el ingeniero y aval de reglas en `/firma` (5 min)

1. En la tarjeta del resultado, el estado del dictamen dice **Pendiente de firma**; pulsar **Ir a firmar** (o **Firma** en la barra).
2. Mostrar el texto que la plataforma presenta siempre: *"Los cálculos los realiza Aquality con base en el modelo cargado y las reglas configuradas. La responsabilidad técnica del dictamen corresponde al ingeniero que lo firma con su matrícula profesional."*
3. **Perfil profesional:** estado **Validado** por el administrador, matrícula, vencimiento del certificado (aviso si vence en menos de 30 días) y la finalidad del tratamiento de los datos (Ley 1581). Un perfil sin validar o con el certificado vencido no puede firmar.
4. **Aval del conjunto de reglas** (opcional en vivo): marcar la declaración, escribir la contraseña y **Avalar versión R-…**. Explicar que el aval es de una versión: si alguien cambia una regla, la versión cambia y los dictámenes nuevos vuelven a decir "reglas sin aval profesional". El panel **Reglas normativas** de `/auditoria` muestra el aval.
5. **Firmar:** en el documento pendiente, descargar el PDF para revisarlo, marcar la **declaración de responsabilidad**, escribir la contraseña (reautenticación; una contraseña equivocada no firma, y tras 5 intentos se bloquea 15 min) y **Firmar documento**. El estado pasa a **Firmado** con la huella de la firma.
6. Descargar el PDF firmado: bloque con nombre, profesión, matrícula, firma escaneada, fecha y hora, versión de las reglas y su aval, huella SHA-256 de la firma y **QR**. Escanear el QR: la verificación pública muestra **quién firmó y con qué matrícula**.
7. **Inmutable:** un documento firmado no se edita. Para corregirlo, **Anular y reemplazar** con motivo: el anulado queda en el historial (su QR dice que fue anulado y por cuál se reemplazó) y el reemplazo nace pendiente de firma. Todo queda en la bitácora de accesos.

**Mensaje:** la plataforma calcula; la responsabilidad técnica es del ingeniero que firma con su matrícula. La firma es electrónica (Ley 527 de 1999, Decreto 2364 de 2012); la firma digital con certificado de una entidad acreditada por el ONAC está prevista sin cambiar el flujo.

## Paso 6 — Reporte regulatorio en `/reportes` (4 min)

1. Hacer clic en **Reportes** en la barra superior.
2. Elegir la red hidráulica y pulsar **Generar reporte de los últimos 7 días**. La tarea corre en Celery y el historial se actualiza solo.
3. Mostrar la tarjeta del reporte:
   - IANC y cloro residual con su número de registros;
   - si no hubo balance o calidad en el periodo, aparece **"Sin datos en el periodo"**, nunca un 0 %;
   - estado **Bloqueado (inmutable)** y su SHA-256;
   - estado de firma **Pendiente de firma**: se firma en `/firma` igual que el dictamen (paso 5b); el bloque "Elaboró / Revisó" del PDF es ahora el bloque de firma.
4. Descargar el PDF: la descarga se verifica contra la huella registrada. Si el archivo se hubiera alterado en el servidor, no se entrega.

## Paso 7 — Proyecto rechazado y verificación del dictamen (4 min)

1. Nuevo proyecto con `proyecto_rechazado_epsg9377.inp` (2 900 hab., zona urbana, residencial unifamiliar) → auditar.
2. Resultado esperado: **Rechazado**, por un incumplimiento normativo y con observaciones:
   - **T4** (■ incumple, normativa): diámetro 50 mm, menor que el mínimo de 75 mm en zona urbana (Art. 63);
   - **J4** (▲ observación, criterio técnico): con 5 L/s de incendio, la presión residual es negativa (< 10 mca). Desde F27 no rechaza: la norma no fija la presión residual en incendio.
3. En el mapa de hallazgos, filtrar por **■ Incumple** y hacer clic en el hallazgo: el mapa vuela al elemento y muestra el artículo.
4. Escanear el QR del dictamen con un celular: abre la verificación pública de la huella, que muestra proyecto, veredicto, fecha, SHA-256 del PDF y el **estado de firma**. Así cualquier tercero confirma que el documento no fue alterado. En un dictamen firmado (paso 5b) el QR muestra además quién firmó y con qué matrícula.

## Paso 8 — Prueba de honestidad: motor caído (3 min)

1. Detener la API (`docker compose stop app`) y recargar cualquier vista.
2. La plataforma muestra "No fue posible verificar la sesión · Sin conexión con el motor" y **no presenta ningún dato**: ni cifras de ejemplo ni gráficos de relleno.
3. Volver a levantar la API y recargar.

**Cierre:** resumir los tres compromisos de la plataforma:
- **dato real o "sin datos"**;
- **decisión humana registrada** antes de cambiar el modelo operativo;
- **documentos verificables por su huella**.

---

## Plan de contingencia

| Falla | Qué hacer |
|---|---|
| El mapa base no carga (sin internet) | Seguir con los paneles: el diagnóstico, el veredicto y los PDF no dependen del mapa. Mencionar que el mapa base local está en la hoja de ruta. |
| La auditoría se queda en "Auditando…" | El worker de la cola `auditoria` no está activo: `docker compose up -d aq_celery_auditoria` (en producción, `celery-auditoria`). |
| El reporte no termina | El worker de la cola `general` no está activo: `docker compose up -d aq_celery_general` (en producción, `celery-general`). |
| La lectura de campo queda "Guardada sin comparar" | No hay simulación a esa hora: elegir una hora dentro de la ventana simulada, o explicar el caso como ejemplo de honestidad. |
| Alguien pregunta por un parámetro normativo | Mostrar la pestaña "Reglas normativas": tipo de fuente, valor, artículo, versión, la cita o la justificación y si la cifra ya se cotejó con el texto literal (`docs/normativa/RES_0330_2017_extractos.md`). |
