# Resolución 0330 de 2017 (RAS) — extractos literales

**Fuente principal:** compilación de la CRA con notas de vigencia (incluye las modificaciones de la Res. 0799 de 2021, la corrección de la Res. 0908 de 2021 y el transitorio de la Res. 0548 de 2022).
- URL: https://normas.cra.gov.co/gestor/docs/pdf/resolucion_minviviendact_0330_2017.pdf — descargado el 2026-12-04, 231 págs.
- Archivo: `res0330_cra.pdf` (SHA-256 `6a24cbf7ffc1a8f8214528e73693abdf79978a71e26ca057b59a15625bec5dda`); texto extraído en `res0330_cra.txt`.

**Contraste:** texto de la Res. 0799 de 2021 (CRA), https://normas.cra.gov.co/gestor/docs/pdf/resolucion_minviviendact_0799_2021.pdf
- Archivo: `res0799_2021_cra.pdf` (83 págs., SHA-256 `04d1703075c3272ede2153f3c4db432241d4229ad4a23f57a8dae1054ad45379`); texto en `res0799_2021_cra.txt`.
- No se usó el compilatorio de minvivienda.gov.co: el de la CRA bastó y se contrastó artículo por artículo con la 0799.

**Método:** texto extraído con pdf.js y copiado tal cual (las líneas citadas salen del .txt con `sed`, sin transcribir a mano). Solo la ecuación del art. 44 es imagen en el PDF; se leyó en la página renderizada (`res0330_pag42_art44.png`). "Pág." es la página del PDF de la CRA.

**¿Qué modificó la Res. 0799 de 2021?** Según su art. 77 y sus arts. 1–76: de los artículos de este extracto, modificó el **56** (art. 15), el **62** (art. 17), el **63** (art. 76), el **64** (art. 18), el **89** (art. 23), el **256** (definiciones, art. 71) y **adicionó el 92A** (art. 24). También modificó el **58** (art. 75). **No modificó** los arts. 43, 44, 47, 57, 61, 70, 71 ni 72: se citan en su texto original de 2017.

> ⚠ **Error de la compilación de la CRA:** el art. 58 aparece con el texto original de 2017, sin nota de vigencia, aunque el art. 75 de la Res. 0799 lo modificó. Abajo se cita el texto vigente tomado de la propia 0799.

---

## Art. 43 — Dotación neta máxima (pág. 42) — NO modificado por la 0799
> ARTÍCULO 43. DOTACIÓN NETA MÁXIMA. La dotación neta debe determinarse haciendo
> uso de información histórica de los consumos de agua potable de los suscriptores, disponible por
> parte de la persona prestadora del servicio de acueducto o, en su defecto, recopilada en el
> Sistema Único de Información (SUI) de la Superintendencia de Servicios Públicos Domiciliarios
> (SSPD), siempre y cuando los datos sean consistentes. En todos los casos, se deberá utilizar un
> valor de dotación que no supere los máximos establecidos en la Tabla 1.
> 
> Tabla 1. Dotación neta máxima por habitante según la altura sobre el nivel del mar de la
> zona atendida
> 
> ALTURA PROMEDIO SOBRE EL NIVEL DEL MAR
> DE LA ZONA ATENDIDA
> 
> DOTACIÓN NETA MÁXIMA
> (L/HAB*DÍA)
> 
> \> 2000 m s. n. m. 120
> 
> 1000 – 2000 m s. n. m. 130
> 
> \< 1000 m s. n. m. 140
> 
> PARÁGRAFO. Para efectos de realizar la equivalencia entre suscriptor y la dotación neta de la
> tabla anterior, se tendrá en cuenta el promedio de habitantes por vivienda determinado en el
> censo DANE inmediatamente anterior para la población objetivo urbana o rural.

## Art. 44 — Dotación bruta y porcentaje máximo de pérdidas (págs. 42–43) — NO modificado por la 0799
> ARTÍCULO 44. DOTACIÓN BRUTA. La dotación bruta para el diseño de cada uno de los
> componentes que conforman un sistema de acueducto se debe calcular conforme a la siguiente
> ecuación:
> 
>
> [ecuación, imagen en el PDF:] **D<sub>bruta</sub> = d<sub>neta</sub>/(1 − %p)**
>
> 
> Dbruta: Dotación bruta
> 
> dneta: Dotación neta
> 
> %p: Porcentaje de pérdidas técnicas máximas para diseño.
> 
> PARÁGRAFO. El porcentaje de pérdidas técnicas máximas en la ecuación anterior engloba el
> total de pérdidas esperadas en todos los componentes del sistema (como conducciones,
> aducciones y redes), así como las necesidades de la planta de tratamiento de agua potable, y no
> deberá superar el 25%.

