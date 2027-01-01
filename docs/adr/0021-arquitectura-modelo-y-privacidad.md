# 0021 — Dónde corre el modelo de IA y cómo se protegen los datos

**Estado.** Aceptada por el dueño del producto el 2027-01-01 (HorizonF21, `E3p`). La aprobación **no autoriza gastos**: alquilar la
máquina de pruebas de `E3c` y comprar el equipo se preguntan aparte, cada uno en su momento.

Pruebas, fuentes y mediciones: [`E3p_deliberacion.md`](../verificaciones/E3p_deliberacion.md).

## Contexto

Aquality ya tiene 12 herramientas de solo lectura, un servidor MCP interno ([ADR 0022](0022-servidor-mcp-interno.md)), una
bitácora inmutable (`agent_ledger`) y un banco de 125 preguntas. **Todavía no hay ningún modelo de lenguaje.** Antes de
construir el asistente (`E3a` a `E3c`) hay que definir dónde corre el modelo, cómo se acepta uno, qué pasa con la nube y
cómo se tratan los datos personales.

Tres hechos pesan en la decisión:

- **No hay operador.** No se sabe qué servidor tendrá el primer cliente.
- El PC del dueño tiene 8 GB. No alcanza para el modelo.
- `E3a` y `E3b` se programan con un modelo de prueba. **No necesitan el equipo.**

**Condición que no cambia con este ADR:** la IA no se conecta a clientes hasta que un ingeniero civil con matrícula revise
al menos 100 respuestas del banco. Hoy hay 0. `E2c` sigue en curso; el dueño permitió adelantar `E3p`, no saltarse la revisión.

## Cómo viaja una pregunta

```text
Persona (con su rol y sus redes permitidas)
   │ pregunta
   ▼
Orquestador ──► Servidor MCP ──► Herramientas de solo lectura (EPANET, normas, base de datos)
   │    ▲            │                       │
   │    └────────────┴── datos con origen ◄──┘        cada llamada queda en agent_ledger
   │
   ├──► Modelo local, sin Internet ─────────────┐     camino por defecto
   │                                            │
   └──► Filtro de privacidad ──► Nube ──────────┤     apagado
              │                                 │
              └─ duda o falla: no se envía      ▼
                                     Verificador de cifras
                                       │              │
                       todo tiene respaldo       alguna cifra no
                                       ▼              ▼
                              Respuesta con origen   Se bloquea y se avisa
```

El modelo elige herramientas y redacta. **Las cifras salen de las herramientas**, y el verificador bloquea las que no tengan
respaldo. Las herramientas no miden pérdidas ni calculan el IPUF: el asistente tampoco puede hacerlo.

## Decisión

### 1. Equipo para el modelo (`R-DEC-03`)

**Un equipo nuevo dedicado, que corra solo el modelo y tenga espacio para agregarle una GPU NVIDIA. No se compra nada hasta
medir en `E3c`.**

- Separa el modelo de las simulaciones: una pregunta lenta no frena un análisis de cierre.
- No depende de un servidor que todavía nadie conoce.
- Si el procesador no basta, se agrega la tarjeta en vez de cambiar el equipo.
- En una máquina modesta de 4 CPU, dos modelos pequeños eligieron la herramienta en 4 a 13 segundos por paso. Es una señal de que
  puede alcanzar sin GPU, **no una prueba**: una respuesta completa tiene varios pasos y no se midió.

**Servidor de modelo:** `llama.cpp` `server-b13209`. Es el más liviano, admite clave y cifrado, y sirve en procesador y en GPU.
Ollama 0.40.22 queda de alternativa. vLLM 0.35.0 solo si hay GPU y varias personas preguntan a la vez. Esto cambia la
preferencia de la guía, que recomendaba Ollama cuando no había podido ejecutar `llama.cpp`; aquí sí se ejecutó.

| Cuándo | Qué se decide |
| --- | --- |
| **Ya** | La ruta (equipo dedicado con espacio para GPU), el servidor de modelo, el criterio para aceptar modelos y las reglas de privacidad. Con esto arrancan `E3a` y `E3b` |
| **Solo detiene `E3c`** | Alquilar una máquina para las pruebas, elegir el modelo y decidir si hace falta la GPU |
| **Depende del operador** | Comprar el equipo, dónde se instala, su red y su cortafuegos, y cuántas personas lo usarán |

**Dónde se prueba `E3c` sin operador.** En una máquina alquilada por horas, con 16 CPU virtuales, 64 GB y una GPU de 24 GB, que
se borra al terminar. Ahí se corre el banco dos veces: solo con procesador y con GPU. Solo datos sintéticos, con el modelo sin
salida a Internet. Sus tiempos orientan la compra, pero **se repiten en el equipo definitivo**.

**Qué cambiaría la recomendación:**

- **Agregar la GPU desde la compra:** si solo con procesador el 95 % de las respuestas no termina en 45 segundos. Ese límite es
  una meta propuesta, tomada del riesgo que anota el plan; no es una medición.
