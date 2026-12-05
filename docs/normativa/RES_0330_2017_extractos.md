# Resolución 0330 de 2017 (RAS), con las modificaciones de la Resolución 0799 de 2021: extractos

> **Estado (5-dic-2026, F27 paso 0B): TEXTO LITERAL PENDIENTE.**
> El mensaje del usuario traía el marcador `[PEGAR AQUÍ EL CONTENIDO COMPLETO DE RES_0330_extractos.md]` en lugar del texto, y desde la nube no se llega a las fuentes oficiales (la CRA y la Alcaldía de Bogotá están bloqueadas). **Este archivo no reproduce el texto oficial y no inventa ninguna cifra.** Cuando el usuario lo entregue, se pega abajo, en "Texto literal", tal cual, y se vuelve a hacer el cotejo. Si una cifra del texto difiere de lo que aplica la plataforma, **manda el texto** (regla del plan, F27).

## Precisiones del usuario (5-dic-2026), en sus palabras

El usuario extrajo el texto en su PC "desde la fuente oficial (la compilación de la CRA, cotejada con la Res. 0799 de 2021)" y adelantó estas precisiones, que la plataforma ya aplica:

- art. 61: presión mínima 10/15 mca, con tolerancias por área (hasta el 10 % con ≥ 8/12 y hasta el 5 % con ≥ 5/10);
- art. 62 (mod. 0799): 50 mca, con 10 % hasta 55 y 5 % hasta 60;
- K1 y K2 en el art. 47, parágrafo 2;
- caudal de hidrantes y número de hidrantes simultáneos en el art. 70 (por población del municipio y tipo de zona: menos de 12.500 → 1; 12.500–60.000 → 3 en zonas densas o comerciales y 1 en unifamiliares; más de 60.000 → 3 y 2);
- distancia de 300 m solo en zona residencial (art. 71);
- diámetro del hidrante según el art. 72;
- art. 92A (adicionado por la 0799): velocidad ≥ 1,8 m/s para lavado, que es una regla de operación;
- la norma no fija velocidades de diseño en la red ni presión residual en incendio;
- art. 58 (sectorización): usa el texto vigente de la 0799, no el de la compilación.

## Tabla de cotejo

"Valor del plan" es la tabla de decisiones de F27 en `docs/proximos-pasos/PLAN_MAESTRO.md` (fuentes secundarias: compilaciones de la CRA, el ICBF, el SENA y el SUIT). "Valor literal" debería salir del texto oficial; mientras no llegue, se anota la precisión del usuario y se marca **sin texto literal**.

