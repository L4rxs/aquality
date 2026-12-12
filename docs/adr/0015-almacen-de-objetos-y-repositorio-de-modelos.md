# 0015 — Almacén de objetos propio (SeaweedFS), interfaz `AlmacenObjetos` y repositorio de modelos

**Contexto.** Hasta F27 los modelos `.inp` (`epanet/modelos/<red>/red_activa.inp`), los
candidatos de calibración, los dictámenes, los PDF firmados, los reportes y los perfiles
profesionales vivían en volúmenes de Docker compartidos por la API y todos los workers. Eso
impide repartir los workers en varios servidores (F20) y llevar la plataforma a AWS o Azure
(F21), y la promoción de un modelo era reescribir un archivo en el disco. F11 pide un
repositorio de modelos versionado con promoción atómica y un almacén de objetos que sirva en
los tres destinos (servidor propio, AWS, Azure) sin cambiar código. Los documentos
**firmados** de F27 deben seguir siendo inmutables también en el almacenamiento.

La imagen `minio/minio` ya no se publica en Docker Hub, así que el servidor S3 propio
necesita otra fuente.

**Decisión.**

- **Interfaz propia `AlmacenObjetos`** (`api.services.almacen`): `guardar`, `leer`,
  `existe`, `borrar`, `listar`, `es_inmutable`, `preparar`. Implementaciones:
  - `s3` (boto3): SeaweedFS propio y Amazon S3. Cambian solo `ALMACEN_S3_ENDPOINT` (vacío
    en AWS) y las credenciales.
  - `azure` (`azure-storage-blob`, con `azure-identity` para la identidad administrada).
  - `local`: solo desarrollo y pruebas; el `init` lo rechaza en producción.

  Se elige con `ALMACEN_TIPO` sin tocar código. No se usa una capa genérica de terceros
  (fsspec o similares): cada proveedor maneja la inmutabilidad a su manera, y esa diferencia
  es justo la que hay que controlar.
- **Inmutabilidad de los firmados.**
  - S3: Object Lock en modo **COMPLIANCE** con fecha de retención (`ALMACEN_RETENCION_DIAS`,
    3 650 por defecto). El bucket se crea con Object Lock, y `preparar()` falla si el bloqueo
    es obligatorio y el bucket no lo tiene.
  - Azure: política de inmutabilidad **bloqueada** (`Locked`). Exige que el contenedor tenga
    habilitada la inmutabilidad por versión; si no, `preparar()` falla y lo explica.
  - Si el proveedor no aplica el bloqueo, el objeto se borra y se informa: el almacén **falla
    cerrado**.
  - Un objeto inmutable solo acepta el mismo contenido, aunque S3 permitiría escribir una
    versión nueva encima.
  - `ALMACEN_BLOQUEO=desactivado` existe solo para emuladores.
- **Servidor S3 propio: SeaweedFS 4.56**, imagen oficial `chrislusf/seaweedfs` de Docker Hub
  (Apache-2.0, publicada por el autor del proyecto). Está fijada por el digest
  multiarquitectura `sha256:01e431db4f26c46be5c9a038e52931e7a067066b4d1fa3cbf08f720481f8466d`,
  comprobado contra la API de Docker Hub el 5-dic-2026.

  Probado aquí:
  - Object Lock en COMPLIANCE: el servidor **rechaza** borrar la versión bloqueada y acortar
    su retención (`AccessDenied`). Escribir encima crea otra versión y conserva la original.
  - Rechaza credenciales incorrectas.

  Las credenciales se definen en el entorno (`ALMACEN_S3_ACCESS_KEY/SECRET_KEY`); sin ellas el
  servicio no arranca, para no quedar abierto.

  Con los valores por defecto SeaweedFS crea como mucho 8 volúmenes de 30 GB y cada colección
  (bucket) reserva 7: el almacén se llenaría sin aprovechar el disco. El compose usa volúmenes
  de 1 GB y tantos como quepan en el disco (`-master.volumeSizeLimitMB=1024 -volume.max=0`).

  Alternativas descartadas:
  - `minio/minio`: ya no se publica la imagen.
  - Compilar MinIO desde el código fuente: es una cadena de suministro propia que habría que
    mantener.
  - Imágenes de MinIO publicadas por terceros: no son una fuente confiable.
  - Garage: no implementa Object Lock.
- **Repositorio de modelos** (`ModelStore`, revisión 0012):
  - Cada versión es una fila de `modelos_version`: número dentro de la red (1, 2, 3…), SHA-256,
    versión padre, origen, quién la aprobó, calibración, métricas y fecha. Un disparador impide
    modificarla. Los `red_activa.inp` anteriores a F11 quedan como la versión 1 de su red.
  - El archivo es un objeto **direccionado por contenido** (`modelos/<sha256>.inp`,
    inmutable). La versión activa es `municipios.modelo_version_id`.
  - **Promover** es una transacción:
    1. bloquear la fila de la red (`FOR UPDATE`);
    2. comparar que la versión activa sigue siendo la base esperada;
    3. insertar la versión nueva;
    4. mover el puntero.

    El archivo ya está completo en el almacén antes de que el puntero cambie. De dos
    promociones concurrentes desde la misma base, la segunda falla con 409.
  - Los workers leen la versión activa desde una caché local verificada por SHA-256: no
    necesitan ningún volumen compartido.
- **Referencias.** Las columnas que guardaban rutas guardan ahora `obj:<clave>`. Las filas
  anteriores a F11 conservan su ruta, porque las filas firmadas no se pueden reescribir
  (disparador de F27). Esa ruta se traduce a una clave con la misma ruta relativa dentro de su
  volumen, y la migración del `init` sube los volúmenes a esas claves: los PDF ya generados
  siguen verificando con su SHA-256, y los firmados quedan bloqueados.
- **Identificadores visibles no secuenciales** (`AUD-…`, `REP-…`) en el PDF, el nombre del
  archivo y la descarga. La restauración registra `restaurado_desde` y avanza las secuencias.

**Azure y Azurite.** El emulador Azurite no implementa las políticas de inmutabilidad. Con
él se prueba todo lo demás (con `ALMACEN_BLOQUEO=desactivado`) y que, con el bloqueo
obligatorio, el almacén falla cerrado. **La inmutabilidad real en Azure queda sin verificar**
hasta probar con una cuenta de Azure (F21).

**Consecuencias.**

- Los workers no montan volúmenes de modelos ni de documentos, y pueden correr en servidores
  distintos.
- El respaldo de F7 incluye el almacén (con el índice de SHA-256 y del bloqueo), y la
  restauración lo repone respetando el bloqueo.
- Un objeto bloqueado no se puede borrar antes de que venza su retención, ni siquiera en una
  restauración: es lo que se busca. Por eso la retención por defecto es larga y se ajusta por
  instalación.
- Los volúmenes anteriores a F11 siguen montados solo en el `init` (con escritura) y en la
  API (en solo lectura) durante la transición.

**Separación por organización (F13, ADR 0016).** Los objetos nuevos se guardan bajo
`org/<id>/…` (modelos: `org/<id>/modelos/<sha256>.inp`). Las claves anteriores a F13 no se
mueven y pertenecen a la organización inicial. `documentos.comprobar_acceso` responde "no
existe" a cualquier otra organización, y el `ModelStore` lee primero la clave de la organización
de la red y después la anterior a F13.
