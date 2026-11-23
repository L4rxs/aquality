# Archivo: motor WASM (epanet-js) y PWA offline

**Retirado en F4 (23-nov-2026).** Estos archivos describen las fases 10.1 (motor EPANET en el navegador con `epanet-js`/WebAssembly) y 10.2 (PWA offline para cuadrillas). Se conservan solo como historia; **no describen el sistema actual ni deben seguirse**.

## Por qué se retiraron

- **Decisión de producto** (`docs/proximos-pasos/PLAN_MAESTRO.md`, sección 1.2): no habrá motor WASM ni modo offline en campo. La oficina prepara la visita, la cuadrilla sale sabiendo qué medir y la lectura se registra en línea en `/campo` o la transcribe la oficina (F12). Todo cálculo hidráulico vive en el backend (WNTR).
- **Resultado incompleto sin aviso:** el análisis de cierres en el navegador cortaba la red en 1000 nodos y 1000 tuberías (`useShutdownAnalysis.ts`). En la red v9 (1592 nodos) faltaba un tercio de la red y nadie lo sabía.
- **Datos inventados:** el análisis WASM dibujaba dos "válvulas virtuales" en los extremos de la tubería aunque el modelo no las tuviera, y el selector rellenaba material y rugosidad con valores supuestos.
- **Dos motores que mantener:** la paridad WASM–WNTR (`validate-wasm-parity.py`) era un costo permanente sin beneficio una vez descartado el uso offline.

## Qué lo reemplaza

"Analizar un cierre" (`/watermain`) llama a `POST /api/v1/escenarios/cierre`, que encola `api.tasks.scenarios.analizar_cierre` en la cola `simulacion_interactiva`. El backend busca las válvulas de aislamiento en la topología real (networkx, `src/api/services/cierre.py`), simula la red base y con el cierre con WNTR y devuelve **todos** los nodos. Si el modelo no tiene válvulas que aíslen el tramo, el resultado lo dice y se cierra solo la tubería.

## Contenido

| Archivo | Era |
|---|---|
| `WASM_ENGINE.md` | `docs/WASM_ENGINE.md` |
| `PWA_OFFLINE.md` | `docs/PWA_OFFLINE.md` |
| `validate-wasm-parity.py` | `scripts/validate-wasm-parity.py` |
| `agentes/` | reglas, flujos y personas de agentes de las fases 10.1 y 10.2 (`.agents/rules`, `.agents/workflows`, `.agents/personas`): se sacaron de `.agents/` para que ningún agente vuelva a construir lo que se decidió retirar |
