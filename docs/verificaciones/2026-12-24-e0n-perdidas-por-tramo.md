# E0n · Pérdidas por tramo

Fecha: 24 de diciembre de 2026. Rama `HorizonF4`. Banco de pruebas en la nube: 4 CPU y 15 GB. **Todas las lecturas son de prueba**: no hay macromedidores reales conectados.

## Cálculo a mano contra el resultado

Línea sintética con tres medidores (20, 12 y 4 L/s) y dos tramos entre ellos.

| Tramo | A mano | Aquality |
| --- | --- | --- |
| Abajo (consumo 2 L/s) | 12 − 4 − 2 = 6 L/s | 6,0 L/s, primero de la lista |
| Arriba (consumo 7 L/s) | 20 − 12 − 7 = 1 L/s | 1,0 L/s, segundo |
| Volumen de Abajo en 24 h | 6 · 3,6 · 24 = 518,4 m³ | 518,4 m³ |

En la red de demostración de Cereté se sembraron pérdidas de 4,5 y 1,0 L/s en dos tramos de una malla, y el cálculo devolvió esos valores.

| Caso | Resultado |
| --- | --- |
| Falta una lectura de 5 minutos | Esa hora y el total de 24 h dicen "Sin datos"; el tramo que no usa ese medidor no cambia |
| Un reloj adelantado 60 min | Se avisa. El total de 24 h queda a menos de 0,05 L/s; el dato por hora se corre más de 0,5 L/s |
| Un camino sin medir, o un tanque dentro del tramo | No se deja guardar, y dice cuál |
| Se reimporta la red sin la tubería del medidor | "Definición por revisar", sin cifra |
| Sin simulación de todo el tramo | "Sin datos": no se supone el consumo |

También se prueban roles, aislamiento entre organizaciones y la migración `0020a_flow_zones` hacia abajo y hacia arriba con datos (`tests/test_flow_zones.py`, `tests/test_f13_organizaciones.py`).

## Errores encontrados al probar

1. **La migración reabría un permiso.** Llamaba a `aq_otorgar_rls()`, que devolvía a la aplicación la escritura en `organizaciones` que `0016` le había quitado. Ahora da permisos solo sobre sus dos tablas, y `scripts/guardrails.py` impide repetirlo.
2. **El mapa de Balance tenía cuatro sectores y porcentajes de pérdida inventados** en el código. No se dibujaban porque ninguna red llegaba a tener sectores en ese módulo. Se borraron.
3. El rechazo de un tramo con un tanque adentro culpaba a la captación de la entrada.

## Tiempo

Red sintética de 5.000 nudos con 20 tramos y 9 días de lecturas: balance 0,5 s, mapa 0,1 s, tablero 0,3 s.

## Pendiente de un ingeniero civil

- **Tolerancia:** no hay valor por defecto. Mientras un tramo no la tenga, su diferencia no se llama pérdida y no genera aviso de pérdida.
- **Consumo:** es la demanda del modelo por hora del día. Si está mal calibrada, su error aparece como pérdida o la esconde.

Cada medidor acepta hasta 500 L/s, el límite actual de la telemetría para caudal.

## Baterías completas

- Servidor: 1.352 de 1.353. Falló el control de salud porque la última simulación de la base de pruebas tenía más de 150 minutos: el aviso era correcto. Con una simulación reciente pasa.
- Interfaz: 163 de 163. Navegador: 42 de 43; la restante era un selector mal escrito en la prueba nueva, y pasa corregida.
