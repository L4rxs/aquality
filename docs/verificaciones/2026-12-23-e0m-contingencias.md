# E0m · Modo contingencia

Fecha: 23 de diciembre de 2026. Rama `HorizonF3`. Banco de pruebas en la nube: 4 CPU y 15 GB.

## Cálculo a mano contra el resultado

Red sintética: una bomba, un tanque de 10 m de diámetro con 2 m útiles y 54 m³/h de consumo.

| Dato | A mano | Aquality |
| --- | --- | --- |
| Volumen útil | π·5²·2 = 157,08 m³ | 157,1 m³ |
| Reserva | 157,08 ÷ 54 = 2,91 h | 2,91 h (02:55) |
| Agua no entregada en 12 h | 54·12 − 157,08 = 490,9 m³ | 490,9 m³ (± 0,5) |

También se comprueban dos bombas en paralelo (una no afecta, las dos sí), captación, tanque, tubería, bomba de potencia constante, un control del modelo que intenta encender la bomba dañada, un modelo que no empieza a medianoche, nudos que ya estaban sin servicio, un tanque sin dimensiones ("Sin datos"), roles y aislamiento entre organizaciones (`tests/test_contingency.py`, `tests/test_f13_organizaciones.py`).

## Errores encontrados al probar

1. **El aviso salía hasta una hora tarde.** Los resultados son horarios: el tanque de Cereté se vaciaba a las 06:16 y el corte se anunciaba a las 07:00. Ahora se usa la hora en que se vacía el tanque.
2. **EPANET se detenía (error 110)** al aislar una red de 4.806 nudos con demanda fija. Ahora el consumo depende de la presión.
3. **El mapa no distinguía** "sin agua por la falla" de "presión baja de la última simulación": usaban el mismo cuadro rojo.

## Tiempo (4.806 nudos, una corrida)

| Falla | Paso del modelo (5 min) | Paso de 1 h (elegido) |
| --- | --- | --- |
| 12 h | 8,9 s | 1,3 s |
| 72 h | 80,6 s | 5,5 s |

Con el paso de 1 h la reserva cambia de 3,24 a 3,22 h y el volumen no entregado, un 0,2 %.

## Pendiente de un ingeniero civil

- **Prioridad:** hoy va primero el sector con más volumen no entregado. No considera hospitales ni colegios: el modelo no los identifica.
- **Reserva:** se cuenta hasta el nivel mínimo del tanque en el modelo, sin apartar volumen para incendio.
- **Consumo con poca presión:** completo desde 5 mca. Es un supuesto de cálculo.

La recuperación después de la reparación no se simula. El orden se muestra como "criterio propuesto, sin aval".
