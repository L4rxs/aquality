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
