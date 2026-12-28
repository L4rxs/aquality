# Lista de verificación antes de hablar de piloto (`R-COMP-01`)

**Estado a 28 de diciembre de 2026: compuerta cerrada.** No hay operador. El ensayo con redes de demostración adelantó trabajo técnico, pero no cumple ni reemplaza ninguna de estas condiciones.

Mientras falte una sola casilla, no se activan las funciones de las etapas siguientes en la red de un operador y no se habla de piloto en ninguna comunicación.

## A. Condiciones que cierran la compuerta

| ✓ | Condición | Con qué se demuestra | Quién | Qué adelantó el ensayo |
|---|---|---|---|---|
| ☐ | 1. El servidor responde por HTTPS con su dominio | `BASE_URL=https://<dominio> scripts/humo_produccion.sh` sin errores | Usuario y operador | La misma prueba pasó en una máquina desechable con certificado interno |
| ☐ | 2. Una cuenta real por cada rol que se use y 0 cuentas de demostración | Listado de cuentas por rol en el informe | Administración | Guía para reemplazar la cuenta inicial |
| ☐ | 3. Todas las reglas activas avaladas, incluida `R-67d1dbf676d2` | Listado de avales vigentes frente a reglas activas | Ingeniero con matrícula | Nada: exige una firma profesional real |
| ☐ | 4. Red del operador calibrada, aprobada con contraseña y con su error medido | Informe de calibración | Ingeniero | El recorrido completo, con lecturas de prueba |
| ☐ | 5. Convenio de datos firmado | Documento archivado **fuera del repositorio** | Usuario, operador y abogado | Un borrador sin validez |
| ☐ | 6. Pruebas automáticas en verde | Resultado de la integración continua | Aquality | Se repiten en cada entrega |
| ☑ | 7. Token de GitHub retirado | Constancia `G-E0-24` | — | Cerrado antes del ensayo |
| ☐ | 8. Página pública sin afirmaciones no medidas | Revisión del usuario | Usuario | Las reglas automáticas pasan; falta la revisión de una persona |
| ☐ | 9. El operador acepta por escrito | Acta firmada, **fuera del repositorio** | Operador | Nada |
| ☐ | 10. El usuario aprueba pasar la compuerta | Mensaje o PR aprobado | Usuario | Nada |

## B. Controles que deben estar cerrados (`R-EST-03`)

El código de estos controles está entregado. La casilla se marca cuando se comprueben **en el servidor del operador**.

| ✓ | Control | Cómo se comprueba |
|---|---|---|
| ☐ | `.01` Aprobar un modelo pide contraseña | Intentar con una contraseña equivocada: debe rechazarlo |
| ☐ | `.02` Aprobar una orden pide contraseña y no dice que se ejecutó | Aprobar una orden de prueba y leer su estado |
| ☐ | `.03` El registro de accesos no se puede modificar | Verificación de la cadena del registro |
| ☐ | `.04` El mapa respeta la organización de cada usuario | Prueba de humo: una tesela ajena responde 403 |
| ☑ | `.05` Token en el historial | Cerrado (`G-E0-24`) |
| ☐ | `.06` Los programas externos usan cuentas de servicio | Listado de cuentas de servicio |
| ☐ | `.07` Las consultas lentas se cortan | Prueba de humo |

`.08` y `.09` pueden quedar abiertos.

## C. Otras comprobaciones en el servidor del operador

- [ ] Un teléfono con datos móviles lee el QR de un dictamen firmado y abre la verificación.
- [ ] Un teléfono lee el QR de un plan de visita.
- [ ] Un respaldo se restaura en otra máquina con los mismos conteos y huellas (`scripts/prueba_restauracion.sh`).
- [ ] La clave que abre los respaldos está guardada en dos lugares fuera del servidor.
- [ ] Línea base repetida en ese servidor y con esa red: cierre, banda de confianza, auditoría, memoria, mapa con varios usuarios, respaldo y restauración.
- [ ] Verificación pendiente en el PC del usuario (`G-E0-29`).
