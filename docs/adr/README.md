# Decisiones de arquitectura (ADR)

Registro corto de las decisiones importantes. Cada ADR dice el contexto, la decisión y
sus consecuencias. Una decisión nueva agrega un archivo `NNNN-titulo.md`; una que cambia
otra la marca como "Reemplazada por".

| ADR | Decisión | Estado |
|---|---|---|
| [0001](0001-celery-colas-separadas.md) | Celery + Redis con colas separadas y tareas rastreadas | Aceptada (F3) |
| [0002](0002-alembic.md) | Alembic como único camino del esquema | Aceptada (F9) |
| [0003](0003-sin-wasm-ni-pwa.md) | Cálculo hidráulico solo en el backend; sin WASM ni modo sin conexión | Aceptada (F4) |
| [0004](0004-martin-teselas.md) | Martin para teselas MVT detrás de la sesión | Reemplazada por [0019](0019-teselas-por-la-api.md) |
| [0005](0005-red-en-vez-de-municipio.md) | `red` en vez de `municipio` en el dominio | Aceptada; aplicada en F13 |
| [0006](0006-dos-modos-de-despliegue.md) | Dos modos de despliegue con el mismo código | Aceptada |
| [0007](0007-errores-rfc9457.md) | Errores de la API en formato RFC 9457 | Aceptada (F10a) |
| [0008](0008-volumenes-produccion-aquality.md) | Volúmenes de producción con el prefijo `aquality_` (no se migran a `aq_`) | Aceptada (F10a, decisión del usuario) |
| [0009](0009-routers-delgados-y-servicios.md) | Routers delgados; lógica de negocio en `services/` con `ErrorDeDominio` | Aceptada (F10a) |
| [0010](0010-capa-de-datos-psycopg3.md) | Capa de datos única: SQLAlchemy 2 + psycopg 3, `sesion_de_tarea` y `COPY` binario | Aceptada (F10b) |
| [0011](0011-ingesta-unica-de-modelos.md) | Un solo servicio de ingesta de `.inp`, con informe previo y confirmación antes de activar la red | Aceptada (F25) |
| [0012](0012-versiones-de-la-plataforma.md) | Versiones de la plataforma (Python 3.14, PostgreSQL 18 + PostGIS 3.6, Node 24, Valkey/Redis) y servicios gestionados equivalentes en AWS y Azure | Aceptada (F26) |
| [0013](0013-particionado-mensual-y-simulacion-incremental.md) | Particionado mensual nativo de PostgreSQL (sin extensiones) y simulación horaria incremental | Aceptada (F8) |
| [0014](0014-firma-electronica-y-preparacion-pades.md) | Firma electrónica del dictamen, aval de reglas e interfaz PAdES preparada | Aceptada (F27) |
| [0015](0015-almacen-de-objetos-y-repositorio-de-modelos.md) | Almacén de objetos propio (SeaweedFS), interfaz `AlmacenObjetos` (S3/Azure) y repositorio de modelos con promoción atómica | Aceptada (F11) |
| [0016](0016-organizaciones-y-rls.md) | Organizaciones y aislamiento con Row-Level Security de PostgreSQL (API, Celery, Martin y almacén) | Aceptada (F13) |
| [0017](0017-impacto-incremental-sobre-usuarios-existentes.md) | Art. 61 en el proyecto (hora de máxima demanda, área) e impacto incremental sobre usuarios existentes, con excepción justificada (criterio técnico del ingeniero civil revisor) | Aceptada (F24c) |
| [0018](0018-codigo-y-esquema-en-ingles.md) | El código nuevo se escribe en inglés, con glosario y comprobación automática; lo anterior se traduce una sola vez | Aceptada (HorizonF1) |
| [0019](0019-teselas-por-la-api.md) | Las teselas del mapa las sirve la API, con autorización y RLS; Martin sale | Aceptada (HorizonF9, `E0b`) |
| [0020](0020-usuario-de-la-aplicacion.md) | La aplicación entra a la base con su propio usuario, no con el dueño | Aceptada (`E0c2`) |
| [0021](0021-arquitectura-modelo-y-privacidad.md) | Dónde corre el modelo de IA local, cuándo se acepta uno, nube apagada y trato de los datos personales | **Propuesta** (HorizonF21, `E3p`); falta la aprobación del dueño |
| [0022](0022-servidor-mcp-interno.md) | Servidor MCP interno (`/mcp/`) montado en la API, sin estado, con cuentas de servicio, RLS por hilo y tasa en Valkey | Aceptada (HorizonF18, `E2b`) |
