# E0c · Claves para otros sistemas, reportes de Grafana y página pública

Fecha: 27 de diciembre de 2026. Rama `HorizonF10`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9, Grafana 12.4.16, Caddy 2.11, Node 24. Datos de prueba.

- **Claves `aqs_`:** una por sistema y organización, creadas por un `admin`. Hoy solo sirven para enviar telemetría.
- **Grafana:** seis vistas de reportes y un rol propio, `grafana_bi`, que solo lee.
- **Página pública:** solo dice lo que el producto hace hoy.
- **Usuario de la aplicación:** solo el diseño, en el [ADR 0020](../adr/0020-usuario-de-la-aplicacion.md). Se programa en `E0c2`.

Cómo actualizar: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 9. Migraciones `0024_service_accounts` y `0025_bi_views`.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (188 archivos), `guardrails.py` | Sin errores |
| Pruebas del servidor, con un worker real | 1.618 correctas y 1 omitida (antes de E0c: 1.528 y la misma omitida) |
| `npm run lint`, `npm run build`, Vitest | Sin errores; 187 de 187 |
| Pruebas en navegador, `e2e/contenedor.sh --trace off`, dos veces seguidas sobre la misma base | Pendiente: corriendo al escribir esta versión |
| Página pública: lint y build | Sin errores |
| Compose de producción: instalación nueva, actualización, respaldo, restauración en sitio y vuelta atrás | Correcto |
| Secretos en los cambios (`gitleaks` 8.30.1) | Ninguno |
| `red_activa.inp`, `sql/legacy/` y `0001_esquema_base.sql` | Sin cambios |

**La prueba omitida** es `test_voided_opinion_is_not_a_reason` (`tests/test_f12_visits.py`): necesita un perfil profesional en la base de prueba y no hay ninguno. Se omitía igual antes de E0c.

## Migraciones

- Ida, vuelta hasta `0014_gestion_usuarios` e ida otra vez, sobre una base con las redes de ejemplo simuladas (12.538 filas). Las dos migraciones de E0c no pierden ninguna fila de las tablas anteriores.
- En la vuelta hasta `0014`, `pipe_flows` pasa de 100 a 0 filas. No es de E0c: esa tabla nace en una migración posterior a `0014` y su `downgrade` la borra.
- `compare_schemas`: el esquema es idéntico por los dos caminos.

## Aislamiento y claves, con dos organizaciones

| Situación | Resultado |
| --- | --- |
| Clave de la organización A con una red de B | No escribe nada en B |
| El `admin` de A busca o revoca una cuenta de B | No la ve; 404 |
| Clave falsa, vencida, revocada o de una organización inactiva | 401 |
| Clave sin el alcance de telemetría | 403, sin contar para el bloqueo de la IP |
| Veinte claves rechazadas desde una IP | 429 |
| Clave válida en **cada** ruta protegida distinta de la ingesta | 401 |
| `aquality_rls` lee una vista de reportes | Permiso denegado |
| Usuarios `admin` e `ingeniero` en la ingesta | Igual que antes |

La clave no aparece en los registros de ningún servicio del compose, en las respuestas posteriores ni en un volcado completo de la base.

## Grafana, con el Compose de producción

| `grafana_bi` | Resultado |
| --- | --- |
| Las 20 consultas de los 5 tableros | Sin errores: 16 con datos y 4 vacías, que muestran "Sin datos" (no hay facturación, balance ni cloro evaluado) |
| Leer `users`, `service_accounts` o `access_logs` | `permission denied` |
| `CREATE TABLE`, `UPDATE` | Rechazados: solo lectura |
| `pg_sleep(9)` | Cortada a los 5 s |

**Dos fallas que solo se vieron con el sistema completo:**

1. **Los tableros llevaban sin funcionar en el navegador desde el paso a Grafana 12.** Esa versión exige la base en `jsonData.database`; sin ella todos los paneles daban error, aunque la API de Grafana sí respondía. Corregido en las tres fuentes.
2. **La primera versión de E0c impedía que Grafana arrancara al actualizar**, porque cambiaba el identificador de una fuente existente. Se fijó el que ya estaba instalado. Una prueba cuida ambas cosas.

## El mapa podía quedar vacío

La segunda corrida en navegador falló en la leyenda del mapa (19c). No era la prueba: el mapa no terminaba de abrir. MapLibre avisa que cargó al dibujar un cuadro, y una tesela que falla no pide dibujar. Mientras no se conoce la organización, las teselas se piden con `org=0` y la API las niega; si todas fallaban después del último cuadro, el aviso no llegaba nunca y la persona veía el mapa sin red.

Es anterior a E0c. Repitiendo solo esa prueba, el mapa quedó vacío en 12 de 22 intentos; con el arreglo, en ninguno de 25.

## Actualización y vuelta atrás, con el Compose de producción

1. Se instaló la versión anterior (`Horizon`, PR #32), se corrió el humo y se dejó un reporte en espera.
2. **Sin `GRAFANA_BI_PASSWORD`:** se detiene, dice qué agregar y dónde leerlo, y no toca los contenedores.
3. **Con la contraseña:** ninguna fila perdida, el reporte en espera se generó y la sesión abierta siguió sirviendo.
4. Respaldo cifrado, revocación de una clave y restauración en sitio: los documentos coincidieron con su SHA-256. La clave revocada después del respaldo volvió a servir, como avisa la guía de respaldo.
5. **Vuelta atrás** según la sección 9.5: solo se perdieron las cuentas de servicio.
6. Instalación nueva desde cero: humo correcto, incluidos el bloqueo 429 y la comprobación nueva del rol de Grafana.

## Diferencias con la instalación real

- La imagen de la API se construyó con una base equivalente, porque los servidores de Debian no están permitidos en este entorno. El CI construye la normal.
- No se probó el perfil de IA (`--profile ml`), ni PostgreSQL administrado (RDS o Azure).
- No se envió telemetría desde un SCADA real.

## Lo que queda

- La API sigue entrando a la base con el dueño: `E0c2`.
- `scripts/rotate-secrets.sh` cambia `POSTGRES_PASSWORD` en el `.env`, pero no dentro de PostgreSQL. Es anterior a E0c y va en `E0c2`.
- La página pública no tiene correo de contacto: falta uno real (`VITE_CONTACT_EMAIL`). Sigue cargando las fuentes de Google.
