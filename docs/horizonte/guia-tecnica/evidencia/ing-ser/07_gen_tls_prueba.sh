#!/usr/bin/env bash
# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: ./gen_tls.sh (CA y certificado de servidor de PRUEBA; no se copian)
# Versiones: OpenSSL 3.0.13
# Origen en el spike: mqtt2/gen_tls.sh
# CA y certificado de servidor de PRUEBA (no se copian a la guía)
set -euo pipefail
cd "$(dirname "$0")/tls"
openssl req -x509 -newkey rsa:3072 -nodes -days 30 -subj "/CN=CA de prueba spike ING" \
  -addext "basicConstraints=critical,CA:true" -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -keyout ca.key -out ca.crt 2>/dev/null
openssl req -newkey rsa:3072 -nodes -subj "/CN=localhost" -keyout servidor.key -out servidor.csr 2>/dev/null
printf "subjectAltName=DNS:localhost,IP:127.0.0.1\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n" > ext.cnf
openssl x509 -req -in servidor.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 -extfile ext.cnf -out servidor.crt 2>/dev/null
chmod 644 servidor.key ca.crt servidor.crt
echo "tls listo: $(openssl version)"