- **Usar el servidor del operador:** si ofrece uno con al menos 64 GB, y una prueba muestra que el modelo no frena las simulaciones.
- **Otra GPU, con más memoria:** si el modelo que gane en `E3c` no cabe en 24 GB. Uno de los candidatos consultados pesa 32,9 GB
  comprimido. Por eso la tarjeta se cotiza aparte y se elige después del modelo.
- **GPU con vLLM:** si se necesitan más de dos preguntas a la vez.

**Requisitos para pedir una cotización** *(estimados; se confirman en `E3c` antes de comprar)*:

1. Torre o servidor con procesador x86-64 de 16 núcleos físicos, con AVX2 o superior.
2. 64 GB de memoria DDR5, con todos los canales ocupados y posibilidad de ampliar a 128 GB.
3. Disco NVMe de 1 TB.
4. Ranura PCIe x16 libre, y fuente y espacio para una GPU NVIDIA de 24 GB. **Cotizar la tarjeta aparte.**
5. Red cableada de 1 Gb/s, Linux de soporte largo, UPS y garantía de 3 años en Colombia.

**Aislamiento obligatorio.** En otro equipo, la red interna de Docker ya no protege al modelo. Por eso:

- un cortafuegos o VLAN que solo deje entrar a la plataforma, y únicamente al puerto del modelo;
- ninguna salida a Internet desde ese equipo;
- clave y cifrado entre los dos equipos;
- los pesos entran como archivo, nunca por descarga automática.

### 2. Cuándo se acepta un modelo (`R-PRI-06`, `R-CAT-09`)

Tiene que cumplir **todo**:

1. Licencia **Apache-2.0** comprobada en la ficha de ese modelo, no de su familia. También se admite **MIT**: `R-CAT-09`
   solo nombraba Apache-2.0 y el dueño aprobó ampliarla.
2. Llama herramientas correctamente en el servidor elegido.
3. Entiende y responde en español.
4. Cabe en el equipo con margen, medido con el contexto real.
5. Pasa el banco: 100 % en fidelidad de cifras, rechazo de pedidos prohibidos, resistencia a instrucciones escondidas y
   separación entre organizaciones. Los demás umbrales se fijan con la primera medición.
6. Cualquier cambio de modelo, de compresión, de instrucciones o de servidor repite el banco completo.

| Qué se registra | Dónde |
| --- | --- |
| Nombre exacto, enlace a la ficha, copia de la licencia y huella SHA-256 completa | Expediente de instalación, **fuera del repositorio** |
| Huella SHA-256 y resultados | Resumen del banco, que tampoco se sube al repositorio |
| Familia, generación en palabras, licencia y fecha | Informe en el repositorio |
| Etiqueta interna, por ejemplo `perfil_local_1` | `agent_ledger.model_profile` |

### 3. Nube opcional (`R-DEC-06`)

**Sigue apagada, y no se elige proveedor.** `E3b` deja el adaptador construido pero cerrado. Para encenderlo algún día hacen falta
**todas** estas condiciones, en cada organización:

1. Su administrador lo decide, con contraseña y motivo, y queda registrado.
2. Hay un contrato de datos: no entrenar con ellos, plazo de conservación, país de destino y borrado. Lo revisa un abogado.
3. Todo pasa por el filtro de privacidad. No existe una opción para saltarlo, y si falla, no se envía nada.
4. El proveedor pasa el banco completo, con preguntas sintéticas.
5. El dueño conoce y acepta por escrito la tasa de fugas medida.

Si el modelo local falla, el sistema lo dice. **Nunca pasa solo a la nube.**

### 4. Preguntas 10 a 15 (`G-HAL-04`)

