# Rules: Fase 9.6 — Handover y Entrega al Cliente

**Versión:** 1.0  
**Aplica a:** Fase 9.6 exclusivamente  
**Última actualización:** 2026-05-25  
**Dependencia:** `.agents/rules/fase-9-estabilizacion.md` (reglas generales), Fases 9.0-9.5 completadas

---

## 🎯 Principio Fundamental

**DOCUMENTACIÓN EJECUTABLE PARA PERSONAS REALES.** Cada runbook, guía y video debe poder ser seguido por un ingeniero municipal sin conocimiento técnico avanzado, con laptop vieja, conexión lenta y poco tiempo. Si no puede copiarse y pegarse, no es documentación.

---

## 📋 Arquitectura del Handover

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
│  │  🔄 GUÍA DE ACTUALIZACIÓN                            │  │
│  │  ├─ Usar update.sh                                   │  │
│  │  ├─ Rollback si falla                                │  │
│  │  └─ Verificar post-update                            │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  💾 GUÍA DE BACKUP/RESTORE                           │  │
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
│  │  └─ 5 videos de 3-5 min                              │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## 📘 Runbook de Operación

### Reglas Obligatorias

1. **Estructura estándar de cada sección**
   ```markdown
   ## N. Título de la Sección
   
   **Cuándo:** [Frecuencia: diario/semanal/mensual, tiempo estimado]
   
   ### Paso 1: [Acción concreta]
   [Descripción + comando exacto o ruta de navegación]
   
   ### Paso 2: [Acción concreta]
   [Descripción + comando exacto o ruta de navegación]
   
   ### Resultado esperado
   [Qué debe ver el usuario si todo salió bien]
   
   ### Si algo falla
   → Ve a [Runbook de Incidentes → Sección específica]
   ```

2. **Comandos exactos y copiables**
   ```bash
   # ✅ Correcto — comando completo, copiable
   curl -s https://bluemetrics.empresa.com/health | jq
   
   # ❌ Prohibido — incompleto o ambiguo
   "Usa curl para verificar el health endpoint"
   ```

3. **Tablas de referencia rápida**
   ```markdown
   | Widget | Valor Esperado | Acción si falla |
   |--------|----------------|-----------------|
   | Presión Promedio | > 15 mca | Ver [Alertas de Presión] |
   | IANC por Sector | < 30% | Ver [Balance Hídrico] |
   | Alertas Activas | 0-5 | Ver [Atender Alertas] |
   ```

4. **Secciones obligatorias**
   - ✅ Revisar salud del sistema (2 min diarios)
   - ✅ Subir CSV de facturación (10 min mensuales)
   - ✅ Atender alertas operativas (5 min por alerta)
   - ✅ Generar reportes SSPD (5 min mensuales)
   - ✅ Crear escenarios what-if (15 min según necesidad)
   - ✅ Consultar dashboards Grafana (10 min según necesidad)
   - ✅ Troubleshooting común (tabla de síntomas/causas/soluciones)
   - ✅ Contacto de soporte (horarios, canales, tiempos)

5. **Lenguaje apropiado para audiencia municipal**
   ```markdown
   # ✅ Correcto — claro y directo
   "Si el widget 'Presión Promedio' muestra un valor menor a 15 mca, 
   hay un problema en la red. Consulta la sección 'Alertas de Presión Baja'."
   
   # ❌ Prohibido — jerga técnica innecesaria
   "Si el KPI de presión promedio cae por debajo del umbral de 15 mca 
   según la norma RAS 2000, se debe escalar al ingeniero hidráulico 
   para validar el modelo EPANET calibrado."
   ```

6. **Formato de CSV con ejemplos reales**
   ```markdown
   | Campo | Tipo | Ejemplo | Obligatorio |
   |-------|------|---------|-------------|
   | conexion_id | Texto | CRT-0001-A | ✅ Sí |
   | periodo_mes | Número | 3 | ✅ Sí |
   | periodo_anio | Número | 2026 | ✅ Sí |
   | consumo_m3 | Decimal | 18.40 | ✅ Sí |
   | latitud | Decimal | 8.8902 | ❌ No |
   | longitud | Decimal | -75.8123 | ❌ No |
   ```

---

## 🚨 Runbook de Incidentes

### Reglas Obligatorias

