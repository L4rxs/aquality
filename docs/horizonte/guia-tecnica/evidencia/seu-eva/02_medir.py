"""Mide recall y precisión de la seudonimización (SEU) sobre el corpus sintético.

Configuraciones:
  A_regex_propio      : solo seu_reglas.detectar (código propio, sin modelo)
  B_presidio_reglas   : Presidio 2.2.366 con los reconocedores propios (EntityRecognizer) +
                        reconocedores predefinidos de Presidio para "es"; SIN NER
  C_presidio_ner_mit  : B + NER spaCy xx_ent_wiki_sm 3.8.0 (licencia MIT; datos WikiNER CC BY 4.0),
                        solo la etiqueta PER
  D_ref_ner_gpl       : B + NER es_core_news_sm 3.8.0 (GPL-3.0). SOLO REFERENCIA: descartado por licencia.

Además: segundo pase (guardia) y política de bloqueo, fugas, ida y vuelta de la sustitución
reversible y registro de conexiones de red salientes durante el análisis.

Uso: python 02_medir.py corpus_seu.jsonl
"""

import json
import os
import socket
import sys
import time

# Debe fijarse ANTES de importar presidio (tldextract crea su extractor al importarse).
os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")

CONEXIONES: list[str] = []
_connect_orig = socket.socket.connect
_gai_orig = socket.getaddrinfo


def _connect_espia(self, addr):
    CONEXIONES.append(f"connect {addr}")
    return _connect_orig(self, addr)


def _gai_espia(host, *a, **k):
    CONEXIONES.append(f"getaddrinfo {host}")
    return _gai_orig(host, *a, **k)


socket.socket.connect = _connect_espia
socket.getaddrinfo = _gai_espia

import seu_reglas  # noqa: E402
from presidio_analyzer import AnalyzerEngine, EntityRecognizer, RecognizerRegistry, RecognizerResult  # noqa: E402
from presidio_analyzer.nlp_engine import NlpEngineProvider  # noqa: E402
from presidio_anonymizer import AnonymizerEngine  # noqa: E402
from presidio_anonymizer.entities import OperatorConfig  # noqa: E402

PII = {"PERSONA", "CEDULA", "NIT", "DIRECCION", "TELEFONO", "CORREO", "CUENTA", "MEDIDOR"}
MAPA_TIPOS = {"PERSON": "PERSONA", "EMAIL_ADDRESS": "CORREO", "PHONE_NUMBER": "TELEFONO",
              "NUMERO_ID": "CEDULA", "NIT_DV_INVALIDO": "NIT"}


class MapaSesion:
    """Sustitución reversible SOLO dentro de Aquality: vive en memoria y muere con la sesión."""

    def __init__(self) -> None:
        self._a_marcador: dict[tuple[str, str], str] = {}
        self._a_original: dict[str, str] = {}
        self._contador: dict[str, int] = {}

    def marcador(self, tipo: str, original: str) -> str:
        clave = (tipo, original)
        if clave not in self._a_marcador:
            n = self._contador.get(tipo, 0) + 1
            self._contador[tipo] = n
            m = f"<{tipo}_{n}>"
            self._a_marcador[clave] = m
            self._a_original[m] = original
        return self._a_marcador[clave]

    def rehidratar(self, texto: str) -> str:
        for m, o in self._a_original.items():
            texto = texto.replace(m, o)
        return texto


class ReconocedorReglasAquality(EntityRecognizer):
    """Envuelve seu_reglas.detectar como reconocedor de Presidio."""

    TIPOS = sorted({r.tipo for r in seu_reglas.REGLAS} | {"NIT_DV_INVALIDO"})

    def __init__(self) -> None:
        super().__init__(supported_entities=self.TIPOS, supported_language="es", name="ReglasAquality")

    def load(self) -> None:
        pass

    def analyze(self, text, entities, nlp_artifacts=None):
        return [RecognizerResult(h.tipo, h.inicio, h.fin, h.puntaje) for h in seu_reglas.detectar(text)
                if h.tipo in entities]


def motor_presidio(modelo: str | None, con_ner: bool) -> AnalyzerEngine:
    conf = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "es", "model_name": modelo}],
        "ner_model_configuration": {
            "model_to_presidio_entity_mapping": {"PER": "PERSON", "PERSON": "PERSON"},
            "labels_to_ignore": ["LOC", "ORG", "MISC", "GPE", "FAC", "DATE", "TIME", "NORP"],
        },
    }
    nlp = NlpEngineProvider(nlp_configuration=conf).create_engine()
    reg = RecognizerRegistry(supported_languages=["es"])
    reg.load_predefined_recognizers(languages=["es"], nlp_engine=nlp)
    if not con_ner:
        reg.remove_recognizer("SpacyRecognizer")
    # Fechas y horas no son datos de suscriptores y aparecen en todo texto técnico (medido en la corrida 1)
    reg.remove_recognizer("DateRecognizer")
    reg.add_recognizer(ReconocedorReglasAquality())
    return AnalyzerEngine(registry=reg, nlp_engine=nlp, supported_languages=["es"])


