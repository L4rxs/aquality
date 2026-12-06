# Resolución 0330 de 2017 (RAS), con las modificaciones de la Resolución 0799 de 2021: extractos

> **Estado (5-dic-2026, F27): TEXTO LITERAL COTEJADO.**
> El usuario extrajo en su PC el texto oficial (compilación de la CRA con notas de vigencia, contrastada artículo por artículo con la Res. 0799 de 2021) y lo entregó en **[`RES_0330_2017_texto_literal.md`](RES_0330_2017_texto_literal.md)**, con la fuente, el SHA-256 de cada PDF y el método de extracción. Ese archivo es la cita: este resume, coteja y explica cómo lo aplica la plataforma. Si una cifra de aquí difiere de aquel, **manda el texto literal**.
> La revisión de Alembic `0008_cotejo_texto_literal` pone en cada regla normativa la cita literal (`audit_rules.texto_citado`), la marca `texto_literal_cotejado = TRUE` y confirma las cifras que el texto respalda.

## Tabla de cotejo (texto literal, 5-dic-2026)

"Valor del plan" es la tabla de decisiones de F27 en `docs/proximos-pasos/PLAN_MAESTRO.md` (fuentes secundarias). "Valor literal" sale de `RES_0330_2017_texto_literal.md`. Fechas de modificación: la Res. 0799 de 2021 se publicó en el Diario Oficial 51.895 del 21-dic-2021 (régimen de transición: art. 78, adicionado por la Res. 0548 de 2022).

| Regla | Valor del plan | Valor literal | Artículo | Resultado |
|---|---|---|---|---|
| Presión mínima dinámica | 10 mca hasta 12.500 hab.; 15 mca por encima | 10 m.c.a. "hasta 12.500 habitantes"; 15 m.c.a. "de más de 12.500". Parágrafo: hasta el 10 % del área con ≥ 8 / 12 m.c.a. y hasta el 5 % con ≥ 5 / 10 m.c.a. | 61 (no modificado por la 0799) | **Coincide** (las tolerancias ya se aplicaban desde 0007) |
| Presión estática máxima | 50 mca | 50 m.c.a. "para sistemas nuevos u optimizaciones". Parágrafo: 10 % del área de la zona de presión hasta 55 m.c.a. y 5 % hasta 60 m.c.a. | 62 (mod. art. 17 Res. 0799/2021) | **Coincide** |
| Diámetro mínimo | 75 mm urbano, 50 mm rural | "no deberá ser inferior a 75 mm para sectores urbanos, mientras que para sectores rurales no deberán ser inferiores a 50 ms [sic]. En caso contrario, se deben realizar los cálculos necesarios…" | 63 (mod. art. 76 Res. 0799/2021) | **Coincide**. Ver la interpretación 2 |
| Distancia entre hidrantes | 300 m residencial; en otras zonas, bomberos o prestador | 300 m "para zonas residenciales"; en zonas públicas, comerciales o industriales "determinada por el cuerpo de bomberos local, o en su defecto, por la entidad prestadora" | 71 (no modificado) | **Coincide**; desde F27b se comprueba como separación entre hidrantes (interpretación 6) |
| Caudal de incendio por hidrante | 5 L/s < 12.500 hab.; 10 L/s por encima | 5 L/s "poblaciones de diseño menores de 12.500"; 10 L/s "para poblaciones de diseño mayores" | 70 num. 1 (no modificado) | **Coincide** (el plan decía art. 71; ya corregido en 0007) |
| Hidrantes en uso simultáneo | 2 unifamiliar / 3 densa; umbral dudoso | Municipios < 12.500: 1. 12.500–60.000: 3 en zonas densas, multifamiliares, comerciales e industriales; 1 en unifamiliares. > 60.000: 3 y 2 | 70 nums. 2–4 (no modificado) | **Difiere del plan; coincide con lo que aplica la plataforma desde 0007** |
| Diámetro del hidrante | No estaba | 75 mm en zonas residenciales < 200 hab/ha y 100 mm en comerciales, industriales o residenciales de alta densidad, para tuberías de hasta 150 mm; 150 mm para tuberías ≥ 150 mm | 72 (no modificado) | **Nueva regla con cifras**: activa desde 0008 (`HIDRANTE_DIAMETRO`, `_DENSA`, `_TUB150`) |
| Dotación neta máxima | 140 / 130 / 120 L/hab·día | Tabla 1: < 1000 m s. n. m. 140; 1000 – 2000 m s. n. m. 130; > 2000 m s. n. m. 120 L/hab·día | 43 (no modificado) | **Coincide**: confirmada |
| K1 / K2 | ≤ 1,3 / 1,6 hasta 12.500; ≤ 1,2 / 1,5 por encima | "menores o iguales de 12.500 habitantes […] K1 ≤ 1.3, K2 ≤ 1.6"; "mayores de 12.500 […] K1 ≤ 1.2, K2 ≤ 1.5" | 47 par. 2 (no modificado) | **Coincide**: confirmadas |
| Pérdidas técnicas de diseño | ≤ 25 % | "no deberá superar el 25%" | 44, parágrafo (no modificado) | **Coincide**: confirmada |
| Velocidad de lavado | 1,8 m/s, de operación | "no será inferior a 1.8 m/s", con hidrantes, válvulas especiales o tapones en puntos muertos | 92A (adicionado por art. 24 Res. 0799/2021) | **Coincide**; operación: observación, no rechaza |
| Velocidad mínima y máxima en servicio | Criterio técnico (0,5 y 3,0 m/s) | La norma no las fija para la red de distribución; 0,5 m/s es del art. 56 (aducción y conducción) | 56 (mod. art. 15 Res. 0799/2021) | **Coincide** (criterio) |
| Presión residual en incendio | Criterio técnico (10 mca) | No la fija ningún artículo (el art. 57 num. 6 remite a los arts. 70–72) | 57 num. 6 | **Coincide** (criterio) |
| Caudal de incendio y QMH | El motor suma el incendio a la QMH | "No corresponde a un caudal adicional al Caudal Máximo Horario de diseño" | 256 (definiciones, mod. art. 71 Res. 0799/2021) | **Interpretación declarada** en el dictamen (ver la interpretación 1) |
| Edad máxima del agua | Criterio técnico (72 h) | — | — | Criterio: nada que cotejar |
| Caída de presión por empalme | Criterio técnico (2 mca) | — | — | Criterio: nada que cotejar |
| Sectorización | No estaba | Texto vigente de la 0799 (la compilación de la CRA trae por error el de 2017) | 58 (mod. art. 75 Res. 0799/2021) | Referencia: se importan los sectores de `[TAGS]`, no se evalúan como regla |
| Volumen de tanque para incendios | No estaba | +25 / 20 / 15 % según riesgo alto / medio / bajo (Ley 1523 de 2012, NSR-10 J.3.3) | 81, parágrafo | Referencia: **no se evalúa** (el proyecto no declara el nivel de riesgo) |

