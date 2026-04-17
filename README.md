# BlueMetrics - Gemelo Digital Hidraulico

## MVP Base - Fase 0 "Core Digital Twin Local"

**Plataforma de Gemelo Digital Hidraulico para Utilities de Agua**

*De servidor vacio a plataforma hidraulica inteligente - Version Local (Sin Docker)*

---

## Indice

1. [Descripcion](#descripcion)
2. [Requisitos](#requisitos)
3. [Arquitectura](#arquitectura)
4. [Instalacion Local Paso a Paso](#instalacion-local-paso-a-paso)
5. [Estructura de Carpetas](#estructura-de-carpetas)
6. [Configuracion](#configuracion)
7. [Uso](#uso)
8. [Agregar un Nuevo Municipio](#agregar-un-nuevo-municipio)
9. [Conectar Grafana](#conectar-grafana)
10. [Migracion a Docker](#migracion-a-docker)
11. [Solucion de Problemas](#solucion-de-problemas)

---

## Descripcion

MVP base para construir un gemelo digital hidraulico funcional con:

- Importacion automatica de archivos `.inp` (modelos EPANET)
- Almacenamiento en PostgreSQL + PostGIS
- Simulaciones WNTR/EPANET cada hora (o manual)
- Resultados de presion, demanda, calidad y edad del agua
- Paneles operativos de gerencia en Grafana
- Soporte multi-municipio: Cerete, Cienaga de Oro, Sahagun, San Carlos

**NO incluye (Fase 1):**
- Progressive Web App de cuadrillas
- Modulos avanzados (calibracion, IA, escenarios, etc.)

**YA incluido en Fase 1:**
- FastAPI con endpoints asíncronos y routers para simulaciones
- Celery/Beat configurado para tareas en segundo plano (simulaciones recurrentes cada hora)
- Stack desplegado usando Docker Compose (PostgreSQL, Redis, App, Celery Worker)

---

## Requisitos

### Hardware Minimo

| Componente | Minimo | Recomendado |
|------------|--------|-------------|
| CPU | 4 nucleos 2.5 GHz | 8 nucleos+ |
| RAM | 8 GB | 16 GB+ |
| Disco | 50 GB libres | 100 GB+ SSD |
| SO | Ubuntu 22.04 / Windows 10/11 + WSL2 / macOS |

### Software Requerido

| Software | Version | Notas |
|----------|---------|-------|
| Python | 3.11+ | Requerido |
| PostgreSQL | 15+ | Con PostGIS 3.3 |
| WNTR | 1.2.0 | Motor de simulacion |
| Grafana | 10.x | Dashboard (opcional, local) |

### Dependencias Python

```
wntr==1.2.0
psycopg2-binary
pandas
python-dotenv
```

---

## Arquitectura

```
┌──────────────────────────────────────────────────────────────────────┐
│                    DOCKER COMPOSE (SERVIDOR LOCAL)                   │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌──────────────┐     ┌──────────────┐       ┌──────────────┐        │
│  │   FastAPI    │────>│ Redis Broker │<──────│ Celery Worker│        │
│  │ (Endpoints)  │     └──────┬───────┘       │ (Background) │        │
│  └──────┬───────┘            │               └──────┬───────┘        │
│         │                    │                      │                │
│         │             ┌──────▼───────┐              │                │
│         └────────────>│  PostgreSQL  │<─────────────┘                │
│                       │  + PostGIS   │                               │
│  ┌──────────────┐     └──────┬───────┘       ┌──────────────┐        │
│  │  .inp files  │────────────┘               │   Grafana    │        │
│  │  (EPANET)    │                            │  Dashboard   │        │
│  └──────────────┘                            └──────────────┘        │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Instalacion Local Paso a Paso

### PASO 1: Instalar PostgreSQL + PostGIS

#### Ubuntu 22.04

```bash
# Actualizar sistema
sudo apt update && sudo apt upgrade -y

# Instalar PostgreSQL con PostGIS
sudo apt install -y postgresql postgresql-client postgis postgresql-15-postgis-3

# Instalar dependencias adicionales
sudo apt install -y build-essential libgomp1 libgdal-dev gdal-bin \
  libproj-dev proj-data proj-bin libgeos-dev python3-dev python3-pip python3-venv

# Iniciar PostgreSQL
sudo systemctl start postgresql
sudo systemctl enable postgresql

# Crear usuario y base de datos
sudo -u postgres psql << 'EOF'
-- Crear usuario
CREATE USER bmuser WITH PASSWORD 'CambiaEstaContrasena2025!';
CREATE DATABASE bluemetrics OWNER bmuser;

-- Habilitar PostGIS
\c bluemetrics
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

-- Permisos
GRANT ALL PRIVILEGES ON DATABASE bluemetrics TO bmuser;
ALTER USER bmuser CREATEDB;
EOF

echo "PostgreSQL instalado y configurado correctamente"
```

#### Windows (WSL2 Ubuntu)

```powershell
# 1. Habilitar WSL2 en Windows
wsl --install -d Ubuntu-22.04

# 2. Abrir Ubuntu y seguir las instrucciones de Ubuntu

# 3. Alternativa: instalar PostgreSQL directamente en Windows
# Descargar de: https://www.postgresql.org/download/windows/
# Instalar con Stack Builder para agregar PostGIS
```

#### macOS

```bash
# Instalar Homebrew si no esta
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Instalar PostgreSQL con PostGIS
brew install postgresql@15 postgis

# Iniciar servicio
brew services start postgresql@15

# Crear base de datos
createdb bluemetrics -U postgres
psql -d bluemetrics -c "CREATE EXTENSION IF NOT EXISTS postgis;"
```

### PASO 2: Crear la Base de Datos

```bash
# Conectar como postgres
sudo -u postgres psql

# En psql, ejecutar:
```

O ejecutar el script SQL incluido:

```bash
# Ir al directorio del proyecto
cd ~/gemelo-hidraulico

# Ejecutar esquema de base de datos
sudo -u postgres psql -d bluemetrics -f sql/schema.sql

# O si ya configuraste el usuario:
psql -U bmuser -d bluemetrics -h localhost -f sql/schema.sql
```

### PASO 3: Instalar Python y Dependencias

```bash
# Ir al directorio del proyecto
cd ~/gemelo-hidraulico

# Crear entorno virtual
python3 -m venv venv

# Activar entorno virtual
source venv/bin/activate  # Linux/macOS/WSL2
# En Windows CMD: venv\Scripts\activate.bat
# En Windows PowerShell: venv\Scripts\Activate.ps1

# Actualizar pip
pip install --upgrade pip

# Instalar dependencias
pip install wntr==1.2.0 psycopg2-binary pandas python-dotenv

# Verificar instalacion
python -c "import wntr; print(f'WNTR version: {wntr.__version__}')"
```

### PASO 4: Configurar Variables de Entorno

```bash
# Copiar archivo de ejemplo
cp .env.example .env

# Editar con tu editor preferido
nano .env  # o vim, code, etc.

# Configurar la URL de base de datos
# En Linux/macOS/WSL2:
DATABASE_URL_HOST=postgresql://bmuser:TU_PASSWORD@127.0.0.1:5432/bluemetrics

# En Windows (PostgreSQL nativo):
DATABASE_URL_HOST=postgresql://bmuser:TU_PASSWORD@localhost:5432/bluemetrics
```

### PASO 5: Verificar Instalacion

```bash
# Activar entorno virtual
source ~/gemelo-hidraulico/venv/bin/activate

# Probar conexion a base de datos
python3 -c "
import psycopg2
import os
from dotenv import load_dotenv
load_dotenv()

try:
    conn = psycopg2.connect(os.getenv('DATABASE_URL_HOST'))
    print('Conexion a PostgreSQL: OK')
    cur = conn.cursor()
    cur.execute('SELECT PostGIS_Version()')
    print(f'PostGIS: {cur.fetchone()[0]}')
    conn.close()
except Exception as e:
    print(f'Error: {e}')
"
```

### PASO 6: Agregar Archivos .inp

1. Copiar tu archivo `.inp` al directorio del municipio:

```bash
# Para Cerete
cp /ruta/a/red_activa.inp ~/gemelo-hidraulico/epanet/modelos/cerete/red_activa.inp

# Verificar
ls -la ~/gemelo-hidraulico/epanet/modelos/cerete/
```

2. Importar a la base de datos:

```bash
# Activar entorno
source ~/gemelo-hidraulico/venv/bin/activate

# Importar red
python3 src/main.py --import cerete

# Verificar importacion
python3 -c "
import psycopg2, os
from dotenv import load_dotenv
load_dotenv()
conn = psycopg2.connect(os.getenv('DATABASE_URL_HOST'))
cur = conn.cursor()
cur.execute('SELECT COUNT(*) FROM nodos WHERE municipio_id=1')
print(f'Nodos importados: {cur.fetchone()[0]}')
cur.execute('SELECT COUNT(*) FROM tuberias WHERE municipio_id=1')
print(f'Tuberias importadas: {cur.fetchone()[0]}')
conn.close()
"
```

---

## Estructura de Carpetas

```
gemelo-hidraulico/
├── README.md                    # Este archivo
├── .env.example                 # Variables de entorno (copiar a .env)
├── docker-compose.yml           # Para migracion futura a Docker
├── requirements.txt             # Dependencias Python
│
├── sql/
│   └── schema.sql               # Esquema de base de datos
│
├── src/
│   ├── core/                    # Configuraciones y entorno
│   ├── db/                      # Conexion a PostgreSQL 
│   ├── epanet/                  # Importador y Motor WNTR
│   ├── orchestrator/            # Scheduler de tareas
│   ├── cli.py                   # Manejo de comandos
│   └── main.py                  # Orquestador principal
│
├── epanet/
│   ├── modelos/                 # Modelos .inp por municipio
│   │   ├── cerete/
│   │   │   └── red_activa.inp
│   │   ├── cienaga_de_oro/
│   │   ├── sahagun/
│   │   └── san_carlos/
│   └── calibrados/              # Versiones calibradas
│
├── logs/                        # Logs de simulacion
└── venv/                        # Entorno virtual Python
```

---

## Configuracion

### Archivo .env

Copiar `.env.example` a `.env` y configurar:

```bash
# Base de datos
DATABASE_URL_HOST=postgresql://bmuser:password@127.0.0.1:5432/bluemetrics

# Municipios activos (separados por coma)
MUNICIPIOS=cerete,cienaga_de_oro,sahagun,san_carlos

# Configuracion de simulacion
SIMULATION_INTERVAL_HOURS=1
DURATION_HOURS=24

# Rutas
INP_DIR=/home/user/gemelo-hidraulico/epanet/modelos
```

### Configuracion de Grafana (Opcional)

Si tienes Grafana instalado localmente:

1. Abrir Grafana: `http://localhost:3000`
2. Ir a Configuration > Data Sources
3. Agregar PostgreSQL:
   - Host: `127.0.0.1:5432`
   - Database: `bluemetrics`
   - User: `bmuser`
   - Password: `TU_PASSWORD`
4. Importar dashboard desde `grafana/dashboard_gerencia.json`

---

## Uso

### Iniciar el Sistema Completo

```bash
# Activar entorno virtual
cd ~/gemelo-hidraulico
source venv/bin/activate

# Ejecutar orquestador (verifica BD, importa si es necesario, inicia simulaciones)
python3 src/main.py
```

### Comandos Individuales

#### Importar un municipio

```bash
python3 src/main.py --import cerete
python3 src/main.py --import cienaga_de_oro
python3 src/main.py --import sahagun
python3 src/main.py --import san_carlos
```

#### Correr simulacion manual

```bash
# Todos los municipios
python3 src/main.py --simulate

# Para verificar rapidamente la conexion
python3 src/main.py --check
```

#### Verificar resultados

```bash
psql -U bmuser -d bluemetrics -c "
SELECT
    m.nombre,
    COUNT(DISTINCT n.id) as nodos,
    COUNT(DISTINCT r.nodo_id) as simulados,
    MAX(r.timestamp) as ultima_simulacion
FROM municipios m
LEFT JOIN nodos n ON n.municipio_id = m.id
LEFT JOIN resultados_simulacion r ON r.municipio_id = m.id
GROUP BY m.id, m.nombre
ORDER BY m.id;
"
```

---

## Agregar un Nuevo Municipio

### Paso 1: Preparar archivo .inp

 Asegurate de que el archivo `.inp` contenga:
- Seccion `[JUNCTIONS]` con nodos
- Seccion `[PIPES]` con tuberias
- Seccion `[COORDINATES]` con posiciones GPS
- Opcional: `[RESERVOIRS]` o `[TANKS]`

### Paso 2: Crear directorio

```bash
mkdir -p ~/gemelo-hidraulico/epanet/modelos/nuevo_municipio
```

### Paso 3: Copiar archivo

```bash
cp /ruta/al/modelo.inp ~/gemelo-hidraulico/epanet/modelos/nuevo_municipio/red_activa.inp
```

### Paso 4: Agregar a la base de datos

```bash
# Conectar a PostgreSQL
psql -U bmuser -d bluemetrics

# Insertar municipio
INSERT INTO municipios (codigo, nombre, departamento, poblacion, activo)
VALUES ('nuevo_municipio', 'Nuevo Municipio', 'Cordoba', 50000, true)
ON CONFLICT (codigo) DO NOTHING;
```

### Paso 5: Importar red

```bash
source ~/gemelo-hidraulico/venv/bin/activate
python3 src/main.py --import nuevo_municipio
```

### Paso 6: Agregar a .env

```bash
# Editar .env y agregar a MUNICIPIOS
MUNICIPIOS=cerete,cienaga_de_oro,sahagun,san_carlos,nuevo_municipio
```

---

## Conectar Grafana

### Instalacion Local de Grafana (Ubuntu)

```bash
# Agregar repository
sudo apt install -y apt-transport-https software-properties-common
wget -q -O - https://packages.grafana.com/gpg.key | sudo apt-key add -
echo "deb https://packages.grafana.com/oss/deb stable main" | sudo tee /etc/apt/sources.list.d/grafana.list

# Instalar
sudo apt update && sudo apt install -y grafana

# Iniciar
sudo systemctl start grafana-server
sudo systemctl enable grafana-server
```

### Configurar Data Source

1. Abrir: `http://localhost:3000`
2. Login: `admin` / `admin` (cambiar password)
3. Configuration > Data Sources > Add data source
4. Seleccionar **PostgreSQL**
5. Configurar:
   - Host: `127.0.0.1:5432`
   - Database: `bluemetrics`
   - User: `bmuser`
   - Password: `TU_PASSWORD`
6. Click en **Save & test**

### Importar Dashboard

1. Ir a Dashboards > Import
2. Cargar `grafana/dashboard_gerencia.json`
3. Seleccionar datasource: PostgreSQL
4. Click en Import

### Paneles Incluidos

1. **Presion Promedio** - Stat con presion media de la red
2. **Nodos Criticos** - Contador de nodos con presion < 10 mca
3. **Evolucion 48h** - Time series de presion promedio
4. **Demanda Total** - Grafica de demanda por hora
5. **Mapa de Presion** - Requiere configuracion de Geoserver (opcional en Fase 0)

---

## Despliegue con Docker (Fase 1)

El proyecto utiliza `docker-compose.yml` para orquestar todos los servicios necesarios:

### Servicios Docker

```yaml
services:
  postgres:      # Base de datos relacional y geoespacial (PostGIS)
  redis:         # Message broker para Celery
  app:           # API REST con FastAPI (Puerto 8000)
  celery-worker: # Procesamiento en background de simulaciones hidraulicas
```

### Despliegue Paso a Paso

1. Clonar el repositorio y configurar variables de entorno en `.env`.
2. Levantar el stack completo:
   ```bash
   docker compose up -d --build
   ```
3. Verificar los servicios:
   ```bash
   docker compose ps
   ```
4. Consultar logs si es necesario:
   ```bash
   docker compose logs -f app
   docker compose logs -f celery-worker
   ```

---

## Solucion de Problemas

### Error: "relation does not exist"

```bash
# Verificar que el esquema esta creado
psql -U bmuser -d bluemetrics -c "\dt"

# Si no hay tablas, ejecutar el schema
psql -U bmuser -d bluemetrics -f sql/schema.sql
```

### Error: "could not connect to server"

```bash
# Verificar que PostgreSQL esta corriendo
sudo systemctl status postgresql

# En Windows, verificar que el servicio esta iniciado
# Ir a Services > postgresql-x64-15 > Start
```

### Error: "permission denied for table"

```bash
# Conectar como postgres
sudo -u postgres psql -d bluemetrics

# Otorgar permisos
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO bmuser;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO bmuser;
```

### WNTR no puede abrir el archivo .inp

```bash
# Verificar que el archivo existe y tiene permisos
ls -la ~/gemelo-hidraulico/epanet/modelos/cerete/red_activa.inp

# Verificar que es un archivo .inp valido
head -20 ~/gemelo-hidraulico/epanet/modelos/cerete/red_activa.inp
# Debe contener [TITLE] o [NETWORK]
```

### Simulacion muy lenta

- Reduc el numero de horas de simulacion en `.env`
- Verifica que no haya nodos flotantes (sin conexion)
- Usa el flag `--test` para pruebas rapidas

### Grafana no conecta a PostgreSQL

1. Verificar que PostgreSQL acepta conexiones remotas (si es necesario)
2. Editar `pg_hba.conf` si es necesario
3. Para local: usar `127.0.0.1`, no `localhost`

---

## Proximos Pasos (Fase 2+)

Habiendo completado la Fase 1 (API Asíncrona y Celery):

1. **Autenticación (JWT)** - Asegurar los endpoints
2. **Geoserver** - Mapa web interactivo
3. **PWA Cuadrillas** - App para operadores de campo
4. **Calibracion Automatica** - Ajustar demandas con facturacion
5. **IA Prophet** - Prediccion de demanda
6. **Isolation Forest** - Deteccion de anomalias
7. **Balance Hidrico** - Calculo de perdidas (IANC)

---

## Licencia

Confidencial - Solo para uso interno

**BlueMetrics v2.0** - Plataforma de Gemelo Digital Hidraulico