def solapes_sin_conflicto(res: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    res = sorted(res, key=lambda r: (-(r[1] - r[0])))
    out: list[tuple[int, int, str]] = []
    for r in res:
        if all(r[1] <= o[0] or r[0] >= o[1] for o in out):
            out.append(r)
    return sorted(out)


def evaluar(docs, detectar_fn, anonimizar_fn):
    por_tipo = {t: {"oro": 0, "cubierto_total": 0, "cubierto_parcial": 0} for t in sorted(PII)}
    pred_tipo: dict[str, dict[str, int]] = {}
    tp_any = fp_any = 0
    tecnicos_total = tecnicos_danados = 0
    ejemplos_fp: list[str] = []
    ejemplos_fn: list[str] = []
    bloqueados = fugas = permitidos_limpios = bloqueo_sin_pii = 0
    motivos_bloqueo: dict[str, int] = {}
    est = {"bloqueados": 0, "bloqueados_sin_pii": 0, "permitidos_limpios": 0, "FUGAS_permitidas_con_pii": 0}
    fugas_estrictas: list[str] = []
    t0 = time.perf_counter()
    for d in docs:
        texto = d["texto"]
        oro = [(a, b, t) for a, b, t in d["spans"]]
        pred = detectar_fn(texto)
        cubierto = [False] * len(texto)
        for a, b, _ in pred:
            for i in range(a, b):
                cubierto[i] = True
        for a, b, t in oro:
            if t == "TECNICO":
                tecnicos_total += 1
                if any(cubierto[a:b]):
                    tecnicos_danados += 1
                    ejemplos_fp.append(f"TECNICO tocado: {texto[a:b]!r}")
                continue
            por_tipo[t]["oro"] += 1
            if all(cubierto[a:b]):
                por_tipo[t]["cubierto_total"] += 1
            elif any(cubierto[a:b]):
                por_tipo[t]["cubierto_parcial"] += 1
                ejemplos_fn.append(f"{t} parcial: {texto[a:b]!r}")
            else:
                ejemplos_fn.append(f"{t} omitido: {texto[a:b]!r}")
        for a, b, tp in pred:
            tipo = MAPA_TIPOS.get(tp, tp)
            st = pred_tipo.setdefault(tipo, {"pred": 0, "tipo_correcto": 0})
            st["pred"] += 1
            golpes = [t for (x, y, t) in oro if not (b <= x or a >= y) and t != "TECNICO"]
            if golpes:
                tp_any += 1
                if tipo in golpes:
                    st["tipo_correcto"] += 1
            else:
                fp_any += 1
                if not any(not (b <= x or a >= y) for (x, y, t) in oro):
                    ejemplos_fp.append(f"{tp} sin oro: {texto[a:b]!r}")
        # Sustitución + guardia + bloqueo
        anon = anonimizar_fn(texto, pred)
        motivos = seu_reglas.guardia(anon)
        tiene_pii = any(t in PII for _, _, t in oro)
        residuo_e = [texto[a:b] for a, b, t in oro if t in PII and texto[a:b] in anon]
        if seu_reglas.guardia_estricta(anon):
            est["bloqueados"] += 1
            est["bloqueados_sin_pii"] += 0 if tiene_pii else 1
        elif residuo_e:
            est["FUGAS_permitidas_con_pii"] += 1
            fugas_estrictas.append(f"{residuo_e}")
        else:
            est["permitidos_limpios"] += 1
        if motivos:
            bloqueados += 1
            for m in motivos:
                motivos_bloqueo[m] = motivos_bloqueo.get(m, 0) + 1
            if not tiene_pii:
                bloqueo_sin_pii += 1
        else:
            residuo = [texto[a:b] for a, b, t in oro if t in PII and texto[a:b] in anon]
            if residuo:
                fugas += 1
                ejemplos_fn.append(f"FUGA permitida: {residuo}")
            else:
                permitidos_limpios += 1
    dur = time.perf_counter() - t0
    tot = {k: sum(v[k] for v in por_tipo.values()) for k in ("oro", "cubierto_total", "cubierto_parcial")}
    return {
        "recall_por_tipo_cobertura_total": {t: f"{v['cubierto_total']}/{v['oro']}" for t, v in por_tipo.items()},
        "parciales_por_tipo": {t: v["cubierto_parcial"] for t, v in por_tipo.items() if v["cubierto_parcial"]},
        "recall_global_cobertura_total": round(tot["cubierto_total"] / tot["oro"], 3),
        "precision_global_cualquier_pii": round(tp_any / max(1, tp_any + fp_any), 3),
        "precision_tipo_por_etiqueta_predicha": {t: f"{v['tipo_correcto']}/{v['pred']}" for t, v in
                                                 sorted(pred_tipo.items())},
        "tecnicos_danados": f"{tecnicos_danados}/{tecnicos_total}",
        "decision": {"bloqueados": bloqueados, "bloqueados_sin_pii": bloqueo_sin_pii,
                     "permitidos_limpios": permitidos_limpios, "FUGAS_permitidas_con_pii": fugas,
                     "motivos": motivos_bloqueo},
        "decision_guardia_estricta": est,
        "fugas_guardia_estricta": fugas_estrictas,
        "ms_por_documento": round(1000 * dur / len(docs), 2),
        "ejemplos_fn": ejemplos_fn[:12],
        "ejemplos_fp": ejemplos_fp[:12],
    }


def anonimizar_propio(texto, pred):
    mapa = MapaSesion()
    out, pos = [], 0
    for a, b, t in sorted(pred):
        out.append(texto[pos:a])
        out.append(mapa.marcador(MAPA_TIPOS.get(t, t), texto[a:b]))
        pos = b
    out.append(texto[pos:])
    return "".join(out)


def main() -> None:
    docs = [json.loads(x) for x in open(sys.argv[1], encoding="utf-8")]
    resultados = {"corpus": sys.argv[1], "documentos": len(docs)}

    resultados["A_regex_propio"] = evaluar(
        docs, lambda tx: [(h.inicio, h.fin, h.tipo) for h in seu_reglas.detectar(tx)], anonimizar_propio)

    anonimizador = AnonymizerEngine()

    def con_presidio(motor):
        def det(tx):
            r = motor.analyze(text=tx, language="es", score_threshold=0.4)
            return solapes_sin_conflicto([(x.start, x.end, x.entity_type) for x in r])

        def anon(tx, pred):
            mapa = MapaSesion()
            res = [RecognizerResult(t, a, b, 1.0) for a, b, t in pred]
            ops = {t: OperatorConfig("custom", {"lambda": (lambda s, _t=t: mapa.marcador(MAPA_TIPOS.get(_t, _t), s))})
                   for t in {x.entity_type for x in res}}
            return anonimizador.anonymize(text=tx, analyzer_results=res, operators=ops).text
        return det, anon

    t = time.perf_counter()
    mB = motor_presidio("xx_ent_wiki_sm", con_ner=False)
    carga_b = time.perf_counter() - t
    resultados["B_presidio_reglas"] = evaluar(docs, *con_presidio(mB))
    resultados["B_presidio_reglas"]["s_carga_motor"] = round(carga_b, 2)
    resultados["B_presidio_reglas"]["reconocedores_es"] = sorted(
        r.name for r in mB.registry.get_recognizers(language="es", all_fields=True))

    t = time.perf_counter()
    mC = motor_presidio("xx_ent_wiki_sm", con_ner=True)
    resultados["C_presidio_ner_mit"] = evaluar(docs, *con_presidio(mC))
    resultados["C_presidio_ner_mit"]["s_carga_motor"] = round(time.perf_counter() - t, 2)

    t = time.perf_counter()
    mD = motor_presidio("es_core_news_sm", con_ner=True)
    resultados["D_ref_ner_gpl"] = evaluar(docs, *con_presidio(mD))
    resultados["D_ref_ner_gpl"]["s_carga_motor"] = round(time.perf_counter() - t, 2)

    # Ida y vuelta de la sustitución reversible (simula la respuesta de NUB con marcadores)
    mapa = MapaSesion()
    original = ("Se programó visita al predio de Ana González Díaz en la Calle 14 # 34-21; teléfono "
                "+57 317 537 3145. El modelo indica 28,4 mca en J-12.")
    pred = [(h.inicio, h.fin, h.tipo) for h in seu_reglas.detectar(original)]
    out, pos = [], 0
    for a, b, tp in sorted(pred):
        out += [original[pos:a], mapa.marcador(tp, original[a:b])]
        pos = b
    out.append(original[pos:])
    enviado = "".join(out)
    respuesta_nube = f"Resumen: se visitará a {mapa.marcador('PERSONA', 'Ana González Díaz')}."
    resultados["ida_y_vuelta"] = {
        "enviado_a_nube": enviado,
        "respuesta_simulada": respuesta_nube,
        "rehidratada": mapa.rehidratar(respuesta_nube),
        "rehidratacion_exacta": mapa.rehidratar(enviado) == original,
    }
    resultados["conexiones_salientes_durante_todo"] = CONEXIONES
    resultados["TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS"] = repr(os.environ.get("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS"))
    print(json.dumps(resultados, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
