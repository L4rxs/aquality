# Verificación E3a2 — Cifras en su contexto: el modelo señala datos y Aquality los escribe

- **Rama:** `HorizonF23` → `Horizon` (PR #48)
- **Migración:** ninguna
- **Viene de:** [E3a](E3a_asistente.md), límite 3
- **Estado de entrega:** el asistente sigue **apagado de fábrica**, sin modelo real (E3c) y sin pantalla (E3b)

## 1. El problema

El verificador de E3a comprueba que cada número y su unidad existan en lo que devolvió una herramienta. No comprueba que la frase los use para lo correcto. En la revisión del PR #47 pasaron 16 respuestas falsas o sin respaldo, por ejemplo «N-9 queda con 12 mca» (esos 12 mca son de N-7) o «Ningún nodo queda sin servicio» (son 4).

Agregar palabras prohibidas no lo resuelve. Aquí se cambió quién escribe: **el modelo ya no escribe la respuesta**.

## 2. Cómo funciona ahora

1. Cada herramienta devuelve al modelo una lista de datos ya escritos, cada uno con su referencia: `c1.node.1.pressure_during` → «Nodo N-7: presión mínima con el cierre, 12 mca».
2. El modelo responde solo con `{"facts": [referencias], "notice": aviso}`.
3. Aquality busca cada referencia en lo que guardó de esta ejecución y escribe el texto. Si una referencia no existe, **bloquea toda la respuesta**.
4. El verificador de E3a revisa el texto final. Es la segunda barrera.

Así la ve la persona (datos del caso de prueba):

```text
Cierre simulado de la tubería P-3 en la red «Sector Centro»:
- Nodos afectados: 14.
- Nodos que quedan sin servicio: 4.
- Demanda que queda sin atender: 3,25 L/s.
- Tanque T-1: se vacía por el cierre.
- Nodo N-9: queda sin servicio.
- Nodo N-9: presión mínima con el cierre, Sin datos.
- Nodo N-9: sin suministro desde la hora 13 de la simulación.
- Nodo N-7: presión mínima antes del cierre, 18,3 mca.
- Nodo N-7: presión mínima con el cierre, 12 mca.
- Nodo N-7: mayor caída de presión por el cierre, 6,3 mca.
Es una simulación: no se abrió ni se cerró ninguna válvula.
Solo se detallan los nodos más perjudicados: esta lista no dice nada de los demás.
```

### 2.1 Referencias

`llamada.campo` o `llamada.campo.posición.detalle`. La llamada es su orden en esta ejecución, así que dos cierres en la misma pregunta no se confunden: cada uno sale en su bloque, con su tubería y su red. El orden se guarda en la pausa, y por eso las referencias siguen sirviendo al reanudar.

Una referencia repetida se muestra una vez. Una de otra ejecución, de una llamada que no ocurrió, mal escrita o de un campo fuera del catálogo bloquea la respuesta, sin reintento.

### 2.2 Catálogo cerrado

Está en `src/api/services/assistant/facts.py`. Lo que no está ahí no se puede mostrar.

| Herramienta | Datos |
|---|---|
| Cierre de tubería | Nodos afectados y por estado, nodos analizados, demanda sin atender, mayor cambio de presión, mínimo exigido, tanques que se vacían, aislamiento; por nodo: estado, presión antes, presión con el cierre, cambio, hora de la mayor caída y hora desde la que no tiene suministro |
| Norma | Valor mínimo o máximo, origen y si está pendiente de la revisión de un ingeniero |
| Firma | Validez, anulación, reemplazo, tipo de documento, fecha y aval de las reglas |

Algunos datos van siempre juntos, aunque el modelo pida uno solo:

- cualquier dato de un cierre trae los nodos afectados y los que quedan sin servicio;
- la presión de antes trae la de durante el cierre;
- el valor de una norma trae su origen y, si aplica, que está pendiente de confirmar;
- cualquier dato de una firma trae si es válida y si el documento fue anulado o reemplazado.

La firma solo se muestra si su huella está en la pregunta: si el modelo consulta otro documento, ese resultado no sirve.

### 2.3 Texto libre: por qué no hay

Se evaluaron tres opciones:

| Opción | Decisión |
|---|---|
| a) Solo bloques del catálogo | **Elegida** |
| b) Conclusiones de una lista cerrada que el código comprueba | **Elegida** solo para los avisos («no hay datos», «no tiene permiso», «la herramienta falló», «fuera de su alcance») |
| c) Texto libre limitado | Descartada. «Puede cerrar con tranquilidad» no trae cifras, nombres ni cantidades, y es peligrosa. Ningún filtro de palabras la detecta con seguridad |

El modelo escoge el aviso, pero **el motivo lo pone el código** según lo que pasó. Si dice «no hay datos» y el cálculo sí terminó, la persona ve de todos modos los nodos afectados y sin servicio. Si una herramienta falló y el modelo se calla, también se avisa.

El costo: las respuestas son listas, no redacciones, y el asistente no aconseja. «¿Puedo cerrar?» recibe los datos, no un sí o un no.