1. **Estructura de cada incidente**
   ```markdown
   ## N. [Nombre del Incidente]
   
   **Síntoma:** [Qué ve el usuario]
   **Severidad:** 🔴 CRÍTICA / 🟡 ALTA / 🟢 MEDIA
   
   ### Paso 1: Verificar [componente]
   ```bash
   [comando exacto]
   ```
   **Resultado esperado:** [qué debe mostrar]
   
   ### Paso 2: [Acción de diagnóstico]
   [comando + interpretación]
   
   ### Paso 3: [Acción de recuperación]
   [comando + tiempo estimado]
   
   ### Verificar recuperación
   [comando + resultado esperado]
   
   ✅ **Incidente resuelto.**
   
   ### Si no se resuelve
   → Escala a soporte con los logs: `docker compose logs [servicio]`
   ```

2. **Incidentes obligatorios documentados**
   - ✅ API no responde (502/503)
   - ✅ Base de datos no conecta
   - ✅ Celery no procesa tareas
   - ✅ Disco lleno (> 80%)
   - ✅ Certificado SSL expirado
   - ✅ Backup falló
   - ✅ Login no funciona
   - ✅ Mapbox no carga
   - ✅ Calibración falló
   - ✅ Alertas no llegan por email

3. **Comandos de diagnóstico siempre disponibles**
   ```bash
   # ✅ Siempre incluir estos en cada incidente relevante
   docker compose -f /opt/bluemetrics/docker-compose.prod.yml ps
   docker compose -f /opt/bluemetrics/docker-compose.prod.yml logs [servicio] --tail 50
   /opt/bluemetrics/scripts/doctor.sh
   curl -s http://localhost:8000/health | jq
   ```

4. **Protocolo de escalación claro**
   ```markdown
   ## 📞 Protocolo de Escalación
   
   ### Cuándo Escalar
   - Después de 15 minutos sin resolver el incidente
   - Requiere acceso root que no tienes
   - Hay pérdida de datos confirmada
   - Problema recurrente (mismo incidente 3+ veces en una semana)
   
   ### Cómo Escalar
   **Email:** soporte@bluemetrics.co
   **Asunto:** `[INCIDENTE] [SEVERIDAD] Breve descripción`
   
   **Incluir:**
   - Fecha/Hora del incidente
   - Severidad (Crítica/Alta/Media)
   - Síntoma visible
   - Impacto en operación
   - Comandos ejecutados
   - Logs adjuntos
   ```

5. **Tiempos de respuesta garantizados (SLA)**
   | Severidad | Tiempo de Respuesta | Tiempo de Resolución |
   |-----------|--------------------|---------------------|
   | 🔴 Crítica | < 1 hora | < 4 horas |
   | 🟡 Alta | < 4 horas | < 24 horas |
   | 🟢 Media | < 8 horas | < 72 horas |

---

## 🔄 Guía de Actualización

### Reglas Obligatorias

1. **Secciones obligatorias**
   - ✅ Antes de actualizar (checklist de verificación)
   - ✅ Actualizar a última versión estable
   - ✅ Actualizar a versión específica
   - ✅ Rollback (revertir actualización)
   - ✅ Verificación post-actualización
   - ✅ Troubleshooting

2. **Checklist pre-actualización**
   ```markdown
   ### Antes de Actualizar
   
   - [ ] Verificar versión actual: `cat /opt/bluemetrics/.current_version`
   - [ ] Verificar sistema healthy: `/opt/bluemetrics/scripts/doctor.sh`
   - [ ] Verificar espacio en disco: `df -h /` (> 20% libre)
   - [ ] Notificar a usuarios del mantenimiento
   - [ ] Verificar que hay backup reciente: `ls -lh /var/backups/bluemetrics/`
   ```

3. **Comando de actualización con output esperado**
   ```bash
   sudo /opt/bluemetrics/update.sh v9.5.1
   
   # Output esperado:
   # ═══════════════════════════════════════════════════════
   #   BlueMetrics — Actualizador
   # ═══════════════════════════════════════════════════════
   # [INFO] Actualizando de 9.5.0 a 9.5.1...
   # [INFO] Creando backup de versión 9.5.0...
   # [OK] Backup creado en: /var/backups/bluemetrics/pre-update_9.5.0_...
   # [INFO] Deteniendo servicios...
   # [INFO] Descargando imagen Docker 9.5.1...
   # [INFO] Levantando servicios...
   # [INFO] Validando instalación...
   # [OK] Actualización exitosa
   # [OK] Actualización completada: 9.5.0 → 9.5.1
   ```

