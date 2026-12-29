# E1c · Calibración de la rugosidad de las tuberías por grupos

Fecha: 29 de diciembre de 2026. Rama `HorizonF15`. Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14, PostgreSQL 18, Valkey 9, Node 22 (el CI usa 24). **Todas las mediciones son sintéticas:** salen de simular una red con rugosidades conocidas y sumar el ruido de un manómetro. No hay mediciones reales de un operador.

- **Grupos:** material, década y diámetro; solo diámetro si falta el material o el año. Sin válvulas, bombas ni tuberías ficticias (2.000 mm o más, o menos de 1 m).
- **Separación:** por punto de medición, con semilla fija (`20261229`): dos tercios para ajustar y un tercio reservado. Mínimo 9 puntos (6 y 3).
- **Sensibilidad:** cuánto cambia la presión, en el punto que más la nota, al bajar 10 % la C del grupo. Si es menor que el ruido del manómetro, o no se distingue de la de otro grupo, queda «no identificable» con factor 1.
- **Ajuste:** Powell (scipy) sobre EPANET, dentro de `RUGOSIDAD_FACTOR` y `RUGOSIDAD_C_HW`. Solo Hazen-Williams.

Cómo actualizar: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 13. Migración `0028_roughness_calibration`.

## Qué tan bien recupera la rugosidad

### Red sintética, 60 semillas

Un embalse, un tramo principal y tres ramales. Factores reales: 0,8 (100 mm), 1,1 (200 mm), 0,75 (300 mm), 0,9 (450 mm) y 0,6 (700 mm). Error del factor: mediana / percentil 95 / máximo.

| Diámetro | Ruido 0,2 mca | Ruido 0,5 mca |
| --- | --- | --- |
| 100 mm | 0,001 / 0,003 / 0,004 | 0,003 / 0,009 / 0,013 |
| 200 mm | 0,003 / 0,010 / 0,013 | 0,009 / 0,026 / 0,041 |
| 300 mm | 0,001 / 0,004 / 0,006 | 0,003 / 0,009 / 0,015 |
| 450 mm | 0,001 / 0,003 / 0,004 | 0,003 / 0,007 / 0,011 |
| 700 mm | Nunca identificable | Nunca identificable |

El error en los puntos reservados baja de 4,40 mca o más a 0,18 o menos (ruido 0,2) y a 0,46 o menos (ruido 0,5). **Esta red se diseñó para que los grupos se noten:** una primera versión tenía tan poco caudal en las tuberías pequeñas que no eran identificables, y se cambió la red, no los umbrales. Las pruebas del repositorio usan las semillas 1 a 10, seguidas.

### Red pública Net3, 20 semillas, 12 puntos, ruido 0,2 mca

Es más parecida a la realidad, y el resultado es peor.

| | Antes | Después |
| --- | --- | --- |
| Error en los puntos del ajuste | 1,77 mca | 0,31 mca |
| Error en los puntos reservados | 1,55 mca | 0,32 mca |
| Error real en toda la red | 1,87 mca | 0,26 mca |

- Más de 550 mm: identificable en 20 de 20; error del factor 0,016 de mediana y 0,054 de máximo.
- 350 a 550 mm: identificable en 11 de 20; error 0,096 de mediana y **0,301 de máximo**.

**La presión mejora mucho más de lo que se conoce cada rugosidad.** Un factor suelto no debe leerse como el estado real de esas tuberías: un grupo «no identificable» con la rugosidad equivocada empuja el factor de sus vecinos.

## Cuándo se puede aprobar

El candidato debe mejorar el error de los reservados frente al modelo activo **y** frente al de demanda en más de `ruido / √(puntos reservados)`, y quedar por debajo de 5 mca. Medido en Net3 con ruido de 0,2 mca por lectura y un desvío propio de 0,5 mca por manómetro, 100 semillas con 6, 9, 12 y 18 puntos (400 casos por fila; con 6 puntos el producto no calibra, se midió para comparar):

