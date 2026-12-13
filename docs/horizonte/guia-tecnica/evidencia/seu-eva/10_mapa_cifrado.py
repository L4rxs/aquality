"""Tabla de mapeo de seudónimos cifrada con AES-GCM (cryptography 50.0.2, ya fijada en requirements-api.lock).

Solo si el mapa debe sobrevivir entre pasos de una tarea (p. ej. guardado en Redis entre llamadas);
por defecto el mapa vive en memoria del proceso del orquestador y se descarta al cerrar la sesión.
"""
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

clave = AESGCM.generate_key(bit_length=256)  # en producción: una clave por sesión, nunca en disco
mapa = {"<PERSONA_1>": "Ana González Díaz", "<DIRECCION_1>": "Calle 14 # 34-21"}
aad = b"sesion:demo|organizacion:1"  # datos asociados: liga el cifrado a la sesión y organización
nonce = os.urandom(12)
cifrado = AESGCM(clave).encrypt(nonce, json.dumps(mapa, ensure_ascii=False).encode(), aad)
print("bytes cifrados:", len(cifrado), "| contiene texto plano:", b"Ana" in cifrado)
recuperado = json.loads(AESGCM(clave).decrypt(nonce, cifrado, aad))
print("ida y vuelta exacta:", recuperado == mapa)
try:
    AESGCM(clave).decrypt(nonce, cifrado, b"sesion:otra|organizacion:2")
except Exception as ex:  # InvalidTag
    print("descifrar con otra sesión/organización falla:", type(ex).__name__)
