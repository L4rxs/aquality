# Rules: Fase 9.1 — Empaquetado Portable Real

**Versión:** 1.0  
**Aplica a:** Fase 9.1 exclusivamente  
**Última actualización:** 2026-05-23  
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md` (reglas generales)

---

## 🎯 Principio Fundamental

**TODO DEBE FUNCIONAR EN SERVIDOR UBUNTU 22.04 VIRGEN.** Cada archivo, script y configuración debe asumir que el servidor no tiene nada preinstalado excepto el sistema operativo base.

---

## 🐳 Docker Compose de Producción

### Reglas Obligatorias para `docker-compose.prod.yml`

1. **CERO bind mounts del repositorio**
   ```yaml
   # ✅ Correcto — volumen nombrado
   volumes:
     - postgres_data:/var/lib/postgresql/data
   
   # ❌ Prohibido — bind mount del repo
   volumes:
     - .:/app:cached
     - ./src:/app/src
   ```

2. **Imágenes versionadas explícitamente**
   ```yaml
   # ✅ Correcto
   image: bluemetrics/api:${VERSION:-9.0.0}
   
   # ❌ Prohibido
   build: ./api
   image: bluemetrics/api:latest
   ```

3. **Límites de recursos en TODOS los servicios**
   ```yaml
   deploy:
     resources:
       limits:
         memory: 2G
         cpus: '2.0'
       reservations:
         memory: 512M
   ```

4. **Puertos solo en localhost**
   ```yaml
   # ✅ Correcto
   ports:
     - "127.0.0.1:8000:8000"
   
   # ❌ Prohibido (expone al internet)
   ports:
     - "8000:8000"
   ```

5. **Healthchecks nativos (Python, no curl)**
   ```yaml
   # ✅ Correcto
   healthcheck:
     test: ["CMD", "python", "-c", 
            "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
   
   # ❌ Evitar (añade dependencia)
   healthcheck:
     test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
   ```

6. **Restart policies explícitas**
   ```yaml
   restart: always  # Opcionalmente: on-failure:3
   ```

7. **Variables de entorno desde `.env`**
   ```yaml
   # ✅ Correcto
   environment:
     POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
   
   # ❌ Prohibido
   environment:
     POSTGRES_PASSWORD: MiPassword123
   ```

### Red Interna

```yaml
networks:
  bluemetrics-net:
    driver: bridge
```

Todos los servicios deben estar en la misma red interna. Solo `postgres`, `redis`, `app` y `grafana` exponen puertos (siempre en `127.0.0.1`).

---

## 🏗️ Dockerfile de Producción

### Reglas para `Dockerfile.prod`

1. **Multi-stage build obligatorio**
   ```dockerfile
   # Stage 1: Builder (compila dependencias)
   FROM python:3.11-slim as builder
   RUN pip install --prefix=/install -r requirements.txt
   
   # Stage 2: Frontend builder
   FROM node:20-alpine as frontend-builder
   RUN npm ci && npm run build
   
   # Stage 3: Runtime (imagen final mínima)
   FROM python:3.11-slim as runtime
   COPY --from=builder /install /usr/local
   COPY --from=frontend-builder /frontend-build/dist ./frontend/dist
   ```

2. **Usuario no-root obligatorio**
   ```dockerfile
   RUN groupadd -r appuser && useradd -r -g appuser -d /app appuser
   USER appuser
   ```

3. **SIN `--reload` en producción**
   ```dockerfile
   # ✅ Correcto
   CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
   
   # ❌ Prohibido
   CMD ["uvicorn", "src.api.main:app", "--reload", ...]
   ```

4. **Layer caching optimizado**
   ```dockerfile
   # Copiar requirements PRIMERO (cachea si no cambian)
   COPY requirements.txt .
   RUN pip install -r requirements.txt
   
   # Luego copiar código fuente
   COPY src/ ./src/
   ```

5. **Labels informativos**
   ```dockerfile
   LABEL maintainer="BlueMetrics <dev@bluemetrics.co>"
   LABEL version="9.0.0"
   LABEL description="BlueMetrics - Gemelo Digital Hidráulico"
   ```

6. **Tamaño objetivo:** < 1.5GB para la imagen final

---

## 🔐 Configuración y Seguridad

### `.env.example` Obligaciones

1. **Sin valores hardcodeados reales**
   ```bash
   # ✅ Correcto
   POSTGRES_PASSWORD=GENERAR_CON_OPENSSL_RAND_BASE64_32
   SECRET_KEY=GENERAR_CON_OPENSSL_RAND_HEX_32
   
   # ❌ Prohibido
   POSTGRES_PASSWORD=MiPasswordSeguro123
   SECRET_KEY=abc123def456
   ```

2. **Comentarios explicativos en cada variable**
   ```bash
   # Genera con: openssl rand -base64 32
   POSTGRES_PASSWORD=...
   ```

3. **Variables agrupadas por categoría**
   - Identidad del sistema
   - Base de datos
   - Seguridad API
   - Servicios externos
   - Rutas

### Validador de `.env`

El script `scripts/validate-env.sh` debe:

1. Verificar que el archivo existe
2. Validar todas las variables obligatorias
3. Detectar valores placeholder inseguros
4. Verificar longitud mínima de passwords
5. Distinguir obligatorias vs opcionales
6. Retornar código de salida 0 (OK) o 1 (FAIL)

---

## 📦 Scripts de Instalación

### Reglas para `install.sh`

1. **Idempotencia absoluta**
   - Puede ejecutarse múltiples veces sin errores
   - Detecta instalación previa y ofrece opciones
   - No duplica usuarios, directorios ni servicios

2. **Validaciones previas**
   ```bash
   # Verificar root
   [ "$EUID" -ne 0 ] && { echo "Requiere sudo"; exit 1; }
   
   # Verificar OS
   [ -f /etc/os-release ] && source /etc/os-release
   [ "$ID" != "ubuntu" ] && { echo "Solo Ubuntu"; exit 1; }
   
   # Verificar recursos
   # RAM ≥ 8GB, CPU ≥ 4 cores, Disco ≥ 20GB
   ```

3. **Instalación de dependencias**
   - Docker (si no está instalado)
   - Docker Compose plugin
   - Utilidades: git, curl, jq, openssl

4. **Generación automática de `.env`**
   ```bash
   POSTGRES_PASSWORD=$(openssl rand -base64 32)
   SECRET_KEY=$(openssl rand -hex 32)
   GRAFANA_PASSWORD=$(openssl rand -base64 24)
   ```

5. **Permisos restrictivos**
   ```bash
   chmod 600 .env
   chown bmuser:bmuser .env
   ```

6. **Configuración de systemd**
   ```ini
   [Unit]
   Description=BlueMetrics Platform
   After=docker.service
   Requires=docker.service
   
   [Service]
   Type=oneshot
   RemainAfterExit=yes
   ExecStart=/usr/bin/docker compose -f docker-compose.prod.yml up -d
   ExecStop=/usr/bin/docker compose -f docker-compose.prod.yml down
   ```

7. **Mensaje final con credenciales**
   - Mostrar password admin UNA SOLA VEZ
   - Indicar dónde se guardó (`credentials.txt`)
   - Advertir que debe cambiarse en primer login

### Reglas para `uninstall.sh`

1. **Confirmación explícita requerida**
   ```bash
   read -p "Escribe 'DESINSTALAR' para confirmar: " confirm
   [ "$confirm" != "DESINSTALAR" ] && exit 0
   ```

2. **Opciones de seguridad**
   - `--force`: Sin preguntas (peligroso, solo automatización)
   - `--keep-data`: Conserva datos y backups

3. **Orden de limpieza**
   1. Detener servicio systemd
   2. Detener contenedores Docker
   3. Eliminar imágenes y volúmenes
   4. Eliminar directorios
   5. Eliminar servicio systemd
   6. (Opcional) Eliminar usuario

---

## 🗄️ Migraciones y Seeds

### Reglas para `scripts/run-migrations.sh`

1. **Orden estricto de ejecución**
   ```bash
   MIGRATIONS=(
     "sql/schema.sql"
     "sql/003_calibracion_tables.sql"
     "sql/004_escenarios_tables.sql"
     "sql/007_ia_stubs_tables.sql"
     "sql/008_telemetria.sql"
   )
   ```

2. **Idempotencia mediante `IF NOT EXISTS`**
   ```sql
   CREATE TABLE IF NOT EXISTS municipios (...);
   INSERT ... ON CONFLICT DO NOTHING;
   ```

3. **Esperar a que PostgreSQL esté listo**
   ```bash
   for i in {1..30}; do
     docker exec $CONTAINER pg_isready && break
     sleep 1
   done
   ```

### Reglas para `scripts/seed-initial.sh`

1. **Password aleatorio, nunca hardcodeado**
   ```bash
   ADMIN_PASSWORD=$(openssl rand -base64 16 | tr -d "=+/" | cut -c1-16)
   ```

2. **Verificar si admin ya existe**
   ```bash
   ADMIN_EXISTS=$(docker exec -i $CONTAINER psql -tAc \
     "SELECT COUNT(*) FROM usuarios WHERE username = 'admin';")
   [ "$ADMIN_EXISTS" -gt 0 ] && echo "Admin ya existe" && exit 0
   ```

3. **Mostrar password UNA SOLA VEZ**
   ```bash
   echo "  Usuario:  admin"
   echo "  Password: ${ADMIN_PASSWORD}"
   echo "  ⚠️  GUARDAR EN LUGAR SEGURO — NO SE MOSTRARÁ NUEVAMENTE"
   ```

4. **Guardar en archivo con permisos restrictivos**
   ```bash
   echo "$ADMIN_PASSWORD" > credentials.txt
   chmod 600 credentials.txt
   ```

---

## 🩺 Scripts de Diagnóstico

### Reglas para `scripts/doctor.sh`

1. **Secciones organizadas**
   - Sistema Operativo
   - Docker
   - Archivos de Configuración
   - Contenedores Docker
   - Servicios Internos
   - Celery Workers
   - Base de Datos
   - Volúmenes y Datos
   - Puertos y Red
   - Servicio Systemd

2. **Modo verbose opcional**
   ```bash
   [ "$1" = "--verbose" ] && VERBOSE=true
   ```

3. **Distinguir checks críticos vs opcionales**
   ```bash
   check "Nombre" "comando" "esperado" "true"   # Crítico
   check "Nombre" "comando" "esperado" "false"  # Opcional (warning)
   ```

4. **Resumen al final**
   ```
   Total: 45 checks
   ✓ Exitosos: 43
   ○ Advertencias: 1
   ✗ Fallidos: 1
   ```

5. **Código de salida**
   - `0` si no hay errores críticos
   - `1` si hay al menos un error crítico

---

## 📂 Estructura de Directorios en Producción

### Directorios del Sistema

```
/opt/bluemetrics/          # Instalación (código, scripts, compose)
/var/lib/bluemetrics/      # Datos persistentes
/var/backups/bluemetrics/  # Backups
/var/log/bluemetrics/      # Logs del sistema
```

### Volúmenes Docker

```yaml
volumes:
  postgres_data:        # BD PostgreSQL
  redis_data:           # Persistencia Redis
  epanet_modelos:       # Archivos .inp activos
  epanet_calibrados:    # Backups de .inp
  calibration_tmp:      # CSVs temporales
  reportes_pdf:         # Reportes generados
  mlflow_artifacts:     # Modelos de IA
  celery_beat_data:     # Schedule persistente
  grafana_data:         # Dashboards y config
```

---

## 🔍 Validación de Instalación

### Gate Binario de Instalación Exitosa

Una instalación se considera exitosa SOLO si:

- [ ] `install.sh` termina con código de salida 0
- [ ] `docker compose -f docker-compose.prod.yml ps` muestra 7 servicios
- [ ] `scripts/doctor.sh` termina con código de salida 0
- [ ] `curl http://localhost:8000/health` retorna `{"status":"healthy","version":"9.0.0"}`
- [ ] Login con credenciales de `credentials.txt` funciona
- [ ] `scripts/validate-env.sh .env` termina con código 0

### Tiempo Máximo de Instalación

- **Objetivo:** < 15 minutos en servidor con internet decente
- **Aceptable:** < 30 minutos
- **Inaceptable:** > 30 minutos (requiere optimización)

---

## 🚫 Anti-Patrones Prohibidos en Fase 9.1

1. **Bind mounts del repo en producción**
   - El código debe estar DENTRO de la imagen Docker
   - Nunca montar `.` o `./src` en contenedores de producción

2. **Passwords hardcodeados**
   - Ni en `.env.example`, ni en scripts, ni en código
   - Todo generado con `openssl rand`

3. **Scripts sin `set -e`**
   ```bash
   # ✅ Obligatorio
   #!/bin/bash
   set -e
   
   # ❌ Prohibido
   #!/bin/bash
   # sin set -e
   ```

4. **Instalación sin validación de prerequisitos**
   - Siempre validar OS, RAM, CPU, disco antes de instalar

5. **Credenciales mostradas más de una vez**
   - Password admin se muestra UNA vez y se guarda en archivo seguro

6. **Servicios expuestos públicamente**
   - Solo puertos 80/443 (Caddy) expuestos al internet
   - Todo lo demás en `127.0.0.1` o red interna Docker

7. **Imágenes sin versionar**
   - Siempre usar tag explícito (`:9.0.0`), nunca `:latest`

8. **Falta de healthchecks**
   - Todos los servicios críticos deben tener healthcheck

9. **Scripts sin confirmación para acciones destructivas**
   - `uninstall.sh` SIEMPRE requiere confirmación explícita

10. **Migraciones no idempotentes**
    - Todas deben usar `IF NOT EXISTS` u `ON CONFLICT DO NOTHING`

---

## 📊 Métricas de Éxito de Fase 9.1

| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Tiempo de instalación | < 15 min | `time ./install.sh` en Ubuntu virgen |
| Tamaño imagen Docker | < 1.5GB | `docker images bluemetrics/api:9.0.0` |
| Checks doctor.sh | 100% pass | `./scripts/doctor.sh` sin errores |
| Bind mounts en prod | 0 | `grep -E "^\s+-\s+\./" docker-compose.prod.yml` |
| Puertos públicos | Solo 80/443 | `ss -tlnp` en servidor |
| Passwords hardcodeados | 0 | `grep -r "password.*=" . --include="*.sh"` |

---

## 🎓 Mentalidad del Agente en Fase 9.1

1. **Servidor virgen es el estándar:** Todo debe funcionar desde cero.
2. **Idempotencia es ley:** Los scripts pueden ejecutarse N veces sin efectos secundarios.
3. **Seguridad por defecto:** Passwords aleatorios, puertos cerrados, usuario no-root.
4. **Diagnóstico integrado:** El cliente debe poder validar su instalación sin soporte.
5. **Un comando, una instalación:** `sudo ./install.sh` debe ser suficiente.

---

## 📚 Referencias

- `.agents/rules/fase-9-estabilizacion.md` — Reglas generales de Fase 9
- `.agents/workflows/11-fase9.1-empaquetado-portable.md` — Workflow STEP a STEP
- `BlueMetrics_Guia_Construccion_v2.0.docx` — Sección 7 (Seguridad y Producción)
- [Docker Compose Production Best Practices](https://docs.docker.com/compose/production/)
- [12 Factor App — Config](https://12factor.net/config)