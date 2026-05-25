# 🔄 Guía de Actualización — BlueMetrics

**Versión:** 9.6.0  
**Última actualización:** 2026-05-25  
**Audiencia:** Administradores de sistema  
**Tiempo de lectura:** 15 minutos

---

## 🎯 Introducción

Esta guía te enseña a actualizar BlueMetrics a nuevas versiones de forma segura. El proceso incluye:

- ✅ Backup automático antes de actualizar
- ✅ Descarga de nueva versión desde GHCR
- ✅ Ejecución de migraciones de base de datos
- ✅ Rollback automático si algo falla
- ✅ Validación post-actualización

**Tiempo total:** 10-15 minutos

---

## 📋 Tabla de Contenidos

1. [Antes de Actualizar](#1-antes-de-actualizar)
2. [Actualizar a Última Versión Estable](#2-actualizar-a-última-versión-estable)
3. [Actualizar a Versión Específica](#3-actualizar-a-versión-específica)
4. [Rollback (Revertir Actualización)](#4-rollback-revertir-actualización)
5. [Verificación Post-Actualización](#5-verificación-post-actualización)
6. [Troubleshooting](#6-troubleshooting)

---

## 1. Antes de Actualizar

### Paso 1: Verificar versión actual

```bash
# SSH al servidor (vía Tailscale)
ssh bmadmin@100.x.x.x

# Ver versión actual
cat /opt/bluemetrics/.current_version
# Ejemplo: 9.5.0
```

### Paso 2: Verificar que el sistema está healthy

```bash
# Ejecutar doctor
/opt/bluemetrics/scripts/doctor.sh

# Verificar health endpoint
curl -s http://localhost:8000/health | jq
```

**Resultado esperado:**
```json
{
  "status": "healthy",
  "version": "9.5.0",
  ...
}
```

**Si el sistema NO está healthy:**
→ NO actualices. Resuelve los problemas primero usando [Runbook de Incidentes](RUNBOOK_INCIDENTES.md).

### Paso 3: Notificar a usuarios

Envía un mensaje a los usuarios:

```
Asunto: Mantenimiento Programado — BlueMetrics

Estimados usuarios,

El sistema BlueMetrics estará en mantenimiento el [FECHA] de [HORA_INICIO] a [HORA_FIN] para instalar la versión [VERSIÓN].

Durante este tiempo, el sistema no estará disponible.

Disculpen las molestias.

Atentamente,
Equipo de Soporte
```

---

## 2. Actualizar a Última Versión Estable

### Paso 1: Ejecutar script de actualización

```bash
# SSH al servidor
ssh bmadmin@100.x.x.x

# Ejecutar actualización (requiere sudo)
sudo /opt/bluemetrics/update.sh
```

**El script ejecutará automáticamente:**

1. ✅ **Backup de base de datos** (5-10 minutos)
   - Dump completo de PostgreSQL
   - Backup de archivos de configuración
   - Backup de volúmenes críticos

2. ✅ **Descarga de nueva imagen** (2-5 minutos)
   - Pull desde GHCR
   - Verificación de integridad

3. ✅ **Detención de servicios** (30 segundos)
   - Graceful shutdown

4. ✅ **Inicio de nueva versión** (1-2 minutos)
   - Levantar contenedores
   - Esperar healthchecks

5. ✅ **Ejecución de migraciones** (1-3 minutos)
   - Aplicar cambios de schema
   - Idempotente (puede ejecutarse múltiples veces)

6. ✅ **Validación post-update** (1 minuto)
   - Ejecutar `doctor.sh`
   - Verificar health endpoint

### Paso 2: Monitorear el progreso

Verás output como este:

```
═══════════════════════════════════════════════════════
  BlueMetrics — Actualizador
═══════════════════════════════════════════════════════

[INFO] Actualizando de 9.5.0 a 9.6.0...
[INFO] Creando backup de versión 9.5.0...
[INFO]   • Backup de PostgreSQL...
[INFO]   • Backup de configuración...
[INFO]   • Backup de volúmenes...
[OK] Backup creado en: /var/backups/bluemetrics/pre-update_9.5.0_20260525_143200
[INFO] Deteniendo servicios...
[INFO] Descargando imagen Docker 9.6.0...
[INFO] Levantando servicios...
[INFO] Esperando a que los servicios estén saludables...
[INFO] Ejecutando migraciones...
[INFO] Validando instalación...
[OK] Actualización exitosa
[OK] Actualización completada: 9.5.0 → 9.6.0
```

### Paso 3: Verificar nueva versión

```bash
# Ver versión actual
cat /opt/bluemetrics/.current_version
# Debe mostrar: 9.6.0

# Verificar health endpoint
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

✅ **Actualización completada exitosamente.**

---

## 3. Actualizar a Versión Específica

Si necesitas actualizar a una versión específica (no la más reciente):

```bash
# Ver versiones disponibles
curl -s https://api.github.com/repos/L4rxs/bluemetrics/releases | jq '.[].tag_name'

# Actualizar a versión específica
sudo /opt/bluemetrics/update.sh v9.5.1
```

**Útil cuando:**
- La versión más reciente tiene bugs
- Necesitas probar una versión específica antes de producción
- Estás siguiendo un plan de actualización gradual

---

## 4. Rollback (Revertir Actualización)

Si la actualización causó problemas, puedes revertir a la versión anterior:

### Paso 1: Verificar que hay versión anterior disponible

```bash
cat /opt/bluemetrics/.previous_version
# Ejemplo: 9.5.0
```

**Si el archivo no existe:**
→ No puedes hacer rollback. Contacta soporte para restaurar desde backup.

### Paso 2: Ejecutar rollback

```bash
sudo /opt/bluemetrics/update.sh --rollback
```

**El script ejecutará:**

1. ✅ Detener servicios actuales
2. ✅ Descargar imagen de versión anterior
3. ✅ Actualizar `.env` con versión anterior
4. ✅ Levantar servicios
5. ✅ Verificar health

**Tiempo estimado:** 3-5 minutos

### Paso 3: Verificar rollback

```bash
cat /opt/bluemetrics/.current_version
# Debe mostrar la versión anterior (ej: 9.5.0)

curl -s http://localhost:8000/health | jq
```

✅ **Rollback completado.** Contacta soporte para reportar el problema de la versión nueva.

---

## 5. Verificación Post-Actualización

Después de actualizar, verifica que todo funciona correctamente:

### Checklist de Verificación

- [ ] **Health endpoint retorna `"status": "healthy"`**
  ```bash
  curl -s http://localhost:8000/health | jq
  ```

- [ ] **Dashboard carga correctamente**
  ```
  https://bluemetrics.tuempresa.com
  ```

- [ ] **Login funciona**
  - Intenta hacer login con tus credenciales

- [ ] **Simulaciones se ejecutan**
  - Ve a `/simulaciones` y verifica que hay simulaciones recientes

- [ ] **Calibraciones funcionan**
  - Sube un CSV de prueba (puede ser el mismo del mes anterior)

- [ ] **Alertas se generan**
  - Ve a `/alertas` y verifica que hay alertas recientes

- [ ] **Grafana muestra datos**
  ```
  https://grafana.bluemetrics.tuempresa.com
  ```

- [ ] **Uptime Kuma muestra todos los monitores en verde**
  ```
  https://kuma.bluemetrics.tuempresa.com
  ```

### Si algo falla

→ Usa [Runbook de Incidentes](RUNBOOK_INCIDENTES.md) para diagnosticar.

→ Si no puedes resolverlo, haz rollback y contacta soporte.

---

## 6. Troubleshooting

### Problema: "El script de actualización falló"

**Causas posibles:**
1. Espacio en disco insuficiente
2. Problema de conexión a GHCR
3. Migración de base de datos falló

**Solución:**

```bash
# 1. Verificar espacio en disco
df -h /

# 2. Ver logs del script
tail -100 /var/log/bluemetrics/update.log

# 3. Si hay espacio y conexión, intentar nuevamente
sudo /opt/bluemetrics/update.sh

# 4. Si sigue fallando, hacer rollback
sudo /opt/bluemetrics/update.sh --rollback
```

### Problema: "Las migraciones fallaron"

**Causas posibles:**
1. Schema incompatible con versión anterior
2. Base de datos corrupta
3. Permisos insuficientes

**Solución:**

```bash
# 1. Ver logs de migraciones
docker compose -f /opt/bluemetrics/docker-compose.prod.yml logs app | grep -i "migration"

# 2. Hacer rollback
sudo /opt/bluemetrics/update.sh --rollback

# 3. Contactar soporte con los logs
```

### Problema: "El rollback falló"

**Causas posibles:**
1. Backup corrupto
2. Imagen de versión anterior no disponible en GHCR

**Solución:**

```bash
# 1. Verificar que el backup existe
ls -lh /var/backups/bluemetrics/pre-update_*

# 2. Restaurar manualmente desde backup
# Ver Guía de Backup/Restore → GUIA_BACKUP_RESTORE.md

# 3. Contactar soporte inmediatamente
```

---

## 📞 Contacto de Soporte

Si tienes problemas durante la actualización:

- **Email:** soporte@bluemetrics.co
- **Telegram:** @BlueMetricsSoporte
- **Teléfono:** +57 300 123 4567 (solo horario laboral)

**Incluye en tu mensaje:**
- Versión actual: `cat /opt/bluemetrics/.current_version`
- Versión a la que intentas actualizar
- Logs del script: `tail -100 /var/log/bluemetrics/update.log`
- Output de doctor: `/opt/bluemetrics/scripts/doctor.sh`

---

## ✍️ Registro de Cambios

| Fecha | Versión | Cambios | Autor |
|-------|---------|---------|-------|
| 2026-05-25 | 9.6.0 | Versión inicial | BlueMetrics Team |
