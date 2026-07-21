# Manual de Uso: HMI SCADA BlueMetrics

Este documento describe la funcionalidad y el flujo de uso del gemelo digital hidráulico interactivo de BlueMetrics, diseñado para operadores e ingenieros.

## 1. Visión General
El HMI (Human-Machine Interface) de BlueMetrics no es solo un dashboard pasivo, es una plataforma de **Tele-Control Bidireccional**. 
Combina visualización de alta densidad (WebGL) con simulaciones preventivas para operar redes hidráulicas reales de manera segura.

## 2. Mapa Principal (Cockpit SCADA)
La vista predeterminada es el mapa geoespacial de la red.

*   **Tiles Vectoriales**: La red se renderiza a 60 FPS usando MapLibre GL JS consumiendo datos desde el servidor MVT interno (`bm_martin`).
*   **Inspección**: Al hacer clic en cualquier tubería o válvula, el *Panel de Propiedades* (derecha) mostrará metadatos y estado actual en tiempo real.
*   **Modo Oscuro**: Sincronizado automáticamente con el sistema operativo para entornos de cuarto de control.

## 3. Detección de Anomalías (STUMPY)
Ubicado en la pestaña **STUMPY**, este módulo alerta sobre comportamientos inusuales detectados mediante Inteligencia Artificial.

*   **Gráfico de Perfil Matricial**: Visualiza en tiempo real las desviaciones (Profile) generadas por STUMPY.
*   **Lista de Alertas**: Clasificadas por severidad (`Alta`, `Media`, `Baja`). 
*   **Interacción**: Al hacer clic en una alerta, el mapa se centrará automáticamente en el nodo afectado.

## 4. Escenarios What-If (Simulación)
Permite planificar operaciones y probar su impacto sin tocar la red física.

1.  Ve a la pestaña **Escenarios**.
2.  Crea un nuevo borrador.
3.  Añade modificaciones: Cierre de tuberías, cambio de estado de válvulas, ajustes de demanda.
4.  Haz clic en **Simular Escenario**. Esto encolará la tarea en Celery usando EPANET/WNTR en el backend.
5.  **Comparación**: Una vez completado, verás una capa de mapa con semaforización verde/roja mostrando nodos beneficiados y perjudicados por el cambio.

## 5. Tele-Control Bidireccional (Operación Crítica)
La pestaña **Telecontrol** permite enviar comandos a dispositivos reales.

> [!CAUTION]
> Toda operación de válvulas requiere la superación de una simulación previa obligatoria (Pre-Sim). 

**Flujo de Operación Segura:**
1.  **Solicitud**: Se selecciona una válvula y se solicita apertura o cierre. El estado pasa a `Pendiente de Simulación`.
2.  **Validación**: El backend corre una simulación WNTR temporal.
    *   Si la simulación detecta un impacto grave (Ej. caída de presión > 10 mca en nodos críticos), el comando se **rechaza automáticamente** (Rollback).
3.  **Aprobación Humana**: Si la simulación es segura (`Simulación Exitosa`), el comando queda a la espera de un Ingeniero Supervisor.
4.  **Ejecución**: El ingeniero revisa los *Nodos Afectados* y aprueba el comando. Se envía a los PLCs.

## 6. Soporte Técnico
*   **Reconexión**: En caso de pérdida de conexión (WebSocket), el sistema intentará reconectar automáticamente cada 5 segundos.
*   **Reportes de Fallos**: Los fallos de sistema se visualizan en rojo en la barra superior. Contactar al equipo de TI si persisten.
