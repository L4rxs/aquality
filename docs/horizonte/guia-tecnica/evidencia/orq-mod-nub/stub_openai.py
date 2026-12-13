"""Servidor stub (FastAPI) que imita POST /v1/chat/completions de un servidor compatible con OpenAI.

1.ª llamada (sin mensajes role=tool): devuelve una tool call a `analizar_cierre`.
2.ª llamada: devuelve texto con las cifras del mensaje role=tool. Registra cada cuerpo recibido.
Uso: python stub_openai.py <puerto> <archivo_registro>
"""
import json, sys, time
import uvicorn
from fastapi import FastAPI, Request

PUERTO, REG = int(sys.argv[1]), sys.argv[2]
app = FastAPI()

@app.get("/v1/models")
def modelos():
    return {"object": "list", "data": [{"id": "modelo-local", "object": "model", "owned_by": "stub"}]}

@app.post("/v1/chat/completions")
async def chat(req: Request):
    cuerpo = await req.json()
    with open(REG, "a") as f:
        f.write(json.dumps({"auth": req.headers.get("authorization", "")[:13], "cuerpo": cuerpo}) + "\n")
    herramientas = [m for m in cuerpo["messages"] if m["role"] == "tool"]
    base = {"id": "chatcmpl-stub", "object": "chat.completion", "created": int(time.time()), "model": cuerpo["model"],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}
    if not herramientas:
        msg = {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1", "type": "function",
               "function": {"name": "analizar_cierre", "arguments": json.dumps({"red_id": 9, "tuberia_id": "P-118"})}}]}
        return {**base, "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls"}]}
    datos = json.loads(herramientas[-1]["content"])
    texto = f"Cerrar P-118 deja {datos['afectados']} nudos afectados y {datos['sin_servicio']} sin servicio."
    return {**base, "choices": [{"index": 0, "message": {"role": "assistant", "content": texto}, "finish_reason": "stop"}]}

uvicorn.run(app, host="127.0.0.1", port=PUERTO, log_level="warning")
