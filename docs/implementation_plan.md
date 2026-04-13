# Refactorización de Arquitectura `src`

Actualmente, tus archivos en la carpeta `src/` (`start.py`, `importar_red.py`, `simular.py`) funcionan más como **scripts independientes** que como una aplicación estructurada. Para tener una verdadera arquitectura usando `src/`, el código debe separarse por **responsabilidades** (modularización).

## Propuesta de Arquitectura para `src/`

Propongo reestructurar la carpeta `src/` de la siguiente manera:

```text
src/
├── core/                   # Configuraciones globales y variables de entorno
│   ├── __init__.py
│   └── config.py           # Carga de variables de .env
├── db/                     # Conexión y utilidades de Base de Datos
│   ├── __init__.py
│   └── database.py         # Funciones get_connection(), check_database()
├── epanet/                 # Lógica de negocio (hidráulica)
│   ├── __init__.py
│   ├── importer.py         # Lógica extraída de importar_red.py
│   └── simulator.py        # Lógica extraída de simular.py
├── orchestrator/           # Orquestación y procesos en segundo plano
│   ├── __init__.py
│   └── scheduler.py        # Lógica de scheduling (bucle de simulación)
├── cli.py                  # Interfaz de línea de comandos (Argparse)
└── main.py                 # Punto de entrada principal (reemplaza a start.py)
```

## Cambios Propuestos

### 1. `core` y `db`
Extraeremos la lógica de conexión a la base de datos y la carga de configuraciones (`.env`) a módulos separados. Esto evita la repetición de código (como los bloques de `psycopg2.connect` dispersos en `start.py`, `simular.py`, etc.).

### 2. Capa de Lógica de Negocio (`epanet`)
Renombraremos y adaptaremos `importar_red.py` y `simular.py` como módulos dentro de `src/epanet/`. Se convertirán en funciones reutilizables que dependerán de `db.database` para interactuar con PostgreSQL.

### 3. Programa Principal (`main.py` y `cli.py`)
`start.py` actualmente tiene la definición de la clase `GemeloHidraulico`, el bucle de scheduling y la configuración de `argparse`. Dividiremos esto:
- `cli.py` manejará los comandos `--check`, `--import`, `--simulate`, etc.
- `main.py` servirá para invocar el CLI.

## User Review Required

> [!IMPORTANT]
> **Refactorización Mayor**
> ¿Estás de acuerdo con dividir los archivos actuales (`start.py`, `simular.py`, `importar_red.py`) en las subcarpetas mencionadas arriba? Este cambio afectará todas las importaciones del proyecto actual.

## Plan de Verificación

### Pruebas Manuales
1. Ejecutar `python src/main.py --check` para verificar la Base de Datos.
2. Ejecutar `python src/main.py --status` para ver el estado del Gemelo con la nueva estructura.
3. Confirmar que no hay errores de `ModuleNotFoundError`.
