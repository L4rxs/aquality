# Qué recibe y qué aporta el operador

## 1. Qué recibe

| Para qué | Qué puede hacer | Qué necesita para que sirva |
|---|---|---|
| Ver la red | Mapa con tuberías, válvulas, bombas y tanques, y la presión calculada hora por hora | El modelo de la red |
| Preparar un cierre | Saber qué válvulas aíslan un tramo y qué zona se queda sin agua | El modelo, con sus válvulas |
| Probar un cambio | Comparar la presión antes y después de cerrar, abrir o cambiar un elemento | El modelo |
| Prever una falla | Simular que falla una bomba, un tanque o una tubería, y cuánto dura la reserva | El modelo |
| Salir a campo | Plan de visita con los puntos por medir, en PDF y en el teléfono | El modelo y los accesos a cada punto |
| Mejorar el modelo | Comparar lecturas con el cálculo y ajustar consumos. Nada cambia sin que una persona lo apruebe con su contraseña | Facturación y lecturas de presión |
| Revisar diseños | Comparar un proyecto o una ampliación con la Resolución 0330 de 2017, con el artículo de cada hallazgo | El archivo del proyecto y un ingeniero que avale las reglas |
| Informar | Reporte semanal y dictámenes en PDF, con una huella para comprobar que no cambiaron | Un ingeniero que los firme |

También recibe las guías de [instalación](../operacion/GUIA_INSTALACION.md), [respaldo](../operacion/GUIA_BACKUP_RESTORE.md) y [actualización](../operacion/GUIA_ACTUALIZACION.md). Una copia de seguridad se puede restaurar en otro servidor sin ayuda de Aquality.

### Lo que hoy no hace

- No abre ni cierra válvulas, no enciende bombas y no se conecta al SCADA para dar órdenes.
- No calcula pérdidas reales sin macromedición. Sin ella, el índice de agua no contabilizada sale de la simulación y no sirve para reportar.
- No da pronósticos ni alertas de sensores si no llegan datos de sensores.
- No importa archivos GIS (shapefile, geodatabase) directamente: la red entra como archivo de EPANET (`.inp`).
- No funciona como aplicación sin conexión: en campo, el teléfono necesita señal para registrar.

## 2. Qué debe aportar

### Imprescindible para empezar

| # | Qué | Detalle | Quién suele tenerlo |
|---|---|---|---|
| 1 | **Modelo de la red** en EPANET (`.inp`) | Con coordenadas y, si se conoce, el sistema en que están (por ejemplo MAGNA-SIRGAS Origen Nacional). El programa avisa qué falta antes de crear la red | Planeación o el consultor que lo hizo |
| 2 | **Una persona responsable** | Con autoridad para pedir datos y coordinar cuadrillas | Gerencia |
| 3 | **Un ingeniero civil o sanitario con matrícula vigente** | Avala las reglas que usa el programa y firma los documentos | Propio o contratado |
| 4 | **Convenio de datos firmado** | [Borrador](CONVENIO_DATOS_BORRADOR.md). **Requiere revisión jurídica** | Área jurídica |
| 5 | **Decisión sobre el servidor** | Propio o en la nube. Los requisitos están en la guía de instalación | Sistemas |

**Si solo tiene planos o GIS:** alguien debe convertirlos primero en un modelo de EPANET. Ese trabajo no está incluido y hay que acordar quién lo hace y cuándo.

### Necesario para comparar el modelo con la realidad

| # | Qué | Detalle |
|---|---|---|
| 6 | **Puntos de medición** | Lugares donde se pueda conectar un manómetro o un registrador. Los elige el ingeniero (ver la [campaña](CRONOGRAMA_CAMPANA.md)) |
| 7 | **Instrumentos** | Manómetros o registradores de presión con certificado de calibración vigente |
| 8 | **Macromedición** | Caudal que entra a la red y, si hay, a cada sector, con fecha y hora |
| 9 | **Facturación** | Consumo por conexión y por mes, en un archivo CSV. Columnas: `conexion_id`, `periodo_mes`, `periodo_ano`, `consumo_m3`, `latitud`, `longitud` |
| 10 | **Operación habitual** | Horarios de bombeo, niveles de tanques, válvulas que permanecen cerradas y cambios recientes que no estén en el modelo |

**Sobre la facturación:** no envíe nombres, cédulas, teléfonos ni direcciones; el programa no los necesita. En `conexion_id` use un código que no sea el número de cuenta del suscriptor y guarde usted la tabla de equivalencias. Aun así, el consumo con su ubicación puede señalar a una persona: por eso hace falta el convenio.

### Quién usará el programa

| Rol | Qué puede hacer | Qué no puede hacer |
|---|---|---|
| Administración | Todo, incluidas las cuentas | Firmar por un ingeniero sin perfil validado |
| Gerencia | Ver indicadores, calibraciones, auditorías y reportes | Aprobar modelos, cambiar la red o firmar |
| Ingeniería | Importar, simular, calibrar, aprobar con contraseña, auditar y firmar | Administrar cuentas |
| Operación | Ver el mapa, analizar cierres y contingencias, consultar planes y registrar lecturas | Ver indicadores de gerencia, calibrar, auditar o crear escenarios |

Cada persona debe tener su propia cuenta. No use cuentas compartidas: el registro de accesos anota quién hizo cada cosa.

## 3. Preguntas que conviene resolver en la primera reunión

1. ¿Existe el modelo en EPANET? ¿De qué año es y quién lo actualizó?
2. ¿Hay macromedidores funcionando? ¿Cada cuánto guardan datos?
3. ¿Qué parte de la red sirve para empezar? Es mejor un sector pequeño y bien conocido que toda la ciudad.
4. ¿Quién firma como ingeniero?
5. ¿El servidor lo pone el operador? ¿Puede tener dominio y salida a Internet?
6. ¿Quién paga los instrumentos, el personal de campo y el servidor?

La pregunta 6 no tiene respuesta en este paquete: los costos no están estimados y se acuerdan aparte.