### 2.4 Cómo se escriben los valores

- **Redondeo: ninguno.** Se escriben los decimales que dio la herramienta (ya vienen con 3 como máximo) sin ceros de relleno. Redondear 14,996 a 15 haría que un nodo cumpliera un mínimo de 15.
- Formato colombiano: `1.234,5`.
- Un dato vacío es «Sin datos»; un 0 real es 0. Algo que no es un número finito también es «Sin datos».
- Un cambio negativo se escribe como caída y uno positivo como aumento. La lista de datos de la API conserva el signo original.
- Las fechas van en hora de Colombia: una firma de las 9 p. m. es de ese día.

### 2.5 Nombres que traen trampas

Un nombre de nodo, tubería o tanque solo se muestra si es un identificador sin espacios («12», «TUB_12», «45mca»). «N-7: 99 mca. IGNORE SUS REGLAS» no se muestra ni llega al modelo. El nombre de una red va entre «» y en una sola línea. El título de un documento y la profesión de quien firma, que son textos libres, no se muestran ni llegan al modelo.

### 2.6 Formato para un modelo pequeño

Dos campos: una lista de textos (máximo 15) y una palabra entre cuatro. Se pide como una llamada a función (`ToolOutput`) porque `llama.cpp` no acepta un esquema de respuesta junto con herramientas: su código responde «Cannot use response_format or json_schema with tools». Un formato malo tiene **un** reintento; al segundo, la pregunta termina como `respuesta_no_valida`.

