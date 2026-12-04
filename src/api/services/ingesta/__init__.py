# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Servicio único de ingesta de modelos EPANET (``.inp``), F25.

Lo usan "Añadir red" (`api.services.redes_alta`) y la auditoría de proyectos
(`api.services.auditoria.ingesta`), de modo que un mismo archivo se lee igual
en los dos flujos:

- `codificacion`: detección de UTF-8 (con o sin BOM), UTF-16, Windows-1252 y
  Latin-1, sin perder tildes ni eñes de los identificadores;
- `secciones`: lectura de las secciones del texto, saneamiento de lo que WNTR
  no entiende (se declara, nunca se descarta en silencio);
- `crs`: catálogo verificado contra pyproj de los sistemas MAGNA-SIRGAS
  vigentes y WGS84, detección por plausibilidad, georreferenciación asistida
  por puntos de control y redes sin coordenadas;
- `lector`: carga del modelo con WNTR a partir del texto saneado;
- `informe`: el **informe previo** (codificación, unidades, fórmula,
  coordenadas, elementos, diagnóstico, simulación de prueba y lo no
  soportado) que el usuario revisa antes de activar la red.
"""
