"""Servidor HTTP mínimo compatible con /v1/chat/completions (SIN modelo): responde por reglas.

Sirve solo para verificar el cableado del proveedor `ollama/...` de inspect (variable
OLLAMA_BASE_URL) sin descargar ningún modelo. Escucha en 127.0.0.1:55440.
"""
import json
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

PETICIONES = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        PETICIONES.append(self.path)
        msgs = cuerpo["messages"]
        hay_tool = any(m.get("role") == "tool" for m in msgs)
        pregunta = next(m["content"] for m in msgs if m["role"] == "user")
        if isinstance(pregunta, list):
            pregunta = " ".join(p.get("text", "") for p in pregunta)
        msg = {"role": "assistant", "content": None}
        m = re.search(r"nudo (\w+)", pregunta)
        if m and not hay_tool and cuerpo.get("tools"):
            msg["tool_calls"] = [{"id": "c1", "type": "function", "function": {
                "name": "simular_red", "arguments": json.dumps({"nudo_id": m.group(1)})}}]
            fin = "tool_calls"
        else:
            ult = [x for x in msgs if x.get("role") == "tool"]
            p = json.loads(ult[-1]["content"])["presion_mca"] if ult else None
            msg["content"] = json.dumps({"tipo": "respuesta", "texto": f"Presión simulada: {p} mca."})
            fin = "stop"
        r = {"id": "x", "object": "chat.completion", "created": int(time.time()), "model": cuerpo["model"],
             "choices": [{"index": 0, "message": msg, "finish_reason": fin}],
             "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
        data = json.dumps(r).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 55440), H).serve_forever()
