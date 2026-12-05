# 0014 — Firma electrónica del dictamen, aval de reglas y preparación para PAdES

**Contexto.** F27 exige que el dictamen de auditoría y el reporte regulatorio semanal los
firme un ingeniero con matrícula profesional vigente (COPNIA), y que el conjunto de reglas
con que se calcula el dictamen tenga aval profesional. La Ley 527 de 1999 y el Decreto 2364
de 2012 reconocen la **firma electrónica** cuando es confiable y apropiada para el fin; la
**firma digital** (art. 28 de la Ley 527) exige además un certificado de una entidad de
certificación acreditada por el ONAC, lo que implica contrato, costo por firma y custodia de
credenciales del firmante: no es viable para el piloto.

**Decisión.**

- **Firma electrónica** propia: perfil profesional validado por un admin (matrícula,
  certificado de vigencia, firma escaneada; sin autovalidación), estado "pendiente de
  firma", reautenticación con contraseña (bloqueo tras 5 fallos en 15 min), declaración de
  responsabilidad aceptada, huella SHA-256 que incluye contenido, firmante, declaración,
  versión de reglas y su aval y la fecha, QR de verificación pública e **inmutabilidad en
  la base** (disparador `documentos_firmados_inmutable`): solo se pasa de firmado a anulado,
  con motivo, y el reemplazo nace pendiente. Todo va a la bitácora sin datos personales.
- **Aval del conjunto de reglas** (`avales_reglas`, inmutable): la versión es la huella de
  código, versión, valores, estado y tipo de fuente de cada regla de auditoría. Cambiar una
  regla cambia la versión y el aval no se arrastra; sin aval el dictamen dice
  "REGLAS SIN AVAL PROFESIONAL" al inicio y en el bloque de firma.
- **PAdES preparado, no implementado**: `api.services.firma_digital` define el protocolo
  `ProveedorFirmaDigital.firmar_pdf(ruta, firmante, razon)` (PAdES-B-LT con sello de
  tiempo), el registro `PROVEEDORES` y la variable `FIRMA_DIGITAL_PROVEEDOR`. Vacía o
  `ninguno` (por defecto) firma electrónicamente; un nombre sin proveedor registrado
  rechaza la firma (503) antes de dibujar, para no degradar en silencio. La columna
  `documentos_firmados.firma_tipo` ya admite `digital_pades`.

**Consecuencias.** El piloto firma sin terceros. Pasar a firma digital es añadir un
conector de la entidad acreditada que cumpla el protocolo y registrarlo, sin migraciones.
La firma electrónica depende de la custodia de la contraseña del ingeniero y del control de
acceso de la instalación; el admin no puede firmar por otro (la firma exige el perfil
validado del propio usuario y su contraseña).