## Art. 47 — Caudales de diseño, con K1 y K2 (pág. 45) — NO modificado por la 0799

K1 y K2 **no están en el art. 44**: están en el parágrafo 2 del art. 47.

> ARTÍCULO 47. CAUDALES DE DISEÑO. Los caudales de diseño de cada uno de los
> componentes del sistema de acueducto, según las variaciones diarias y horarias que pueden
> presentar, se establecen en la Tabla 2.
> 
> Tabla 2. Caudales de Diseño
> 
> COMPONENTE CAUDAL DE DISEÑO
> 
> Captación fuente superficial Hasta 2 veces QMD
> 
> Captación fuente subterránea QMD
> 
> Desarenador QMD
> 
> Aducción QMD
> 
> Conducción QMD
> 
> Tanque QMD
> 
> Red de Distribución QMH
> 
> PARÁGRAFO 1o. El caudal de diseño para captación de fuentes superficiales será hasta 2 veces
> el QMD; pero el excedente debe devolverse a la fuente.
> 
> PARÁGRAFO 2o. Los factores de mayoración K1 y K2 deben calcularse para cada caso con
> base en los registros históricos de macromedición. En condiciones excepcionales en las que
> dicha información no esté disponible, debe justificarse la selección de los valores empleados.
> Para poblaciones menores o iguales de 12.500 habitantes, al periodo de diseño, en ningún caso
> el factor K1 será superior a 1.3 ni el factor K2 superior a 1.6. Para poblaciones mayores de 12.500
> habitantes, al periodo de diseño, en ningún caso el factor K1 será superior a 1.2 ni el factor K2
> superior a 1.5.
> 
> PARÁGRAFO 3o. En aquellos casos en que se cuente con sistemas de bombeo en la aducción,
> el caudal de diseño corresponde al caudal máximo diario (QMD) proyectado al período de diseño,
> afectado por el porcentaje de horas diarias de bombeo.
> 

## Art. 56 — Aducción y conducción: velocidad mínima (págs. 48–50) — MODIFICADO por el art. 15 de la Res. 0799 de 2021

Solo el fragmento sobre velocidad y presiones. **Aplica a aducciones y conducciones, no a la red de distribución.**

> SISTEMAS DE TRANSPORTE Y DISTRIBUCIÓN.
> ARTÍCULO 56. ADUCCIÓN Y CONDUCCIÓN. <Artículo modificado por el artículo 15 de la
> Resolución 799 de 2021. El nuevo texto es el siguiente:> Los sistemas de aducción y conducción
> […]
> La velocidad mínima debe ser de 0.5 m/s, o aquella que genere un esfuerzo cortante en la pared
> de la tubería mínimo de 1,50 Pa, mientras que la velocidad máxima no deberá sobrepasar los
> límites de velocidad recomendados para el material del ducto a emplear y/o los accesorios
> correspondientes.
> La tubería seleccionada deberá soportar la sumatoria de las presiones dinámicas y la máxima
> sobrepresión ocurrida por causas de un fenómeno de golpe de ariete, esto afectado por un factor
> de seguridad que dependerá del tipo de sistema: 1,3 para sistemas por bombeo y 1,1 para
> sistemas por gravedad.
> […]
> Se deberá garantizar una presión dinámica mínima de cinco (5) metros en los puntos topográficos
> más elevados, tomando como referencia la cota clave del ducto.

Texto original de 2017 (antes de la 0799), mismo punto:

> La velocidad mínima debe ser de 0.5 m/s, mientras que la velocidad máxima no deberá sobrepasar los límites
> de velocidad recomendados para el material del ducto a emplear y/o los accesorios correspondientes.
> La presión que debe soportar la tubería, incluyendo la onda de sobrepresión que genera el golpe de ariete, en
> ningún caso deberá exceder la presión de trabajo recomendada por el fabricante del ducto. La onda de
> subpresión no debe generar presiones manométricas inferiores a 10 mca.

