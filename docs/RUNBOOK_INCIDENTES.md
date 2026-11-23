# 🚨 Runbook de Incidentes — BlueMetrics

**Versión:** 9.6.0  
**Última actualización:** 2026-05-25  
**Audiencia:** Administradores de sistema, ingenieros de soporte  
**Tiempo de lectura:** 20 minutos

---

## 🎯 Introducción

Este runbook te enseña a responder incidentes graves. Al terminar de leerlo sabrás:

- ✅ Diagnosticar por qué el sistema falló
- ✅ Restaurar servicios caídos
- ✅ Recuperar datos desde backups
- ✅ Escalar a soporte cuando sea necesario

**Regla de oro:** Si después de 15 minutos no has resuelto el incidente, **escala a soporte inmediatamente**.

---

## 📋 Tabla de Contenidos

1. [API No Responde](#1-api-no-responde)
2. [Base de Datos No Conecta](#2-base-de-datos-no-conecta)
3. [Celery No Procesa Tareas](#3-celery-no-procesa-tareas)
4. [Disco Lleno](#4-disco-lleno)
5. [Certificado SSL Expirado](#5-certificado-ssl-expirado)
6. [Backup Falló](#6-backup-falló)
7. [Protocolo de Escalación](#7-protocolo-de-escalación)

---

## 1. API No Responde

**Síntoma:** El dashboard no carga, `curl https://bluemetrics.tuempresa.com/health` retorna timeout o error 502/503.

**Severidad:** 🔴 CRÍTICA — Sistema completamente fuera de servicio

### Paso 1: Verificar que el contenedor está corriendo

```bash
# SSH al servidor (vía Tailscale)
ssh bmadmin@100.x.x.x

# Ver estado de contenedores
docker compose -f /opt/bluemetrics/docker-compose.prod.yml ps
```

**Resultado esperado:**
```
NAME                STATUS
bm_app              Up (healthy)
bm_postgres         Up (healthy)
bm_redis            Up (healthy)
bm_celery_general   Up (healthy)
bm_celery_sim       Up (healthy)
bm_celery_beat      Up (healthy)
bm_grafana          Up (healthy)
```

**Si `bm_app` muestra `Exited` o `Restarting`:**

```bash
# Ver logs del contenedor
docker compose -f /opt/bluemetrics/docker-compose.prod.yml logs app --tail 50

# Buscar errores comunes:
# - "ModuleNotFoundError" → Dependencia faltante
# - "Connection refused" → PostgreSQL/Redis no disponibles
# - "Address already in use" → Puerto 8000 ocupado
```

### Paso 2: Reiniciar el contenedor

```bash
# Reiniciar solo el contenedor de la API
docker compose -f /opt/bluemetrics/docker-compose.prod.yml restart app

# Esperar 30 segundos
sleep 30

# Verificar que está healthy
docker compose -f /opt/bluemetrics/docker-compose.prod.yml ps app
```

### Paso 3: Verificar health endpoint

```bash
curl -s http://localhost:8000/health | jq
```

**Si retorna `"status": "healthy"`:**
✅ **Incidente resuelto.** Documenta en bitácora y continúa.

**Si sigue fallando:**
→ Escala a soporte con los logs completos:
```bash
docker compose -f /opt/bluemetrics/docker-compose.prod.yml logs app > /tmp/api_logs.txt
# Enviar /tmp/api_logs.txt a soporte@bluemetrics.co
```

---

## 2. Base de Datos No Conecta

**Síntoma:** El health endpoint muestra `"postgres": {"status": "unhealthy"}`, las queries fallan con "connection refused".

**Severidad:** 🔴 CRÍTICA — Sin base de datos no hay datos

### Paso 1: Verificar contenedor PostgreSQL

```bash
docker compose -f /opt/bluemetrics/docker-compose.prod.yml ps postgres
```

**Si muestra `Exited`:**

```bash
# Ver logs
docker compose -f /opt/bluemetrics/docker-compose.prod.yml logs postgres --tail 50

# Buscar errores:
# - "FATAL: data directory has wrong ownership" → Problema de permisos
# - "FATAL: could not write to file" → Disco lleno
# - "FATAL: out of memory" → RAM insuficiente
```

### Paso 2: Reiniciar PostgreSQL

```bash
docker compose -f /opt/bluemetrics/docker-compose.prod.yml restart postgres

# Esperar 20 segundos
sleep 20

# Verificar que acepta conexiones
docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec postgres pg_isready -U bluemetrics_user
```

**Resultado esperado:**
```
postgres:5432 - accepting connections
```

### Paso 3: Verificar integridad de datos

```bash
# Conectar a la base de datos
docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec postgres psql -U bluemetrics_user -d bluemetrics

# Ejecutar queries de verificación
SELECT COUNT(*) FROM municipios;
SELECT COUNT(*) FROM nodos;
SELECT COUNT(*) FROM resultados_simulacion WHERE timestamp > NOW() - INTERVAL '24 hours';

# Salir
\q
```

**Si las queries retornan datos:**
✅ **Incidente resuelto.**

**Si las queries fallan o retornan 0 filas:**
→ Necesitas restaurar desde backup. Ve a [Guía de Backup/Restore](GUIA_BACKUP_RESTORE.md).

---

## 3. Celery No Procesa Tareas

**Síntoma:** Las simulaciones no se ejecutan, las calibraciones quedan en estado `pendiente`, el health endpoint muestra `"celery": {"status": "unhealthy"}`.

**Severidad:** 🟡 ALTA — Sistema funciona pero no procesa tareas asíncronas

### Paso 1: Verificar workers Celery

```bash
# Ver estado de workers
docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec celery-general celery -A src.core.celery_app inspect ping

docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec celery-sim celery -A src.core.celery_app inspect ping
```

**Resultado esperado:**
```
celery@bm_celery_general: OK
celery@bm_celery_sim: OK
```

**Si no responde o muestra error:**

```bash
# Reiniciar workers
docker compose -f /opt/bluemetrics/docker-compose.prod.yml restart celery-general celery-sim celery-beat

# Esperar 30 segundos
sleep 30

# Verificar nuevamente
docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec celery-general celery -A src.core.celery_app inspect ping
```

### Paso 2: Verificar tareas registradas

```bash
docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec celery-general celery -A src.core.celery_app inspect registered
```

**Debe mostrar lista de tareas incluyendo:**
- `api.tasks.calibration.run_calibration_pipeline`
- `api.tasks.scenarios.run_scenario_simulation`
- `app.tasks.hydraulic.correr_simulacion`

**Si faltan tareas:**
→ Escala a soporte (problema de código).

---

## 4. Disco Lleno

**Síntoma:** Alertas de Uptime Kuma "Disco > 80%", logs muestran "No space left on device", PostgreSQL no puede escribir.

**Severidad:** 🔴 CRÍTICA — Sistema puede colapsar en cualquier momento

### Paso 1: Verificar uso de disco

```bash
# Ver uso de disco
df -h

# Ver qué está consumiendo espacio
du -sh /var/lib/docker/* | sort -hr | head -10
du -sh /var/log/* | sort -hr | head -10
du -sh /opt/bluemetrics/* | sort -hr | head -10
```

### Paso 2: Limpiar logs antiguos

```bash
# Limpiar logs de Docker mayores a 7 días
find /var/lib/docker/containers/ -name "*-json.log" -mtime +7 -delete

# Limpiar logs del sistema
sudo journalctl --vacuum-time=7d

# Limpiar logs de Caddy
find /var/log/caddy/ -name "*.log" -mtime +7 -delete
```

### Paso 3: Limpiar imágenes Docker antiguas

```bash
# Ver imágenes antiguas
docker images | grep "<none>"

# Eliminar imágenes no utilizadas
docker image prune -f

# Eliminar imágenes de versiones antiguas de BlueMetrics (excepto las 3 más recientes)
docker images bluemetrics/api --format "{{.Tag}}" | sort -V | head -n -3 | xargs -I {} docker rmi bluemetrics/api:{}
```

### Paso 4: Verificar espacio liberado

```bash
df -h /
```

**Si ahora hay > 20% libre:**
✅ **Incidente resuelto.**

**Si sigue lleno:**
→ Necesitas expandir disco o mover datos a NAS. Contacta soporte.

---

## 5. Certificado SSL Expirado

**Síntoma:** Navegador muestra "Su conexión no es privada", `curl -I https://bluemetrics.tuempresa.com` muestra certificado expirado.

**Severidad:** 🟡 ALTA — Sistema funciona pero usuarios no pueden acceder

### Paso 1: Verificar estado de Caddy

```bash
sudo systemctl status caddy
```

**Si muestra errores de certificado:**

```bash
# Ver logs de Caddy
sudo journalctl -u caddy --no-pager -n 50 | grep -i "certificate"
```

### Paso 2: Forzar renovación de certificado

```bash
# Recargar Caddy (intenta renovar certificados automáticamente)
sudo systemctl reload caddy

# Esperar 2 minutos
sleep 120

# Verificar certificado
curl -I https://bluemetrics.tuempresa.com | grep -i "expire"
```

**Si el certificado se renovó:**
✅ **Incidente resuelto.**

**Si sigue expirado:**
→ Problema de DNS o Let's Encrypt. Contacta soporte.

---

## 6. Backup Falló

**Síntoma:** el monitor push de Uptime Kuma del respaldo (`RESPALDO_AVISO_URL`) no recibió señal en más de 25 h, o el cron de `scripts/respaldo.sh` terminó con error.

**Severidad:** 🟡 ALTA — Sin respaldo reciente, riesgo de pérdida de datos

### Paso 1: Ver el log del respaldo

```bash
# El cron recomendado escribe aquí (ver docs/GUIA_BACKUP_RESTORE.md)
tail -50 /var/log/aquality/respaldo.log
# Cada línea "ERROR:" dice qué falló: postgres detenido, falta la clave age,
# destino S3 inaccesible, credenciales, etc.
```

### Paso 2: Ejecutar el respaldo a mano

```bash
cd /opt/aquality && sudo scripts/respaldo.sh
# Imprime la ubicación del respaldo y termina con código 0
```

### Paso 3: Comprobar el respaldo

```bash
# Destino local
ls -lh /var/backups/aquality/ | tail -3
# Destino S3/MinIO
aws s3 ls s3://<bucket>/<prefijo>/ ${RESPALDO_S3_ENDPOINT:+--endpoint-url $RESPALDO_S3_ENDPOINT} | tail -3
```

**Si el respaldo manual funcionó:** revisa por qué falló el cron (`crontab -l`, permisos de Docker).

**Si también falla:** escala con el log completo. Mientras tanto, no borres respaldos antiguos.

---

## 7. Protocolo de Escalación

### Cuándo Escalar a Soporte

Escala **inmediatamente** si:

1. ❌ Después de 15 minutos no has resuelto el incidente
2. ❌ El incidente requiere acceso root que no tienes
3. ❌ Hay pérdida de datos confirmada
4. ❌ El problema es recurrente (mismo incidente 3+ veces en una semana)
5. ❌ No entiendes los logs o errores

### Cómo Escalar

**Email:** soporte@bluemetrics.co

**Asunto:** `[INCIDENTE] [SEVERIDAD] Breve descripción`

**Cuerpo del email:**

```
## Incidente
- **Fecha/Hora:** 2026-05-25 14:32 COT
- **Severidad:** Crítica / Alta / Media
- **Síntoma:** API no responde, retorna 502
- **Impacto:** Dashboard fuera de servicio, usuarios no pueden trabajar

## Diagnóstico Realizado
1. Verifiqué contenedores: `bm_app` está en estado `Restarting`
2. Revisé logs: Error "ModuleNotFoundError: No module named 'wntr'"
3. Intenté reiniciar: `docker compose restart app` pero sigue fallando

## Evidencia Adjunta
- api_logs.txt (logs del contenedor)
- doctor_output.txt (output de `./scripts/doctor.sh`)
- screenshots del dashboard

## Entorno
- **Versión BlueMetrics:** 9.6.0
- **Servidor:** Ubuntu 22.04 LTS
- **Docker:** 24.0.5
```

**Telegram:** @BlueMetricsSoporte

Envía el mismo mensaje pero en formato más corto.

### Tiempos de Respuesta Garantizados

| Severidad | Tiempo de Respuesta | Tiempo de Resolución |
|-----------|--------------------|--------------------|
| 🔴 **Crítica** | < 1 hora | < 4 horas |
| 🟡 **Alta** | < 4 horas | < 24 horas |
| 🟢 **Media** | < 8 horas | < 72 horas |

---

## 📞 Contacto de Emergencia

**Fuera de horario laboral (noches y fines de semana):**

- **Telegram:** @BlueMetricsEmergencia (solo incidentes críticos)
- **Teléfono:** +57 300 987 6543 (solo si el sistema está completamente caído)

**Regla:** Solo contactar fuera de horario si el incidente es **CRÍTICO** y afecta operación de la planta.

---

## ✍️ Registro de Cambios

| Fecha | Versión | Cambios | Autor |
|-------|---------|---------|-------|
| 2026-05-25 | 9.6.0 | Versión inicial | BlueMetrics Team |