| Regla | Valor del plan | Valor literal | Artículo | Resultado |
|---|---|---|---|---|
| Presión mínima dinámica | 10 mca hasta 12.500 hab.; 15 mca por encima; sin tolerancia | Sin texto literal. Precisión: 10/15 mca, con hasta el 10 % del área ≥ 8/12 y hasta el 5 % ≥ 5/10 | 61 | **Difiere**: faltaban las tolerancias por área |
| Presión estática máxima | 50 mca; sin tolerancia | Sin texto literal. Precisión: 50 mca, con hasta el 10 % del área hasta 55 y el 5 % hasta 60 | 62 (mod. 0799) | **Difiere**: faltaban las tolerancias por área |
| Diámetro mínimo | 75 mm urbano, 50 mm rural | Sin texto literal ni precisión | 63 (mod. 0799) | **Sin cotejar**: se aplica el valor del plan, marcado "sin texto literal" |
| Distancia entre hidrantes | 300 m en zona residencial; en otras zonas, el valor del cuerpo de bomberos o del prestador | Sin texto literal. Precisión: 300 m solo en zona residencial | 71 | **Coincide** |
| Caudal de incendio por hidrante | 5 L/s por debajo de 12.500 hab., 10 L/s por encima | Sin texto literal. Precisión: está en el art. 70, por población y tipo de zona (no da las cifras) | 70 (el plan decía 71) | **Difiere el artículo**; las cifras quedan sin cotejar |
| Hidrantes en uso simultáneo | 2 en residencial unifamiliar y 3 en zonas densas; umbral dudoso | Sin texto literal. Precisión: < 12.500 hab. → 1; 12.500–60.000 → 3 en zonas densas o comerciales y 1 en unifamiliares; > 60.000 → 3 y 2 | 70 (el plan decía 71) | **Difiere**: el artículo y el número de hidrantes |
| Diámetro del hidrante | No estaba en la tabla | Sin texto literal. Precisión: lo fija el art. 72 (no da la cifra) | 72 | **Nueva regla** sin valor: no se evalúa hasta tener el texto |
| Dotación neta máxima | 140 / 130 / 120 L/hab·día bajo 1.000 m, entre 1.000 y 2.000 m y sobre 2.000 m s. n. m. | Sin texto literal ni precisión | 43 | **Sin cotejar** |
| K1 / K2 | ≤ 1,3 / 1,6 hasta 12.500 hab.; ≤ 1,2 / 1,5 por encima | Sin texto literal. Precisión: art. 47, parágrafo 2 (no da las cifras) | 47 par. 2 (el plan dudaba entre 44 y 47) | **Artículo resuelto**; las cifras quedan sin cotejar |
| Pérdidas técnicas de diseño | ≤ 25 % | Sin texto literal ni precisión | 44 | **Sin cotejar** |
| Velocidad de lavado | La red puede alcanzar 1,8 m/s (Res. 0799); no es límite en servicio | Sin texto literal. Precisión: art. 92A, adicionado por la 0799, regla de **operación** | 92A | **Coincide el valor**; es de operación: produce observación, no rechaza un diseño |
| Velocidad mínima y máxima en servicio | Criterio técnico (0,5 y 3,0 m/s) | Precisión: la norma no las fija | — | **Coincide** (criterio) |
| Presión residual en incendio | Criterio técnico (10 mca) | Precisión: la norma no la fija | — | **Coincide** (criterio) |
| Edad máxima del agua | Criterio técnico (72 h) | — | — | Criterio: no hay nada que cotejar |
| Caída de presión por empalme | Criterio técnico (2 mca) | — | — | Criterio: no hay nada que cotejar |
| Sectorización | No estaba en la tabla | Precisión: art. 58 en el texto vigente de la 0799, no el de la compilación | 58 (mod. 0799) | **Referencia nueva** sin texto: la plataforma importa los sectores de `[TAGS]` (paso 0A) pero no los evalúa como regla |

## Cómo se mide el "área" de las tolerancias (arts. 61 y 62)

La norma admite que una parte del **área** quede por debajo de la presión mínima o por encima de la máxima, dentro de unas bandas. Un modelo de EPANET no trae el área de servicio de cada nudo, así que la plataforma la mide así, y lo declara en el dictamen:

- **Área de cada nudo = la mitad de la longitud de las tuberías que llegan a él** (Σ L/2). En una red de distribución, la tubería sigue las calles, y la longitud de calle servida es la mejor medida del área servida que hay en un `.inp`.
  - No se cuenta por nudos: un tramo modelado con muchos nudos pesaría más que uno igual con pocos.
  - No se pondera por demanda: un sector con poca demanda declarada sigue siendo área servida.
- Entran las uniones del proyecto (los hidrantes también). No entran tanques ni embalses.
- **Fracción** = área de los nudos en la banda ÷ área de todas las uniones evaluadas.
- Art. 61: se evalúa en la hora de máximo consumo (QMH). Art. 62: en el escenario estático (demanda nula y tanques llenos).
- **Las bandas se anidan** (lectura más exigente; queda por confirmar con el texto literal). Con mínimo de 10 mca:
  - toda la red ≥ 5 mca;
  - bajo 10 mca, a lo sumo el 10 % del área;
  - bajo 8 mca, a lo sumo el 5 % del área.

  Con mínimo de 15 mca, las bandas son 12 y 10 mca. Para la máxima de 50 mca:
  - toda la red ≤ 60 mca;
  - sobre 50 mca, a lo sumo el 10 % del área;
  - sobre 55 mca, a lo sumo el 5 % del área.
- Un nudo fuera del límite pero dentro de una banda que cumple su tolerancia es una **observación** ("dentro de la tolerancia del art. 61: x % del área"). Si una banda supera su porcentaje, o un nudo cae fuera de la última banda, sus nudos son **incumplimientos**.

## Texto literal

_Pendiente: el usuario lo entrega y se pega aquí tal cual, con el número de cada artículo y la fecha de su modificación._