## Art. 57 — Modelación de redes de distribución, num. 6: escenario de incendio (pág. 52) — NO modificado por la 0799
> ARTÍCULO 57. MODELACIÓN DE REDES DE DISTRIBUCIÓN DE AGUA. Todos los
> sistemas de redes de distribución deben contar con un modelo hidráulico, a través del cual se
> pueda predecir el comportamiento frente a diferentes condiciones operativas, de mantenimiento o
> de expansión. Deben tenerse en cuenta las siguientes consideraciones:
> 1. La modelación debe realizarse en período extendido, con frecuencia horaria, incorporando en
> los nodos los patrones de consumo medidos en campo. En condiciones excepcionales en las que
> dicha información no esté disponible, debe justificarse la selección de los patrones empleados.
> 2. Los programas utilizados para la modelación hidráulica deben incorporar el método del
> gradiente para sus cálculos.
> 3. Todos los modelos hidráulicos deben estar calibrados y validados, con base en las series
> disponibles de presión, caudal y niveles de tanques.
> 4. La validación de los modelos hidráulicos debe realizarse con una frecuencia mínima de cinco
> años, o cada que se realice un cambio que afecte sustancialmente las condiciones operativas del
> sistema.
> 5. El diseño de la red debe contemplar los sitios de salida para mediciones piezométricas, de
> caudal y puntos de muestreo en red de distribución.
> 6. Se deberá implementar un escenario de modelación que contemple la operación de la red de
> distribución bajo la premisa de contingencia por incendio; para lo cual se deben tener en cuenta
> las disposiciones contempladas en los artículos 70, 71 y 72 de la presente resolución.
> 
> PARÁGRAFO. Para la implementación de los requisitos 3 y 4, tendrán un plazo de cinco años las
> poblaciones al periodo de diseño, menores o iguales a 60.000 habitantes y de tres años, las
> poblaciones mayores a dicho límite.

## Art. 58 — Sectorización hidráulica — MODIFICADO por el art. 75 de la Res. 0799 de 2021 (texto vigente tomado de la 0799, pág. 81–82)
> “Artículo 58. Sectorización hidráulica. Todas las redes deben estar sectorizadas con el fin de
> lograr la racionalización del servicio. El diseño de la sectorización debe estar basado en los
> resultados obtenidos en la modelación hidráulica, en la cual se establezcan los límites mínimos y
> máximos de presiones para garantizar el correcto funcionamiento del sistema. Cada sector de la red
> se debe encontrar definido y aislado hidráulicamente de otros sectores. La sectorización tiene como
> objetivos:
> a) Controlar fugas en las zonas de presión
> b) Controlar la presión en diferentes zonas.
> c) Facilitar las labores de mantenimiento preventivo programado.
> d) Controlar el agua no contabilizada.
> 
> e) Optimizar la operación del servicio
> f) Prever la concesión de la operación de la red a diferentes empresas prestadoras del servicio.
> 
> PARÁGRAFO. Todos los sectores hidráulicos definidos deben contar con equipos de medición de
> caudal en todas las entradas, así como en todas las salidas hacia otros sectores”.

## Art. 61 — Presiones de servicio mínimas (págs. 54–55) — NO modificado por la 0799
> ARTÍCULO 61. PRESIONES DE SERVICIO MÍNIMAS EN LA RED DE DISTRIBUCIÓN. La
> presión dinámica mínima en la red de distribución debe ser de 10 m.c.a. en sistemas con
> 
> poblaciones de diseño de hasta 12.500 habitantes. Para poblaciones de diseño de más de 12.500
> habitantes la presión dinámica mínima debe ser de 15 m.c.a.
> 
> PARÁGRAFO. El área a abastecer con una presión dinámica inferior puede corresponder hasta el
> 10% del área total, siempre que la presión mínima sea superior o igual a 8 m.c.a. para
> poblaciones de diseño de menos de 12.500 habitantes y de 12 m.c.a. para poblaciones de diseño
> mayor a 12.500 habitantes.
> Se puede abastecer con una presión dinámica hasta el 5% del área total, siempre que la presión
> mínima sea superior o igual a 5 m.c.a. para poblaciones de diseño de menos de 12.500
> habitantes y de 10 m.c.a. para poblaciones de diseño mayor a 12.500 habitantes.
> 
> Doctrina Concordante
> 
> Concepto SUPERSERVICIOS 69 de 2020

