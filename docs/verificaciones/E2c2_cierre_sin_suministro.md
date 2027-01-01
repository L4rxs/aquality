# Cierres que vacían el tanque: sin servicio, no una presión absurda

Corrección de los defectos 2 y 3 que encontró el banco de evaluación ([`E2c_eva.md`](E2c_eva.md), sección 5). Existían antes del banco.

## Qué pasaba

Al cerrar la tubería principal, el tanque sostiene la red unas horas y luego se vacía. Desde ahí los nodos no tienen
ninguna fuente, pero EPANET (demanda fija) los sigue resolviendo y devuelve valores sin sentido.

| Modelo (copia) | Tubería cerrada | Antes: «peor caída» | Ahora |
| --- | --- | ---: | --- |
| San Carlos | `P_IMPULSION` | −18 589 178 mca | Sin suministro desde la hora 13 |
| Sahagún | `P_CONDUCCION` | −117 046 136 mca | Sin suministro desde la hora 10 |
| Ciénaga de Oro | `P_IMPULSION_PRINCIPAL` | −124 806 872 mca | Sin suministro desde la hora 7 |
| El Mirador (sintética) | `P-1` | −30 094 314 mca | Sin suministro desde la hora 4 |
| Loma Alta (sintética) | `P-1` | Error interno en inglés | Sin suministro desde la hora 5 |

Dónde se veía: en el análisis de cierres (pantalla, borrador de la orden y herramienta `analyze_shutdown`). En los escenarios hipotéticos, la
presión no cabía en la columna y el escenario terminaba en error. En la simulación previa de maniobras, el rechazo era
correcto, pero citaba una caída de millones de mca.

## Cómo se corrigió

- `src/api/services/supply.py` lee del propio EPANET, hora por hora, qué tramos están cerrados (cierra la salida de un
  tanque vacío) y busca si cada nodo llega a un embalse o tanque. Si no llega, la presión es «Sin datos». **No hay un
  umbral de presión inventado.**
- El nodo queda `sin_servicio` con el motivo `suministro_agotado` y la hora en que pierde el agua.
- Si EPANET se detiene sin converger, se repite dejándolo continuar. Solo se acepta si en esa hora ningún nodo tenía
  fuente; si alguno la tenía, la respuesta es «Sin datos», en español.
- Escenarios: esas horas se guardan en `NULL`, se marcan como críticas y salen primero.
- Maniobras: dejar nodos sin suministro es riesgo alto por sí solo, sin comparar con un umbral.
- `task_status` pasa a 1.1.0: agrega `supply_loss_hour` y `emptied_tanks`.
- La caché de la simulación base cambia de versión y se recalcula sola.

## Límites

- La hora es la del paso de la simulación (una hora), contada desde el inicio del día simulado, con el cierre activo desde
  el comienzo y el nivel inicial del tanque que trae el modelo. En campo depende del nivel real del tanque.
- No se revisaron la auditoría, la calibración, la calidad del agua ni la simulación normal: no cierran tuberías, pero un
  modelo cuyo tanque se vacíe solo podría tener el mismo problema.
