# Ensayo de puesta en marcha sin operador (`E0e`)

Fecha: 28 de diciembre de 2026. Rama `HorizonF12`, creada desde `Horizon` (`0dd482e5`, PR #35).

**Esto es un ensayo con redes de demostración. No es un piloto y no cumple `R-COMP-01`.** Ninguna cifra de este informe habla de precisión hidráulica: son tiempos, memoria y conteos del programa.

## 1. Resumen

| Punto | Resultado |
|---|---|
| Instalación desde cero siguiendo la guía | Funciona, después de corregir la guía y los scripts (sección 3) |
| `scripts/humo_produccion.sh` en la instalación de ensayo | Sin errores |
| Recorrido por rol en la pantalla | Completo, hasta un dictamen **pendiente de firma** |
| Lo que cada rol no debe poder hacer | 313 de 313 intentos rechazados, sobre las 137 rutas de la API |
| Respaldo y restauración en una instalación vacía | 110 tablas comparadas por conteo y huella; diferencias explicadas en la sección 5 |
| Pruebas automáticas | Sección 7 |
| Paquete para el operador | [`docs/piloto/`](../../piloto/README.md), pendiente de revisión del usuario y de un abogado |

## 2. Equipo y redes

- **Equipo:** máquina virtual de nube desechable. 4 procesadores virtuales Intel Xeon a 2,10 GHz, 16 GB de memoria, sin memoria de intercambio, Linux 6.18, Docker 29.10.2 y Compose 5.8.1. Todos los servicios en la misma máquina.
- **Dirección:** `https://aquality.internal`, con certificado interno. Sin dominio ni Internet hacia la máquina.
- **Redes:**
  - *Cereté ensayo*: `epanet/modelos/cerete/red_activa.inp`, reimportada con el importador actual. 1.585 nudos y 7 tanques o embalses: 1.592 nodos.
  - *Red sintética 5.000*: 4.806 nodos, hecha con `scripts/generate_large_network.py`.
  - *Red de ejemplo*: 1.109 nodos, también sintética. Solo para las capturas de la página pública.

Las tres tienen el rótulo «Red de demostración».

## 3. Instalación desde cero

Con las imágenes ya construidas y los volúmenes vacíos, `docker compose up -d` tardó 30,5 s hasta quedar todo sano.

| Qué pasaba con la guía | Qué se hizo |
|---|---|
| Al clonar sin indicar la rama se instalaba `main`, 91 commits atrás | La guía pide la versión entregada |
| Se aceptaban las claves de ejemplo del `.env`, y se podía entrar con la contraseña de administrador publicada en el repositorio | El arranque las rechaza en 1,4 s y dice cuáles son |
| Una clave faltante hacía esperar 60 s con un mensaje confuso | Mensaje directo |
| No decía requisitos, puertos, dirección pública, primer ingreso, roles, respaldos ni qué hacer si algo falla | Guía nueva: [`GUIA_INSTALACION.md`](../../operacion/GUIA_INSTALACION.md) |
| `.env.example` decía versión 9.0.0 | Corregido |
| Solo una de las cuatro redes que vienen instaladas tenía el rótulo de demostración | Las cuatro lo tienen |

## 4. Recorrido por rol

Todo se hizo en la pantalla, con una cuenta por rol. Las lecturas y la facturación son inventadas para la prueba y están marcadas así.

| Paso | Rol | Resultado |
|---|---|---|
| Importar | Ingeniería | 1.585 nudos en 4,9 s ([captura](capturas/01-importar.webp)) |
| Simular un cierre | Operación | Cierre de una troncal: 1.078 nodos sin servicio ([captura](capturas/02-cierre.webp)) |
| Crear un escenario | Ingeniería | 4,75 s ([captura](capturas/03-escenario.webp)) |
| Preparar una visita | Ingeniería | 15 puntos, PDF y enlace público con rótulo ([captura](capturas/04-visita.webp)) |
| Registrar mediciones de prueba | Operación, teléfono simulado | 6 lecturas con la nota «Dato de prueba» ([captura](capturas/05-medicion-telefono.webp)) |
| Calibrar | Ingeniería | 250 facturas inventadas, 2,6 s. El resultado no dice nada de precisión |
| Aprobar con contraseña | Ingeniería | Contraseña errada: [rechazada](capturas/06-aprobar-clave-errada.webp). Correcta: [aprobada](capturas/07-calibracion-aprobada.webp) |
| Auditar una ampliación | Ingeniería | Rechazada: 113 incumplimientos, 1.295 advertencias y 5 reglas sin evaluar ([captura](capturas/08-auditoria.webp)) |
| Generar un dictamen | Ingeniería | Queda «pendiente de firma». Sin perfil profesional, firmar responde 403 ([captura](capturas/09-firma-sin-perfil.webp)) |
| Contingencia | Operación | Falla de una bomba, simulada |
| Reporte semanal | Gerencia | Con rótulo, «Sin datos» donde falta y pendiente de firma ([captura](capturas/10-gerencia-informes.webp)) |

**Lo que no se debe poder hacer.** Se probaron las 137 rutas de la API: 130 intentos sin sesión, 18 con ingeniería, 73 con gerencia y 92 con operación. Los 313 fueron rechazados.

Las capturas no tienen mapa de fondo, nombres de personas ni claves.

## 5. Respaldo y restauración

| Medida | Resultado |
|---|---|
| Respaldo cifrado completo | 7,6 s; 6,2 MB |
| Restauración en otra instalación vacía, con arranque y verificación | 38 s |
| Archivos del almacén | 18 con la misma huella; los firmados siguen protegidos contra borrado. Hay uno más, una marca interna sin datos que el arranque reescribe |
| Dictámenes consultados en su verificación pública | 2 de 2, con la misma huella |
| Prueba de humo en la instalación restaurada | Sin errores |
| Tablas comparadas por conteo y huella | 110 |

No todas las tablas quedaron iguales. Difieren el registro de accesos (dos tablas) y la de usuarios, por el ingreso de la propia prueba, y el balance hídrico, porque una tarea programada escribió a las 14:10 y el respaldo es de las 14:07. Las demás son idénticas.

La segunda instalación estaba en la **misma máquina**, separada y vacía. Restaurar en otro servidor físico sigue pendiente.

## 6. Línea base técnica

Tiempos vistos por quien usa la API. Mediana, y entre paréntesis el mínimo y el máximo. Son pocas repeticiones: sirven como referencia para comparar, no como garantía.

| Operación | Red | Tiempo | Repeticiones |
|---|---|---|---|
| Cierre en frío (sin simulación guardada) | 1.592 nodos | 0,69 s (0,65–1,14) | 3 |
| Cierre con la simulación guardada | 1.592 nodos | 0,56 s (0,54–0,80) | 6 |
| Cierre en frío | 4.806 nodos | 2,57 s (2,43–2,65) | 3 |
| Cierre con la simulación guardada | 4.806 nodos | 2,02 s (1,77–2,24) | 3 |
| Banda de confianza, 30 simulaciones | 1.592 nodos | 1,34 s (1,33–1,80) | 3 |
| Banda de confianza, 30 simulaciones | 4.806 nodos | 13,2 s (12,3–14,1) | 4 |
| Auditoría de una ampliación | 1.592 nodos | 4,74 s (4,66–5,02) | 3 |
| Informe previo de importación | 4.806 nodos | 2,06 s | 1 |
| Importación completa | 4.806 nodos | 8,53 s | 1 |

«En frío» significa sin la simulación guardada, pero con el programa ya encendido.

**Mapa con varios usuarios** (10 s por fila, dos redes, acercamientos 12 a 15, sin errores):

| Usuarios a la vez | Teselas por segundo | Mediana | 95 % por debajo de |
|---|---|---|---|
| 1 | 59 | 15,8 ms | 27,8 ms |
| 5 | 186 | 25,4 ms | 43,3 ms |
| 10 | 190 | 51 ms | 80,8 ms |
| 20 | 177 | 108 ms | 155 ms |

Los usuarios simulados compartían cuatro cuentas y salían de la misma máquina: no incluye la demora de una red real. La tesela más grande pesó 163 KB.

**Memoria:** 1,9 GB en reposo y 2,8 GB en el momento más alto, sumando todos los servicios.

## 7. Pruebas automáticas

| Prueba | Resultado |
|---|---|
| `pytest tests/`, entrando como `aquality_app_login`, con almacenes S3 y Azure de prueba y el corpus público | 1.828 pruebas, todas en verde al final. La primera corrida dio 1.820 en verde, 6 fallos y 2 omitidas (ver abajo) |
| Vitest | 195 de 195 |
| `ruff`, `mypy`, `scripts/guardrails.py`, ESLint, compilación de la aplicación y de la página pública | Sin errores |
| E2E en un entorno como el del CI, dos corridas seguidas sin reintentos | 51 de 51 en cada una (6,6 y 6,9 min) |
| E2E contra la instalación de ensayo | 47 de 51 (ver abajo) |
| Humo en la instalación de ensayo | Sin errores, incluidas las comprobaciones de Valkey, Grafana y usuario de la base |
| `scripts/prueba_restauracion.sh` contra el respaldo del ensayo | Sin errores, 56 s con el humo incluido |
| Revisión visual: 10 pantallas, escritorio y teléfono, claro y oscuro | 40 vistas sin desbordes ni errores, todas con el rótulo |
| SHA-256 de todos los `red_activa.inp` | Iguales antes y después |

**Los 6 fallos de `pytest`** eran todos el mismo: esta máquina trae `pg_dump` 16 y se niega a respaldar un servidor 18. Con el cliente 18, que es el que instala el CI, los seis archivos completos pasaron: 108 de 108. Las 2 omitidas pedían `gitleaks` y un perfil profesional en la base; también se corrieron y pasaron. La suite se repartió en tres partes, cada una con su propia base, su Valkey y su *worker*.

**Las 4 E2E que no pasan contra el ensayo** necesitan lecturas de sensores inventadas: `flow-zones.spec.ts:17`, `modules.spec.ts:143` y `visual.spec.ts:83` (dos temas). `seed_test_telemetry` se niega a crearlas con `APP_ENV=production`, y así debe ser. Las cuatro pasan en el entorno como el del CI.

Las corridas E2E son anteriores al último ajuste de un texto del centro de operaciones y de un mensaje de prueba. El CI del PR las repite sobre la versión final.

## 8. Defectos corregidos

| Defecto | Efecto | Arreglo |
|---|---|---|
| Un escenario grande tardaba más de 115 s guardando resultados | La pantalla parecía colgada | Se guardan en bloque: 4,75 s |
| Un escenario decía «82.370 nodos críticos» en una red de 1.592 | Cifra falsa: contaba cada hora | Cuenta nodos: 1.078 |
| `prueba_restauracion.sh` fallaba siempre con un dominio real, y le habría pedido un certificado a Let's Encrypt | El simulacro no servía en producción | Usa su propia dirección local |
| `restore.sh` no aceptaba un respaldo guardado en una carpeta local | Había que copiarlo a mano | Acepta `local:/ruta` |
| `aquality_app_login` podía cambiar sus propios ajustes, y quedaban guardados | Podía quitarse el límite de tiempo de las consultas | Se limpian en cada arranque y se repone la contraseña |
| `grafana_bi` tenía el mismo problema | Podía quitarse sus límites | Se limpian y se reponen solo lectura y 5 segundos |
| El rótulo de demostración faltaba en el teléfono, en campo, en el enlace de visita, en el dictamen, en la orden de trabajo y en el aviso de contingencia | Se podía tomar por una red real | Agregado |
| El índice de agua no contabilizada se decía hecho «con registros reales» | Sale de la simulación | El texto lo dice |
| El centro de operaciones decía «el servidor no responde» a quien no tenía permiso | Mensaje falso | Dice que el rol no tiene acceso |
| La línea de tiempo y la barra no cabían en el teléfono | Botones tapados | Versión compacta |
| El informe previo decía que `[TAGS]` «no se usa», pero de ahí salen los sectores | Se contradecía | Dice qué se lee |
| `test_pdf_with_table_sketch_and_qr` fallaba con nombres de nodo largos | Fallo que dependía de la red | Acepta el corte en dos líneas y exige el nombre completo; el CI instala `pdftotext` |

## 9. Lo que queda por resolver

Ninguno se resolvió aquí porque cambia el alcance.

| Defecto o límite | Fase propuesta |
|---|---|
| El balance hídrico y el IANC se calculan de la simulación. La red de demostración muestra 61,55 % «sobre el límite» sin tener un solo medidor. Hoy solo lo aclara el texto | `E1c`, donde ya está planeado |
| Un usuario no puede cambiar su contraseña desde la pantalla después del primer ingreso | Antes de `E0d` |
| El menú muestra todos los módulos a todos los roles. Operación puede llenar un escenario que no puede crear | Antes de `E0d` |
| Los tableros de Grafana no llevan el rótulo de demostración; exige cambiar vistas de la base de datos | Próxima fase con migraciones |
| El dictamen de un diseño nuevo no tiene red asociada y por eso no puede llevar el rótulo | Decisión del usuario |
| Al aprobar una calibración, los puntos validados en campo vuelven a cero: es una versión nueva del modelo | Decidir en `E0d` |
| Los nombres de las redes que vienen instaladas no tienen tildes («Cerete») | Menor |

## 10. Lo que no se probó

- Un dominio público y su certificado. El QR leído desde un teléfono queda para `E0d`.
- Un teléfono real: se simuló el tamaño de su pantalla.
- La instalación de paquetes del sistema dentro de las imágenes: esta máquina no llega a `deb.debian.org`. La comprueba el CI.
- Restaurar en otro servidor físico y varios días de uso continuo.
- La verificación en el PC del usuario (`G-E0-29`).

## 11. Lo que solo un operador puede cerrar

1. Entregar el modelo de su red y confirmar que coincide con la operación actual.
2. Firmar el convenio de datos, después de la revisión jurídica.
3. Dar acceso a los puntos y tomar las lecturas de la campaña `F17`. Sin ellas no hay error medido.
4. Entregar macromedición. Sin ella no hay balance de pérdidas real.
5. Nombrar a sus usuarios y a su responsable.
6. Definir el servidor y el dominio.
7. Aceptar por escrito.

Además hace falta un ingeniero con matrícula, que avale las reglas y firme, y la aprobación del usuario. La lista completa está en [`LISTA_VERIFICACION_COMPUERTA.md`](../../piloto/LISTA_VERIFICACION_COMPUERTA.md).
