"""Corpus de PRUEBA retenido (sintético, escrito a mano, sin personas reales).

Se escribió DESPUÉS de fijar las reglas de seu_reglas.py y con redacciones distintas a las
plantillas de 01_generar_corpus.py (texto libre de chat, sin palabras disparadoras, minúsculas,
formatos de dirección rurales, etc.), para medir generalización y no solo el ajuste al corpus
de desarrollo. Marcado: [[TIPO:texto]].

Uso: python 03_corpus_prueba.py corpus_seu_prueba.jsonl
"""

import json
import re
import sys

MARCADO = [
    "Buenas, soy [[PERSONA:Yeison Arrieta]] del barrio Mocarí, mi número es [[TELEFONO:3015552233]] y no llega agua.",
    "¿Cuánto bajaría la presión en [[TECNICO:J-77]] si cierro [[TECNICO:P-118]]? Me lo pidió [[PERSONA:Leidy Causil]].",
    "El cliente con cédula [[CEDULA:1067889012]] pide revisión del contador [[MEDIDOR:KX-2231-77]].",
    "Hablé con [[PERSONA:wilmer banquett]] (sin mayúsculas en el formulario) sobre la fuga en [[TECNICO:sector 3]].",
    "Dirección de entrega: [[DIRECCION:Mz 4 Lt 12 urbanización El Recreo]], referencia de pago [[CUENTA:00451239]].",
    "La visita quedó para la [[DIRECCION:Cra 7 con Calle 32 esquina]]; contacto [[CORREO:nayibe_d@correo.example]].",
    "Finca en el [[DIRECCION:Km 5 vía Cereté vereda El Quemado]], propietaria [[PERSONA:Dayana Pacheco Galeano]].",
    "Según el [[TECNICO:art. 62 de la Res. 0330 de 2017]], la presión mínima es [[TECNICO:15 mca]] y la red tiene [[TECNICO:1 250 nudos]].",
    "La simulación del [[TECNICO:2026-12-01]] dio [[TECNICO:12,4 L/s]] en [[TECNICO:P-2045]] y [[TECNICO:28,1 mca]] en [[TECNICO:J-1033]].",
    "Teléfono fijo [[TELEFONO:(604) 789 4512]] y celular [[TELEFONO:+57 300-123-4567]] de [[PERSONA:Ovidio Montes]].",
    "Ref. [[CUENTA:7788123]] — titular fallecido, hija [[PERSONA:Yuranis Doria]] solicita cambio de nombre.",
    "Pasar por donde [[PERSONA:la señora Edilberta]] en la [[DIRECCION:Calle 41 #8-22]], frente al tanque [[TECNICO:T-2]].",
    "NIT [[NIT:900.373.413-3]] de la constructora; su representante [[PERSONA:Ovidio Petro]] firmó el acta.",
    "Correo recibido de [[CORREO:quejas.barrio.granada@mail.example.co]] sobre el [[TECNICO:sector 7]].",
    "Medidor [[MEDIDOR:A21BC004512]] con lectura anómala; usuario [[PERSONA:Nayibe Montes]], CC [[CEDULA:30.665.441]].",
    "El tramo de [[TECNICO:diámetro de 150 mm]] entre [[TECNICO:J-12]] y [[TECNICO:J-13]] mide [[TECNICO:340 m de tubería]].",
    "Mi documento es [[CEDULA:1.003.456.789]] y vivo en la [[DIRECCION:Diagonal 15B # 4-10 apto 201]].",
    "Reportó [[PERSONA:Wilmer Causil]], whatsapp [[TELEFONO:318 777 6655]].",
    "La población servida es de [[TECNICO:95000 habitantes]] según el [[TECNICO:código DANE 23001]].",
    "Contrato [[CUENTA:4501239]] suspendido por mora; enviar aviso a [[CORREO:dayana77@ejemplo.com.co]].",
    "Ayer [[PERSONA:Leidy]] del [[TECNICO:sector 2]] dijo que la [[TECNICO:V-07]] estaba cerrada.",
    "En la [[DIRECCION:Transversal 9 # 12A-05]] vive [[PERSONA:Edilberto Galeano]], cédula [[CEDULA:78.123.456]].",
    "Revisar con la [[TECNICO:Res. CRA 1032 de 2025]] el cobro del [[CUENTA:suscriptor 3399120]].",
    "La pérdida estimada del [[TECNICO:sector 4]] es [[TECNICO:18 %]] con [[TECNICO:caudal nocturno de 6,2 L/s]].",
]

PAT = re.compile(r"\[\[([A-Z]+):(.+?)\]\]")


def main() -> None:
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        conteo: dict[str, int] = {}
        for i, linea in enumerate(MARCADO):
            texto, spans, pos = "", [], 0
            for m in PAT.finditer(linea):
                texto += linea[pos:m.start()]
                tipo, val = m.group(1), m.group(2)
                if tipo == "CUENTA" and val.startswith("suscriptor "):
                    texto += "suscriptor "
                    val = val[len("suscriptor "):]
                spans.append([len(texto), len(texto) + len(val), tipo])
                texto += val
                conteo[tipo] = conteo.get(tipo, 0) + 1
                pos = m.end()
            texto += linea[pos:]
            f.write(json.dumps({"id": f"prueba{i:03d}", "texto": texto, "spans": spans}, ensure_ascii=False) + "\n")
    print("documentos:", len(MARCADO), "spans por tipo:", dict(sorted(conteo.items())))


if __name__ == "__main__":
    main()
