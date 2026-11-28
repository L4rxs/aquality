# 0003 — Cálculo hidráulico solo en el backend; sin WASM ni modo sin conexión

**Contexto.** El análisis de cierres corría en el navegador con `epanet-js` y cortaba
la red en 1.000 nodos sin avisar. Mantener dos motores (navegador y servidor) duplicaba
la lógica y los resultados podían diferir.

**Decisión.** Todo cálculo hidráulico vive en el backend (WNTR con EPANET 2.2). No hay
PWA ni modo sin conexión: la oficina prepara la visita, la cuadrilla consulta el plan en
línea y registra la lectura en `/campo` o la transcribe la oficina.

**Consecuencias.** Un solo motor, auditable, sobre la red completa. El análisis de cierre
es una tarea asíncrona. El material anterior está en `docs/archive/wasm-pwa/`.
