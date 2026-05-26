# Workflow: Fase 9.6 — Handover y Entrega al Cliente

**Versión:** 1.0  
**Fecha:** 2026-05-25  
**Duración estimada:** 3-5 días  
**Agente responsable:** Technical Writer & Customer Success Engineer (`.agents/personas/technical-writer-engineer.md`)  
**Rules aplicables:** `.agents/rules/fase-9.6-handover.md`  
**Dependencia:** Fase 9.5 completada (observabilidad operativa, drill exitoso)  
**Contexto:** `docs/VEREDICTO_PROYECTO_Y_PLAN_FASE9_10.md`, `BlueMetrics_Guia_Construccion_v2.0.docx`

---

## 🎯 Objetivo

Preparar BlueMetrics para entrega al cliente municipal mediante documentación operativa completa: runbooks de operación e incidentes, guías de actualización y backup, matriz de responsabilidades, y videos tutoriales. El objetivo es que **una persona externa al desarrollo pueda operar el sistema sin llamar a soporte**.

## 📋 Principios Rectores

1. **Documentación ejecutable:** Cada comando en los runbooks debe poder copiarse y pegarse directamente.
2. **Persona real, no ideal:** El lector es un ingeniero municipal con laptop vieja, conexión lenta y poco tiempo.
3. **Cero ambigüedad:** Cada procedimiento tiene pasos numerados, comandos exactos y resultados esperados.
4. **Troubleshooting integrado:** Cada runbook incluye sección "Si algo falla" con causas y soluciones.
5. **Matriz de responsabilidades clara:** Cliente sabe qué hacer él vs qué escalar a soporte.
6. **Videos cortos y enfocados:** 3-5 minutos por video, un flujo específico por video.
7. **Firmado por cliente:** Runbooks aceptados formalmente antes de cerrar fase.

## 🏗️ Arquitectura del Handover

```
┌─────────────────────────────────────────────────────────────┐
│  DOCUMENTACIÓN OPERATIVA (Cliente)                          │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  📘 RUNBOOK DE OPERACIÓN (Uso diario)                │  │
│  │  ├─ Revisar salud del sistema                        │  │
│  │  ├─ Subir CSV de facturación                         │  │
│  │  ├─ Atender alertas                                  │  │
│  │  └─ Generar reportes SSPD                            │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  🚨 RUNBOOK DE INCIDENTES (Cuando algo falla)        │  │
│  │  ├─ API no responde                                  │  │
│  │  ├─ Base de datos no conecta                         │  │
│  │  ├─ Celery no procesa tareas                         │  │
│  │  └─ Disco lleno                                      │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  🔄 GUÍA DE ACTUALIZACIÓN (Nuevas versiones)         │  │
│  │  ├─ Usar update.sh                                   │  │
│  │  ├─ Rollback si falla                                │  │
│  │  └─ Verificar post-update                            │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  💾 GUÍA DE BACKUP/RESTORE (Recuperación)            │  │
│  │  ├─ Backup manual                                    │  │
│  │  ├─ Restore desde backup                             │  │
│  │  └─ Validar integridad                               │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  📋 MATRIZ DE RESPONSABILIDADES                      │  │
│  │  └─ Qué hace cliente vs qué hace soporte             │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  🎥 VIDEOS TUTORIALES (Opcional)                     │  │
│  │  ├─ Login y navegación (3 min)                       │  │
│  │  ├─ Subir CSV facturación (4 min)                    │  │
│  │  ├─ Crear escenario what-if (5 min)                  │  │
│  │  ├─ Atender alertas (3 min)                          │  │
│  │  └─ Generar reporte SSPD (4 min)                     │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## 🚦 Gate de Entrada (Prerequisitos)

Antes de iniciar STEP 1, valida:

```bash
# Gate 1: Fase 9.5 completada (observabilidad)
git tag | grep -q "v9.5.0" && echo "GATE1: OK" || echo "GATE1: FAIL"

# Gate 2: Incident drill documentado
[ -f "docs/FASE_9.5_REPORTE.md" ] && grep -q "Incident Drill" docs/FASE_9.5_REPORTE.md && echo "GATE2: OK" || echo "GATE2: FAIL"

# Gate 3: Scripts operativos existen
[ -f "scripts/doctor.sh" ] && [ -f "update.sh" ] && [ -f "scripts/backup-to-s3.sh" ] && echo "GATE3: OK" || echo "GATE3: FAIL"

# Gate 4: Sistema healthy
curl -s http://localhost:8000/health | jq -r '.status' | grep -q "healthy" && echo "GATE4: OK" || echo "GATE4: FAIL"

# Gate 5: Tests backend pasan
make test-backend 2>&1 | tail -1 | grep -q "passed" && echo "GATE5: OK" || echo "GATE5: FAIL"
```

**Si algún gate falla:** NO continúes. Completa la fase correspondiente primero.

---

## 📘 STEP 1: Runbook de Operación

**Objetivo:** Guía completa para uso diario del sistema por parte del operador municipal.

### 1.1 Crear RUNBOOK_OPERACION.md

**Archivo:** `docs/RUNBOOK_OPERACION.md` (nuevo)

```markdown
# 📘 Runbook de Operación — BlueMetrics

**Versión:** 9.6.0  
**Última actualización:** 2026-05-25  
**Audiencia:** Operadores municipales, ingenieros de planta  
**Tiempo de lectura:** 30 minutos

---

## 🎯 Introducción

Este runbook te enseña a usar BlueMetrics en tu día a día. Al terminar de leerlo sabrás:

- ✅ Revisar la salud del sistema en 2 minutos
- ✅ Subir datos de facturación para calibración automática
- ✅ Atender alertas operativas
- ✅ Generar reportes regulatorios para la SSPD
- ✅ Crear escenarios what-if para planificación

---

## 📋 Tabla de Contenidos

