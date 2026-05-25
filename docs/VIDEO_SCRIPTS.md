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