## Art. 62 — Presiones de servicio máximas (pág. 55) — MODIFICADO por el art. 17 de la Res. 0799 de 2021
> ARTÍCULO 62. PRESIONES DE SERVICIO MÁXIMAS EN LA RED DE DISTRIBUCIÓN.
> 
> <Artículo modificado por el artículo 17 de la Resolución 799 de 2021. El nuevo texto es el
> siguiente:> A partir de la expedición de la presente resolución, para sistemas nuevos u
> optimizaciones, la presión estática máxima debe ser de 50 m.c.a. Para cumplir con esta
> condición, la red de distribución debe estar subdividida en tantas zonas de presión como se
> requieran.
> 
> PARÁGRAFO. En una misma zona de presión se pueden presentar presiones estáticas mayores
> a la máxima definida; en este caso, el área a abastecer con una presión estática superior puede
> corresponder al 10% del área de la zona de presión, desde que no se sobrepase una presión de
> 55 m.c.a. y hasta el 5% del área de la zona de presión, desde que no sobrepase una presión de
> 60 m.c.a.
> 
> Notas de Vigencia
> 
> - Artículo modificado por el artículo 17 de la Resolución 799 de 2021, 'por la cual se modifica la Resolución
> 0330 de 2017', publicada en el Diario Oficial No. 51.895 de 21 de diciembre de 2021.
> Tener en cuenta el régimen de transición establecido para la Resoluicón 799 de 2021 - Artículo 78- por el
> artículo 1 de la Resolución 548 de 2022, 'por la cual se adiciona un artículo transitorio a la Resolución 799 de
> 2021', publicada en el Diario Oficial No. 52.107 de 26 de julio de 2022.
> 
> Doctrina Concordante
> 
> Concepto SUPERSERVICIOS 69 de 2020
> 
> Legislación Anterior
> 
> Texto original de la Resolución 330 de 2017:
> 
> ARTÍCULO 62. A partir de la expedición de la presente resolución, para sistemas nuevos u optimizaciones, la
> presión estática máxima debe ser de 50 m.c.a. Para cumplir con esta condición, la red de distribución debe
> estar subdividida en tantas zonas de presión como se requieran.
> PARÁGRAFO 1o. En una misma zona de presión se pueden presentar presiones estáticas mayores a la
> máxima definida; en este caso, el área a abastecer con una presión estática superior puede corresponder al
> 10% del área de la zona de presión, desde que no se sobrepase una presión de 55 m.c.a. y hasta el 5% del
> área de la zona de presión, desde que no sobrepase una presión de 60 m.c.a.
> PARÁGRAFO 2o. El uso de cámaras de quiebre para la regulación de presiones está limitado exclusivamente
> a líneas en las cuales se transporte agua cruda.
> 

## Art. 63 — Diámetro interno real mínimo (pág. 56) — MODIFICADO por el art. 76 de la Res. 0799 de 2021

Nota: "50 ms" [sic] está así en el texto oficial de la 0799 (pág. 82); el original de 2017 decía "50 mm".

> ARTÍCULO 63. DIÁMETRO INTERNO REAL MÍNIMO EN LA RED DE DISTRIBUCIÓN.
> 
> <Artículo modificado por el artículo 76 de la Resolución 799 de 2021. El nuevo texto es el
> siguiente:> El diámetro mínimo en las redes de distribución no deberá ser inferior a 75 mm para
> sectores urbanos, mientras que para sectores rurales no deberán ser inferiores a 50 ms. En caso
> contrario, se deben realizar los cálculos necesarios que permitan garantizar que, con el diámetro
> interno real de la tubería seleccionada, se cumplan las condiciones mínimas establecidas.
> 
> Notas de Vigencia
> 
> - Artículo modificado por el artículo 76 de la Resolución 799 de 2021, 'por la cual se modifica la Resolución
> 0330 de 2017', publicada en el Diario Oficial No. 51.895 de 21 de diciembre de 2021.
> Tener en cuenta el régimen de transición establecido para la Resoluicón 799 de 2021 - Artículo 78- por el
> artículo 1 de la Resolución 548 de 2022, 'por la cual se adiciona un artículo transitorio a la Resolución 799 de
> 2021', publicada en el Diario Oficial No. 52.107 de 26 de julio de 2022.
> 
> Legislación Anterior
> 
> Texto original de la Resolución 330 de 2017:
> 
> ARTÍCULO 63. El diámetro mínimo en las redes de distribución no deberá ser inferior a 75 mm para sectores
> urbanos, mientras que para sectores rurales no deberán ser inferiores a 50 mm. Se deben realizar los
> cálculos necesarios que permitan garantizar que, con el diámetro interno real de la tubería seleccionada, se
> cumplan las condiciones mínimas establecidas.
> 