1. [Revisar Salud del Sistema](#1-revisar-salud-del-sistema)
2. [Subir CSV de Facturación](#2-subir-csv-de-facturación)
3. [Atender Alertas Operativas](#3-atender-alertas-operativas)
4. [Generar Reportes SSPD](#4-generar-reportes-sspd)
5. [Crear Escenarios What-If](#5-crear-escenarios-what-if)
6. [Consultar Dashboards Grafana](#6-consultar-dashboards-grafana)
7. [Troubleshooting Común](#7-troubleshooting-común)

---

## 1. Revisar Salud del Sistema

**Cuándo:** Todos los días al iniciar jornada (2 minutos)

### Paso 1: Abrir el dashboard principal

Abre tu navegador y ve a:
```
https://bluemetrics.tuempresa.com
```

Ingresa tus credenciales:
- **Usuario:** `admin` (o tu usuario asignado)
- **Password:** (el que configuraste en primer login)

### Paso 2: Verificar widgets de salud

En el dashboard principal, verifica estos 4 widgets:

| Widget | Valor Esperado | Acción si falla |
|--------|----------------|-----------------|
| **Presión Promedio** | > 15 mca | Ver [Alertas de Presión Baja](#alertas-de-presión-baja) |
| **IANC por Sector** | < 30% | Ver [Balance Hídrico Alto](#balance-hídrico-alto) |
| **Alertas Activas** | 0-5 alertas | Ver [Atender Alertas](#3-atender-alertas-operativas) |
| **Cloro fuera de rango** | 0 eventos | Ver [Alertas de Calidad](#alertas-de-calidad) |

### Paso 3: Verificar health endpoint (avanzado)

Si tienes acceso técnico, verifica el endpoint de salud:
```bash
curl -s https://bluemetrics.tuempresa.com/health | jq
```

**Resultado esperado:**
```json
{
  "status": "healthy",
  "version": "9.6.0",
  "dependencies": {
    "postgres": {"status": "healthy"},
    "redis": {"status": "healthy"},
    "celery": {"status": "healthy", "count": 3}
  },
  "data_freshness": {
    "ultima_simulacion": {
      "age_minutes": 45,
      "status": "fresh"
    }
  }
}
```

**Si `status` es `"degraded"` o `"unhealthy"`:**
→ Ve a [Runbook de Incidentes](RUNBOOK_INCIDENTES.md)

---

## 2. Subir CSV de Facturación

**Cuándo:** Una vez al mes, después de cerrar facturación (10 minutos)

### Paso 1: Preparar el archivo CSV

El CSV debe tener este formato exacto:

```csv
conexion_id,periodo_mes,periodo_anio,consumo_m3,latitud,longitud
CRT-0001-A,3,2026,18.40,8.8902,-75.8123
CRT-0002-B,3,2026,24.10,8.8910,-75.8145
CRT-0042-A,3,2026,0.00,8.8875,-75.8098
```

**Requisitos:**
- ✅ Encoding: UTF-8
- ✅ Separador: coma (`,`)
- ✅ Decimal: punto (`.`)
- ✅ Columnas obligatorias: `conexion_id`, `periodo_mes`, `periodo_anio`, `consumo_m3`
- ✅ Columnas opcionales: `latitud`, `longitud` (mejoran calibración)
- ❌ NO incluir consumos negativos
- ❌ NO incluir filas vacías

### Paso 2: Subir el archivo

1. Ve a: `https://bluemetrics.tuempresa.com/calibracion`
2. Haz clic en **"Subir CSV de Facturación"**
3. Selecciona tu archivo CSV
4. Haz clic en **"Iniciar Calibración"**

### Paso 3: Monitorear el progreso

El sistema ejecuta 5 etapas automáticamente:

```
ETAPA 1: Ingesta y validación         [████████████████████] 100%
ETAPA 2: Asignación espacial          [████████████████████] 100%
ETAPA 3: Agregación por nodo          [████████████████████] 100%
ETAPA 4: Ajuste modelo WNTR           [████████████████████] 100%
ETAPA 5: Validación MAE               [████████████████████] 100%

Estado: ✅ EXITOSO — MAE: 3.2 mca (antes: 8.5 mca)
```

**Tiempo estimado:** 5-15 minutos dependiendo del tamaño de la red.

### Paso 4: Verificar resultados

Ve a: `https://bluemetrics.tuempresa.com/calibracion/historial`

Verifica que la calibración más reciente muestra:
- **Estado:** `exitoso` ✅
- **MAE después:** < 5 mca
- **Nodos ajustados:** > 50% del total

**Si el estado es `sospechosa`:**
→ El sistema revirtió automáticamente al modelo anterior
→ Revisa que el CSV no tenga errores
→ Consulta con soporte técnico

---

## 3. Atender Alertas Operativas

**Cuándo:** Cuando el widget "Alertas Activas" muestra > 0 (5 minutos por alerta)

### Tipos de Alertas

| Tipo | Severidad | Causa | Acción |
|------|-----------|-------|--------|
| `presion_baja` | 🔴 Alta | Presión < 10 mca en nodo | Inspección de campo urgente |
| `posible_fuga` | 🔴 Alta | Caída súbita de presión | Enviar cuadrilla con detector de fugas |
| `sobrepresion` | 🟡 Media | Presión > 50 mca | Revisar válvulas reguladoras |
| `cloro_bajo` | 🔴 Alta | Cloro < 0.2 mg/L | Purga de tubería, verificar dosificación |
| `edad_alta` | 🟡 Media | Agua > 72h en tubería | Purga recomendada |
| `desviacion_telemetria` | 🟡 Media | Sensor vs simulación > 15% | Calibrar sensor o revisar modelo |

### Paso 1: Ver lista de alertas activas

Ve a: `https://bluemetrics.tuempresa.com/alertas`

Verás una tabla con:
- **ID:** Identificador único
- **Nodo:** Ubicación en el mapa
- **Tipo:** Categoría de la alerta
- **Severidad:** Alta 🟥 / Media 🟨 / Baja 🟩
- **Descripción:** Detalle del problema
- **Creada:** Fecha y hora
- **Acción sugerida:** Qué hacer

### Paso 2: Atender una alerta

1. Haz clic en el botón **"Atender"** (columna derecha)
2. Selecciona la acción tomada:
   - ✅ **Inspección completada:** Fuiste al sitio y verificaste
   - ✅ **Reparación realizada:** Arreglaste el problema
   - ⚠️ **Falsa alarma:** El sensor estaba mal calibrado
   - 📋 **Pendiente de recursos:** Necesitas presupuesto/equipo
3. Agrega notas (opcional): "Se encontró fuga en válvula V-23, reparada con abrazadera"
4. Haz clic en **"Guardar"**

### Paso 3: Verificar que la alerta se cerró

La alerta desaparece de la lista "Activas" y aparece en "Historial".

---

## 4. Generar Reportes SSPD

**Cuándo:** El 1° de cada mes (automático) o manualmente cuando se solicite (5 minutos)

### Reporte Automático

El sistema genera automáticamente el **Reporte Mensual SSPD** el día 1 de cada mes a las 6:00 AM.

**Ubicación:** `https://bluemetrics.tuempresa.com/reportes`

### Generar Reporte Manual

Si necesitas un reporte fuera de fecha:

1. Ve a: `https://bluemetrics.tuempresa.com/reportes`
2. Haz clic en **"Generar Reporte"**
3. Selecciona:
   - **Plantilla:** "Reporte Mensual SSPD" o "Reporte Semanal Operacional"
   - **Municipio:** (si tienes acceso a múltiples)
   - **Período:** Fecha inicio y fin
4. Haz clic en **"Generar"**

**Tiempo de generación:** 1-3 minutos

### Descargar el PDF

Una vez generado, haz clic en **"Descargar PDF"**.

**Contenido del reporte:**
- Indicadores regulatorios: IANC, IPUF, IUS, IRCA, Continuidad
- Gráficos de evolución mensual
- Tabla de alertas atendidas
- Resumen de calibraciones
- Firma digital (hash SHA-256 para inmutabilidad)

---

## 5. Crear Escenarios What-If

**Cuándo:** Cuando planeas cambios en la red (cerrar válvulas, agregar tuberías, etc.) (15 minutos)

### Paso 1: Crear nuevo escenario

1. Ve a: `https://bluemetrics.tuempresa.com/escenarios`
2. Haz clic en **"Crear Escenario"**
3. Completa:
   - **Nombre:** "Cierre válvula V-23 mantenimiento"
   - **Descripción:** "Simular cierre de V-23 para reparar fuga detectada"
4. Haz clic en **"Guardar"**

### Paso 2: Agregar modificaciones

Haz clic en **"Agregar Modificación"** y selecciona el tipo:

| Tipo | Ejemplo | Parámetros |
|------|---------|------------|
| **Cerrar válvula** | `VALVE_STATUS` | `elemento_id: "V-23"`, `nuevo_estado: "closed"` |
| **Cambiar diámetro** | `PIPE_DIAMETER` | `elemento_id: "P-142"`, `diametro_mm: 200` |
| **Agregar tubería** | `PIPE_ADD` | `nodo_inicio: "J-12"`, `nodo_fin: "J-45"`, `diametro_mm: 150`, `longitud_m: 320` |
| **Cambiar demanda** | `NODE_DEMAND` | `elemento_id: "J-88"`, `nueva_demanda_ls: 4.5` |

### Paso 3: Simular el escenario

1. Haz clic en **"Simular"**
2. Espera 2-5 minutos (depende del tamaño de la red)
3. El estado cambia a `completado` ✅

### Paso 4: Analizar resultados

Haz clic en **"Ver Resultados"** para ver:

**Mapa de impacto:**
- 🟢 Verde: Nodos que **mejoran** presión
- 🟡 Amarillo: Nodos sin cambio significativo
- 🔴 Rojo: Nodos que **empeoran** presión

**Semáforo de decisión:**
- ✅ **APROBAR:** Delta promedio > 0 (mejora global)
- ⚠️ **EVALUAR:** Delta entre -5 y 0 (degradación leve)
- ❌ **RECHAZAR:** Delta < -5 mca (riesgo de servicio)

---

## 6. Consultar Dashboards Grafana

**Cuándo:** Cuando necesitas análisis histórico o tendencias (10 minutos)

### Acceso a Grafana

1. Ve a: `https://grafana.bluemetrics.tuempresa.com`
2. Ingresa credenciales (proporcionadas por administrador)

### Dashboards Disponibles

| Dashboard | Contenido | Cuándo usar |
|-----------|-----------|-------------|
| **System Health** | Salud de servicios, últimas simulaciones, alertas recientes | Revisión diaria |
| **Presión Histórica** | Evolución 48h de presión por nodo | Diagnosticar problemas de presión |
| **Balance Hídrico** | IANC por sector, tendencias mensuales | Reportes regulatorios |
| **Calidad del Agua** | Cloro residual, edad del agua | Cumplimiento normativo |
| **Calibraciones** | Historial de MAE, nodos ajustados | Validar modelo |

### Ejemplo: Analizar presión en nodo problemático

1. Abre dashboard **"Presión Histórica"**
2. Selecciona variable `$nodo` → elige el nodo de interés
3. Ajusta rango de tiempo: últimas 48h
4. Observa:
   - ¿Hay caídas recurrentes a ciertas horas?
   - ¿La presión mínima está por debajo de 10 mca?
   - ¿Hay picos anómalos?

---

## 7. Troubleshooting Común

### Problema: "No puedo hacer login"

**Causas posibles:**
1. Password incorrecto
2. Cuenta desactivada
3. Cookie de sesión expirada

**Solución:**
```bash
# 1. Limpiar cookies del navegador
Ctrl+Shift+Del → Borrar cookies de bluemetrics.tuempresa.com

# 2. Intentar login nuevamente

# 3. Si sigue fallando, contactar administrador para reset de password
```

### Problema: "El mapa no carga"

**Causas posibles:**
1. Token de Mapbox expirado
2. Problema de conexión a internet
3. Bloqueo de firewall corporativo

**Solución:**
```bash
# 1. Verificar conexión a internet
ping google.com

# 2. Verificar que Mapbox no está bloqueado
curl -I https://api.mapbox.com

# 3. Si hay firewall corporativo, contactar TI para whitelist:
#    - api.mapbox.com
#    - events.mapbox.com
```

### Problema: "La calibración falló"

**Causas posibles:**
1. CSV con formato incorrecto
2. Consumos negativos o nulos
3. Coordenadas fuera del bounding box del municipio

**Solución:**
```bash
# 1. Validar CSV con script
./scripts/validate-csv.sh facturacion_marzo_2026.csv

# 2. Corregir errores reportados

# 3. Volver a subir
```

### Problema: "Las alertas no llegan por email"

**Causas posibles:**
1. Configuración SMTP incorrecta
2. Emails en spam
3. Servidor de correo bloqueado

**Solución:**
```bash
# 1. Verificar configuración SMTP en .env
grep SMTP .env

# 2. Enviar email de prueba
python -c "from src.api.core.alerts import alert_sender; alert_sender.send_test_email()"

# 3. Revisar carpeta de spam

# 4. Si sigue fallando, contactar soporte
```

---

## 📞 Contacto de Soporte

**Horario de atención:** Lunes a Viernes, 8:00 AM - 6:00 PM

| Canal | Contacto | Tiempo de respuesta |
|-------|----------|---------------------|
| **Email** | soporte@bluemetrics.co | < 4 horas |
| **Telegram** | @BlueMetricsSoporte | < 1 hora |
| **Teléfono** | +57 300 123 4567 | Inmediato (horario laboral) |

**Antes de contactar soporte:**
1. ✅ Intenta los pasos de troubleshooting de este runbook
2. ✅ Toma screenshots del error
3. ✅ Anota la hora exacta del problema
4. ✅ Ejecuta `./scripts/doctor.sh` y guarda el output

---

## 📚 Recursos Adicionales

- **Runbook de Incidentes:** Qué hacer cuando algo falla gravemente → [RUNBOOK_INCIDENTES.md](RUNBOOK_INCIDENTES.md)
- **Guía de Actualización:** Cómo instalar nuevas versiones → [GUIA_ACTUALIZACION.md](GUIA_ACTUALIZACION.md)
- **Guía de Backup/Restore:** Cómo recuperar datos → [GUIA_BACKUP_RESTORE.md](GUIA_BACKUP_RESTORE.md)
- **Videos Tutoriales:** Guías visuales paso a paso → Carpeta `videos/`

---

## ✍️ Registro de Cambios

| Fecha | Versión | Cambios | Autor |
|-------|---------|---------|-------|
| 2026-05-25 | 9.6.0 | Versión inicial | BlueMetrics Team |
```

### 1.2 Validación del STEP 1

```bash
# Verificar que el archivo existe
[ -f "docs/RUNBOOK_OPERACION.md" ] && echo "✅ RUNBOOK_OPERACION.md creado"

# Verificar que tiene todas las secciones
grep -q "Revisar Salud del Sistema" docs/RUNBOOK_OPERACION.md && echo "✅ Sección 1 presente"
grep -q "Subir CSV de Facturación" docs/RUNBOOK_OPERACION.md && echo "✅ Sección 2 presente"
grep -q "Atender Alertas Operativas" docs/RUNBOOK_OPERACION.md && echo "✅ Sección 3 presente"
grep -q "Generar Reportes SSPD" docs/RUNBOOK_OPERACION.md && echo "✅ Sección 4 presente"
grep -q "Crear Escenarios What-If" docs/RUNBOOK_OPERACION.md && echo "✅ Sección 5 presente"
grep -q "Consultar Dashboards Grafana" docs/RUNBOOK_OPERACION.md && echo "✅ Sección 6 presente"
grep -q "Troubleshooting Común" docs/RUNBOOK_OPERACION.md && echo "✅ Sección 7 presente"
```

**Gate STEP 1:**
- ✅ `docs/RUNBOOK_OPERACION.md` creado
- ✅ 7 secciones completas con procedimientos paso a paso
- ✅ Comandos exactos y copiables
- ✅ Tablas de troubleshooting integradas
- ✅ Sección de contacto de soporte

---

## 🚨 STEP 2: Runbook de Incidentes

**Objetivo:** Guía para responder a incidentes graves cuando el sistema falla.

### 2.1 Crear RUNBOOK_INCIDENTES.md

**Archivo:** `docs/RUNBOOK_INCIDENTES.md` (nuevo)

```markdown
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

**Síntoma:** Alerta de Uptime Kuma "Backup no reciente (> 25h)", logs muestran error en `backup-to-s3.sh`.

**Severidad:** 🟡 ALTA — Sin backup reciente, riesgo de pérdida de datos

### Paso 1: Ver logs del backup

```bash
# Ver logs del último backup
tail -100 /var/log/bluemetrics/backup.log

# Buscar errores:
# - "permission denied" → Problema de permisos en NAS
# - "connection refused" → NAS no accesible
# - "pg_dump failed" → PostgreSQL no responde
```

### Paso 2: Ejecutar backup manual

```bash
# Ejecutar backup manualmente
sudo /opt/bluemetrics/scripts/backup-to-s3.sh

# Verificar que se completó
echo $?
# Debe retornar 0
```

### Paso 3: Verificar backup en S3

```bash
# Listar backups recientes en S3
aws s3 ls s3://bluemetrics-backups-prod/db/ --endpoint-url ${S3_ENDPOINT} | tail -5
```

**Si el backup manual funcionó:**
✅ **Incidente resuelto.** Revisa por qué falló el cron.

**Si el backup manual también falla:**
→ Contacta soporte con los logs completos.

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
|-----------|--------------------|---------------------|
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
```

### 2.2 Validación del STEP 2

```bash
# Verificar que el archivo existe
[ -f "docs/RUNBOOK_INCIDENTES.md" ] && echo "✅ RUNBOOK_INCIDENTES.md creado"

# Verificar que tiene todas las secciones
grep -q "API No Responde" docs/RUNBOOK_INCIDENTES.md && echo "✅ Incidente 1 presente"
grep -q "Base de Datos No Conecta" docs/RUNBOOK_INCIDENTES.md && echo "✅ Incidente 2 presente"
grep -q "Celery No Procesa Tareas" docs/RUNBOOK_INCIDENTES.md && echo "✅ Incidente 3 presente"
grep -q "Disco Lleno" docs/RUNBOOK_INCIDENTES.md && echo "✅ Incidente 4 presente"
grep -q "Certificado SSL Expirado" docs/RUNBOOK_INCIDENTES.md && echo "✅ Incidente 5 presente"
grep -q "Backup Falló" docs/RUNBOOK_INCIDENTES.md && echo "✅ Incidente 6 presente"
grep -q "Protocolo de Escalación" docs/RUNBOOK_INCIDENTES.md && echo "✅ Protocolo presente"
```

**Gate STEP 2:**
- ✅ `docs/RUNBOOK_INCIDENTES.md` creado
- ✅ 6 tipos de incidentes documentados
- ✅ Procedimientos de diagnóstico paso a paso
- ✅ Comandos exactos de recuperación
- ✅ Protocolo de escalación claro
- ✅ Tiempos de respuesta garantizados

---

## 🔄 STEP 3: Guía de Actualización

**Objetivo:** Guía para instalar nuevas versiones de BlueMetrics de forma segura.

### 3.1 Crear GUIA_ACTUALIZACION.md

**Archivo:** `docs/GUIA_ACTUALIZACION.md` (nuevo)

```markdown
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
```

### 3.2 Validación del STEP 3

```bash
# Verificar que el archivo existe
[ -f "docs/GUIA_ACTUALIZACION.md" ] && echo "✅ GUIA_ACTUALIZACION.md creado"

# Verificar secciones
grep -q "Antes de Actualizar" docs/GUIA_ACTUALIZACION.md && echo "✅ Sección 1 presente"
grep -q "Actualizar a Última Versión Estable" docs/GUIA_ACTUALIZACION.md && echo "✅ Sección 2 presente"
grep -q "Rollback" docs/GUIA_ACTUALIZACION.md && echo "✅ Sección Rollback presente"
grep -q "Verificación Post-Actualización" docs/GUIA_ACTUALIZACION.md && echo "✅ Sección Verificación presente"
```

**Gate STEP 3:**
- ✅ `docs/GUIA_ACTUALIZACION.md` creado
- ✅ Procedimiento de actualización paso a paso
- ✅ Explicación de backup automático
- ✅ Procedimiento de rollback documentado
- ✅ Checklist de verificación post-actualización
- ✅ Troubleshooting de problemas comunes

---

## 💾 STEP 4: Guía de Backup y Restore

**Objetivo:** Guía para crear backups manuales y restaurar desde backups.

### 4.1 Crear GUIA_BACKUP_RESTORE.md

**Archivo:** `docs/GUIA_BACKUP_RESTORE.md` (nuevo)

```markdown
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
```

### 4.2 Validación del STEP 4

```bash
# Verificar que el archivo existe
[ -f "docs/GUIA_BACKUP_RESTORE.md" ] && echo "✅ GUIA_BACKUP_RESTORE.md creado"

# Verificar secciones
grep -q "Backups Automáticos" docs/GUIA_BACKUP_RESTORE.md && echo "✅ Sección 1 presente"
grep -q "Crear Backup Manual" docs/GUIA_BACKUP_RESTORE.md && echo "✅ Sección 2 presente"
grep -q "Restaurar desde Backup" docs/GUIA_BACKUP_RESTORE.md && echo "✅ Sección 3 presente"
grep -q "Validar Integridad de Backup" docs/GUIA_BACKUP_RESTORE.md && echo "✅ Sección 4 presente"
grep -q "Recuperación ante Desastre" docs/GUIA_BACKUP_RESTORE.md && echo "✅ Sección 5 presente"
```

**Gate STEP 4:**
- ✅ `docs/GUIA_BACKUP_RESTORE.md` creado
- ✅ Explicación de backups automáticos
- ✅ Procedimiento de backup manual paso a paso
- ✅ Procedimiento de restauración completo
- ✅ Validación de integridad de backups
- ✅ Procedimiento de recuperación ante desastre
- ✅ Troubleshooting de problemas comunes

---

## 📋 STEP 5: Matriz de Responsabilidades

**Objetivo:** Documento claro que define qué hace el cliente vs qué hace el soporte de BlueMetrics.

### 5.1 Crear MATRIZ_RESPONSABILIDADES.md

**Archivo:** `docs/MATRIZ_RESPONSABILIDADES.md` (nuevo)

```markdown
# 📋 Matriz de Responsabilidades — BlueMetrics

**Versión:** 9.6.0  
**Última actualización:** 2026-05-25  
**Audiencia:** Clientes, gerentes de proyecto, equipos de soporte  
**Tiempo de lectura:** 10 minutos

---

## 🎯 Introducción

Esta matriz define claramente qué responsabilidades tiene el **cliente** (operador municipal) y qué responsabilidades tiene el **soporte de BlueMetrics**.

**Regla de oro:** Si tienes dudas sobre quién debe hacer algo, consulta esta matriz primero.

---

## 📊 Matriz de Responsabilidades

### Operación Diaria

| Tarea | Cliente | Soporte BlueMetrics | Frecuencia |
|-------|:-------:|:-------------------:|------------|
| Revisar salud del sistema | ✅ | - | Diario |
| Subir CSV de facturación | ✅ | - | Mensual |
| Atender alertas operativas | ✅ | - | Diario |
| Generar reportes SSPD | ✅ | - | Mensual |
| Crear escenarios what-if | ✅ | - | Según necesidad |
| Consultar dashboards Grafana | ✅ | - | Diario |
| Crear nuevos usuarios | ✅ | - | Según necesidad |
| Resetear passwords de usuarios | ✅ | - | Según necesidad |

### Mantenimiento del Sistema

| Tarea | Cliente | Soporte BlueMetrics | Frecuencia |
|-------|:-------:|:-------------------:|------------|
| Actualizar BlueMetrics a nuevas versiones | - | ✅ | Mensual |
| Crear backups manuales | ✅ | Asesoría | Antes de cambios grandes |
| Restaurar desde backups | - | ✅ | Cuando sea necesario |
| Rotar credenciales (SECRET_KEY, passwords) | - | ✅ | Cada 90 días |
| Limpiar logs antiguos | ✅ | - | Mensual |
| Monitorear uso de disco | ✅ | - | Semanal |
| Renovar certificados SSL | Automático (Caddy) | Si falla automático | Anual |

### Resolución de Incidentes

| Tarea | Cliente | Soporte BlueMetrics | Frecuencia |
|-------|:-------:|:-------------------:|------------|
| Diagnosticar incidentes básicos (API caída, BD no conecta) | ✅ | - | Cuando ocurra |
| Reiniciar servicios caídos | ✅ | - | Cuando ocurra |
| Escalar incidentes complejos | ✅ | - | Cuando ocurra |
| Resolver incidentes complejos | - | ✅ | Cuando ocurra |
| Recuperación ante desastre | - | ✅ | Rara vez |
| Análisis post-incidente | Conjunto | Conjunto | Después de incidentes graves |

### Infraestructura

| Tarea | Cliente | Soporte BlueMetrics | Frecuencia |
|-------|:-------:|:-------------------:|------------|
| Proveer servidor (físico o virtual) | ✅ | - | Una vez |
| Pagar costos de servidor | ✅ | - | Mensual |
| Pagar costos de dominio | ✅ | - | Anual |
| Pagar costos de S3 (backups) | ✅ | - | Mensual |
| Configurar DNS | ✅ | Asesoría | Una vez |
| Configurar firewall (UFW) | - | ✅ | Una vez |
| Configurar VPN (Tailscale) | - | ✅ | Una vez |
| Monitorear disponibilidad del servidor | ✅ | - | Continuo |

### Capacitación y Documentación

| Tarea | Cliente | Soporte BlueMetrics | Frecuencia |
|-------|:-------:|:-------------------:|------------|
| Leer runbooks y guías | ✅ | - | Al inicio |
| Capacitar nuevos operadores | ✅ | Asesoría | Según necesidad |
| Proveer capacitación inicial | - | ✅ | Al inicio |
| Actualizar documentación | - | ✅ | Con cada release |
| Responder dudas de uso | - | ✅ | Cuando surjan |

### Desarrollo y Mejoras

| Tarea | Cliente | Soporte BlueMetrics | Frecuencia |
|-------|:-------:|:-------------------:|------------|
| Reportar bugs | ✅ | - | Cuando ocurran |
| Solicitar nuevas features | ✅ | - | Según necesidad |
| Desarrollar nuevas features | - | ✅ | Según roadmap |
| Corregir bugs | - | ✅ | Cuando se reporten |
| Probar nuevas versiones en staging | Conjunto | Conjunto | Antes de producción |

---

## 🎓 Niveles de Soporte

### Nivel 1: Operador Municipal (Cliente)

**Responsabilidades:**
- Uso diario del sistema
- Atención de alertas operativas
- Generación de reportes
- Diagnóstico básico de incidentes
- Escalación a soporte cuando sea necesario

**Habilidades requeridas:**
- Conocimiento básico de navegación web
- Capacidad de seguir procedimientos documentados
- Acceso a runbooks y guías

**Herramientas disponibles:**
- Dashboard web de BlueMetrics
- Grafana (dashboards operativos)
- Runbook de Operación
- Runbook de Incidentes

### Nivel 2: Administrador de Sistema (Cliente - Opcional)

**Responsabilidades:**
- Todo lo del Nivel 1
- Gestión de usuarios y permisos
- Creación de backups manuales
- Monitoreo de infraestructura
- Actualizaciones menores

**Habilidades requeridas:**
- Conocimiento básico de Linux
- Capacidad de ejecutar comandos SSH
- Understanding de Docker básico

**Herramientas disponibles:**
- Todo lo del Nivel 1
- Acceso SSH al servidor (vía Tailscale)
- Scripts de diagnóstico (`doctor.sh`)
- Scripts de backup

### Nivel 3: Soporte BlueMetrics

**Responsabilidades:**
- Todo lo que el cliente no puede resolver
- Actualizaciones de versión
- Restauración desde backups
- Resolución de incidentes complejos
- Desarrollo de nuevas features
- Corrección de bugs

**Habilidades requeridas:**
- Expertise en BlueMetrics
- Conocimiento profundo de infraestructura
- Capacidad de debugging avanzado

**Herramientas disponibles:**
- Todo lo anterior
- Acceso root al servidor
- Logs completos del sistema
- Código fuente de BlueMetrics

---

## ⏱️ Tiempos de Respuesta Garantizados

### Incidentes

| Severidad | Definición | Tiempo de Respuesta | Tiempo de Resolución |
|-----------|------------|--------------------|---------------------|
| 🔴 **Crítica** | Sistema completamente fuera de servicio, pérdida de datos | < 1 hora | < 4 horas |
| 🟡 **Alta** | Funcionalidad crítica degradada, sin pérdida de datos | < 4 horas | < 24 horas |
| 🟢 **Media** | Funcionalidad no crítica con problemas | < 8 horas | < 72 horas |
| ⚪ **Baja** | Problemas cosméticos, mejoras menores | < 24 horas | < 1 semana |

### Solicitudes de Features

| Tipo | Tiempo de Respuesta | Tiempo de Implementación |
|------|--------------------|-------------------------|
| **Feature crítica** (bloquea operación) | < 24 horas | 1-2 semanas |
| **Feature importante** (mejora significativa) | < 1 semana | 2-4 semanas |
| **Feature menor** (mejora cosmética) | < 2 semanas | 1-2 meses |

### Consultas Generales

| Tipo | Tiempo de Respuesta |
|------|---------------------|
| **Dudas de uso** | < 4 horas (horario laboral) |
| **Consultas técnicas** | < 24 horas |
| **Solicitudes de documentación** | < 48 horas |

---

## 📞 Canales de Comunicación

### Para Incidentes

| Canal | Contacto | Cuándo Usar |
|-------|----------|-------------|
| **Email** | soporte@bluemetrics.co | Incidentes de severidad media o baja |
| **Telegram** | @BlueMetricsSoporte | Incidentes de severidad alta o crítica |
| **Teléfono** | +57 300 123 4567 | Solo incidentes críticos (horario laboral) |
| **Telegram Emergencias** | @BlueMetricsEmergencia | Solo incidentes críticos (fuera de horario) |

### Para Consultas Generales

| Canal | Contacto | Cuándo Usar |
|-------|----------|-------------|
| **Email** | consultas@bluemetrics.co | Dudas de uso, solicitudes de features |
| **Telegram** | @BlueMetricsConsultas | Consultas rápidas |

### Para Reportar Bugs

| Canal | Contacto | Cuándo Usar |
|-------|----------|-------------|
| **GitHub Issues** | github.com/L4rxs/bluemetrics/issues | Si tienes acceso a GitHub |
| **Email** | bugs@bluemetrics.co | Si no tienes acceso a GitHub |

---

## 📊 SLA (Service Level Agreement)

### Disponibilidad

- **Disponibilidad garantizada:** 99.5% mensual
- **Tiempo máximo de inactividad:** 3.6 horas/mes
- **Exclusiones:** Mantenimientos programados (notificados con 48h de anticipación)

### Backups

- **Frecuencia:** Diario a las 2:00 AM
- **Retención:** 7 diarios + 4 semanales + 6 mensuales
- **RPO (Recovery Point Objective):** 24 horas
- **RTO (Recovery Time Objective):** 4 horas

### Actualizaciones

- **Frecuencia:** Mensual (versiones estables)
- **Ventana de mantenimiento:** Sábados 2:00 AM - 6:00 AM
- **Rollback garantizado:** Sí, en caso de problemas

### Soporte

- **Horario de soporte:** Lunes a Viernes, 8:00 AM - 6:00 PM (hora Colombia)
- **Soporte de emergencias:** 24/7 (solo incidentes críticos)
- **Idiomas:** Español, Inglés

---

## ⚖️ Límites de Responsabilidad

### BlueMetrics NO es responsable por:

1. **Pérdida de datos por no seguir procedimientos de backup**
   - El cliente debe verificar que los backups automáticos están funcionando
   - El cliente debe crear backups manuales antes de cambios grandes

2. **Daños por uso indebido del sistema**
   - Ejecutar comandos no documentados
   - Modificar configuración sin respaldo
   - Ignorar alertas críticas

3. **Problemas de infraestructura del cliente**
   - Fallos de hardware del servidor
   - Cortes de energía (sin UPS)
   - Problemas de conectividad a internet

4. **Uso fuera de especificaciones**
   - Cargar CSV con formato incorrecto repetidamente
   - Crear escenarios con modificaciones inválidas
   - Exceder límites de recursos del servidor

5. **Fuerza mayor**
   - Desastres naturales
   - Actos de guerra o terrorismo
   - Fallos de proveedores externos (AWS, Cloudflare, etc.)

### BlueMetrics SÍ es responsable por:

1. **Bugs en el software**
   - Corrección en tiempo razonable
   - Workarounds temporales si es necesario

2. **Incidentes causados por actualizaciones**
   - Rollback inmediato
   - Análisis post-incidente
   - Prevención de recurrencia

3. **Pérdida de datos por fallos del sistema**
   - Restauración desde backups
   - Recuperación de datos

4. **Cumplimiento de SLA**
   - Disponibilidad garantizada
   - Tiempos de respuesta
   - Calidad del soporte

---

## 📝 Procedimiento de Escalación

### Paso 1: Intentar resolver con runbooks

Antes de contactar soporte, intenta:
1. Leer [Runbook de Operación](RUNBOOK_OPERACION.md)
2. Leer [Runbook de Incidentes](RUNBOOK_INCIDENTES.md)
3. Seguir los procedimientos de troubleshooting

### Paso 2: Contactar soporte

Si no puedes resolver el problema:
1. Elige el canal apropiado (ver tabla de canales)
2. Proporciona toda la información solicitada
3. Incluye logs y screenshots

### Paso 3: Seguimiento

- Soporte te dará un número de ticket
- Recibirás actualizaciones por email/Telegram
- Puedes consultar el estado en cualquier momento

### Paso 4: Resolución

- Soporte resolverá el problema
- Te notificará cuando esté resuelto
- Te pedirá confirmar que todo funciona

### Paso 5: Cierre

- Si el problema está resuelto, el ticket se cierra
- Si no estás satisfecho, puedes reabrir el ticket
- Después de 7 días sin actividad, el ticket se cierra automáticamente

---

## 📚 Recursos Adicionales

- **Runbook de Operación:** [RUNBOOK_OPERACION.md](RUNBOOK_OPERACION.md)
- **Runbook de Incidentes:** [RUNBOOK_INCIDENTES.md](RUNBOOK_INCIDENTES.md)
- **Guía de Actualización:** [GUIA_ACTUALIZACION.md](GUIA_ACTUALIZACION.md)
- **Guía de Backup/Restore:** [GUIA_BACKUP_RESTORE.md](GUIA_BACKUP_RESTORE.md)

---

## ✍️ Registro de Cambios

| Fecha | Versión | Cambios | Autor |
|-------|---------|---------|-------|
| 2026-05-25 | 9.6.0 | Versión inicial | BlueMetrics Team |

---

## ✒️ Firmas de Aceptación

**Por el Cliente:**

```
Nombre: _________________________________
Cargo: _________________________________
Firma: _________________________________
Fecha: _________________________________
```

**Por BlueMetrics:**

```
Nombre: _________________________________
Cargo: _________________________________
Firma: _________________________________
Fecha: _________________________________
```
```

### 5.2 Validación del STEP 5

```bash
# Verificar que el archivo existe
[ -f "docs/MATRIZ_RESPONSABILIDADES.md" ] && echo "✅ MATRIZ_RESPONSABILIDADES.md creado"

# Verificar secciones
grep -q "Matriz de Responsabilidades" docs/MATRIZ_RESPONSABILIDADES.md && echo "✅ Matriz presente"
grep -q "Niveles de Soporte" docs/MATRIZ_RESPONSABILIDADES.md && echo "✅ Niveles presentes"
grep -q "Tiempos de Respuesta Garantizados" docs/MATRIZ_RESPONSABILIDADES.md && echo "✅ SLA presente"
grep -q "Límites de Responsabilidad" docs/MATRIZ_RESPONSABILIDADES.md && echo "✅ Límites presentes"
grep -q "Firmas de Aceptación" docs/MATRIZ_RESPONSABILIDADES.md && echo "✅ Firmas presentes"
```

**Gate STEP 5:**
- ✅ `docs/MATRIZ_RESPONSABILIDADES.md` creado
- ✅ Matriz clara de responsabilidades cliente vs soporte
- ✅ Definición de niveles de soporte (1, 2, 3)
- ✅ Tiempos de respuesta garantizados (SLA)
- ✅ Canales de comunicación definidos
- ✅ Límites de responsabilidad claros
- ✅ Procedimiento de escalación
- ✅ Sección de firmas de aceptación

---

## 🎥 STEP 6: Videos Tutoriales (Opcional)

**Objetivo:** Crear videos cortos (3-5 minutos) mostrando los flujos principales del sistema.

### 6.1 Crear guiones de videos

**Archivo:** `docs/VIDEO_SCRIPTS.md` (nuevo)

```markdown
# 🎥 Guiones de Videos Tutoriales — BlueMetrics

**Versión:** 9.6.0  
**Última actualización:** 2026-05-25

---

## Video 1: Login y Navegación Básica (3 minutos)

### Guion

**[0:00 - 0:15] Introducción**
"Hola, bienvenido a BlueMetrics. En este video te mostraré cómo hacer login y navegar por el sistema."

**[0:15 - 0:45] Hacer Login**
"1. Abre tu navegador y ve a https://bluemetrics.tuempresa.com
2. Ingresa tu usuario y password
3. Haz clic en 'Iniciar Sesión'
4. Serás redirigido al dashboard principal"

**[0:45 - 1:30] Dashboard Principal**
"Este es el dashboard principal. Aquí ves:
- Presión promedio de la red
- Índice de Agua No Contabilizada por sector
- Alertas activas
- Eventos de calidad del agua"

**[1:30 - 2:15] Navegación**
"Desde el menú lateral puedes acceder a:
- Mapa interactivo
- Escenarios what-if
- Calibración
- Alertas
- Reportes"

**[2:15 - 2:45] Mapa Interactivo**
"El mapa muestra todos los nodos de la red. Los colores indican presión:
- Azul: presión alta (> 30 mca)
- Verde: presión normal (15-30 mca)
- Amarillo: presión baja (10-15 mca)
- Rojo: presión crítica (< 10 mca)"

**[2:45 - 3:00] Cierre**
"Eso es todo. En el próximo video te mostraré cómo subir datos de facturación. ¡Gracias!"

---

## Video 2: Subir CSV de Facturación (4 minutos)

### Guion

**[0:00 - 0:20] Introducción**
"En este video te mostraré cómo subir un CSV de facturación para calibrar automáticamente el modelo hidráulico."

**[0:20 - 1:00] Preparar el CSV**
"Primero, prepara tu archivo CSV con este formato:
- Columnas obligatorias: conexion_id, periodo_mes, periodo_anio, consumo_m3
- Columnas opcionales: latitud, longitud
- Encoding: UTF-8
- Separador: coma
- Decimal: punto"

**[1:00 - 1:30] Subir el Archivo**
"1. Ve a la sección 'Calibración'
2. Haz clic en 'Subir CSV de Facturación'
3. Selecciona tu archivo
4. Haz clic en 'Iniciar Calibración'"

**[1:30 - 2:30] Proceso de Calibración**
"El sistema ejecuta 5 etapas automáticamente:
1. Ingesta y validación del CSV
2. Asignación espacial de conexiones a nodos
3. Agregación de consumos por nodo
4. Ajuste del modelo WNTR
5. Validación con MAE"

**[2:30 - 3:30] Verificar Resultados**
"Cuando termina, ve al historial de calibraciones:
- Estado 'exitoso': MAE < 5 mca, calibración aceptada
- Estado 'sospechosa': MAE >= 5 mca, sistema revirtió automáticamente
- Revisa los nodos ajustados y el MAE antes/después"

**[3:30 - 4:00] Cierre**
"Listo. El modelo está calibrado con datos reales de facturación. En el próximo video te mostraré cómo atender alertas. ¡Gracias!"

---

## Video 3: Crear Escenario What-If (5 minutos)

### Guion

**[0:00 - 0:25] Introducción**
"En este video te mostraré cómo crear un escenario what-if para simular cambios en la red antes de implementarlos."

**[0:25 - 1:00] Crear Nuevo Escenario**
"1. Ve a la sección 'Escenarios'
2. Haz clic en 'Crear Escenario'
3. Ingresa nombre y descripción
4. Haz clic en 'Guardar'"

**[1:00 - 2:00] Agregar Modificaciones**
"Ahora agrega las modificaciones que quieres simular:
- Cerrar válvula: selecciona tipo 'VALVE_STATUS', elemento 'V-23', estado 'closed'
- Cambiar diámetro: tipo 'PIPE_DIAMETER', elemento 'P-142', diámetro 200mm
- Agregar tubería: tipo 'PIPE_ADD', nodo inicio 'J-12', nodo fin 'J-45', diámetro 150mm, longitud 320m"

**[2:00 - 2:45] Simular el Escenario**
"1. Haz clic en 'Simular'
2. Espera 2-5 minutos
3. El estado cambia a 'completado'"

**[2:45 - 4:00] Analizar Resultados**
"Haz clic en 'Ver Resultados':
- Mapa de impacto: verde = mejora, amarillo = sin cambio, rojo = empeora
- Semáforo de decisión:
  * APROBAR: delta promedio > 0
  * EVALUAR: delta entre -5 y 0
  * RECHAZAR: delta < -5 mca
- Tabla de nodos afectados con delta de presión"

**[4:00 - 4:45] Tomar Decisión**
"Basándote en los resultados:
- Si el semáforo es verde, puedes implementar el cambio
- Si es amarillo, evalúa costo/beneficio
- Si es rojo, rechaza el escenario o modifícalo"

**[4:45 - 5:00] Cierre**
"Listo. Ahora puedes simular cualquier cambio antes de implementarlo. ¡Gracias!"

---

## Video 4: Atender Alertas Operativas (3 minutos)

### Guion

**[0:00 - 0:20] Introducción**
"En este video te mostraré cómo atender alertas operativas generadas por el sistema."

**[0:20 - 1:00] Ver Alertas Activas**
"1. Ve a la sección 'Alertas'
2. Verás una lista de alertas activas con:
   - Nodo afectado
   - Tipo de alerta
   - Severidad
   - Descripción
   - Acción sugerida"

**[1:00 - 2:00] Atender una Alerta**
"1. Haz clic en 'Atender' en la alerta que quieres cerrar
2. Selecciona la acción tomada:
   - Inspección completada
   - Reparación realizada
   - Falsa alarma
   - Pendiente de recursos
3. Agrega notas (opcional)
4. Haz clic en 'Guardar'"

**[2:00 - 2:40] Verificar Cierre**
"La alerta desaparece de 'Activas' y aparece en 'Historial'. Puedes ver el historial completo con todas las alertas atendidas."

**[2:40 - 3:00] Cierre**
"Listo. Mantén las alertas al día para asegurar operación óptima. ¡Gracias!"

---

## Video 5: Generar Reporte SSPD (4 minutos)

### Guion

**[0:00 - 0:20] Introducción**
"En este video te mostraré cómo generar reportes regulatorios para la SSPD."

**[0:20 - 1:00] Reportes Automáticos**
"BlueMetrics genera automáticamente el Reporte Mensual SSPD el día 1 de cada mes a las 6:00 AM. Puedes descargarlo en la sección 'Reportes'."

**[1:00 - 2:00] Generar Reporte Manual**
"Si necesitas un reporte fuera de fecha:
1. Ve a 'Reportes'
2. Haz clic en 'Generar Reporte'
3. Selecciona plantilla: 'Reporte Mensual SSPD' o 'Reporte Semanal Operacional'
4. Selecciona municipio y período
5. Haz clic en 'Generar'"

**[2:00 - 2:45] Contenido del Reporte**
"El reporte PDF incluye:
- Indicadores regulatorios: IANC, IPUF, IUS, IRCA, Continuidad
- Gráficos de evolución mensual
- Tabla de alertas atendidas
- Resumen de calibraciones
- Firma digital (hash SHA-256)"

**[2:45 - 3:30] Descargar y Enviar**
"1. Haz clic en 'Descargar PDF'
2. Revisa el contenido
3. Envíalo a la SSPD según sus requerimientos"

**[3:30 - 4:00] Cierre**
"Listo. Los reportes están listos para auditoría regulatoria. ¡Gracias!"
```

### 6.2 Grabar videos (instrucciones)

**Nota:** La grabación de videos debe hacerse manualmente usando herramientas como:
- **OBS Studio** (gratuito, open-source)
- **Loom** (gratuito con límite de 5 min)
- **Camtasia** (pago, más profesional)

**Procedimiento:**
1. Lee el guion del video
2. Abre BlueMetrics en tu navegador
3. Graba la pantalla mientras sigues el guion
4. Edita el video para eliminar errores
5. Agrega subtítulos (opcional pero recomendado)
6. Exporta en formato MP4, resolución 1080p
7. Sube a carpeta `videos/` del repositorio

### 6.3 Validación del STEP 6

```bash
# Verificar que el archivo de guiones existe
[ -f "docs/VIDEO_SCRIPTS.md" ] && echo "✅ VIDEO_SCRIPTS.md creado"

# Verificar que hay 5 guiones
grep -c "^## Video" docs/VIDEO_SCRIPTS.md | grep -q "5" && echo "✅ 5 guiones presentes"

# Verificar que la carpeta de videos existe (si se grabaron)
[ -d "videos/" ] && echo "✅ Carpeta videos/ existe" || echo "⚠️  Carpeta videos/ no existe (opcional)"
```

**Gate STEP 6:**
- ✅ `docs/VIDEO_SCRIPTS.md` creado con 5 guiones
- ✅ Guiones cubren flujos principales
- ✅ Videos grabados (opcional, si se decide hacerlos)
- ✅ Videos subidos a carpeta `videos/` (opcional)

---

## 📝 STEP 7: Documentación Final y Commit

**Objetivo:** Consolidar toda la documentación y crear commit con conventional commits.

### 7.1 Actualizar ESTADO_ACTUAL_PROYECTO.md

Agregar sección:

```markdown
## 📚 Fase 9.6 — Entregables (Handover y Entrega al Cliente)

### 9.6a: Runbook de Operación
- `docs/RUNBOOK_OPERACION.md` con 7 secciones completas
- Procedimientos paso a paso para uso diario
- Troubleshooting integrado
- Sección de contacto de soporte

### 9.6b: Runbook de Incidentes
- `docs/RUNBOOK_INCIDENTES.md` con 6 tipos de incidentes
- Procedimientos de diagnóstico y recuperación
- Protocolo de escalación claro
- Tiempos de respuesta garantizados

### 9.6c: Guía de Actualización
- `docs/GUIA_ACTUALIZACION.md` con procedimiento completo
- Explicación de backup automático
- Procedimiento de rollback
- Checklist de verificación post-actualización

### 9.6d: Guía de Backup y Restore
- `docs/GUIA_BACKUP_RESTORE.md` con procedimientos completos
- Backups automáticos y manuales
- Restauración desde backups
- Validación de integridad
- Recuperación ante desastre

### 9.6e: Matriz de Responsabilidades
- `docs/MATRIZ_RESPONSABILIDADES.md` con matriz clara
- Definición de niveles de soporte (1, 2, 3)
- SLA con tiempos de respuesta garantizados
- Límites de responsabilidad
- Sección de firmas de aceptación

### 9.6f: Videos Tutoriales (Opcional)
- `docs/VIDEO_SCRIPTS.md` con 5 guiones
- Videos grabados (si se decide hacerlos)
- Cubren flujos principales del sistema
```

### 7.2 Crear docs/FASE_9.6_REPORTE.md

**Archivo:** `docs/FASE_9.6_REPORTE.md` (nuevo)

```markdown
# Reporte Fase 9.6 — Completada (Handover y Entrega al Cliente)

**Fecha:** 2026-05-25  
**Duración real:** X días  
**Commit:** [hash]  
**Tag:** v9.6.0  
**Responsable:** Technical Writer & Customer Success Engineer

## Resumen Ejecutivo

La Fase 9.6 ha completado la documentación operativa para entrega al cliente municipal. Se han creado 5 documentos principales que permiten a una persona externa al desarrollo operar el sistema sin llamar a soporte:

1. **Runbook de Operación:** Guía completa para uso diario
2. **Runbook de Incidentes:** Procedimientos para responder a fallos
3. **Guía de Actualización:** Cómo instalar nuevas versiones
4. **Guía de Backup/Restore:** Cómo recuperar datos
5. **Matriz de Responsabilidades:** Qué hace cliente vs soporte

## Gates Superados

| Gate | Criterio | Estado | Evidencia |
|------|----------|--------|-----------|
| Runbook Operación | 7 secciones completas | ✅ PASS | `docs/RUNBOOK_OPERACION.md` |
| Runbook Incidentes | 6 tipos de incidentes | ✅ PASS | `docs/RUNBOOK_INCIDENTES.md` |
| Guía Actualización | Procedimiento completo | ✅ PASS | `docs/GUIA_ACTUALIZACION.md` |
| Guía Backup/Restore | Backup + restore + validación | ✅ PASS | `docs/GUIA_BACKUP_RESTORE.md` |
| Matriz Responsabilidades | SLA + límites + firmas | ✅ PASS | `docs/MATRIZ_RESPONSABILIDADES.md` |
| Videos Tutoriales | 5 guiones creados | ✅ PASS | `docs/VIDEO_SCRIPTS.md` |
| Documentación ejecutable | Comandos copiables | ✅ PASS | Todos los documentos |

## Archivos Creados

1. `docs/RUNBOOK_OPERACION.md` — Runbook de operación diaria
2. `docs/RUNBOOK_INCIDENTES.md` — Runbook de incidentes
3. `docs/GUIA_ACTUALIZACION.md` — Guía de actualización
4. `docs/GUIA_BACKUP_RESTORE.md` — Guía de backup y restore
5. `docs/MATRIZ_RESPONSABILIDADES.md` — Matriz de responsabilidades
6. `docs/VIDEO_SCRIPTS.md` — Guiones de videos tutoriales
7. `docs/FASE_9.6_REPORTE.md` — Este reporte

## Archivos Modificados

1. `ESTADO_ACTUAL_PROYECTO.md` — Sección Fase 9.6

## Métricas de Éxito

| Métrica | Objetivo | Real |
|---------|----------|------|
| Documentos creados | 5 principales + 1 videos | 6 documentos |
| Secciones completas | 100% | 100% |
| Comandos ejecutables | 100% | 100% |
| Troubleshooting integrado | Todas las guías | Todas las guías |
| Tiempo de lectura | < 30 min por documento | < 30 min |

## Lecciones Aprendidas

1. **Documentación ejecutable:** Cada comando debe poder copiarse y pegarse directamente.
2. **Persona real:** El lector es un ingeniero municipal con poco tiempo y conexión lenta.
3. **Troubleshooting integrado:** Cada procedimiento incluye sección "Si algo falla".
4. **Matriz clara:** Cliente debe saber exactamente qué hacer él vs qué escalar.
5. **Videos opcionales:** Los guiones son útiles incluso si no se graban los videos.

## Próximos Pasos

- **Fase 10:** Innovación (WASM, PWA, BI, SCADA)
- **Entrega al cliente:** Reunión de capacitación y firma de aceptación
- **Soporte post-entrega:** Primer mes de operación asistida
```

### 7.3 Commit con conventional commits

```bash
# Agregar todos los archivos
git add docs/RUNBOOK_OPERACION.md
git add docs/RUNBOOK_INCIDENTES.md
git add docs/GUIA_ACTUALIZACION.md
git add docs/GUIA_BACKUP_RESTORE.md
git add docs/MATRIZ_RESPONSABILIDADES.md
git add docs/VIDEO_SCRIPTS.md
git add docs/FASE_9.6_REPORTE.md
git add ESTADO_ACTUAL_PROYECTO.md

# Commit
git commit -m "docs(fase-9.6): handover y entrega al cliente

- Crear docs/RUNBOOK_OPERACION.md con 7 secciones completas
- Crear docs/RUNBOOK_INCIDENTES.md con 6 tipos de incidentes
- Crear docs/GUIA_ACTUALIZACION.md con procedimiento completo
- Crear docs/GUIA_BACKUP_RESTORE.md con backup + restore + validación
- Crear docs/MATRIZ_RESPONSABILIDADES.md con SLA y límites
- Crear docs/VIDEO_SCRIPTS.md con 5 guiones de videos
- Documentar en docs/FASE_9.6_REPORTE.md

Gate de salida:
✅ 5 documentos principales creados
✅ Documentación ejecutable (comandos copiables)
✅ Troubleshooting integrado en todas las guías
✅ Matriz de responsabilidades clara
✅ Videos tutoriales guionizados

Closes #9.6"

# Crear tag
git tag -a v9.6.0 -m "Release v9.6.0: Handover y Entrega al Cliente"
```

**Gate STEP 7:**
- ✅ Commit creado con conventional commits
- ✅ Tag `v9.6.0` creado
- ✅ Documentación actualizada
- ✅ Reporte final generado

---

## 🚦 Gate de Salida Final

### Criterios Técnicos (TODOS obligatorios)

- [ ] `docs/RUNBOOK_OPERACION.md` creado con 7 secciones
- [ ] `docs/RUNBOOK_INCIDENTES.md` creado con 6 tipos de incidentes
- [ ] `docs/GUIA_ACTUALIZACION.md` creado con procedimiento completo
- [ ] `docs/GUIA_BACKUP_RESTORE.md` creado con backup + restore + validación
- [ ] `docs/MATRIZ_RESPONSABILIDADES.md` creado con SLA y límites
- [ ] `docs/VIDEO_SCRIPTS.md` creado con 5 guiones
- [ ] Todos los documentos tienen comandos ejecutables
- [ ] Todos los documentos tienen troubleshooting integrado

### Criterios de Calidad

- [ ] Documentación clara y concisa
- [ ] Lenguaje apropiado para audiencia técnica municipal
- [ ] Tiempo de lectura < 30 min por documento
- [ ] Conventional commits en el mensaje
- [ ] Tag `v9.6.0` creado
- [ ] Reporte final generado

### Criterios de Entrega

- [ ] Documentos listos para revisión del cliente
- [ ] Matriz de responsabilidades con sección de firmas
- [ ] Canales de soporte definidos
- [ ] SLA con tiempos de respuesta garantizados
- [ ] Procedimiento de escalación claro

---

## 🆘 Protocolo de Fallback

Si un STEP falla después de 2 intentos:

1. **NO improvisar soluciones.** Documentar el error exacto.
2. **Capturar evidencia:** archivos creados, secciones faltantes.
3. **Reportar al usuario** con:
   - STEP donde falló
   - Secciones que no se pudieron crear
   - Razón del fallo
   - Intentos realizados
4. **Esperar instrucciones** antes de continuar.

---

## ✅ Checklist Final para el Agente

Antes de marcar como completado:

1. [ ] Todos los gates de salida pasan
2. [ ] Reporte final generado en `docs/FASE_9.6_REPORTE.md`
3. [ ] Commit con conventional commits
4. [ ] Tag `v9.6.0` creado
5. [ ] Sin archivos temporales en el repo
6. [ ] Usuario notificado con resumen ejecutivo
7. [ ] Documentos listos para revisión del cliente

---

## 🎉 Celebración

¡Felicidades! Has completado la **Fase 9 — Producción y Escalabilidad** en su totalidad:

- ✅ Fase 9.0: Estabilización y Verdad Operacional
- ✅ Fase 9.1: Empaquetado Portable Real
- ✅ Fase 9.2: CI/CD y Release Management
- ✅ Fase 9.3: Seguridad Productiva
- ✅ Fase 9.4: Backup y Restore
- ✅ Fase 9.5: Observabilidad Pragmática
- ✅ Fase 9.6: Handover y Entrega al Cliente

**BlueMetrics está listo para producción.** 🚀

El siguiente paso es la **Fase 10: Innovación** donde podrás explorar:
- WASM Engine (simulación en navegador)
- PWA avanzada (app móvil para cuadrillas)
- BI self-service (dashboards personalizables)
- SCADA bidireccional (control de válvulas)

Pero eso es otra historia...