### Interpretaciones que debe asumir el ingeniero firmante

1. **Incendio y QMH:** el art. 256 dice que el caudal de incendio no es adicional al QMH. El motor lo suma en la hora de máximo consumo (lectura más exigente) y el dictamen lo declara.
2. **Diámetro mínimo:** el art. 63 admite un diámetro menor "en caso contrario" si se hacen los cálculos que garanticen las condiciones mínimas. La plataforma no puede verificar esos cálculos: un diámetro menor sigue saliendo como incumplimiento, y el ingeniero puede justificarlo en su firma o en un nuevo dictamen.
3. **Umbral de 12.500 hab.:** el art. 61 dice "hasta 12.500" en el texto y "menos de 12.500" en el parágrafo; el art. 70 dice "menores de" y "mayores"; el art. 47, "menores o iguales". La plataforma asigna exactamente 12.500 hab. al grupo menor en los arts. 47, 61 y 70 num. 1, y al intermedio en los nums. 2–4 del art. 70 ("entre 12.500 y 60.000").
4. **Población del art. 70:** los nums. 2–4 hablan de la población del municipio; la plataforma usa la población de diseño del proyecto.
5. **Densidad del art. 72:** si el proyecto no declara la densidad, se supone < 200 hab/ha en zona unifamiliar y ≥ 200 en multifamiliar, y el hallazgo es observación. La zona pública no aparece en el art. 72: se aplica el valor de zonas comerciales, como observación.
6. **Art. 71, separación entre hidrantes (F27b, D-F11-7):** el texto dice "La distancia máxima **entre hidrantes** debe ser de 300 m para zonas residenciales". La regla normativa `HIDRANTE_DIST_MAX` comprueba la separación entre hidrantes **consecutivos**, medida **por la red** (suma de longitudes de tubería, más exigente que la línea recta): el árbol de expansión mínima de los hidrantes del proyecto no puede tener tramos de más de 300 m (en zonas no residenciales, el valor del cuerpo de bomberos o del prestador). Solo cuentan los hidrantes del proyecto. Sin hidrantes en más de 300 m de tubería, incumple (art. 70 num. 2: todo incendio "debe ser atendido mínimo por un (1) hidrante", leído con el 71); con un solo hidrante no hay separación que medir. La **cobertura** (ningún nudo a más de 150 m de un hidrante), que antes era la regla normativa, es ahora el criterio técnico `HIDRANTE_COBERTURA`: solo observaciones.
7. **Demanda existente reemplazada (F27b, D-F11-8):** al acoplar una ampliación, el informe previo propone los nudos de la red existente con demanda dentro del área del proyecto (envolvente convexa de sus nudos con un margen igual al radio de empalme). Es una propuesta: el usuario confirma cuáles atiende ahora el proyecto, y solo esos se ponen en demanda cero en la copia en memoria del modelo acoplado (la red activa no cambia). El dictamen lista los nudos y los L/s descontados.
8. **Art. 61 sobre los usuarios existentes (F27b, D-F11-9):** las bandas del parágrafo se aplican al impacto del proyecto sobre la red existente con la misma medida de área (Σ L/2) y el mínimo según la población de la red existente. El "área total" es el área servida de la red existente, y **solo cuenta el área que el proyecto lleva por debajo de cada banda** (presión sin el proyecto ≥ límite > presión con el proyecto). Los déficits anteriores al proyecto se informan pero no se le atribuyen: contar toda el área bajo el mínimo rechazaría cualquier acople a una red con déficit previo por algo que el proyecto no causa. Un nudo llevado bajo la última banda (5 / 10 mca) siempre incumple.
9. **Nudos sin servicio por diseño (F27b, D-F11-10):** un nudo sin camino a un embalse o tanque cuando se quitan los enlaces cerrados en el `.inp` (válvula o empalme cerrado a propósito) no se evalúa por presión; si tiene demanda, queda como observación.