## Art. 70 — Caudal de incendios (págs. 58–59) — NO modificado por la 0799
> ARTÍCULO 70. CAUDAL DE INCENDIOS. La demanda mínima contra incendios debe
> estimarse teniendo en cuenta las siguientes especificaciones:
> 1. Para sistemas con poblaciones de diseño menores de 12.500 habitantes, los hidrantes deben
> instalarse en tuberías con capacidad de conducir al menos 5 L/s y deben descargar como mínimo
> un caudal de 5 L/s. Para poblaciones de diseño mayores, los hidrantes deben instalarse en
> tuberías con la capacidad de conducir al menos 10 L/s y deben descargar como mínimo un caudal
> de 10 L/s.
> 2. Para municipios con una población menor de 12.500 habitantes, cualquier incendio,
> independientemente del uso de la zona en que ocurra, debe ser atendido mínimo por un (1)
> hidrante.
> 
> 3. Para municipios con poblaciones entre 12.500 y 60.000 habitantes, los incendios que ocurran
> en zonas residenciales densamente pobladas o zonas con edificios multifamiliares, comerciales e
> industriales deben ser servidos mínimo por tres (3) hidrantes bajo uso simultáneo. Los incendios
> en las zonas residenciales unifamiliares deben ser servidos mínimo por un solo hidrante.
> 4. Para municipios con poblaciones de más de 60.000 habitantes, los incendios que ocurran en
> zonas residenciales densamente pobladas o zonas con edificios multifamiliares, comerciales e
> industriales deben ser servidos mínimo por tres (3) hidrantes bajo uso simultáneo. Los incendios
> en las zonas residenciales unifamiliares deben ser servidos mínimo por dos (2) hidrantes en uso
> simultáneo.
> 

## Art. 71 — Disposición de los hidrantes (pág. 59) — NO modificado por la 0799
> ARTÍCULO 71. DISPOSICIÓN DE LOS HIDRANTES. La distancia máxima entre hidrantes
> debe ser de 300 m para zonas residenciales. Para zonas públicas, comerciales o industriales, la
> distancia máxima entre hidrantes debe ser determinada por el cuerpo de bomberos local, o en su
> defecto, por la entidad prestadora del servicio de acueducto. Se proyectarán hidrantes en la
> cercanía de edificaciones donde se concentren numerosas personas como centros educativos,
> hospitalarios, religiosos, teatros, entre otros.
> 

## Art. 72 — Diámetros mínimos de los hidrantes (pág. 59) — NO modificado por la 0799
> ARTÍCULO 72. DIÁMETROS MÍNIMOS DE LOS HIDRANTES. Para todos los casos, los
> diámetros mínimos de los hidrantes contra incendios, colocados en la red de distribución de agua
> potable, deben ser de 75 mm en zonas residenciales con densidades menores de 200 Hab/Ha y
> 100 mm en sectores comerciales e industriales, o zonas residenciales con alta densidad, para
> tuberías de hasta 150 mm de diámetro. Para tuberías con diámetros superiores o iguales que 150
> mm, los hidrantes deben tener un diámetro de 150 mm.

## Art. 81, parágrafo — Volumen de tanque para incendios (pág. 67) — (no figura como modificado por la 0799)
> PARÁGRAFO. El volumen de almacenamiento determinado se debe incrementar para provisión
> de control de incendios estructurales en los siguientes porcentajes, de acuerdo con el nivel de
> riesgo establecido en los “planes de gestión de riesgo y estrategia de respuesta” de la localidad
> respectiva, en el marco de la Ley 1523 de 2012.
> Riesgo ALTO: 25%
> Riesgo MEDIO: 20%
> Riesgo BAJO: 15%
> El nivel de riesgo, se debe construir teniendo en cuenta las categorías del literal J.3.3 del Título J
> “Requisitos de protección contra incendios en edificaciones” del Reglamento Colombiano de
> Construcción Sismorresistente NSR-10.

