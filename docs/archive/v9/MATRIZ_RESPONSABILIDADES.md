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