La revisión `0013_auditoria_acoplada` sube la versión de `HIDRANTE_DIST_MAX` y de `P_MIN_DIN_*` y agrega `HIDRANTE_COBERTURA`: el conjunto de reglas cambia de versión y queda **sin aval** hasta que un ingeniero lo avale. Los documentos firmados no cambian.

## Cómo se mide el "área" de las tolerancias (arts. 61 y 62)

La norma admite que una parte del **área** quede por debajo de la presión mínima o por encima de la máxima, dentro de unas bandas. Un modelo de EPANET no trae el área de servicio de cada nudo, así que la plataforma la mide así, y lo declara en el dictamen:

- **Área de cada nudo = la mitad de la longitud de las tuberías que llegan a él** (Σ L/2). En una red de distribución, la tubería sigue las calles, y la longitud de calle servida es la mejor medida del área servida que hay en un `.inp`.
  - No se cuenta por nudos: un tramo modelado con muchos nudos pesaría más que uno igual con pocos.
  - No se pondera por demanda: un sector con poca demanda declarada sigue siendo área servida.
- Entran las uniones del proyecto (los hidrantes también). No entran tanques ni embalses.
- **Fracción** = área de los nudos en la banda ÷ área de todas las uniones evaluadas.
- Art. 61: se evalúa en la hora de máximo consumo (QMH). Art. 62: en el escenario estático (demanda nula y tanques llenos).
- **Las bandas se anidan** (lectura más exigente, compatible con el parágrafo literal de los arts. 61 y 62). Con mínimo de 10 mca:
  - toda la red ≥ 5 mca;
  - bajo 10 mca, a lo sumo el 10 % del área;
  - bajo 8 mca, a lo sumo el 5 % del área.

  Con mínimo de 15 mca, las bandas son 12 y 10 mca. Para la máxima de 50 mca:
  - toda la red ≤ 60 mca;
  - sobre 50 mca, a lo sumo el 10 % del área;
  - sobre 55 mca, a lo sumo el 5 % del área.
- Un nudo fuera del límite pero dentro de una banda que cumple su tolerancia es una **observación** ("dentro de la tolerancia del art. 61: x % del área"). Si una banda supera su porcentaje, o un nudo cae fuera de la última banda, sus nudos son **incumplimientos**.

## Texto literal

Está en [`RES_0330_2017_texto_literal.md`](RES_0330_2017_texto_literal.md) (arts. 43, 44, 47, 56, 57, 58, 61, 62, 63, 70, 71, 72, 81, 89, 92A y 256), con la fuente, la fecha de descarga (4-dic-2026), el SHA-256 de los PDF y la nota sobre el error del art. 58 en la compilación de la CRA. No se copia aquí para que haya una sola fuente.
