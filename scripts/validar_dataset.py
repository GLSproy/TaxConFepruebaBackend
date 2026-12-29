# -*- coding: utf-8 -*-
"""
Validador del dataset JSONL para QLoRA de TaxConFe (formato instruction/context/response).

Uso:  python scripts/validar_dataset.py <ruta.jsonl>

Reglas alineadas con:
  - ai_model_core/training/qlora_trainer.py (_load_jsonl_samples): una fila solo se
    entrena si 'instruction' y 'response' existen y no estan vacios; 'context' puede
    ser cadena vacia pero se recomienda llenarlo con el contexto normativo.
  - data_pipeline/schemas.py (TrainingSample): instruction/context/response son str;
    campos extra opcionales: legal_citations (list[str]), hierarchy_levels (list[int]),
    source_origin ("official_normative" | "hitl_curated").
  - Scripts exportadores del proyecto (ingest_bateria_ff.py / curation_service.py):
    metadata con norma_base, nivel_verificacion, fuente, enlace.

Verifica:
  - JSON parseable, una fila por linea
  - 'instruction', 'context' y 'response' presentes y con tipo texto
  - instruction/response no vacios (si faltan, el entrenador descarta la fila)
  - campos extra permitidos y con tipos esperados (avisos, no rompen el loader)
  - metadata presente con claves esperadas (norma_base, nivel_verificacion, fuente, enlace)
  - placeholders {{...}} detectados (informativo, se entrenan tal cual)
  - avisos si hay emojis o linea de Fuente al final de 'response'
Salida: resumen + lista de problemas. Exit code 1 si hay errores duros.
"""
import json
import re
import sys
from collections import Counter

CLAVES_METADATA = {"norma_base", "nivel_verificacion", "fuente", "enlace"}
SOURCE_ORIGINS_VALIDOS = {"official_normative", "hitl_curated"}
EMOJI_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U00002B00-\U00002BFF"
    "\U0000200D"
    "\U0000FE0F"
    "\U000020E3"
    "]",
    flags=re.UNICODE,
)
LINEA_FUENTE_RE = re.compile(
    r"\s*(?:\U0001F4DA|\U0001F50E|\U0001F517)?\s*\**\s*(?:fuente|fuentes|referencias?)\b",
    re.IGNORECASE,
)


