# Campaña de medición (F17)

La campaña responde una sola pregunta: **¿cuánto se aleja el modelo de lo que ocurre de verdad en su red?** Sin ella, todo lo que muestra Aquality es un cálculo.

> Las duraciones son una **propuesta para planear**, no una medición: nadie ha hecho todavía esta campaña con Aquality. El ingeniero y el operador las ajustan según el tamaño del sector, el personal y los permisos.

## Antes de empezar la semana 1

- [ ] Convenio de datos firmado (después de la revisión jurídica).
- [ ] Programa instalado y probado, con respaldo diario.
- [ ] Una cuenta por persona. Ninguna cuenta de demostración.
- [ ] Responsable del operador e ingeniero nombrados.

## Calendario propuesto

| Semana | Qué se hace | Quién | Con qué se cierra |
|---|---|---|---|
| 1 | Entregar el modelo, importarlo y revisar el informe previo | Operador e ingeniero | Red importada, con la lista de lo que falta |
| 1–2 | Corregir el modelo: válvulas cerradas, horarios de bombeo, niveles, tramos nuevos | Operación e ingeniero | Modelo que coincide con la operación actual |
| 2 | Elegir los puntos y visitarlos para confirmar que se puede medir | Ingeniero y cuadrilla | Lista de puntos aprobada por el ingeniero |
| 2 | Revisar los instrumentos y sus certificados | Operación | Certificados archivados |
| 3 | Lecturas y registradores en campo | Cuadrilla | Lecturas registradas con hora, punto e instrumento |
| 4 | Revisar lecturas dudosas y repetir las que hagan falta | Ingeniero y cuadrilla | Conjunto de lecturas aceptado |
| 4–5 | Calibrar con facturación y comparar con las lecturas | Ingeniero | Propuesta de modelo con su error medido |
| 5 | Aprobar o rechazar el modelo, con contraseña | Ingeniero | Decisión registrada |
| 5–6 | Informe con resultados y límites | Ingeniero y Aquality | Informe entregado al operador |

Si la semana 1 muestra que el modelo está muy desactualizado, se corrige primero. Medir sobre un modelo equivocado gasta la campaña.

## Cómo se eligen los puntos

La cantidad y la ubicación las decide el ingeniero (`R-DEC-07`). Aquality sugiere puntos y explica por qué, pero no decide. Conviene cubrir:

- la salida de cada tanque o planta;
- el punto más alto y el más bajo;
- el extremo más alejado de la fuente;
- los lugares con quejas de baja presión;
- cada sector, no solo el centro.

**Aparte unos puntos que no se usen para ajustar.** Si todas las lecturas se usan para calibrar, no queda ninguna para saber si el modelo acierta donde no se ajustó. Hoy el programa no hace esa separación solo: la lleva el ingeniero.

## Cómo se toma una lectura

1. Llegue al punto del plan (hoja impresa o teléfono). La hoja trae la presión **esperada**, que es un cálculo.
2. Purgue, espere a que la aguja se estabilice y anote **lo que marca el instrumento**, aunque no se parezca a lo esperado.
3. Registre presión, unidad, hora exacta y código del instrumento.
4. Escriba en observaciones lo que pueda cambiar la lectura: bomba apagada, válvula cerrada, daño cercano.
5. Si no pudo medir, dígalo. No escriba 0 ni un valor aproximado.

Para comparar, el programa necesita una simulación guardada de la misma hora. Si no la tiene, guarda la lectura sin comparar y lo avisa.

## Qué se considera un resultado aceptable

El programa no deja aprobar un modelo cuyo error medio frente a las lecturas sea de 5 metros de columna de agua o más, ni uno que empeore el modelo anterior. Si no hay lecturas que comparar, exige escribir una frase que reconoce que no se validó en campo. Ese es un límite del programa. **No es una promesa de precisión ni un requisito de la norma:** el ingeniero decide si el error medido basta para el uso que se le quiere dar.

El informe final debe decir cuántas lecturas hubo, dónde, con qué instrumentos, cuál fue el error y en qué zonas no se midió.
