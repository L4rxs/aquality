"""Spike: dependencias que trae mcp==2.3.0 en un venv vacío, campos de AccessToken y AuthSettings,
y búsqueda de límites de tasa en el SDK y en starlette (no existe ninguno).

Uso (venv con solo mcp==2.3.0): python 16_sdk_dependencias_y_limites.py
"""
import importlib.metadata as m
import pathlib
import re

dists = sorted((d.metadata["Name"].lower(), d.version) for d in m.distributions())
print(f"distribuciones instaladas: {len(dists)}")
print(" ", " ".join(f"{n}=={v}" for n, v in dists))
print("requires('mcp'):")
for r in m.requires("mcp"):
    print("  ", r)

from mcp.server.auth.provider import AccessToken  # noqa: E402
from mcp.server.auth.settings import AuthSettings  # noqa: E402

print("AccessToken campos:", list(AccessToken.model_fields))
print("AuthSettings campos obligatorios:", [k for k, f in AuthSettings.model_fields.items() if f.is_required()])

patron = re.compile(r"rate.?limit|ratelimit|too many requests|\b429\b", re.IGNORECASE)
for paquete in ("mcp", "starlette"):
    raiz = pathlib.Path(__import__(paquete).__file__).parent
    hallados = []
    for py in raiz.rglob("*.py"):
        for i, linea in enumerate(py.read_text(errors="replace").splitlines(), 1):
            if patron.search(linea):
                hallados.append(f"{py.relative_to(raiz.parent)}:{i}: {linea.strip()[:100]}")
    print(f"coincidencias de límite de tasa en {paquete} ({len(hallados)}):")
    for h in hallados[:15]:
        print("  ", h)