def _es_texto(valor: object) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def validar(ruta: str) -> int:
    rows, errores, avisos = [], [], []
    with open(ruta, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append((i, json.loads(line)))
            except json.JSONDecodeError as e:
                errores.append(f"linea {i}: JSON invalido: {e}")

    if not rows:
        print(f"[X] {ruta}: 0 filas")
        return 1

    meta_keys: set = set()
    extra_keys: Counter = Counter()
    con_placeholders = 0
    vacios = []
    lens, ctx_lens, resp_lens = [], [], []
    ids = []
    fila_ids = []
    emojis_en_response = []
    fuente_en_response = []
    context_vacios = 0

    for i, r in rows:
        if not isinstance(r, dict):
            errores.append(f"linea {i}: no es un objeto JSON")
            continue

        if "messages" in r and "instruction" not in r:
            errores.append(
                f"linea {i}: formato antiguo 'messages'; se espera 'instruction'/'context'/'response'"
            )
            continue

        for campo in ("instruction", "context", "response"):
            if campo not in r:
                if campo == "context":
                    avisos.append(f"linea {i}: sin 'context' (el loader lo acepta vacio)")
                else:
                    errores.append(f"linea {i}: sin '{campo}'")

        instruction = r.get("instruction")
        context = r.get("context")
        response = r.get("response")

        if "instruction" in r and not _es_texto(instruction):
            errores.append(f"linea {i}: 'instruction' vacio o no es texto")
        if "response" in r and not _es_texto(response):
            errores.append(f"linea {i}: 'response' vacio o no es texto")
        if "context" in r:
            if not isinstance(context, str):
                errores.append(f"linea {i}: 'context' no es texto")
            elif not context.strip():
                context_vacios += 1
                avisos.append(f"linea {i}: 'context' vacio (se pierde la fuente normativa)")
            else:
                ctx_lens.append(len(context))

        if not _es_texto(instruction) or not _es_texto(response):
            continue

        response_txt = response
        lens.append(len(instruction) + len(context or "") + len(response_txt))
        resp_lens.append(len(response_txt))

        for campo in r.keys():
            if campo not in ("instruction", "context", "response"):
                extra_keys[campo] += 1

        if "{{" in " ".join(
            x for x in (instruction, context or "", response_txt) if isinstance(x, str)
        ):
            con_placeholders += 1

        md = r.get("metadata") or {}
        if not isinstance(md, dict):
            avisos.append(f"linea {i}: 'metadata' no es un objeto")
            md = {}
        meta_keys.update(md.keys())
        faltan = CLAVES_METADATA - set(md.keys())
        if faltan:
            avisos.append(f"linea {i}: metadata sin claves: {sorted(faltan)}")
        rid = md.get("id") or md.get("indice")
        ids.append(rid if rid is not None else None)
        rid_estable = md.get("fila_id") or md.get("chunk_id")
        fila_ids.append(rid_estable if rid_estable is not None else None)

        legal = r.get("legal_citations")
        if legal is not None and (
            not isinstance(legal, list) or not all(isinstance(c, str) for c in legal)
        ):
            avisos.append(f"linea {i}: 'legal_citations' deberia ser lista de textos")

        niveles = r.get("hierarchy_levels")
        if niveles is not None:
            if not isinstance(niveles, list) or not all(isinstance(n, int) for n in niveles):
                avisos.append(f"linea {i}: 'hierarchy_levels' deberia ser lista de enteros")
            elif any(n < 1 or n > 5 for n in niveles):
                avisos.append(f"linea {i}: 'hierarchy_levels' fuera de rango 1-5: {niveles}")

        origen = r.get("source_origin")
        if origen is not None and origen not in SOURCE_ORIGINS_VALIDOS:
            avisos.append(f"linea {i}: source_origin no esperado: {origen!r}")

        if EMOJI_RE.search(response_txt):
            emojis_en_response.append(i)
        lineas_resp = [ln for ln in response_txt.strip().splitlines() if ln.strip()]
        if lineas_resp and LINEA_FUENTE_RE.match(lineas_resp[-1]):
            fuente_en_response.append(i)

    dup = [k for k, v in Counter(x for x in ids if x is not None).items() if v > 1]
    if dup:
        avisos.append(f"ids duplicados en metadata: {dup[:5]}")
    dup_fid = [k for k, v in Counter(x for x in fila_ids if x is not None).items() if v > 1]
    if dup_fid:
        avisos.append(f"fila_id/chunk_id duplicados en metadata: {dup_fid[:5]}")
    if emojis_en_response:
        avisos.append(f"filas con emojis en response: {emojis_en_response[:10]}")
    if fuente_en_response:
        avisos.append(f"filas con linea de Fuente al final de response: {fuente_en_response[:10]}")

    def _stats(valores: list) -> str:
        if not valores:
            return "n/d"
        return f"{min(valores)}/{sum(valores)//len(valores)}/{max(valores)}"

    print(f"ARCHIVO: {ruta}")
    print(f"FILAS: {len(rows)}")
    print(f"CAMPOS EXTRA: {dict(extra_keys)}")
    print(f"METADATA KEYS: {sorted(meta_keys)}")
    print(f"FILAS CON PLACEHOLDERS {{{{...}}}}: {con_placeholders}")
    print(f"CONTEXT VACIOS: {context_vacios}")
    print(f"LONG CARACTERES TOTAL (instruction+context+response) min/med/max: {_stats(lens)}")
    print(f"LONG CARACTERES CONTEXT min/med/max: {_stats(ctx_lens)}")
    print(f"LONG CARACTERES RESPONSE min/med/max: {_stats(resp_lens)}")
    print(f"IDS DUPLICADOS: {dup or 'ninguno'}")
    print(f"AVISOS ({len(avisos)}):")
    for a in avisos[:10]:
        print(f"  - {a}")
    print(f"ERRORES ({len(errores)}):")
    for e in errores[:10]:
        print(f"  - {e}")
    print("VEREDICTO:", "VALIDO para QLoRA" if not errores else "REQUIERE CORRECCION")
    return 1 if errores else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(validar(sys.argv[1]))