| Situación | Regla «basta con mejorar» | Regla elegida |
| --- | --- | --- |
| No había nada que corregir | Aprobable en 164 de 400 | **0 de 400** |
| Había un error real | Aprobable en 359 de 400, y 12 empeoraban la red | Aprobable en 248 de 400, **ninguno la empeoraba** |

**El costo:** la regla elegida deja sin aprobar cerca de un tercio de los candidatos que sí servían. Se guardan y se muestran; con más puntos o un manómetro más preciso pueden pasar.

## Rugosidad o agua que falta en las demandas

**Solo con presiones no se pueden distinguir.** Con Hazen-Williams, una C multiplicada por 0,75 pierde lo mismo que un caudal 33 % mayor. La calibración de demanda usa la facturación, que no incluye las fugas. En la red sintética, con todas las tuberías bien y 25 % del agua perdida, la calibración dio un factor de 0,75 en todos los grupos y bajó el error de los reservados de 8,74 a 0,37 mca. Lo encontró la revisión del PR.

Por eso, cuando un candidato se puede aprobar, se prueba también la explicación contraria: un solo factor para todas las demandas, sin tocar las tuberías. Si explica los puntos reservados igual de bien (la diferencia cabe en `ruido / √(puntos reservados)`), el resultado lo avisa y pide revisar el balance de agua. **No impide aprobar:** una red envejecida por igual da el mismo resultado, y eso lo decide el ingeniero.

Net3, 20 semillas, 18 puntos, ruido 0,2 mca:

| Situación | Candidatos aprobables | Con aviso |
| --- | --- | --- |
| Tuberías bien y 25 % del agua perdida | 20 de 20 | **20 de 20**, con un consumo 33 % mayor |
| Rugosidad cambiada, entre 0,6 y 1,2 por grupo | 20 de 20 | 5 de 20: el consumo también lo explica |

- La primera versión buscaba solo hacia abajo y avisaba en 1 de 20: las bombas y los tanques cambian de estado y crean mínimos falsos. Ahora barre todo el rango (0,5 a 3) y afina.
- En Net6 (3.829 tuberías) tarda 33 s, además de los tiempos de abajo. Si no alcanza a terminar en 90 s, lo dice.
- **Si hay fugas y rugosidad a la vez, puede no avisar,** y los factores quedan corridos. Por eso la pantalla siempre recuerda revisar el balance de agua.

## Tiempo y memoria

Calibración completa (leer, separar, medir sensibilidades, buscar, escribir y medir errores), sin la base ni la cola. La memoria incluye las librerías del proceso.

| Red | Tuberías | Simulaciones | Tiempo | Memoria máxima |
| --- | --- | --- | --- | --- |
| Cereté v9 (copia) | 1.583 | 78 | 8,6 s | 308 MB |
| Net6, 30 puntos, un grupo identificable | 3.829 | 29 | 19,7 s | 374 MB |
| **Net6, 60 puntos, cuatro grupos identificables** | 3.829 | 293 | **151,7 s** | 375 MB |
| BWSN2, 30 puntos, un grupo identificable | 14.822 | 18 (3 no convergieron) | 13,8 s | **519 MB** |

- El tercer caso usa un ruido irreal de 0,02 mca para obligar a buscar cuatro grupos, y corrió con otras pruebas al mismo tiempo.
- BWSN2 es la red más grande disponible, pero EPANET no converge en ella en todos los estados: su tiempo **no** representa una búsqueda completa. Con varios grupos identificables puede agotar los 400 s de búsqueda; en ese caso se usa lo mejor encontrado y se avisa. Esto se probó con un reloj simulado, no con esa red.
- La tarea tiene un límite de 570 s (600 s forzado).

## Decisiones