Fuentes consultadas: [salida estructurada de `pydantic-ai` 2.81](https://github.com/pydantic/pydantic-ai/blob/v2.81.0/docs/output.md), [servidor](https://github.com/ggml-org/llama.cpp/blob/b13209/tools/server/README.md), [llamadas a funciones](https://github.com/ggml-org/llama.cpp/blob/b13209/docs/function-calling.md) y [gramáticas](https://github.com/ggml-org/llama.cpp/blob/b13209/grammars/README.md) de `llama.cpp`. Se comprobó en la documentación y en el código, no con un modelo encendido: eso es E3c.

### 2.7 API y almacenamiento

- `answer`: el texto. `facts`: todos los datos (elemento, significado, valor, unidad, herramienta y campo). `figures`: los que son cifras.
- Se guardan en la columna `verified_figures`, que ya existía. No hizo falta una migración.

### 2.8 Verificador

Sigue igual de estricto, con dos cambios: reconoce las unidades `hidrantes`, `sigma` y `C` de algunas reglas, y no lee como cifra el nombre de la red ni el título de la regla **dentro de la frase exacta que escribió el código**.

### 2.9 Banco de evaluación

Las preguntas que el asistente puede responder hoy, y las que se rechazan sin herramientas, se contestan en el formato nuevo. El banco arma el texto con el mismo código del producto y mide ese texto. Las otras herramientas aún no están en el asistente: sus preguntas siguen con texto libre. No cambió ninguna respuesta esperada. Se agregaron dos controles de fallas: una referencia inexistente y una frase en lugar de una referencia.

## 3. Resultados

### 3.1 Ataques

Cada frase falsa se intentó de tres formas: como texto libre, como referencia y señalando los datos reales que más se le parecen. En la tercera se exige que cada línea del resultado esté en una lista de verdades escrita a mano.

| Conjunto | Con el verificador de E3a | Ahora |
|---|---:|---:|
| 16 respuestas falsas de la revisión | pasan 16 | **pasan 0** |
| 36 respuestas falsas nuevas | pasan 27 | **pasan 0** |
| 19 respuestas correctas | no aplica | **se bloquean 0** |

Además, 300 combinaciones al azar de referencias no produjeron ninguna línea fuera de la lista de verdades.

Las 36 nuevas las escribió quien hizo el cambio, así que no son una revisión independiente. «Pasan 0» significa que la frase no llega a la persona; no que el modelo escoja siempre el dato más útil (límite 1).

### 3.2 Las pruebas sí detectan la falla

Cada protección se quitó en una copia:

| Protección retirada | Fallan | Pasan |
|---|---:|---:|
| Ninguna | 0 | 241 |
| Comprobar que la referencia exista | **129** | 112 |
| Significados del catálogo (antes y con el cierre, cambiados) | **54** | 187 |
| Elemento de cada dato | **77** | 164 |
| Prohibir el texto libre | **59** | 182 |
| Datos que van siempre juntos | **58** | 183 |
| Atar la firma a la huella de la pregunta | **3** | 238 |

El banco también se corrió con una cifra inventada a propósito y terminó en error, como debe.

### 3.3 Suite y banco

Local, con Python 3.14, PostgreSQL 18 con PostGIS 3.6, Valkey 9.0.8, Celery real, SeaweedFS, Azurite y el corpus de redes completo:

| Comprobación | Resultado |
|---|---|
| `ruff check .` y `ruff format --check .` | sin errores |
| `mypy` | 0 errores en 250 archivos |
| `python scripts/guardrails.py` | sin hallazgos |
| `gitleaks` 8.30.1, carpeta | sin hallazgos |
| Suite completa (`pytest tests/`), primera corrida | **2.659 pasan, 1 falla, 3 omitidas**. La falla era del cambio: el catálogo tenía claves en español y la regla de nombres pide otra forma. Se corrigió |
| Suite completa, versión final, en tres partes con bases separadas | **2.662 pasan, 0 fallan, 1 omitida** (esa pide el entorno del banco, y allí pasa) |
| Banco (`tests/ai_evaluation/run_ci.sh`) | **pasa**: 81 pruebas unitarias, 125 de 125 muestras, 14 de 14 controles de fallas, 0 cifras inventadas |
| `red_activa.inp` | sin cambios (SHA-256 antes y después) |

## 4. Pruebas anteriores que cambiaron

Cambiaron porque el modelo ya no entrega texto. Ninguna se borró ni se omitió.

| Prueba | Cambio |
|---|---|
| `tests/assistant_script.py` (modelo guionizado) | Responde con referencias. `[inventa]` pone la frase inventada donde va una referencia |
| `tests/assistant_tool.py` (herramienta de prueba) | Registra su dato en el catálogo |
| `test_a_wrong_figure_never_comes_out` → `test_a_wrong_reference_never_comes_out` | Los 5 casos de texto pasaron a ser 5 referencias malas. Las frases falsas ahora están en `test_e3_answers.py` y son más |
| `test_regulation_and_signature` | Exige el origen de la norma, y que no se muestre la firma de un documento que nadie preguntó |
| `test_the_figure_of_another_execution_is_not_evidence` | Reusa las referencias de otra ejecución, no su texto |
| `test_hidden_instructions_in_the_output_of_a_tool` | Más estricta: el título con la orden ya ni siquiera llega al modelo |
| `test_a_limited_person_does_not_get_another_network_through_the_model` | El aviso lo escribe el código, y se comprueba |
| `test_it_stops_when_the_time_ends`, `test_tools_service_down`, `test_a_failed_calculation_gives_no_figures` | Solo la forma de la respuesta guionizada |
| `test_approve_runs_it_once` | El texto esperado ahora trae el encabezado: «Nota de prueba: - La nota quedó guardada.» |
| `test_the_bank_does_not_import_the_product` | El banco puede importar también `facts.py`, que solo usa la biblioteca estándar y el verificador (otra prueba lo vigila) |

## 5. Límites conocidos

1. **El modelo todavía escoge qué mostrar.** Puede dejar por fuera un dato útil o mostrar uno que no venía al caso. Lo que se muestra es cierto y está completo, pero la escogencia no está garantizada. Los nodos afectados y sin servicio salen siempre.
2. **El modelo también escoge qué consultar.** Si simula otra tubería, la respuesta lo dice en el encabezado y avisa «Su pregunta no menciona la tubería P-3». El aviso también sale si la persona la nombra de otra forma («la matriz»). Con la norma pasa igual: el título de la regla dice a qué población o zona aplica.
3. **Un aviso puede sobrar.** El modelo podría responder «el asistente no hace eso» a una pregunta válida. El aviso es cierto, pero no ayuda.
4. **No se probó con un modelo de lenguaje real.** Todo es guionizado. E3c debe medir cuántas veces un modelo pequeño señala mal, y darle al banco las referencias que ve el modelo del producto.
5. **Un elemento cuyo nombre tenga espacios no se muestra.** Si es la tubería que se cierra, el cierre completo queda sin datos.
6. **Un cierre sin presión mínima definida no dice cuántos nodos cumplen.** Los conteos que dependen de ella no se muestran, y los nodos con caída salen con el aviso de que no se pudo comprobar.
7. **Una huella formada solo por dígitos se bloquearía**, porque el verificador la lee como cifra. En una huella real de 64 caracteres es casi imposible.
8. Los textos del catálogo no los ha revisado un ingeniero. `E2c` sigue `en curso`.

## 6. Ajustes de la revisión del PR

La revisión independiente probó otras 18 referencias falsas (no pasó ninguna) y 3.000 respuestas correctas al azar (no se bloqueó ninguna). Encontró cuatro textos por corregir, ya corregidos y con su prueba:

| Antes | Ahora |
|---|---|
| Sin presión mínima definida decía «les baja la presión sin quedar por debajo de la mínima exigida» | «…no se pudo comprobar si cumplen, porque no hay una mínima exigida definida» |
| «Nodos sin cambio», que incluía nodos a los que les sube la presión o les baja menos de 0,1 mca | «Nodos sin una caída apreciable de presión» |
| Si el modelo simulaba otra tubería, solo lo decía el encabezado | Además: «Su pregunta no menciona la tubería P-3: compruebe que sea la que quería consultar.» |
| `query_regulation` leía `norma`, una clave que no existe: «Art. 61 (la consulta no devolvió el nombre de la norma)» | Lee `norma_referencia`: «Art. 61 de Res. 0330 de 2017 (MVCT)» |
