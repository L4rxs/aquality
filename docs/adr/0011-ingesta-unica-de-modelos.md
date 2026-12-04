# 0011 — Un solo servicio de ingesta de modelos `.inp`, con informe previo y confirmación

**Contexto.** Hasta F10b había dos lecturas distintas de un `.inp`: "Añadir red"
(`routers/redes.py`, con SQL en el router) lo leía como UTF-8 con `errors="ignore"` y
suponía coordenadas WGS84, y la auditoría (`services/auditoria/ingesta.py`) detectaba
solo 4 sistemas de coordenadas. Un modelo en metros MAGNA-SIRGAS quedaba dibujado en
cualquier parte, un archivo en Windows-1252 perdía tildes y eñes, y la red se activaba
sin que nadie revisara lo que se había leído. El nombre de la red nueva podía pisar
el de otra.

**Decisión.**
- **Un solo servicio** (`api.services.ingesta`: `codificacion`, `secciones`, `crs`,
  `lector`, `informe`) para "Añadir red" y para la auditoría. Lo que WNTR no entiende se
  sanea y se **declara** en el informe; nunca se descarta en silencio.
- **Dos pasos con confirmación** (`api.services.redes_alta`, tabla `importaciones_red`):
  1. subir → **informe previo** (codificación, unidades, fórmula, coordenadas,
     elementos, diagnóstico topológico, simulación de prueba de 48 h y lo no soportado),
     sin crear ninguna red ni escribir en `epanet/modelos`;
  2. confirmar con nombre, población (Art. 61), sistema de coordenadas o puntos de
     control y la marca de demostración → la red se crea inactiva y una tarea de Celery
     la importa, la simula y la activa.
- **Coordenadas:** catálogo de los sistemas MAGNA-SIRGAS (Origen Nacional EPSG:9377, los
  orígenes Gauss-Krüger 3114–3118 y sus equivalentes MAGNA-SIRGAS 2018 11114–11118, las
  32 cuadrículas urbanas 6244–6275 y las geográficas 4686 y 20046), WGS84 y UTM 17N–19N
  y 18S–19S, con nombre y área de uso comprobados contra pyproj al cargar el catálogo; detección por plausibilidad con elección del usuario si hay
  ambigüedad; coordenadas locales con dos o más puntos de control (transformación de
  semejanza, Helmert 2D); redes sin coordenadas importables (sin mapa, `nodos.geom` NULL). La red
  operativa se guarda reproyectada a WGS84 (`ST_Transform`); el `.inp` conserva sus
  coordenadas originales y `municipios.crs_origen`/`georreferencia` dicen cómo se llevan.
- **Nombres:** el código interno se translitera del nombre (`Cereté` → `cerete`); si choca
  con otra red recibe un sufijo único (`_2`). Reemplazar una red existente exige elegirla
  y escribir su nombre exacto; el modelo anterior queda en `backups/`.
- **Fidelidad:** se respetan los pasos de tiempo del modelo (no se fuerza 1 h), controles,
  reglas, curvas, válvulas de todos los tipos, emisores, calidad, unidades y las tres
  fórmulas (con demanda dependiente de la presión si el modelo la pide). La simulación de
  prueba usa la ventana completa del modelo hasta 48 h y un alto de EPANET (`HALT`,
  `UNBALANCED STOP`) se informa en español como "no apto para simular".
- **Escala:** sin límites fijos de nodos en el frontend; `/red/nodos` y `/red/tuberias`
  paginan por cursor (`despues_de`, `siguiente`, hasta 10 000 por página); el mapa de la
  red sigue en teselas de Martin.
- **Corpus en CI:** casos sintéticos versionados (`tests/corpus/sinteticos`) y redes
  públicas descargadas en CI según `tests/corpus/manifiesto.json` (licencia y sha256 de
  cada una); las que no tienen licencia verificada no se versionan.
- `municipios.es_demostracion`: la interfaz (barra superior y "Añadir red") y los PDF
  (visitas y reportes) rotulan las redes de demostración.

**Consecuencias.** Un `.inp` se lee igual en los dos flujos y ninguna red se activa sin
la revisión del usuario. Lo que la plataforma no soporta queda escrito en el informe
previo. El alta pasó a ser asíncrona en dos llamadas (`POST /redes/importaciones` →
`POST /redes/importaciones/{id}/confirmar`); el endpoint anterior de una sola llamada ya
no existe. Revisión de Alembic `0003_importacion_universal` (columnas nuevas con valor
por defecto; sin cambios de configuración de despliegue). Medición en el registro de F25
del plan.
