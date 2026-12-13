"""Comprueba si Presidio (vía tldextract) intenta salir a Internet al validar un correo.

Uso: python 04_red_tldextract.py   (con y sin TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS="")
Se usa un directorio de caché vacío para simular la primera ejecución en un servidor nuevo.
"""
import os
import socket
import tempfile

os.environ["TLDEXTRACT_CACHE"] = tempfile.mkdtemp()
intentos = []
_c = socket.getaddrinfo


def espia(host, *a, **k):
    intentos.append(host)
    raise OSError("red cortada en la prueba")


socket.getaddrinfo = espia
from presidio_analyzer.predefined_recognizers import EmailRecognizer  # noqa: E402

r = EmailRecognizer(supported_language="es")
res = r.analyze("escribir a ana.12@correo.example o a luz.7@ejemplo.com.co hoy", entities=["EMAIL_ADDRESS"])
print("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS =", repr(os.environ.get("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS")))
print("intentos de resolución DNS:", intentos)
print("correo detectado:", [(x.entity_type, x.start, x.end, round(x.score, 2)) for x in res])
