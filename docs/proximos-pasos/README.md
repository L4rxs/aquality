# Próximos pasos

- [`PLAN_MAESTRO.md`](PLAN_MAESTRO.md): plan operativo único post-M2 (etapas `E0`–`E6`, fases `S0`–`E6c`), alineado con [`AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md) (`R-…`) y [`docs/horizonte/guia-tecnica/`](../horizonte/guia-tecnica/00-INDICE.md) (`G-…`). **Es la fuente de verdad operativa.**
- [`plan.yaml`](plan.yaml): espejo legible por máquina de la tabla de fases (`§2.3` de `PLAN_MAESTRO.md`), dependencias, decisiones `R-DEC`, IDs y criterios `"Hecho cuando"`.
- [`PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`](PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md): documento antecedente evaluado en `R-PRO` del roadmap (**no** es fuente operativa de trabajo).
- [`../horizonte/GUIA_CONVOCATORIAS.md`](../horizonte/GUIA_CONVOCATORIAS.md): guía operativa independiente para postular Aquality (asumida al `100 %` tras `E0`–`E6`) a convocatorias por calendario anual.
- [`../archive/PLAN_MAESTRO_HASTA_M2.md`](../archive/PLAN_MAESTRO_HASTA_M2.md): archivo histórico íntegro con las fases `F0.5`–`F24d`, decisiones `D-…` y bitácoras hasta `M2`.

## Cómo arrancar un chat nuevo

Pega este mensaje (cambia la fase si quieres adelantar una autorizada explícitamente):

> Lee `docs/proximos-pasos/PLAN_MAESTRO.md` (`§0`–`§3`) y `docs/proximos-pasos/plan.yaml`. Toma la primera fase en estado `pendiente` cuyas dependencias (`Depende de`) estén en `hecha` y sin una decisión `R-DEC` bloqueante abierta (o la fase **`<ID>`** si la indico), siguiendo la regla de parada obligatoria de `§0`. Lee únicamente los `R-…` y `G-…` citados en su subsección de `§4`. Al terminar, actualiza `PLAN_MAESTRO.md` y `plan.yaml`, haz commits limpios en la rama `HorizonF<n>` creada desde `Horizon`, abre un PR en borrador y resúmeme qué hiciste, qué ejecutaste en la nube y qué verificación o decisión pendiente requiere mi PC o aprobación.

Una fase por chat y un PR revisable por fase. Si una fase alcanza el límite del chat, deja el bloque consistente cerrado y anota el estado exacto antes de entregar.