## Art. 89 — Fugas y pérdidas en la red de distribución (pág. 68) — MODIFICADO por el art. 23 de la Res. 0799 de 2021
> ARTÍCULO 89. FUGAS Y PÉRDIDAS DE AGUA EN LA RED DE DISTRIBUCIÓN DE AGUA
> POTABLE. <Artículo modificado por el artículo 23 de la Resolución 799 de 2021. El nuevo texto
> es el siguiente:> Se deberá establecer el porcentaje de pérdidas, tanto para cada uno de los
> sectores hidráulicos, como para el global del sistema. En los casos en que las pérdidas se
> encuentren por encima del valor máximo permitido, se deberá diseñar e implementar un programa
> de control y reducción de las mismas. En todo caso, el prestador del servicio deberá establecer un
> Plan de Reducción de Pérdidas, de acuerdo con lo definido en el marco regulatorio vigente.
> 
> Notas de Vigencia
> 

## Art. 92A — Velocidad de 1,8 m/s para remoción de biopelículas (pág. 69) — ADICIONADO por el art. 24 de la Res. 0799 de 2021
> 
> ARTÍCULO 92A. OPERACIÓN Y MANTENIMIENTO DE LAS REDES DE DISTRIBUCIÓN.
> 
> <Artículo adicionado por el artículo 24 de la Resolución 799 de 2021. El nuevo texto es el
> siguiente:> La velocidad para remoción de biopelículas y depósitos inorgánicos al interior de las
> tuberías de la red de distribución no será inferior a 1.8 m/s. Estas velocidades se deben alcanzar
> ya sea utilizando los hidrantes o válvulas especiales y/o tapones removibles en puntos muertos de
> la red.

## Art. 256 — Definición "Caudal de incendio" (pág. 197) — artículo MODIFICADO por el art. 71 de la Res. 0799 de 2021
> Caudal de incendio. Es el caudal de una red de distribución destinado a combatir las
> emergencias por causa de los incendios. No corresponde a un caudal adicional al Caudal Máximo
> Horario de diseño de la red, sin embargo, se debe asegurar durante todo el periodo de diseño de
> las redes de distribución.

---

## Respuestas directas

1. **Velocidad en redes de distribución:** la norma **no fija** velocidad mínima ni máxima de diseño para la red de distribución. La única velocidad que aplica a la red de distribución es la del **art. 92A** (≥ 1,8 m/s), que es un requisito de **operación y mantenimiento** (lavado para remover biopelículas y depósitos inorgánicos, con hidrantes, válvulas especiales o tapones en puntos muertos), no un criterio de diseño en caudal máximo horario. La velocidad mínima de **0,5 m/s** (o la que dé ≥ 1,50 Pa de esfuerzo cortante) y la máxima "según el material" son del **art. 56**, para **aducciones y conducciones**.
2. **Presión residual en condición de incendio:** la norma **no fija ninguna**. Se buscó "residual", "incendio" e "hidrante" en todo el texto: el art. 57 num. 6 exige modelar el escenario de incendio "teniendo en cuenta" los arts. 70, 71 y 72, y estos solo fijan caudales, número de hidrantes simultáneos, distancias y diámetros. La única presión que aparece es la mínima de servicio del art. 61 (10 / 15 m.c.a.), que la norma no vincula explícitamente a la condición de incendio.
3. **Distancia entre hidrantes por tipo de zona:** solo para zonas residenciales (300 m). Para zonas públicas, comerciales o industriales la norma no da cifra: la fija el cuerpo de bomberos local o, en su defecto, el prestador.
4. **Porcentaje máximo de pérdidas:** 25 % (parágrafo del art. 44), como pérdidas técnicas máximas **para diseño** en la dotación bruta. El art. 89 (operación) remite a "el valor máximo permitido" y al marco regulatorio, sin cifra.
5. **Umbral de 12.500 habitantes:** los arts. 61 y 70 hablan de "poblaciones de diseño"; los numerales 2–4 del art. 70 hablan de "municipios con una población". Hay un hueco literal: el art. 61 dice "hasta 12.500" en el texto principal pero "menos de 12.500" y "mayor a 12.500" en el parágrafo; el art. 70 num. 1 dice "menores de 12.500" y "mayores", y el art. 47 dice "menores o iguales" y "mayores".