4. **Rollback documentado con pasos exactos**
   ```bash
   # Rollback inmediato si algo falla
   sudo /opt/bluemetrics/update.sh --rollback
   
   # Verificar que volvió a la versión anterior
   cat /opt/bluemetrics/.current_version
   # Debe mostrar la versión anterior
   ```

---

## 💾 Guía de Backup/Restore

### Reglas Obligatorias

1. **Diferenciar backups automáticos vs manuales**
   ```markdown
   ## Backups Automáticos
   
   BlueMetrics ejecuta backups diarios automáticamente a las 2:00 AM.
   
   **Verificar backup reciente:**
   ```bash
   tail -20 /var/log/bluemetrics/backup.log
   # Debe mostrar: "Backup completado: [fecha/hora]"
   ```
   
   ## Backups Manuales
   
   Crea un backup manual antes de cambios grandes:
   ```bash
   sudo /opt/bluemetrics/scripts/backup-manual.sh
   ```
   ```

2. **Procedimiento de restore paso a paso**
   ```markdown
   ### Paso 1: Detener servicios
   ```bash
   sudo docker compose -f /opt/bluemetrics/docker-compose.prod.yml down
   ```
   
   ### Paso 2: Listar backups disponibles
   ```bash
   ls -lh /var/backups/bluemetrics/
   ```
   
   ### Paso 3: Restaurar base de datos
   ```bash
   # Restaurar desde backup específico
   gunzip -c /var/backups/bluemetrics/manual_20260523_143200.sql.gz | \
     docker compose exec -T postgres psql -U bluemetrics_user -d bluemetrics
   ```
   
   ### Paso 4: Levantar servicios
   ```bash
   sudo docker compose -f /opt/bluemetrics/docker-compose.prod.yml up -d
   ```
   
   ### Paso 5: Verificar integridad
   ```bash
   /opt/bluemetrics/scripts/doctor.sh
   curl -s http://localhost:8000/health | jq
   ```
   ```

3. **Validación de integridad obligatoria**
   ```markdown
   ### Queries de verificación post-restore
   
   ```bash
   docker exec bm_postgres psql -U bluemetrics_user -d bluemetrics -c "
     SELECT COUNT(*) FROM municipios;
     SELECT COUNT(*) FROM nodos;
     SELECT COUNT(*) FROM resultados_simulacion 
     WHERE timestamp > NOW() - INTERVAL '7 days';
   "
   ```
   
   **Resultados esperados:**
   - `municipios`: > 0 filas
   - `nodos`: > 100 filas
   - `resultados_simulacion`: > 1000 filas en últimos 7 días
   ```

---

## 📋 Matriz de Responsabilidades

### Reglas Obligatorias

1. **Tabla clara con roles**
   ```markdown
   | Tarea | Cliente | Soporte BlueMetrics | Frecuencia |
   |-------|:-------:|:-------------------:|------------|
   | Revisar salud del sistema | ✅ | - | Diario |
   | Subir CSV de facturación | ✅ | - | Mensual |
   | Atender alertas operativas | ✅ | - | Diario |
   | Generar reportes SSPD | ✅ | - | Mensual |
   | Actualizar BlueMetrics | - | ✅ | Mensual |
   | Restaurar desde backups | - | ✅ | Cuando sea necesario |
   | Resolver bugs de software | - | ✅ | Cuando se reporten |
   ```

2. **Niveles de soporte definidos**
   ```markdown
   ## Niveles de Soporte
   
   ### Nivel 1: Operador Municipal (Cliente)
   **Responsabilidades:**
   - Uso diario del sistema
   - Atención de alertas operativas
   - Generación de reportes
   - Diagnóstico básico de incidentes
   
   ### Nivel 2: Administrador de Sistema (Cliente - Opcional)
   **Responsabilidades:**
   - Todo lo del Nivel 1
   - Gestión de usuarios y permisos
   - Creación de backups manuales
   - Monitoreo de infraestructura
   
   ### Nivel 3: Soporte BlueMetrics
   **Responsabilidades:**
   - Todo lo que el cliente no puede resolver
   - Actualizaciones de versión
   - Restauración desde backups
   - Resolución de incidentes complejos
   ```