| Decisión | Por qué |
| --- | --- |
| Se busca con un error que pesa menos las lecturas muy alejadas (pseudo-Huber), con direcciones iniciales sacadas de las sensibilidades | Con el error absoluto medio, Powell se quedaba atascado: hasta 0,34 de error en un factor. Con esto, 0,014. Con un manómetro dañado (+6 mca): 0,11 frente a 0,27 con mínimos cuadrados. El error que se muestra sigue siendo el absoluto medio |
| `RUIDO_MANOMETRO` es una regla nueva (0,5 mca) | No existía el dato. Queda pendiente de revisión del ingeniero |
| Mínimo de 9 puntos | Con menos de 3 reservados no hay con qué juzgar |
| Las lecturas de ensayo (`samples = -1`) no se usan | Son sembradas para pruebas, no medidas |
| Una sola calibración de rugosidad en curso por red | Bloqueo en la solicitud e índice único en la base |
| La limpieza nocturna no borra candidatos de calibraciones con tarea abierta | Podía dejar sin archivo a la que estaba corriendo |

## Resultados

| Comprobación | Resultado |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` (205 archivos), `guardrails.py` | Sin errores |
| Pruebas del servidor, con un worker real, entrando como `aquality_app_login`, en tres partes paralelas con su propia base | 1.988 correctas y 1 omitida (`gitleaks` no está en este banco; el CI sí lo corre). En la primera pasada fallaron 6: 4 pedían incluir lo que agrega `0028` o que el servicio no abriera su propia sesión, y se corrigieron; 2 eran del banco, cuya base aceptaba conexiones sin contraseña |
| Dos solicitudes simultáneas y una tarea repetida | Una sola calibración y un solo resultado |
| Aislamiento entre dos organizaciones y roles | Correcto en lecturas, escrituras, tarea y API |
| Migración: subir, bajar y subir con calibraciones de rugosidad ya creadas | Correcto; permisos iguales tras `aq_grant_rls()` |
| `compare_schemas`: base nueva frente a la cadena anterior | Idénticas |
| `npm run lint`, `npm run build`, Vitest | Sin errores; 214 de 214 |
| Pruebas en navegador, `e2e/contenedor.sh --trace off` | 51 de 51 en tres corridas, la última con la versión final; sin regenerar capturas |
| Flujo real en el navegador: solicitar, seguir y ver el resultado, con 17 puntos sintéticos en Cereté | Correcto, tras corregir el bucle de abajo. Error en reservadas: 4,65 (activo), 4,09 (demanda) y 0,43 mca (rugosidad). No se aprobó, para no tocar el modelo |
| `red_activa.inp`, `sql/legacy/` y `0001_esquema_base.sql` | Sin cambios |

En ese flujo todos los grupos tenían un factor real de 0,65 y se encontraron 0,81, 0,59 y 0,67, más uno no identificable: otra vez la presión queda bien y los factores sueltos no.

El tamaño de la imagen `api` lo mide el CI en cada PR; esta fase no agrega librerías.

## Defectos encontrados

- **La búsqueda se quedaba atascada** (arriba). Corregido antes de integrar.
- **El panel de calibración consultaba sin parar al terminar una tarea.** Ya pasaba con la calibración de demanda; con la de rugosidad, además, el resultado no aparecía hasta recargar. Se vio en el navegador, no en las pruebas unitarias. Corregido, con una prueba que falla con el código anterior.
- **Una calibración sin mediciones suficientes decía «El archivo del candidato ya no existe»,** aunque nunca hubo candidato. Corregido.
- **La calibración de demanda sí valida con lecturas de ensayo** (`samples = -1`). Es anterior a esta fase y no se cambió. Solo afecta a instalaciones donde se sembró telemetría de prueba.
- **La «Longitud» de una tubería dice «Sin dato» al abrirla desde el mapa:** la tesela no trae ese campo, aunque la base sí lo tiene. No se cambió.
- **Las redes importadas no traen material ni año de instalación,** así que hoy todas se agrupan solo por diámetro.

## Lo que no se hizo ni se probó

- **Mediciones reales** y prueba de hidrante, que es lo que más ayuda a distinguir grupos.
- **Un mismo manómetro portátil usado en varios puntos** cuenta como varios puntos. Si está descalibrado, el error queda en los dos lados y la comprobación no lo descubre.
- **Válvulas cerradas o diámetros mal escritos:** un factor en el límite los sugiere, pero no los identifica.
- **Una búsqueda completa en una red de más de 4.000 tuberías** que converja.
- **La revisión de las tres reglas** por un ingeniero.
