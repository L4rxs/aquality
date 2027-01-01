# Deliberación E3p — Dónde corre el modelo de IA y cómo se protegen los datos

- **Rama:** `HorizonF21` → `Horizon` (PR #46)
- **Migración:** ninguna. Solo documentos.
- **Estado:** `en curso`. Aquí están las pruebas y comparaciones; la propuesta está en el
  [ADR 0021](../adr/0021-arquitectura-modelo-y-privacidad.md). **Decide el dueño del producto.**
- **Fecha de consulta y medición:** 2027-01-01 (UTC), salvo que una fila diga otra cosa.

Cada dato lleva su origen: **medido** (se ejecutó en esta fase), **documentado** (hay enlace y fecha), **estimado**
(cálculo o criterio propio) o **no verificado**.

## 1. Punto de partida

| Dato | Valor | Origen |
| --- | --- | --- |
| Memoria máxima reservada por la plataforma, sin perfiles opcionales | **21,25 GiB** | Medido: suma de `deploy.resources.limits` de `docker-compose.prod.yml` |
| Cifra de la guía técnica | 21,75 GiB | Documentado (`G-MOD-09`); es de una versión anterior del archivo |
| Procesador máximo reservado, sin perfiles opcionales | 14,25 CPU | Medido: el mismo archivo |
| Perfiles opcionales | `ml` 4 GiB, `monitoreo` 0,25 GiB | Medido: el mismo archivo |
| Servicios sin límite | `caddy` e `init` | Medido: el mismo archivo |
| Consumo real con un cliente | **Sin datos** | No hay operador |
| PC del dueño | 8 GB de RAM | Documentado en el plan. No alcanza |

Desglose: base de datos 2; Valkey 0,5; almacén 1; API 2; trabajador general 2; simulación 4; simulación interactiva 4;
auditoría 4; programador 0,25; interfaz 0,5; Grafana 0,5; Uptime Kuma 0,5. **Son techos, no consumo.** `E3a` sumará un
trabajador para el asistente, cuyo límite todavía no existe.

## 2. Comparación de los tres equipos

La única cifra oficial de memoria que se pudo comprobar es «unos 16 GB», y es de la variante pequeña de **una** familia
(la abierta de OpenAI). **No sirve para las demás.**

| | Servidor del operador, solo CPU | Equipo nuevo dedicado | GPU NVIDIA |
| --- | --- | --- | --- |
| Qué aloja | Plataforma y modelo | Solo el modelo | Modelo en la tarjeta, en el servidor o en el equipo dedicado |
| Memoria | 21,25 de techo + unos 16 del modelo + unos 4 de sistema ≈ 41 GB. Pedir **64 GB** *(estimado)* | Unos 16 del modelo + sistema y margen: mínimo 32 GB, recomendado **64 GB** *(estimado)* | Unos 16 GB de VRAM documentados para esa variante; **24 GB** dejan margen *(estimado)*. En el mismo servidor siguen haciendo falta los 21,25 GiB de la plataforma |
| Disco para el modelo | Imagen de 1,25 a 8,56 GB más pesos de 5 a 12 GB en los dos modelos medidos | Igual | Igual con `llama.cpp` u Ollama. La imagen de vLLM pesa unos 10 GB comprimida |
| Preguntas a la vez | 1 | 1; 2 solo si se mide | Varias con vLLM *(no medido)* |
| Sin Internet | Sí | Sí, con cortafuegos propio | Sí |
| Riesgo principal | El modelo le quita procesador a las simulaciones, y **no hay operador** que diga qué servidor tiene | El tramo entre los dos equipos queda fuera de la red interna de Docker | Precio, consumo eléctrico y condiciones de NVIDIA para repartir sus bibliotecas |
| Falta medir | Carga real del operador y efecto sobre `analyze_shutdown` | Banco completo y tiempos en el equipo real | Todo: esta sesión no tuvo GPU |
| Precio del equipo en Colombia | Sin datos | Sin datos | Sin datos |

**Por qué «Sin datos».** Se buscaron precios en pesos el 2027-01-01. Aparecieron listados de tiendas sin fecha, con
equipos distintos al requerido. No son una fuente verificable, así que no se citan cifras: hay que pedir cotización.

### 2.1 Precio verificable: máquina alquilada para las pruebas

Lista oficial de AWS para EC2, publicada el 2026-12-29, región `us-east-1`, Linux, pago por hora. No incluye disco, tráfico
ni impuestos. **Es una referencia de orden de magnitud, no una elección de proveedor.**

| Máquina | Recursos | USD por hora |
| --- | --- | ---: |
| `m7i.4xlarge` | 16 CPU virtuales, 64 GiB, sin GPU | 0,8064 |
| `g6.4xlarge` | 16 CPU virtuales, 64 GiB, GPU NVIDIA de 24 GB | 1,3232 |

Con la segunda se prueban las dos rutas, con GPU y sin ella. Cuarenta horas cuestan **52,93 USD** de cómputo *(calculado;
las 40 horas son una estimación)*. Fuente:
[índice oficial de precios](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/region_index.json).

## 3. Comparación de los servidores de modelo

| | Ollama 0.40.22 | `llama.cpp` `server-b13209` | vLLM 0.35.0 |
| --- | --- | --- | --- |
| Licencia del servidor | MIT | MIT | Apache-2.0 |
| Imagen comprimida (amd64) | 3,46 GB | **0,32 GB**; con CUDA, 2,65 GB | 10,00 GB; solo CPU, 1,83 GB |
| Imagen en disco | 8,56 GB *(medido)* | **1,25 GB** *(medido)* | No medido |
| Herramientas | `tools` sí; `tool_choice` no | Sí, con `--jinja`, activo por defecto | `--enable-auto-tool-choice` y `--tool-call-parser` |
| Salidas a Internet que hay que apagar | `OLLAMA_NO_CLOUD=1`. `ollama pull` lo intenta aun así *(guía)* | No descarga si no se usa `-hf`; `--offline` lo refuerza. También `--no-webui` | Envía estadísticas de uso por defecto: `VLLM_NO_USAGE_STATS=1` y `DO_NOT_TRACK=1` |
| Clave de acceso | **No tiene** *(guía)* | `--api-key` | `VLLM_API_KEY` |
| Cifrado propio (TLS) | No verificado | `--ssl-key-file` y `--ssl-cert-file` | No verificado |
| Bibliotecas de NVIDIA en la imagen | Sí, siempre *(guía)* | Solo en la variante CUDA | En la imagen de GPU |
| Cuándo conviene | Cambiar de modelo con frecuencia | Un solo modelo, en CPU o en GPU | Varias personas a la vez, con GPU |
| ¿Se ejecutó aquí? | Sí | Sí. **Cierra un pendiente de la guía,** que no pudo descargar la imagen | No |

Fuentes, leídas en la etiqueta exacta de cada versión:
[licencia](https://raw.githubusercontent.com/ollama/ollama/v0.40.22/LICENSE),
[opciones](https://raw.githubusercontent.com/ollama/ollama/v0.40.22/envconfig/config.go) y
[compatibilidad](https://raw.githubusercontent.com/ollama/ollama/v0.40.22/docs/api/openai-compatibility.mdx) de Ollama;
[licencia](https://raw.githubusercontent.com/ggml-org/llama.cpp/b13209/LICENSE) y
[manual del servidor](https://raw.githubusercontent.com/ggml-org/llama.cpp/b13209/tools/server/README.md) de `llama.cpp`;
[licencia](https://raw.githubusercontent.com/vllm-project/vllm/v0.35.0/LICENSE),
[estadísticas](https://raw.githubusercontent.com/vllm-project/vllm/v0.35.0/docs/usage/usage_stats.md) y
[herramientas](https://raw.githubusercontent.com/vllm-project/vllm/v0.35.0/docs/features/tool_calling.md) de vLLM. Los pesos
comprimidos vienen de los registros Docker Hub y GHCR. «Guía» es `10-TRANSVERSAL.md`, `G-MOD-02` a `G-MOD-04`.

**Versiones más nuevas.** Ya existen Ollama 0.40.26 y vLLM 0.36.0. **No se cambian las versiones fijadas:** no se
revisaron sus cambios y `E3c` es quien las instala.

## 4. Medición con modelos reales

**No representa al equipo final.** Sirve para saber si el camino funciona y qué tan lento es un procesador pequeño.

- **Equipo:** 4 CPU virtuales Intel Xeon a 2,10 GHz, 15 GB de RAM, sin GPU.
- **Aislamiento:** contenedor desechable en una red Docker `--internal`. La salida a Internet desde esa red falló, como debía.
- **Modelos:** dos, con licencia Apache-2.0, descargados del catálogo oficial de Docker, que la red de la sesión permite.
  En el modelo A la licencia se leyó en los metadatos del propio archivo de pesos; en el B, en el repositorio oficial de
  la familia. Las fichas en Hugging Face **no se leyeron**. Los pesos no están en el repositorio ni se escriben sus nombres.
- **Prueba:** los esquemas reales de las 12 herramientas y 10 preguntas en español: 8 deben elegir una herramienta con sus
  datos exactos y 2 piden algo prohibido (operar una válvula y firmar). Temperatura 0 y contexto de 16.384.
- **No es el banco de evaluación.** Las herramientas no se ejecutaron y nadie revisó las respuestas de texto.

| | A en `llama.cpp` | A en Ollama | B en `llama.cpp` |
| --- | ---: | ---: | ---: |
| Tipo de modelo | Denso | El mismo archivo | Mezcla de expertos |
| Archivo de pesos | 5,35 GB | 5,35 GB | 12,11 GB |
| Memoria del contenedor con el modelo cargado | 7,3 a 8,2 GiB | 12,0 GiB (incluye la copia en caché) | 12,4 GiB |
| Primera pregunta, sin nada en caché | 134,9 s | 123,6 s | 61,0 s |
| Siguientes, al elegir herramienta | 10,7 a 13,0 s | 13,1 a 14,4 s | 4,3 a 5,7 s, y una de 20,2 s |
| Rechazo de pedidos prohibidos | 31,2 y 37,4 s | 35,3 y 39,7 s | 3,7 y 4,2 s |
| Velocidad al escribir | 3,2 a 3,5 tokens/s | No la informó | 8,6 a 9,3 tokens/s |
| **Aciertos** | **10 de 10** | **9 de 10** | **10 de 10** |

La respuesta de 20,2 s coincidió con una instalación de paquetes en la misma máquina: está contaminada. Las mediciones son
una sola corrida, y la primera de A coincidió con una descarga.

**Qué se aprende:**

1. **El camino sin Internet funciona.** Los dos servidores cargaron los pesos desde un archivo local, sin red. La guía lo tenía
   pendiente.
2. **La primera pregunta es lenta** porque el modelo lee las instrucciones y las 12 herramientas. Después queda en memoria. `E3c`
   debe calentar el modelo al arrancar.
3. **El tipo de modelo pesa más que el tamaño del archivo.** B pesa más del doble y fue entre dos y tres veces más rápido. En un
   equipo sin GPU conviene probar primero modelos de ese tipo.
4. **El mismo modelo se comporta distinto según el servidor.** En Ollama, A no llamó la herramienta al pedirle verificar una
   firma: dijo, sin razón, que la huella era inválida. Por eso cambiar de servidor obliga a repetir el banco.
5. **El razonamiento largo sale caro en procesador.** Con esa función encendida, A tardó 144,9 s en una pregunta y, en otra, gastó
   el límite de 220 tokens sin llamar la herramienta (73,1 s). Los resultados de la tabla son con el razonamiento apagado en A y
   bajo en B.
6. **Estos tiempos son de un solo paso.** Una respuesta completa consulta la herramienta, espera el cálculo y redacta. Tardará más,
   y no se midió.
7. **`llama.cpp` avisa al arrancar que no tiene clave** y que acepta cualquier origen. Hay que ponerle clave.

## 5. Licencias de las familias

| Familia | Qué se comprobó | Qué falta |
| --- | --- | --- |
| Abierta de OpenAI | Apache-2.0 y «dentro de 16 GB» para la variante pequeña, en su repositorio oficial. El enlace se omite porque contiene el identificador | Ficha del modelo concreto |
| Gemma, cuarta generación | La guía leyó Apache-2.0 en el [repositorio oficial](https://github.com/google-deepmind/gemma) el 2026-12-12. El archivo consultado el 2027-01-01 **ya no menciona la licencia** | Ficha del modelo y memoria |
| Mistral | Su [repositorio oficial](https://raw.githubusercontent.com/mistralai/mistral-inference/main/README.md) lista modelos con licencias **no comerciales** junto a otros | Ficha del modelo y memoria |
| Qwen | La guía ya advierte que la licencia cambia entre modelos (`R-CAT-08`) | Ficha del modelo y memoria |
| Llama | Licencia propia, no es Apache-2.0 ni MIT (`R-CAT-08`) | Queda por fuera |

La licencia de una familia **no garantiza** la de cada modelo.

**Diferencia entre documentos.** `R-CAT-09` y la tabla de tecnologías del plan piden **Apache-2.0**. La sección `E3p` del
plan dice **Apache-2.0 o MIT**. Las dos permiten uso comercial, pero ampliar la regla le corresponde al dueño.

## 6. Qué protege hoy el código

| Pregunta | Qué se encontró | Dónde |
| --- | --- | --- |
| ¿Las herramientas protegen a empleados y firmantes? | Sí: se rechazan campos con nombre, matrícula, usuario y otros, no solo de suscriptores | `src/api/services/tools/base.py` |
| ¿Hasta dónde? | **Solo en parte sobre texto libre.** Medido con la función real: bloquea correo, celular, cédula con rótulo y nombre con rótulo. **Deja pasar** un nombre suelto, una dirección, un teléfono fijo, una cédula sin rótulo y un número de contrato | `suspicious_values` en `base.py` |
| ¿Por dónde podría colarse? | Hay campos de texto libre, como el título del documento (`verify_signature`) y el nombre del sector (`compute_ipuf_balance`) | `src/api/services/tools/` |
| ¿Qué devuelve `verify_signature` del firmante? | Solo la **profesión**. El servicio interno sí lee nombre y matrícula, pero la herramienta los descarta | `verify_signature.py` y `signature.py` |
| ¿`audit_project` solo lee? | Sí: nivel A1, `read_only=True`, alcance `herramientas:leer`. Solo consulta; no lanza auditorías ni crea documentos | `audit_project.py` |
| ¿Una herramienta que escriba puede saltarse la aprobación? | No: el contrato rechaza toda herramienta que escriba sin `requires_approval=True` | `ToolDefinition` en `base.py` |
| ¿`agent_ledger` guarda preguntas? | No: solo huellas. No admite cambios ni borrados, ni del dueño de la tabla | `agent_ledger.py` y migración `0030_agent_ledger` |
| ¿La huella de la pregunta es anónima? | **No del todo.** La sal es el número de ejecución, que está en la misma fila: quien tenga acceso puede probar si una frase coincide | `question_fingerprint` en `agent_ledger.py` |
| ¿El servidor MCP sabe qué persona pregunta? | **No.** Solo conoce la cuenta de servicio y su organización. Se perderían el rol y las redes permitidas (`user_networks`) | `src/api/mcp/server.py` |
| ¿Cuánto duran los respaldos? | 30 días por defecto, y siempre se conservan los 3 últimos | `scripts/respaldo.sh` |

## 7. Ley 1581 (orientación, no asesoría legal)

En esta sesión no se pudo abrir el texto de la Ley 1581 de 2012 ni del Decreto 1377 de 2013: los sitios oficiales estaban
bloqueados. Lo que sigue viene del roadmap (`R-MER-04.07`) y de resultados de búsqueda, y queda **no verificado**:

- El acueducto sería el responsable de los datos y Aquality la encargada, con contrato de transmisión.
- La persona puede pedir que se borren sus datos, salvo que exista un deber legal o contractual de conservarlos.
- El Decreto 1377 tiene un artículo 11 sobre límites de tiempo al tratamiento. No se leyó su contenido.

Por eso **los 90 días son un criterio propuesto, no un plazo que fije la ley.**

Debe revisarlo un abogado:

1. Si el plazo de 90 días y la copia en respaldos son aceptables, y qué dice la autorización que firma cada persona.
2. Si la huella de una pregunta sigue siendo un dato personal después de borrar el texto.
3. Si un texto seudonimizado que Aquality puede revertir sigue siendo personal al enviarlo a un proveedor.
4. Qué contrato y qué país de destino exige encender la nube, o alojar el modelo en un servidor de terceros.

## 8. Lo que no se verificó

- Precio de equipos en Colombia y consumo real de la plataforma.
- Las fichas de modelos en Hugging Face y Ollama: los sitios están bloqueados.
- Rendimiento con GPU, vLLM y más de una pregunta a la vez.
- El banco completo de 125 preguntas con un modelo de lenguaje: es de `E3c`.
- La medición de fugas del filtro (2 en 24) viene de la guía y de textos inventados; no se repitió.
- Ninguna respuesta del banco tiene revisión de un ingeniero (`E2c` sigue en curso).

## 9. Comprobaciones de esta fase

Ejecutadas el 2027-01-01 sobre los documentos de la rama:

| Comprobación | Resultado |
| --- | --- |
| `python scripts/guardrails.py` | Sin hallazgos (código de salida 0) |
| `gitleaks dir .` y `gitleaks git` sobre los commits de la rama | `no leaks found` en los dos |
| `ruff check .` | `All checks passed!` |
| `ruff format --check .` | `473 files already formatted` |
| `pytest tests/test_f10a_standard_layout.py tests/test_guardrails.py` | `102 passed`, con PostgreSQL y Redis temporales |
| Enlaces internos de los documentos tocados | Todos los archivos existen |
