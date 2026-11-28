# 0006 — Dos modos de despliegue con el mismo código

**Contexto.** Los primeros clientes (operadores y alcaldías) pueden exigir servidores
propios; otros preferirán una nube con varias alcaldías.

**Decisión.** El mismo código y las mismas imágenes se instalan en servidores del
operador (F20) y en una nube pública, AWS o Azure, una sola, elegida según el primer
contrato (F21). Contenedores sin estado, configuración por variables de entorno, el
frontend lee su configuración en ejecución (`/config.json`) y el almacenamiento de
objetos irá detrás de una interfaz propia con implementaciones S3 y Azure Blob (F11).

**Consecuencias.** Nada atado a un proveedor de nube; el compose de producción es la
referencia de ambos modos.
