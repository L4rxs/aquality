# 💾 Guía de Backup y Restore — BlueMetrics

**Versión:** 9.6.0  
**Última actualización:** 2026-05-25  
**Audiencia:** Administradores de sistema  
**Tiempo de lectura:** 20 minutos

---

## 🎯 Introducción

Esta guía te enseña a:

- ✅ Crear backups manuales de la base de datos
- ✅ Restaurar desde backups automáticos
- ✅ Validar integridad de backups
- ✅ Recuperar el sistema después de fallo catastrófico

**Regla de oro:** Un backup no probado NO es un backup. Prueba tus backups regularmente.

---

## 📋 Tabla de Contenidos

1. [Backups Automáticos](#1-backups-automáticos)
2. [Crear Backup Manual](#2-crear-backup-manual)
3. [Restaurar desde Backup](#3-restaurar-desde-backup)
4. [Validar Integridad de Backup](#4-validar-integridad-de-backup)
5. [Recuperación ante Desastre](#5-recuperación-ante-desastre)
6. [Troubleshooting](#6-troubleshooting)

---

## 1. Backups Automáticos

### Configuración Actual

BlueMetrics ejecuta backups automáticos diariamente:

- **Hora:** 2:00 AM (hora local)
- **Frecuencia:** Diario
- **Retención:** 7 diarios + 4 semanales + 6 mensuales
- **Ubicación:** S3 (AWS o compatible)
- **Encriptación:** AES-256

### Verificar Backups Automáticos

```bash
# Ver logs de backups recientes
tail -20 /var/log/bluemetrics/backup.log

# Verificar que el último backup fue exitoso
grep "Backup completado" /var/log/bluemetrics/backup.log | tail -1
```

**Resultado esperado:**
```
2026-05-25 02:15:32 - Backup completado: 20260525_021530
```

**Si el backup falló:**
→ Ve a [Runbook de Incidentes → Backup Falló](RUNBOOK_INCIDENTES.md#6-backup-falló)

### Listar Backups en S3

```bash
# Ver backups disponibles
aws s3 ls s3://bluemetrics-backups-prod/db/ --endpoint-url ${S3_ENDPOINT}

# Ejemplo de output:
# 2026-05-25 02:15:32    123456789 bluemetrics_prod_20260525_021530.sql.gz
# 2026-05-24 02:15:28    123456789 bluemetrics_prod_20260524_021528.sql.gz
# ...
```

---

## 2. Crear Backup Manual

### Cuándo Crear Backup Manual

- Antes de actualizar BlueMetrics
- Antes de hacer cambios grandes en la base de datos
- Antes de ejecutar migraciones manuales
- Cuando sospechas que algo puede fallar

### Paso 1: Crear backup de base de datos

```bash
# SSH al servidor
ssh bmadmin@100.x.x.x

# Crear directorio para backups manuales
mkdir -p /var/backups/bluemetrics/manual

# Crear backup de PostgreSQL
docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec postgres \
  pg_dump -U bluemetrics_user bluemetrics | gzip > /var/backups/bluemetrics/manual/manual_$(date +%Y%m%d_%H%M%S).sql.gz

# Verificar que se creó
ls -lh /var/backups/bluemetrics/manual/
```

**Resultado esperado:**
```
-rw-r--r-- 1 root root 150M May 25 14:32 manual_20260525_143200.sql.gz
```

### Paso 2: Crear backup de configuración

```bash
# Backup de .env
cp /opt/bluemetrics/.env /var/backups/bluemetrics/manual/.env.backup_$(date +%Y%m%d_%H%M%S)

# Backup de docker-compose.prod.yml
cp /opt/bluemetrics/docker-compose.prod.yml /var/backups/bluemetrics/manual/docker-compose.prod.yml.backup_$(date +%Y%m%d_%H%M%S)

# Backup de Caddyfile
cp /etc/caddy/Caddyfile /var/backups/bluemetrics/manual/Caddyfile.backup_$(date +%Y%m%d_%H%M%S)
```

### Paso 3: Crear backup de volúmenes críticos

```bash
# Backup de modelos EPANET
docker run --rm \
  -v bluemetrics_epanet_modelos:/source:ro \
  -v /var/backups/bluemetrics/manual:/backup \
  alpine tar czf /backup/epanet_modelos_$(date +%Y%m%d_%H%M%S).tar.gz -C /source .

# Backup de reportes generados
docker run --rm \
  -v bluemetrics_reportes_pdf:/source:ro \
  -v /var/backups/bluemetrics/manual:/backup \
  alpine tar czf /backup/reportes_pdf_$(date +%Y%m%d_%H%M%S).tar.gz -C /source .
```

### Paso 4: Subir backup manual a S3 (opcional)

```bash
# Subir backup manual a S3
aws s3 cp /var/backups/bluemetrics/manual/ s3://bluemetrics-backups-prod/manual/ --recursive --endpoint-url ${S3_ENDPOINT}
```

✅ **Backup manual completado.**

---

## 3. Restaurar desde Backup

### Cuándo Restaurar

- Base de datos corrupta
- Pérdida de datos por error humano
- Rollback de actualización falló
- Recuperación ante desastre

### Paso 1: Detener servicios

```bash
# SSH al servidor
ssh bmadmin@100.x.x.x

# Detener servicios
docker compose -f /opt/bluemetrics/docker-compose.prod.yml down
```

### Paso 2: Descargar backup desde S3

```bash
# Crear directorio temporal
mkdir -p /tmp/restore

# Listar backups disponibles
aws s3 ls s3://bluemetrics-backups-prod/db/ --endpoint-url ${S3_ENDPOINT}

# Descargar backup específico (ejemplo: backup de hace 2 días)
aws s3 cp s3://bluemetrics-backups-prod/db/bluemetrics_prod_20260523_021528.sql.gz /tmp/restore/ --endpoint-url ${S3_ENDPOINT}
```

### Paso 3: Restaurar base de datos

```bash
# Iniciar solo PostgreSQL
docker compose -f /opt/bluemetrics/docker-compose.prod.yml up -d postgres

# Esperar a que esté listo
sleep 10

# Restaurar backup
gunzip -c /tmp/restore/bluemetrics_prod_20260523_021528.sql.gz | \
  docker compose -f /opt/bluemetrics/docker-compose.prod.yml exec -T postgres \
  psql -U bluemetrics_user -d bluemetrics
```

**Tiempo estimado:** 5-15 minutos dependiendo del tamaño del backup.

### Paso 4: Restaurar volúmenes (si es necesario)

```bash
# Restaurar modelos EPANET
docker run --rm \
  -v bluemetrics_epanet_modelos:/target \
  -v /tmp/restore:/backup \
  alpine sh -c "cd /target && tar xzf /backup/epanet_modelos_20260523_021528.tar.gz"
```

### Paso 5: Iniciar todos los servicios

```bash
# Levantar todos los servicios
docker compose -f /opt/bluemetrics/docker-compose.prod.yml up -d

# Esperar 30 segundos
sleep 30

# Verificar health
curl -s http://localhost:8000/health | jq
```

**Resultado esperado:**
```json
{
  "status": "healthy",
  "version": "9.6.0",
  ...
}
```

✅ **Restauración completada.**

---

## 4. Validar Integridad de Backup

### Cuándo Validar

- Mensualmente (prueba programada)
- Después de crear backup manual importante
- Antes de depender de un backup para restauración

### Paso 1: Crear entorno de prueba

```bash
# Crear directorio para prueba de restore
mkdir -p /tmp/restore_test

# Descargar backup reciente
aws s3 cp s3://bluemetrics-backups-prod/db/bluemetrics_prod_20260525_021530.sql.gz /tmp/restore_test/ --endpoint-url ${S3_ENDPOINT}

# Iniciar PostgreSQL temporal en puerto diferente
docker run -d --name postgres_test \
  -e POSTGRES_DB=bluemetrics_test \
  -e POSTGRES_USER=test_user \
  -e POSTGRES_PASSWORD=test_pass \
  -p 5433:5432 \
  postgis/postgis:15-3.3

# Esperar a que esté listo
sleep 10
```

### Paso 2: Restaurar backup en entorno de prueba

```bash
# Restaurar backup
gunzip -c /tmp/restore_test/bluemetrics_prod_20260525_021530.sql.gz | \
  docker exec -i postgres_test psql -U test_user -d bluemetrics_test
```

### Paso 3: Ejecutar queries de verificación

```bash
# Conectar a la base de datos de prueba
docker exec -it postgres_test psql -U test_user -d bluemetrics_test

# Ejecutar queries de verificación
SELECT COUNT(*) FROM municipios;
SELECT COUNT(*) FROM nodos;
SELECT COUNT(*) FROM resultados_simulacion WHERE timestamp > NOW() - INTERVAL '7 days';
SELECT MAX(timestamp) FROM resultados_simulacion;

# Salir
\q
```

**Resultado esperado:**
- `municipios`: > 0 filas
- `nodos`: > 100 filas
- `resultados_simulacion`: > 1000 filas en últimos 7 días
- `MAX(timestamp)`: dentro de las últimas 24 horas

### Paso 4: Limpiar entorno de prueba

```bash
# Detener y eliminar contenedor de prueba
docker stop postgres_test
docker rm postgres_test

# Limpiar archivos temporales
rm -rf /tmp/restore_test
```

✅ **Backup validado exitosamente.**

---

## 5. Recuperación ante Desastre

### Escenario: Servidor completamente destruido

Si el servidor físico/virtual fue destruido (fallo de hardware, desastre natural, etc.):

### Paso 1: Provisionar nuevo servidor

1. Crear nuevo servidor Ubuntu 22.04 LTS
2. Configurar SSH con Tailscale
3. Verificar recursos mínimos (8GB RAM, 4 CPU, 100GB disco)

### Paso 2: Instalar BlueMetrics

```bash
# Clonar repositorio
git clone https://github.com/L4rxs/bluemetrics.git /opt/bluemetrics
cd /opt/bluemetrics

# Ejecutar instalador
sudo ./install.sh

# Seguir instrucciones del instalador
```

### Paso 3: Restaurar desde backup más reciente

```bash
# Descargar backup más reciente desde S3
aws s3 cp s3://bluemetrics-backups-prod/db/ /tmp/restore/ --recursive --endpoint-url ${S3_ENDPOINT}

# Identificar backup más reciente
ls -t /tmp/restore/*.sql.gz | head -1

# Restaurar siguiendo procedimiento de [Restaurar desde Backup](#3-restaurar-desde-backup)
```

### Paso 4: Restaurar configuración

```bash
# Restaurar .env desde backup
aws s3 cp s3://bluemetrics-backups-prod/config/.env /opt/bluemetrics/.env --endpoint-url ${S3_ENDPOINT}

# Restaurar Caddyfile
aws s3 cp s3://bluemetrics-backups-prod/config/Caddyfile /etc/caddy/Caddyfile --endpoint-url ${S3_ENDPOINT}

# Reiniciar Caddy
sudo systemctl restart caddy
```

### Paso 5: Verificar restauración completa

```bash
# Ejecutar doctor
/opt/bluemetrics/scripts/doctor.sh

# Verificar health endpoint
curl -s http://localhost:8000/health | jq

# Verificar que todos los servicios están healthy
docker compose -f /opt/bluemetrics/docker-compose.prod.yml ps
```

✅ **Recuperación ante desastre completada.**

---

## 6. Troubleshooting

### Problema: "El backup está corrupto"

**Síntoma:** Al restaurar, PostgreSQL reporta errores de sintaxis o datos incompletos.

**Solución:**

```bash
# 1. Intentar con backup anterior
aws s3 ls s3://bluemetrics-backups-prod/db/ --endpoint-url ${S3_ENDPOINT}
# Elegir backup de día anterior

# 2. Verificar integridad del archivo
gunzip -t /tmp/restore/backup.sql.gz
# Si falla, el archivo está corrupto

# 3. Contactar soporte si todos los backups están corruptos
```

### Problema: "No hay espacio en disco para restaurar"

**Solución:**

```bash
# 1. Verificar espacio disponible
df -h /

# 2. Limpiar archivos innecesarios
docker system prune -f
sudo journalctl --vacuum-time=7d

# 3. Si sigue sin espacio, expandir disco o usar servidor temporal
```

### Problema: "La restauración tomó demasiado tiempo"

**Causa:** Backup muy grande (> 10GB)

**Solución:**

```bash
# 1. Restaurar solo tablas críticas primero
gunzip -c backup.sql.gz | grep -E "CREATE TABLE|INSERT INTO (municipios|nodos|tuberias)" | \
  docker exec -i postgres psql -U bluemetrics_user -d bluemetrics

# 2. Luego restaurar tablas históricas
gunzip -c backup.sql.gz | grep -E "INSERT INTO resultados_simulacion" | \
  docker exec -i postgres psql -U bluemetrics_user -d bluemetrics
```

---

## 📞 Contacto de Soporte

Si tienes problemas con backups o restauración:

- **Email:** soporte@bluemetrics.co
- **Telegram:** @BlueMetricsSoporte
- **Teléfono:** +57 300 123 4567

**Incluye en tu mensaje:**
- Fecha del backup que intentas restaurar
- Logs del proceso de restauración
- Output de `df -h` (espacio en disco)
- Output de `docker ps` (contenedores corriendo)

---

## ✍️ Registro de Cambios

| Fecha | Versión | Cambios | Autor |
|-------|---------|---------|-------|
| 2026-05-25 | 9.6.0 | Versión inicial | BlueMetrics Team |
