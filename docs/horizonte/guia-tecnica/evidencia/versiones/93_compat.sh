#!/usr/bin/env bash
# ¿Se puede añadir el paquete nuevo a la imagen api sin mover ninguna versión de requirements-api.lock?
export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS
cd /home/claude/spikes/versiones/compat
echo "# Spike VERSIONES — co-resolución de cada paquete nuevo con requirements-core.txt + requirements-sim.txt usando requirements-api.lock como RESTRICCIONES (-c)"
echo "# Fecha: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# Comando por grupo: uv pip compile --python-version 3.14 --python-platform x86_64-manylinux_2_28 requirements-core.txt requirements-sim.txt nuevo.in -c restricciones_api_lock.txt"
echo "# Resultado OK = cabe sin mover ninguna versión fijada; FALLA = conflicto (se muestra la causa)"
while read -r grupo specs; do
  [ -z "$grupo" ] && continue
  echo "$specs" | tr ' ' '\n' > nuevo.in
  printf "\n## %s  (%s)\n" "$grupo" "$specs"
  if out=$(uv pip compile -q --python-version 3.14 --python-platform x86_64-manylinux_2_28 requirements-core.txt requirements-sim.txt nuevo.in -c restricciones_api_lock.txt --no-header --no-annotate 2>&1); then
     base=$(grep -cE '^[A-Za-z0-9]' restricciones_api_lock.txt); tot=$(echo "$out" | grep -cE '^[A-Za-z0-9]')
     echo "OK: $tot paquetes en total (lock actual: $base); nuevos respecto del lock:"
     echo "$out" | grep -E '^[A-Za-z0-9]' | sed 's/ *;.*//' | while read l; do grep -qix "$l" <(sed 's/ *;.*//' restricciones_api_lock.txt) || printf "%s " "$l"; done; echo
  else
     echo "FALLA:"; echo "$out" | head -n 14
  fi
done <<'LIST'
mcp mcp==2.3.0
fastmcp fastmcp==4.2.9
pydantic-ai-slim pydantic-ai-slim[openai,mcp]==2.81.0
pydantic-ai pydantic-ai==2.81.0
langgraph langgraph==1.3.3
inspect-ai inspect-ai==0.3.297
presidio presidio-analyzer==2.2.366 presidio-anonymizer==2.2.366
spacy spacy==3.8.21
statsforecast statsforecast==2.1.1
mlforecast+lightgbm mlforecast==1.1.0 lightgbm==4.7.0
scikit-learn-1.9.1 scikit-learn==1.9.1
scikit-learn-1.10.0 scikit-learn==1.10.0
epanet-plus epanet-plus==0.3.3
asyncua asyncua==2.2.0
mqtt aiomqtt==2.5.1 paho-mqtt==2.2.0
pymodbus pymodbus==3.16.3
pyomo+highspy pyomo==6.11.0 highspy==1.16.1
ortools ortools==9.15.6755
pymoo pymoo==0.6.2
chama chama==0.3.0
epyt-flow epyt-flow==0.17.5
ORQ+MCP+SEU+ANA(juntos) mcp==2.3.0 pydantic-ai-slim[openai,mcp]==2.81.0 statsforecast==2.1.1 mlforecast==1.1.0 lightgbm==4.7.0 epanet-plus==0.3.3
LIST
