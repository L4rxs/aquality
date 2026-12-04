# Corpus de redes para la importación universal (F25)

Redes EPANET con las que se prueba "Añadir red" y la auditoría: que se lean
con sus identificadores exactos, que el informe previo diga la verdad, que se
simulen 24 h con resultados horarios, que se importen a la base en el lugar
correcto y que el mapa (capas de Martin) las muestre completas.

Hay dos partes:

| Parte | Dónde | ¿Se versiona? |
|---|---|---|
| Casos sintéticos difíciles | `sinteticos/` (los genera `generar_sinteticos.py`) | Sí: obra propia de Aquality |
| Redes públicas | `descargas/` (las baja `descargar.py`) | **No**: se descargan en el CI |

## Redes públicas y sus licencias

Las redes públicas **no se versionan**. Para varias, la licencia de los datos
no está escrita en la fuente o no se pudo consultar desde el entorno de
desarrollo (las páginas de uky.edu, exeter.ac.uk, zenodo.org y batadal.net no
respondieron). Ante la duda se tratan como **no redistribuibles**: el CI las
descarga de su fuente y verifica el SHA-256 fijado en `manifiesto.json`.

| Grupo | Redes | Fuente usada | Licencia | ¿Verificada? |
|---|---|---|---|---|
| EPANET | Net1, Net2, Net3 | `raw.githubusercontent.com/OpenWaterAnalytics/EPANET` (rama `dev`) | MIT (LICENSE del repositorio) | Sí |
| WNTR | Net6 | `raw.githubusercontent.com/USEPA/WNTR` (rama `main`) | Revised BSD (LICENSE.md del repositorio) | Sí |
| KY | KY1 a KY15 | Rueda `epyt-2.3.5.4` de PyPI (`epyt/networks/asce-tf-wdst/`) | Sin licencia de datos explícita. Base de datos WDST de la Universidad de Kentucky (aporte de L. Ormsbee según `Sources.md`). El paquete EPyT es EUPL-1.2, lo que no cambia la licencia de los datos. | No |
| BattLeDIM | L-Town v1.2 | Rueda `epyt-2.3.5.4` (`epyt/networks/L-TOWN.inp`) | La del conjunto BattLeDIM 2020 (KIOS, Universidad de Chipre), publicada en Zenodo | No (Zenodo no respondió) |
| BATADAL | C-Town | `raw.githubusercontent.com/afmurillo/DHALSIM` (`examples/ctown_topology/ctown_map.inp`) | MIT para el repositorio DHALSIM. No se verificó la licencia del conjunto BATADAL original. | No |
| Exeter CWS | Richmond (estándar y esqueleto), Anytown, Hanoi, New York Tunnels, Gessler 1985 | Rueda `epyt-2.3.5.4` (`epyt/networks/exeter-benchmarks/`) | Sin licencia de datos explícita (Centre for Water Systems, Universidad de Exeter) | No |
| ASCE TF WDST | BWSN Network 2 (12 523 nudos, la red más grande del corpus: se usa para medir) | Rueda `epyt-2.3.5.4` | Sin licencia de datos explícita | No |

La rueda de EPyT se usa porque PyPI es un espejo estable y verificable (SHA-256
de la rueda en `manifiesto.json`) de redes cuyas páginas originales no
respondieron. Si una fuente cambia, `descargar.py` informa "SHA-256 distinto";
**no se reemplaza el hash sin revisar qué cambió**.

> Si alguien confirma por escrito la licencia de un grupo, actualice
> `licencia_verificada` y `redistribuible` en el manifiesto y esta tabla. Solo
> entonces se podría versionar ese archivo.

## Casos sintéticos

`generar_sinteticos.py` escribe redes pequeñas (12 nudos en malla, embalse,
tanque y bomba) con coordenadas calculadas con pyproj desde puntos reales de
Colombia:

| Archivo | Qué prueba |
|---|---|
| `magna_9377_cerete.inp` | MAGNA-SIRGAS 2018 Origen Nacional (EPSG:9377): se detecta sin preguntar |
| `magna_3116_bogota_latin1.inp` | Origen Bogotá en metros, archivo **Latin-1** con identificadores con tildes y eñes |
| `magna_3115_cali_cp1252.inp` | Origen Oeste, archivo **Windows-1252** (comillas tipográficas, raya) |
| `magna_3117_arauca.inp`, `magna_3118_puerto_carreno.inp`, `magna_3114_tumaco.inp` | Los demás orígenes MAGNA-SIRGAS en metros |
| `magna_6257_medellin_urbana.inp` | Grilla urbana de Medellín (coincide a menos de 10 m con el origen Bogotá: se ofrece como equivalente) |
| `wgs84_monteria_gpm_dw_emisores.inp` | WGS84, **GPM**, **Darcy-Weisbach**, emisores, una válvula de cada tipo (PRV, PSV, PBV, FCV, TCV, GPV), regla, controles, **edad del agua**, paso hidráulico de 15 min y 48 h de duración |
| `magna_9377_cmh_pdd_cloro.inp` | CMH, **demanda dependiente de la presión** (PDA) y cloro |
| `sin_coordenadas.inp` | Red sin `[COORDINATES]`: se importa sin mapa |
| `coordenadas_locales.inp` | Coordenadas de dibujo: georreferenciación con puntos de control |
| `epanet23_leakage.inp` | Sección `[LEAKAGE]` de EPANET 2.3: se declara en el informe y el resto se importa |
| `bloqueante_sin_fuente.inp` | Sin embalses ni tanques: el informe lo marca bloqueante y no se puede confirmar |

Si cambia el generador: `python tests/corpus/generar_sinteticos.py`. La prueba
`test_los_sinteticos_versionados_son_los_que_genera_el_script` falla si los
archivos versionados no coinciden con lo que genera.

## Cómo correrlo

```bash
python tests/corpus/descargar.py                # baja lo que falte (caché en descargas/)
pytest tests/test_f25_corpus.py                 # sin descargas, se salta
CORPUS_OBLIGATORIO=1 pytest tests/test_f25_corpus.py   # como en el CI: falla si falta algo
python scripts/medir_importacion.py tests/corpus/descargas/BWSN_Network_2.inp   # tiempos
```

## La red de demostración de Cereté (`cerete_demo_v10`)

`cerete_demo_v10` (EPSG:9377, unos 4 981 nudos, 2 918 válvulas, 357 hidrantes,
5 sectores y emisores) **no está en el repositorio ni en el corpus**: se armó
con datos de OpenStreetMap (ODbL) y solo existe en el equipo del usuario. Se
carga como cualquier red, desde la interfaz:

1. Entrar con un usuario `admin` o `ingeniero` y abrir **Añadir red**.
2. Subir el `.inp`. El informe previo debe decir *Sistema detectado:
   EPSG:9377* y listar las válvulas por tipo, los emisores y el diagnóstico.
3. Escribir el nombre (p. ej. "Cereté demostración v10"), la población (o
   marcar que no se conoce) y marcar **Red de demostración**.
4. Confirmar. Si ya hay una red con ese nombre, la nueva queda con sufijo;
   para reemplazar una, elíjala en "¿Reemplazar una red existente?" y escriba
   su nombre exacto.

La atribución que pide la ODbL ("© colaboradores de OpenStreetMap") va con
la red donde se muestre fuera de Aquality.
