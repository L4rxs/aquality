# 0017 — Art. 61 en el proyecto e impacto incremental sobre los usuarios existentes

**Estado.** Aceptada (F24c, defecto D-M2-5 de la verificación en el PC previa a M2).

**Naturaleza del criterio.** Este ADR recoge un **criterio técnico de ingeniería** propuesto
por el **ingeniero civil revisor** de la plataforma y aprobado por el usuario el
12-dic-2026. **No es una interpretación jurídica** de la Resolución 0330 de 2017: la norma
no dice cómo juzgar el efecto de un proyecto nuevo sobre usuarios que ya están conectados,
y ese vacío se llena aquí con criterio de ingeniería, editable y trazable.

**Texto literal del art. 61** (`docs/normativa/RES_0330_2017_texto_literal.md`):

> ARTÍCULO 61. PRESIONES DE SERVICIO MÍNIMAS EN LA RED DE DISTRIBUCIÓN. La presión dinámica
> mínima en la red de distribución debe ser de 10 m.c.a. en sistemas con poblaciones de
> diseño de hasta 12.500 habitantes. Para poblaciones de diseño de más de 12.500 habitantes
> la presión dinámica mínima debe ser de 15 m.c.a.
>
> PARÁGRAFO. El área a abastecer con una presión dinámica inferior puede corresponder hasta
> el 10% del área total, siempre que la presión mínima sea superior o igual a 8 m.c.a. para
> poblaciones de diseño de menos de 12.500 habitantes y de 12 m.c.a. para poblaciones de
> diseño mayor a 12.500 habitantes. Se puede abastecer con una presión dinámica hasta el 5%
> del área total, siempre que la presión mínima sea superior o igual a 5 m.c.a. para
> poblaciones de diseño de menos de 12.500 habitantes y de 10 m.c.a. para poblaciones de
> diseño mayor a 12.500 habitantes.

**Contexto.** En la verificación previa a M2 (D-M2-5), las cinco auditorías de Acacias
salían RECHAZADAS por la regla `EMPALME_DELTA_MAX`: cualquier caída de presión de un
usuario existente por encima de un umbral fijo rechazaba el proyecto, aunque el usuario
siguiera muy por encima del mínimo, y al revés, una caída pequeña que cruzaba el mínimo
quedaba oculta. Además el art. 61 se verificaba con la media diaria y mezclando los nudos
de frontera del proyecto (D-M2-6).

**Decisión.**

1. **Cumplimiento normativo (art. 61, no editable por el ingeniero).**
   - Se verifica en la **hora de máxima demanda**, no con la media diaria.
   - Las tolerancias del parágrafo se miden sobre el **área** (cada nudo representa la
     mitad de la longitud de sus tramos, Σ L/2).
   - Más de 12.500 habitantes: 15 mca; hasta 10 % del área entre 12 y 15; hasta 5 % entre
     10 y 12; sin tolerancia bajo 10. Hasta 12.500: 10 mca; 10 % hasta 8; 5 % hasta 5.
   - La población es la **población de diseño del sistema**. Si la red existente no la
     declara, el informe previo la marca como **parámetro por confirmar**
     (`POBLACION_SISTEMA_POR_CONFIRMAR`) y el impacto queda sin evaluar.
   - Se aplica a los nudos de consumo del proyecto, sin los nudos de frontera (D-M2-6).
   - Si el proyecto incumple, el veredicto es **RECHAZADO**.

2. **Impacto incremental (criterio técnico, editable por versión de reglas).** Para cada
   usuario existente, en la hora de máxima demanda: presión **A** (sin el proyecto), **B**
   (con el proyecto), variación absoluta y porcentual. Clases de caída (reglas
   `EMPALME_CAIDA_MENOR` 0,05 m, `EMPALME_CAIDA_REVISION` 0,10 m,
   `EMPALME_CAIDA_SIGNIFICATIVA` 0,30 m):
   despreciable < 0,05; menor 0,05–0,10; requiere revisión 0,10–0,30; significativa > 0,30.
   **Un umbral de variación nunca oculta un cruce de límite**: todo usuario que pasa por
   debajo de 15/12/10 (o 10/8/5) queda marcado, sea cual sea la caída. Se informa el
   aumento del área en cada banda del parágrafo y, aparte, el **déficit preexistente**
   (usuarios que ya estaban bajo el límite sin el proyecto). `EMPALME_DELTA_MAX` queda
   inactiva (se conserva para los dictámenes antiguos).

3. **Veredicto.**
   - **APROBADO**: el proyecto cumple y ningún usuario existente cruza un límite ni cae
     ≥ 0,10 m.
   - **APROBADO CON OBSERVACIONES** (requiere revisión técnica): hay cruces con caída
     < 0,10 m, o caídas ≥ 0,10 m sin nadie por debajo del límite absoluto (10 mca con más
     de 12.500 habitantes; 5 mca hasta 12.500). El dictamen dice "requiere revisión
     técnica" y lista los usuarios.
   - **RECHAZADO**: el proyecto incumple un artículo normativo, o lleva a usuarios
     existentes por debajo del límite absoluto con una caída ≥ 0,10 m.
   - **Excepción justificada**, solo para este último caso: el ingeniero firmante puede
     emitir APROBADO CON OBSERVACIONES con justificación técnica y medidas de mitigación
     obligatorias (mínimo 20 caracteres cada una), reautenticándose y con perfil
     profesional habilitado para firmar. Queda en la bitácora
     (`auditoria_excepcion_justificada`) con su nombre y matrícula; el dictamen muestra el
     veredicto automático original y la excepción. Un incumplimiento del propio proyecto no
     admite excepción.

4. **Indicadores complementarios** (no deciden): media diaria y mínimo del periodo simulado,
   con y sin proyecto, por usuario afectado, visibles en el dictamen y en `/auditoria`.

5. **Separación de parámetros.** El ingeniero ajusta los umbrales técnicos (lo que crea una
   versión nueva del conjunto de reglas, sin aval) y justifica excepciones. Los requisitos
   normativos solo los cambia el administrador, con el artículo de origen y una
   justificación del cambio; el intento de un no administrador devuelve 403 y queda en la
   bitácora (`regla_normativa_denegada`). Todo cambio conserva los resultados originales,
   el historial y la justificación.

**Consecuencias.**

- La migración `0019_impacto_incremental_empalme` crea las tres reglas técnicas, anota el
  criterio en `P_MIN_DIN_*`, desactiva `EMPALME_DELTA_MAX` y añade
  `auditoria_corridas.veredicto_automatico` y `excepcion`. El conjunto de reglas resultante
  es una **versión nueva sin aval**, y el dictamen lo dice. Los dictámenes ya firmados no
  cambian.
- El corpus sintético `tests/corpus/generar_acoplados.py` (`CASOS_IMPACTO`) fija un caso por
  rama del veredicto (`tests/test_f24c_impacto.py`).
- Resultado esperado en la próxima verificación de Acacias en el PC: Z1 diseño APROBADO
  CON OBSERVACIONES; Z1 con errores RECHAZADO; Z1 con refuerzo APROBADO CON OBSERVACIONES;
  Z4 hipotética RECHAZADO; Z4 con refuerzo RECHAZADO salvo excepción justificada.