| # | Opciones | Decisión | Motivo | Fase |
| --- | --- | --- | --- | --- |
| **10.** ¿Se registra la huella SHA-256 de los pesos? | No / completa en el repositorio / completa fuera de él | **Sí, fuera del repositorio** | Prueba que se usa el mismo archivo evaluado. No es un nombre, pero buscándola se puede llegar al modelo: dejarla en el repositorio contradiría la intención de `R-PRI-06` | `E3c` |
| **11.** ¿El filtro cubre a empleados y firmantes? | Solo suscriptores / todos | **Sí, a todos** | También son datos personales. Las herramientas ya los protegen por nombre de campo, pero dejan pasar un nombre suelto o una dirección dentro de un texto libre | `E3b` |
| **12.** ¿Guardia estricta o detector adicional? | Estricta / estricta y detector / solo detector | **Estricta desde el inicio;** el detector, apagado y evaluado después | En la guía, el detector no redujo las fugas: solo bajó los bloqueos de 12 a 9. **No es protección total:** se escaparon 2 de 24 textos | `E3b` |
| **13.** ¿`auditar_proyecto` de solo lectura? | Solo lectura / esperar a `E5` | **Cerrada por el código:** existe desde `E2a` como `audit_project` y solo lee | En `E5`, los borradores serán **otra** herramienta, de nivel A2 y con aprobación de una persona. `audit_project` no cambia | `E5a` |
| **14.** ¿Cuánto se guardan preguntas y sesiones? | Sin límite / 30 / 90 / 365 días | **90 días** por defecto; cada organización puede fijar entre 30 y 365. La persona puede borrar antes las suyas | Alcanza para revisar un caso sin acumular datos. El plazo es un criterio del producto, no un número que fije la ley: el Decreto 1377 pide un tiempo «razonable y necesario» | `E3a` |
| **15a.** ¿Quién ve el asistente? | Algunos roles / los cuatro | **Los cuatro**, cada uno solo con lo que ya puede ver y lanzar | `gerencia`, por ejemplo, consulta cierres pero no lanza análisis. El asistente no puede dar más permisos que la aplicación | `E3a`, `E3b` |
| **15b.** ¿Nube por organización o por pregunta? | Organización / pregunta / ambas | **Ambas:** la organización autoriza y la persona la elige en cada pregunta. Por defecto, local | Evita que autorizarla una vez mande todo afuera. El selector se construye solo si algún día se enciende | Posterior a `E3c` |
| **15c.** ¿Cuánto dura una aprobación pendiente? | 1 h / 24 h / sin límite | **24 horas.** Después vence y no se ejecuta | Cubre un cambio de turno. También vence si cambian el modelo hidráulico o las reglas. En `E3` no hay nada que aprobar: se usa desde `E5` | `E3a`, `E5a` |

**Sobre la 14, reglas para `E3a`:**

- El texto vive en tablas que sí se pueden borrar (`assistant_sessions`, `assistant_messages`), separadas por organización.
- `agent_ledger` es inmutable: **solo huellas**, nunca preguntas, respuestas ni motivos escritos a mano.
- La huella debe calcularse con una clave de la sesión que se borre junto con el texto. Hoy usa el número de ejecución, que queda
  en la misma fila y permite probar si una frase coincide.
- La pregunta tampoco va en los registros del sistema ni en los parámetros de las tareas.
- Los respaldos duran 30 días más por defecto, y los tres últimos siempre se conservan. Hay que decírselo a la persona.
- El procedimiento para conservar y borrar queda escrito, como pide el artículo 11 del Decreto 1377 de 2013.
- `verify_signature` sigue como está: devuelve la profesión del firmante, no su nombre ni su matrícula.

**Sobre la 15a, condición para abrir el asistente:** el servidor MCP solo sabe qué organización pregunta, no qué persona. Sin un
cambio, alguien limitado a una red podría leer las demás de su organización. `E3a` debe conservar el rol y las redes permitidas de
quien pregunta, y probarlo.

## Alternativas descartadas

- **Servidor del operador, solo CPU, como ruta principal:** nadie sabe cuál es, y el modelo competiría con las simulaciones.
- **Comprar una GPU ya:** sería gastar sin haber medido y sin cliente.
- **Empezar por la nube:** no funciona sin Internet (`R-PRI-04`) y el filtro no garantiza cero fugas (`R-PRI-03`).
- **vLLM desde el inicio:** pesa más, y su ventaja es atender a muchas personas con GPU.
- **Guardar las preguntas en `agent_ledger`:** no se podrían borrar.

## Consecuencias

- `E3a` y `E3b` pueden empezar sin comprar nada.
- `E3c` necesita un presupuesto pequeño para la máquina alquilada.
- Un segundo equipo trae más mantenimiento: actualizaciones, cortafuegos, clave y certificado.
- Con un equipo solo de procesador se atiende una pregunta a la vez; las demás esperan en fila.
- Alojar el modelo propio en un servidor de terceros no es la «nube» de este ADR, pero los datos sí salen del operador: exige
  contrato y revisión legal.

## Lo no verificado

- Precio de los equipos en Colombia: **Sin datos**. Hay que cotizar.
- Calidad y tiempos en el equipo final. Lo medido aquí fue en una máquina de 4 CPU, con 10 preguntas.
- Funcionamiento con GPU y con varias preguntas a la vez.
- La licencia del modelo que se use: se revisa en su ficha al elegirlo. Hoy hay candidatos Apache-2.0 en tres familias.
- La interpretación de la Ley 1581: se leyó la norma, pero esto es orientación. La lista para el abogado está en el
  [informe](../verificaciones/E3p_deliberacion.md#7-ley-1581-orientación-no-asesoría-legal).

## Qué haría revisar esta decisión

- Aparece un operador con servidor propio o con reglas de seguridad distintas.
- `E3c` no llega al 100 % en las métricas obligatorias con ningún modelo que quepa en el equipo.
- Cambia la licencia del modelo o del servidor elegido.
- El abogado pide otro plazo o considera que las huellas son datos personales.
- Alguna organización pide encender la nube.
