# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Single ingestion service for EPANET models (``.inp``), F25.

"Add network" (`api.services.network_registration`) and the project audit
(`api.services.audit.ingestion`) use it, so the same file is read the same way in both:

- `encoding`: detects UTF-8 (with or without BOM), UTF-16, Windows-1252 and Latin-1 without
  losing accents or eñes of the identifiers;
- `sections`: reads the sections of the text and cleans what WNTR does not understand (it is
  reported, never silently discarded);
- `crs`: catalogue, checked against pyproj, of the current MAGNA-SIRGAS systems and WGS84,
  detection by plausibility, georeferencing assisted by control points and networks without
  coordinates;
- `reader`: loads the model with WNTR from the cleaned text;
- `import_report`: the **preliminary report** (encoding, units, formula, coordinates,
  elements, diagnosis, trial simulation and what is not supported) that the user reviews
  before activating the network.
"""
