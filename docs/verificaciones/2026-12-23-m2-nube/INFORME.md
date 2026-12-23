# Verificación en la nube después de M2 — informe (`E0p`)

Fecha: 2026-12-23. Rama `HorizonF2`, creada desde `Horizon` (`29c0ddb`, igual a `main`). Máquina temporal de Linux con
4 CPU y 15 GB de RAM. Mismas versiones que el CI: Python 3.14, PostgreSQL 18 + PostGIS 3.6, Valkey 9.0.8, SeaweedFS 4.56,
Azurite 3.35.0, Martin 1.16.1 y Playwright 1.60. Diferencias con el CI: PyTorch no se instaló y Martin se compiló desde
crates.io, porque la red de esta máquina bloquea sus servidores; Node es 22 y no 24.

## Resultado

| Punto | Resultado |
|---|---|
| `ruff`, formato, `mypy`, `guardrails.py`, ESLint | Sin errores |
| `pytest tests/` (con almacenes, *worker* y corpus) | 1.271 pasan, 1 omitida, 2 fallan; las 2 explicadas abajo y en verde al repetir sus archivos (87 de 87) |
| Vitest | 147 de 147 |
| E2E, dos corridas seguidas | 41 de 41 en cada una, sin reintentos (6,2 y 6,7 min) |
| Humo, respaldo, simulacro de restauración y restauración en sitio | En verde sobre `29c0ddb` en GitHub Actions (corrida 51123501061). No se repitieron en esta máquina |
| `red_activa.inp` | SHA-256 iguales antes y después |

Los dos fallos de `pytest` no eran del producto:

- `test_desbloquear_usuario_y_permisos`: otra tanda de pruebas corría a la vez contra el mismo Valkey y borra los contadores
  de ingreso al arrancar. No se deben correr dos `pytest` contra el mismo Valkey.
- Una prueba nueva suponía que la rugosidad cero llegaba al informe previo; en realidad se rechaza antes, al leer. Corregida.

## Importador: medidas que el modelo no trae

El plan suponía que el defecto estaba en las tuberías. No era así:

- **Tuberías:** ya estaban protegidas. Sin columna de longitud, diámetro o rugosidad, o con diámetro o rugosidad cero, el
  archivo se rechaza con el número de línea. Con longitud cero, el informe previo bloquea la importación.
- **Válvulas y bombas:** EPANET no define su longitud ni su rugosidad, ni el diámetro de las bombas. La plataforma guardaba
  100 m, C = 120 y 100 mm, y la ficha los mostraba como datos del modelo.

Ahora quedan vacías («Sin datos») y el informe previo lo declara; una válvula sin diámetro se nombra como advertencia. No se
usaban para calcular: la simulación lee el `.inp`. **Las redes ya importadas conservan los valores viejos hasta que se
reimporten.**

## Tiempos en frío (red sintética de 4.806 nudos y 2.736 tuberías)

Generada con `scripts/generar_red_grande.py --nodos 5000`. API y *worker* sin contenedor, dos procesos de Celery.
Una sola medición de cada caso.

| Medida | Resultado |
|---|---|
| Alta de la red (importar, simular, niveles) | 19,9 s: simulación 17,1, confianza 2,3, importación 0,6 |
| Cierre en frío | 2,7 s de tarea (simulación base 1,1, cierre 1,2); 3,2 s para el usuario |
| Cierre con la base ya guardada | 2,1 s; 2,6 s para el usuario |
| Confianza en frío (30 muestras) | 19,8 s: muestras 18,0, base 0,8, lectura 0,5 |
| Cierre pedido durante la confianza | 2,0 s: no espera |
| API durante la confianza (43 consultas) | mediana 23 ms, p95 31 ms, máximo 78 ms |
| Memoria | API 428 MB; Celery 2,2 GB sumando sus procesos (cuenta varias veces la memoria compartida) |

En el PC del usuario (8 GB, WSL2) el cierre en frío tardó 20,8 s en M2b con 4.981 nudos. La diferencia es del equipo: no se
repitió la medición allí.

## Minutos de GitHub Actions

GitHub cobra cada trabajo redondeado al minuto siguiente. Corrida 51123501061 sobre `main`:

| Trabajo | Minutos |
|---|---|
| E2E (dos corridas) | 17 |
| Backend con Redis y con Valkey | 9 + 8 |
| Producción | 8 |
| Frontend, seguridad, pre-commit y resumen | 2 + 2 + 1 + 1 |
| **Total** | **48** |

Con `E6a`, un PR en borrador o que solo toca planes e informes corre los trabajos livianos y omite los pesados (42 de los 48
minutos). Un PR listo cuesta lo mismo más el trabajo nuevo de ruff y mypy, que si falla evita gastar los pesados.

Medido en el PR #22 (corrida 51385154212):

| Tipo de PR | Antes | Ahora |
|---|---|---|
| En borrador o que solo toca planes e informes | 48 | 9 |
| Listo para revisar | 48 | 54 |

Un PR listo cuesta 6 minutos más: 3 del trabajo nuevo y el resto por variación entre equipos (E2E 19 en vez de 17,
producción 10 en vez de 8). El ahorro está en los borradores y en los documentos. La corrida gastó además 8 minutos en un
intento fallido de producción: el puerto 443 del equipo de GitHub estaba ocupado. La repetición pasó sin cambiar nada, y
desde `HorizonF3` el registro dice qué programa lo ocupa.

## Cierre de `E0p`

El PR #22 pasó completo en GitHub Actions: servidor con Valkey y con Redis, navegador, imágenes, humo, respaldo cifrado y
restauración, con el importador corregido.

El usuario respondió `G-HAL-04` #1 a #4 el 2026-12-23: sí a las cuatro (plan maestro, §3.2).

## Cierre de `E6a`

`make ci-completo` pasa de principio a fin (1.313 pruebas del servidor y 156 de interfaz). Al correrlo entero por primera
vez aparecieron dos errores del propio comando: probaba el servidor sin `APP_ENV=test`, y validar los contenedores exigía
un `.env`. Queda un límite: si el equipo tiene un `.env` real, `make secretos` lo marca, aunque git lo ignora.