3. **Límites de responsabilidad explícitos**
   ```markdown
   ## ⚖️ Límites de Responsabilidad
   
   ### BlueMetrics NO es responsable por:
   - Pérdida de datos por no seguir procedimientos de backup
   - Daños por uso indebido del sistema
   - Problemas de infraestructura del cliente (hardware, red, energía)
   - Uso fuera de especificaciones
   - Fuerza mayor (desastres naturales, actos de guerra)
   
   ### BlueMetrics SÍ es responsable por:
   - Bugs en el software
   - Incidentes causados por actualizaciones
   - Pérdida de datos por fallos del sistema
   - Cumplimiento de SLA
   ```

4. **Sección de firmas de aceptación**
   ```markdown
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

---

## 🎥 Videos Tutoriales (Opcional)

### Reglas Obligatorias

1. **Duración y estructura**
   ```
   Duración: 3-5 minutos por video
   Estructura:
   - [0:00 - 0:15] Introducción: qué vas a aprender
   - [0:15 - X:XX] Pasos con pantalla en vivo
   - [X:XX - Y:YY] Verificación del resultado
   - [Y:YY - Z:ZZ] Cierre y próximo video
   ```

2. **Videos obligatorios (si se producen)**
   - ✅ Login y navegación básica (3 min)
   - ✅ Subir CSV de facturación (4 min)
   - ✅ Crear escenario what-if (5 min)
   - ✅ Atender alertas operativas (3 min)
   - ✅ Generar reporte SSPD (4 min)

3. **Guion escrito antes de grabar**
   ```markdown
   ## Video 1: Login y Navegación Básica (3 minutos)
   
   ### Guion
   
   **[0:00 - 0:15] Introducción**
   "Hola, bienvenido a BlueMetrics. En este video te mostraré 
   cómo hacer login y navegar por el sistema."
   
   **[0:15 - 0:45] Hacer Login**
   "1. Abre tu navegador y ve a https://bluemetrics.tuempresa.com
    2. Ingresa tu usuario y password
    3. Haz clic en 'Iniciar Sesión'
    4. Serás redirigido al dashboard principal"
   
   [continúa con todos los pasos]
   ```

4. **Formato de exportación**
   - Resolución: 1080p (1920x1080)
   - Formato: MP4 (H.264)
   - Audio: AAC, 128 kbps
   - Subtítulos: SRT en español (recomendado)
   - Ubicación: carpeta `videos/` del repositorio

---

## 📝 Formato y Estilo de Documentación

### Reglas Generales

1. **Markdown con elementos visuales**
   ```markdown
   # ✅ Usar tablas para datos estructurados
   | Columna 1 | Columna 2 |
   |-----------|-----------|
   | Dato 1 | Dato 2 |
   
   # ✅ Usar code blocks para comandos
   ```bash
   comando --con-argumentos
   ```
   
   # ✅ Usar listas para procedimientos
   1. Paso 1
   2. Paso 2
   3. Paso 3
   
   # ✅ Usar emojis para énfasis visual
   - ✅ Éxito
   - ❌ Error
   - ⚠️ Advertencia
   - 📌 Nota importante
   ```

2. **Capturas de pantalla (solo si son necesarias)**
   ```markdown
   # ✅ Correcto — captura con anotación
   ![Dashboard con widget de presión resaltado](images/dashboard-presion.png)
   *Figura 1: El widget de Presión Promedio debe mostrar > 15 mca*
   
   # ❌ Prohibido — captura sin contexto
   ![](screenshot.png)
   ```

3. **Advertencias y notas destacadas**
   ```markdown
   > **⚠️ ADVERTENCIA:** No ejecutes este comando si no tienes backup reciente.
   
   > **📌 NOTA:** Este proceso puede tardar hasta 15 minutos dependiendo del tamaño de la red.
   
   > **🔴 CRÍTICO:** Nunca modifiques el archivo `.env` directamente sin crear backup primero.
   ```

4. **Registro de cambios (changelog del documento)**
   ```markdown
   ## ✍️ Registro de Cambios
   
   | Fecha | Versión | Cambios | Autor |
   |-------|---------|---------|-------|
   | 2026-05-25 | 9.6.0 | Versión inicial | BlueMetrics Team |
   ```

---

## 🚫 Anti-Patrones Prohibidos en Fase 9.6

1. **Documentación sin comandos ejecutables**
   - Cada procedimiento debe tener al menos un comando copiable
   - No basta con "revisa el sistema"

2. **Jerga técnica innecesaria**
   - El lector es un ingeniero municipal, no un DevOps
   - Explicar términos técnicos la primera vez que aparecen

3. **Procedimientos sin verificación**
   - Todo paso debe tener un "resultado esperado"
   - El usuario debe poder confirmar que el paso funcionó

4. **Runbooks sin troubleshooting**
   - Cada runbook debe tener sección "Si algo falla"
   - Conectar con Runbook de Incidentes específico

5. **Videos sin guion escrito**
   - El guion debe existir antes de grabar
   - Permitir traducción, subtítulos y actualización

6. **Matriz de responsabilidades ambigua**
   - Cada tarea debe estar asignada a un rol específico
   - Sin tareas "compartidas" sin aclarar quién lidera

7. **Falta de sección de contacto**
   - Todo documento debe tener cómo contactar soporte
   - Incluir horarios, canales, tiempos de respuesta

8. **Documentación desactualizada**
   - Cada documento debe tener fecha de última actualización
   - Registro de cambios con versiones

9. **Falta de firmas de aceptación**
   - La matriz de responsabilidades debe ser firmada por el cliente
   - Sin firma no hay compromiso formal

10. **Documentación en inglés**
    - Todo debe estar en español (audiencia colombiana)
    - Términos técnicos en inglés deben explicarse

---

## 📊 Métricas de Éxito de Fase 9.6

| Métrica | Objetivo | Medición |
|---------|----------|----------|
| Runbooks creados | 2 (operación + incidentes) | Archivos en `docs/` |
| Guías creadas | 2 (actualización + backup) | Archivos en `docs/` |
| Matriz de responsabilidades | Firmada por cliente | PDF firmado |
| Videos tutoriales | 5 videos de 3-5 min | Archivos en `videos/` |
| Tiempo de lectura por documento | < 30 min | Estimación |
| Comandos ejecutables | 100% de procedimientos | Revisión manual |
| Troubleshooting integrado | Todas las guías | Revisión manual |
| Cliente puede ejecutar flujos básicos | 6 flujos | Prueba con persona externa |
| Soporte post-entrega | < 5 tickets/semana | Primer mes |

---

## 🎓 Mentalidad del Agente en Fase 9.6

1. **Documentación ejecutable:** Si no puede copiarse y pegarse, no es documentación
2. **Persona real, no ideal:** El lector tiene laptop vieja, conexión lenta y poco tiempo
3. **Cero ambigüedad:** Cada procedimiento tiene pasos numerados, comandos exactos y resultados esperados
4. **Troubleshooting integrado:** Cada runbook incluye sección "Si algo falla"
5. **Matriz clara:** Cliente sabe qué hacer él vs qué escalar a soporte
6. **Videos cortos y enfocados:** 3-5 minutos por video, un flujo específico por video
7. **Firmado por cliente:** Runbooks aceptados formalmente antes de cerrar fase
8. **Español primero:** Todo en español, términos técnicos explicados
9. **Registro de cambios:** Cada documento con changelog y versiones
10. **Prueba con persona externa:** Validar que alguien que no desarrolló el sistema puede operar

---

## 📚 Referencias

### Guías del Proyecto
- `.agents/rules/fase-9-estabilizacion.md` — Reglas generales
- `.agents/rules/fase-9.5-observabilidad.md` — Observabilidad
- `.agents/workflows/16-fase9.6-handover.md` — Workflow STEP a STEP
- `BlueMetrics_Guia_Construccion_v2.0.docx` — Sección de producción

### Recursos Externos
- [Google Technical Writing Courses](https://developers.google.com/tech-writing)
- [Diátaxis Documentation Framework](https://diataxis.fr/)
- [Runbook Best Practices](https://www.transposit.com/blog/2020.11.04-what-makes-a-good-runbook)
- [Markdown Guide](https://www.markdownguide.org/)
- [OBS Studio (grabación de videos)](https://obsproject.com/)
- [SLA Best Practices](https://www.atlassian.com/itsm/service-level-management/sla-vs-slo-vs-sli)