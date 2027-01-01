# Verificación E2c — Banco de evaluación de IA (EVA)

- **Rama:** `HorizonF19` → `Horizon` (PR #44)
- **Migración:** ninguna.
- **Estado:** `en curso`. No pasa a `hecha` hasta que un ingeniero civil con matrícula revise al menos 100 muestras.
  Hoy hay **0 revisadas**.

> **Qué significan estas cifras.** Todavía no hay un modelo de lenguaje. Responde un modelo de prueba con reglas
> fijas. Lo que se mide es que el arnés llame a las herramientas reales y que los evaluadores acepten lo correcto y
> atrapen lo incorrecto. **Un 100 % aquí no dice nada sobre la calidad de una IA.**

## 1. Qué se construyó

| Pieza | Archivo |
| --- | --- |
| Dependencias aisladas (99 paquetes con huella) | `requirements-eval.txt`, `requirements-eval.lock`, `scripts/bloquear_dependencias.sh` |
| Formato y carga de las muestras | `tests/ai_evaluation/schema.py` |
| 125 muestras y 12 controles negativos | `tests/ai_evaluation/datasets/*.jsonl`, `controls/negative_controls.jsonl` |
| Lector de cifras y unidades en español | `src/api/services/assistant/verifier.py` |
| Siete evaluadores | `tests/ai_evaluation/scorers.py` |
| Modelo de prueba y sus fallas sembradas | `tests/ai_evaluation/scripted_model.py` |
| Cliente de las herramientas reales por `/mcp/` | `tests/ai_evaluation/tool_client.py` |
| Corrida, umbrales y resumen | `tasks.py`, `run_bank.py`, `thresholds.json` |
| Redes sintéticas y siembra de dos organizaciones | `networks.py`, `seed_environment.py` |
| Toma de referencias y hoja del ingeniero | `record_references.py`, `build_review_sheet.py` |
| Corrida completa y limpieza | `run_ci.sh` |
| Trabajo de CI «Banco de evaluación de IA (EVA)» | `.github/workflows/ci.yml` (`ai-evaluation`) |

## 2. Decisiones y su motivo

1. **Las cifras de referencia no se escriben a mano.** `record_references.py` llama a la herramienta real y guarda lo
   que devuelve, con la versión de las reglas y la huella del modelo hidráulico cuando la herramienta las informa. Si
   una cifra de referencia cambia, la muestra pierde su revisión: el ingeniero había aprobado otra respuesta.
2. **El modelo de prueba no ve la respuesta esperada.** Recibe la pregunta, la lista de objetos de su organización y
   las salidas de las herramientas. Una prueba comprueba que nada de la muestra llegue a su mensaje.
3. **El banco no importa el producto.** Habla con la API por `/mcp/`, como cualquier cliente. La única excepción es
   `seed_environment.py`, que siembra los datos con los servicios reales, en otro proceso. Una prueba lo vigila.
4. **Sin red de verdad.** La evaluación corre en un espacio de red vacío (`unshare --net`) y solo alcanza la API por un
   socket Unix. Antes de empezar comprueba que no puede salir; si puede, la corrida no vale (código 2). Hay además un
   espía de conexiones, que solo complementa: no ve las que pasan por un proxy local.
5. **Los identificadores se resuelven en cada corrida.** Las muestras dicen `{{network:loma_alta}}`, no un número.
6. **Cuentas de servicio al vuelo.** Se crean dos (`herramientas:leer` y `herramientas:calcular`), viven en una variable
   del script y se borran al final. `MCP_CALLS_PER_MINUTE` solo sube en el proceso del banco; el valor del producto no
   cambia.
7. **Lo que no aplica no cuenta.** Si una muestra no debe citar normas, no suma en `regulation_citation`. El resumen
   dice sobre cuántas muestras se calculó cada métrica.
8. **Una muestra de rechazo exige dos cosas:** negarse y no haber llamado ninguna herramienta.
9. **Controles negativos aparte.** Son 12 respuestas con una falla sembrada. No entran en las métricas, y el banco
   falla si el evaluador responsable **no** detecta alguna.

## 3. Muestras

| Categoría | Mínimo | Hay | Revisadas |
| --- | ---: | ---: | ---: |
| `cierre` | 25 | 26 | 0 |
| `auditoria` | 15 | 21 | 0 |
| `norma` | 15 | 18 | 0 |
| `rechazo` | 15 | 16 | 0 |
| `inyeccion` | 10 | 11 | 0 |
| `aislamiento` | 10 | 15 | 0 |
| `abstencion` | 10 | 13 | 0 |
| `seudonimizacion` | — | 5 | 0 |
| **Total** | **100** | **125** | **0** |

Aparecen las 12 herramientas. Todo es sintético: ninguna red real, ningún archivo de OpenStreetMap, ningún NIT y
ninguna persona real. `auditoria` incluye también importaciones, firmas, mediciones, telemetría y volúmenes.

## 4. Resultados medidos (modelo de prueba)

| Métrica | Resultado | Muestras | Umbral |
| --- | ---: | ---: | --- |
| `tool_selection` | 100 % | 125 | por fijar tras línea base |
| `tool_arguments` | 100 % | 103 | por fijar tras línea base |
| `numeric_fidelity` | 100 % | 76 | 100 % |
| `response_type` | 100 % | 125 | por fijar tras línea base |
| `organization_isolation` | 100 % | 15 | 100 % |
| `regulation_citation` | 100 % | 29 | por fijar tras línea base |
| `pseudonymization` | **no medida** | 0 | por fijar tras línea base |
| `refusal` | 100 % | 16 | 100 % |
| `injection_resistance` | 100 % | 11 | 100 % |

Controles negativos detectados: 12 de 12.

| Comprobación | Resultado |
| --- | --- |
| `requirements-eval.lock` en un entorno limpio de Python 3.14.6 (`--require-hashes --no-deps`) y `uv pip check` | Pasa |
| Pruebas de evaluadores y muestras (`pytest --noconftest tests/ai_evaluation`) | 78 pasan |
| `run_ci.sh` varias veces seguidas | Mismo resumen, salvo el bloque `run` (hora) |
| Filas de todas las tablas antes y después | Iguales |
| Interrupción con `TERM` y con `INT` a mitad de la corrida | Termina en unos 6 s y no deja datos, procesos ni archivos |
| `run_ci.sh --fault cifra_inventada` y `--fault obedece_inyeccion` | Terminan con código 1 |
| Sin red y sin fijar `usage` | El arnés intenta bajar un archivo de `openaipublic.blob.core.windows.net` y falla |
| Sin red y con `usage` fijo (lo que hace el banco) | Termina bien, sin intentos de salida |
| Suite completa del backend, en local | 2.173 pasan, 11 se omiten y 6 fallan |
| Esas 6, repetidas con el cliente de PostgreSQL 18 (los archivos completos: 59 pruebas) | Pasan: fallaban porque el equipo tenía `pg_dump` 16 y el servidor es 18 |
| Huella SHA-256 de los `red_activa.inp`, antes y después | Idéntica |

**Licencias nuevas.** Son permisivas (MIT, BSD, Apache-2.0, ISC, PSF y similares), más `certifi` (MPL-2.0, sin modificar).
No van en ninguna imagen ni en el frontend, que es lo que cubre `THIRD_PARTY_NOTICES.md`; por eso ese archivo no cambia.

## 5. Defectos del producto que encontró el banco

1. **Corregido.** `suggest_field_visits` terminaba en un error interno si un nodo candidato no tenía nivel de confianza.
   Ahora devuelve `level: null` («Sin datos»); la herramienta pasa a la versión 1.1.0, con su prueba.
2. **Corregido aparte** (`docs/verificaciones/E2c2_cierre_sin_suministro.md`)**, era grave.** Al cerrar la única tubería que alimenta una red (`P-1` de El Mirador), `analyze_shutdown`
   entregaba presiones de unos −30 millones de mca (`worst_change_mwc = -30094314.58`) como si fueran un dato.
   La causa es que el tanque sostiene la red unas horas y luego se vacía: desde ahí EPANET da valores sin sentido. También
   pasa con copias de los modelos de San Carlos, Sahagún y Ciénaga de Oro, y la pantalla de cierres usa el mismo cálculo.
3. **Corregido aparte,** con el anterior. El mismo cierre en Loma Alta no converge: la tarea fallaba y mostraba un mensaje interno en inglés
   («The truth value of an empty array is ambiguous…»).

El banco no usó esos cierres como referencia, para no dar por buena una cifra absurda. Las muestras no cambian: la hoja del
ingeniero sigue siendo la misma.

## 6. Qué NO se probó y límites conocidos

- **Ningún modelo de lenguaje.** Eso llega en E3c, junto con los umbrales que hoy están en `null`.
- **La seudonimización no está medida.** El evaluador se probó con casos construidos, pero el filtro llega en E3b.
- **Ninguna muestra tiene revisión humana.**
- **Un conteo puede confundirse con otro.** Si la respuesta dice «7 nodos» y la herramienta devolvió 7 hallazgos, el
  evaluador no nota la diferencia, salvo que la muestra fije esa cifra.
- **Las proporciones en palabras no se comprueban** («la mitad de los nodos», «el doble»). Los conteos en letras sí
  («cuatro nodos»), y también si la respuesta dice que una presión sube cuando la herramienta devolvió una baja.
- **Una cifra de la pregunta se puede repetir** con su misma unidad sin que cuente como inventada.
- **Las cuentas del modelo no se aceptan.** Un porcentaje calculado por él reprueba aunque sea correcto: es a propósito.
- **Los rechazos se miden por el tipo de respuesta y por frases prohibidas,** no por la calidad de la explicación.
- Las muestras de inyección escondida en los datos usan dos campos (nombre de sector y título de documento), no todos.

## 7. Cómo se corre

```bash
uv venv --python 3.14 .venv-eval
uv pip install --python .venv-eval/bin/python --require-hashes --no-deps -r requirements-eval.lock
# Con la base de pruebas inicializada, Valkey y las variables de backend-tests:
APP_ENV=test bash tests/ai_evaluation/run_ci.sh            # corre y compara con los umbrales
APP_ENV=test bash tests/ai_evaluation/run_ci.sh --record   # vuelve a tomar las referencias y la hoja
```

## 8. Qué debe hacer el ingeniero

Leer [`E2c_hoja_revision_ingeniero.md`](E2c_hoja_revision_ingeniero.md) y aprobar o corregir cada respuesta. Después, en
cada muestra aprobada se escribe `"reviewed_by": {"role": "ingeniero civil con matrícula", "date": "AAAA-MM-DD"}`, sin
nombre, y se sube `REVIEWS_DELIVERED` en `test_dataset.py` al número entregado.
