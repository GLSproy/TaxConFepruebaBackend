# -*- coding: utf-8 -*-
"""
ENGORDADOR — adaptado al formato de entrenamiento de TaxConFe (backend).

Lee un JSONL de entrada en formato messages (system/user/assistant) y genera
un JSONL con el formato que espera ai_model_core/training/qlora_trainer.py:
  {"instruction": ..., "context": ..., "response": ..., "legal_citations": [...],
   "hierarchy_levels": [...], "source_origin": ..., "metadata": {...}}
Las respuestas se reescriben en texto plano, con tono serio y profesional,
sin emojis y sin linea de fuente al final (la fuente va en context).

Reglas del MVP:
  - Solo uso de APIs GRATUITAS para generar datos de entrenamiento.
    Nunca en produccion: el core sigue siendo Qwen3-4B local (Ollama).
  - Idempotente: filas ya procesadas no se re-engordan (hash del par original).
  - Failover: Groq -> Gemini -> NVIDIA NIM -> Cloudflare, con reintentos.
  - Las CIFRAS del original no deben alterarse: guarda numerica verificada;
    si el proveedor cambia una cifra, reintenta y si persiste marca
    metadata.fuga_cifras=true para revision humana (nunca elimina la fila).
  - La FUENTE y el criterio original se registran en context con el formato exacto
    de scripts/ingest_bateria_ff.py ([CHUNK:BAT-...] Nivel N | ... | Fuente: ...
    Criterio y validación: ...); el enlace queda en metadata. A la API se le
    prohibe inventar fuentes y anadir lineas de Fuente en response.
  - Placeholders {{...}} (Fase 2) pasan intactos: prohibido rellenarlos.

Uso (desde TaxConFe/backend; --input es obligatorio):
  python scripts/engordar_dataset.py --input data/datasets/dataset_input.jsonl --dry-run
  python scripts/engordar_dataset.py --input data/datasets/dataset_input.jsonl
  python scripts/engordar_dataset.py --input data/datasets/dataset_input.jsonl --limite 10
  python scripts/engordar_dataset.py --input data/datasets/dataset_input.jsonl --reprocesar

Claves (por variable de entorno o en scripts/.env — NUNCA se imprimen):
  GROQ_API_KEY          (recomendado, gratuito y rapido)
  GEMINI_API_KEY
  NIM_API_KEY
  CLOUDFLARE_API_KEY + CLOUDFLARE_ACCOUNT_ID
Modelos por proveedor (opcionales): GROQ_MODEL, GEMINI_MODEL, NIM_MODEL, CF_MODEL
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:  # consola Windows con acentos
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = Path(__file__).resolve().parent          # TaxConFe/backend/scripts
BACKEND_DIR = AQUI.parent                       # TaxConFe/backend
# La salida se genera dentro de data/datasets del backend (se puede sobreescribir con --output).
RUTA_OUTPUT_DEF = BACKEND_DIR / "data" / "datasets" / "dataset_gordo_taxconfe.jsonl"

# ---------------------------------------------------------------- proveedores
PROVEEDORES = [
    {
        "nombre": "groq",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "clave_env": "GROQ_API_KEY",
        # Catalogo Groq verificado el 2026-12-19: los Llama de texto fueron retirados.
        "modelos": ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"],
        "modelo_env": "GROQ_MODEL",
        "extra_headers": {},
    },
    {
        "nombre": "gemini",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "clave_env": "GEMINI_API_KEY",
        "modelos": ["gemini-2.5-flash", "gemini-flash-latest"],
        "modelo_env": "GEMINI_MODEL",
        "extra_headers": {},
    },
    {
        "nombre": "nim",
        "url": "https://integrate.api.nvidia.com/v1/chat/completions",
        "clave_env": "NIM_API_KEY",
        "modelos": ["meta/llama-3.3-70b-instruct"],
        "modelo_env": "NIM_MODEL",
        "extra_headers": {},
    },
    {
        "nombre": "cloudflare",
        "url": "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions",
        "clave_env": "CLOUDFLARE_API_KEY",
        "modelos": ["@cf/meta/llama-3.3-70b-instruct-fp8-fast"],
        "modelo_env": "CF_MODEL",
        "extra_headers": {},
    },
]

PROMPT_ESTILO = """\
Eres un editor de estilo. Reescribes respuestas tributarias para que sean claras, \
ordenadas y con tono serio y profesional, en espanol de Peru, SIN cambiar el contenido.

REGLAS INVIOLABLES:
1. TODAS las cifras, tasas, porcentajes, fechas, montos, plazos y numeros de norma o \
casilla del texto original deben aparecer EXACTAMENTE IGUAL. No redondees, no conviertas, no agregues cifras.
2. Si ves marcadores como {{TASA}} o {{FECHA}}, dejalos EXACTAMENTE igual, sin rellenar.
3. No agregues normas, casos, supuestos ni hechos que no esten en la respuesta original. \
Si quieres ampliar, hazlo solo con explicacion pedagogica breve de lo que ya esta escrito.
4. No agregues fuentes, enlaces ni una linea de Fuente/Referencias al final de la respuesta. \
La fuente se registra fuera de la respuesta.
5. Conserva el sentido exacto: si el original tiene matices (condiciones, excepciones, \
"requiere revision humana"), mantenlos.

FORMATO DE SALIDA (solo la respuesta reescrita, sin preambulos ni comillas):
Usa texto plano, con encabezados simples y viñetas con guion (-). No uses emojis, iconos, \
simbolos decorativos, negritas con asteriscos ni encabezados con #.
Respuesta directa: 1-2 lineas con el quid.
Detalle: 3-6 viñetas breves que desarrollan el razonamiento del original.
Observaciones: solo si el original contiene condiciones, excepciones o avisos \
(1-3 viñetas); si no hay nada que observar, omite esta seccion.

TEXTO A REESCRIBIR (pregunta + respuesta actual). Devuelve SOLO la nueva respuesta:"""


# ------------------------------------------------------------------- utilidades
def cargar_env(ruta_env: Path) -> None:
    """Carga KEY=VALUE de .env en os.environ. Nunca imprime valores."""
    if not ruta_env.exists():
        return
    for linea in ruta_env.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, _, v = linea.partition("=")
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


def fila_id(fila: dict) -> str:
    """Hash estable del par original (system+user+assistant) para idempotencia."""
    contenido = json.dumps(fila["messages"], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(contenido.encode("utf-8")).hexdigest()[:16]


def numeros(texto: str) -> set:
    """Set de valores numericos normalizados (1,000 -> 1000.0; 10,5 -> 10.5)."""
    res = set()
    for t in re.findall(r"\d+(?:[.,]\d+)*", texto):
        t2 = t.rstrip(".,")
        if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", t2):  # miles estilo 1,000
            t2 = t2.replace(",", "")
        else:  # decimal estilo 10,5 (uso peruano con punto normalmente)
            t2 = t2.replace(",", ".")
        try:
            res.add(round(float(t2), 4))
        except ValueError:
            pass
    return res


def llamar_api(prov: dict, clave: str, modelo: str, mensajes: list) -> str:
    url = prov["url"].format(account=os.environ.get("CLOUDFLARE_ACCOUNT_ID", ""))
    cuerpo = json.dumps({
        "model": modelo,
        "messages": mensajes,
        "temperature": 0.2,
        "max_tokens": 2048,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=cuerpo, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {clave}")
    req.add_header("User-Agent", "taxfe-engordador/0.1")  # sin esto, Groq responde 403 (bloqueo anti-bot)
    for h, v in prov["extra_headers"].items():
        req.add_header(h, v)
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    uso = data.get("usage") or {}  # consumo reportado por el proveedor (si lo envia)
    USO["llamadas"] += 1
    USO["prompt_tokens"] += int(uso.get("prompt_tokens") or 0)
    USO["completion_tokens"] += int(uso.get("completion_tokens") or 0)
    USO["total_tokens"] += int(uso.get("total_tokens") or 0)
    return (data.get("choices") or [{}])[0].get("message", {}).get("content", "").strip()


USO = {"llamadas": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def descubrir_account_cf(clave: str) -> str:
    """Intenta autodetectar el account ID de Cloudflare con la API key (GET /accounts).
    Devuelve el id o cadena vacia. Nunca imprime la clave."""
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/accounts")
    req.add_header("Authorization", f"Bearer {clave}")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("success") and data.get("result"):
            return (data["result"][0] or {}).get("id", "")
    except Exception:
        return ""
    return ""


def engordar_una(fila: dict, activos: list) -> tuple:
    """Devuelve (texto_gordo, proveedor_usado, modelo_usado). Lanza RuntimeError si todos fallan."""
    user = fila["messages"][1]["content"]
    assistant = fila["messages"][2]["content"]
    mensajes = [
        {"role": "system", "content": PROMPT_ESTILO},
        {"role": "user", "content": f"PREGUNTA:\n{user}\n\nRESPUESTA ACTUAL:\n{assistant}"},
    ]
    ultimo_error = None
    for prov in activos:
        clave = os.environ.get(prov["clave_env"], "")
        modelos = [os.environ[prov["modelo_env"]]] if prov["modelo_env"] in os.environ else prov["modelos"]
        for modelo in modelos:
            clave_invalida = False
            for intento in range(2):  # 2 intentos por modelo (reintentos por 429/5xx)
                try:
                    texto = llamar_api(prov, clave, modelo, mensajes)
                    if texto:
                        return texto, prov["nombre"], modelo
                    ultimo_error = f"{prov['nombre']}/{modelo}: respuesta vacia"
                    break  # vacio 2 veces no mejora con otro intento: siguiente modelo
                except urllib.error.HTTPError as e:
                    ultimo_error = f"{prov['nombre']}/{modelo}: HTTP {e.code}"
                    if e.code in (401, 403):  # clave invalida: este proveedor no sirve
                        clave_invalida = True
                        break
                    if e.code in (429, 500, 502, 503, 504):
                        time.sleep(5 * (intento + 1))
                        continue
                    break  # 404 modelo inexistente u otro: siguiente modelo
                except Exception as e:  # timeout, red, etc.
                    ultimo_error = f"{prov['nombre']}/{modelo}: {type(e).__name__}"
                    time.sleep(5 * (intento + 1))
            if clave_invalida:
                break  # siguiente proveedor
            # fin de modelos sin clave invalida -> siguiente modelo (o proveedor si se acaban)
    raise RuntimeError(f"Todos los proveedores fallaron. Ultimo error: {ultimo_error}")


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


def quitar_emojis(texto: str) -> str:
    """Elimina emojis/iconos y variantes decorativas para dejar texto plano."""
    limpio = EMOJI_RE.sub("", texto)
    limpio = re.sub(r"[ \t]{2,}", " ", limpio)
    limpio = re.sub(r"[ \t]+\n", "\n", limpio)
    return limpio.strip()


LINEA_FUENTE_RE = re.compile(
    r"^[ \t]*(?:📚|🔎|🔗)?[ \t]*\**[ \t]*(?:fuente|fuentes|referencias?)\b[^\n]*$",
    flags=re.IGNORECASE | re.MULTILINE,
)


def quitar_lineas_fuente(texto: str) -> str:
    """Elimina cualquier linea de fuente/referencia dentro de response (la fuente va en context)."""
    limpio = LINEA_FUENTE_RE.sub("", texto)
    limpio = re.sub(r"[ \t]+\n", "\n", limpio)
    limpio = re.sub(r"\n{3,}", "\n\n", limpio)
    return limpio.strip()


def _map_hierarchy(verification_level: str, norm_base: str) -> int:
    """Mismo mapeo de niveles que scripts/ingest_bateria_ff.py (_map_hierarchy)."""
    ver_lower = (verification_level or "").lower()
    norm_lower = (norm_base or "").lower()
    if "observancia obligatoria" in ver_lower or "observancia obligatoria" in norm_lower:
        return 3  # RTF_OBSERVANCIA_OBLIGATORIA
    if "rtf" in norm_lower or "tribunal fiscal" in ver_lower or "casacion" in norm_lower:
        return 4  # OTRAS_RTF_CASACIONES
    if "texto de la norma" in ver_lower:
        return 1  # NORMA_VIGENTE
    if ("informe" in ver_lower or "orientación" in ver_lower
            or "orientacion" in ver_lower or "sunat" in ver_lower):
        return 2  # INFORME_OFICIO_SUNAT
    return 1  # NORMA_VIGENTE


def construir_contexto(fila: dict, md: dict, nivel: int, chunk_tag: str) -> str:
    """Replica el context de scripts/ingest_bateria_ff.py:export_jsonl (mismo formato
    que las filas BAT de data/datasets/train_balanced_v0.5.jsonl):
    [CHUNK:BAT-<form>-<num>] Nivel N | <norma_base> | Formulario/Casilla: <casilla> | Bloque: <bloque>. Fuente: <fuente>. Criterio y validación: <answer> <validation_rule>
    Aqui no hay validation_rule separado, por lo que el criterio es la respuesta original.
    """
    casilla = str(fila.get("casilla") or md.get("casilla") or "").strip()
    bloque = str(fila.get("bloque") or md.get("bloque") or "").strip()
    norma_base = str(md.get("norma_base") or "").strip()
    fuente = str(md.get("fuente") or "").strip()
    criterio = fila["messages"][2]["content"].strip()
    return (
        f"[CHUNK:{chunk_tag}] Nivel {nivel} | {norma_base} | "
        f"Formulario/Casilla: {casilla} | Bloque: {bloque}. "
        f"Fuente: {fuente}. "
        f"Criterio y validación: {criterio}"
    ).strip()


def construir_gordo(fila: dict, texto: str, prov: str, modelo: str) -> dict:
    md = dict(fila.get("metadata") or {})
    # Conservar los campos de contexto del dataset origen dentro de metadata.
    for clave in ("id", "formulario", "bloque", "casilla"):
        if clave in fila and clave not in md:
            md[clave] = fila[clave]

    fid = fila_id(fila)
    formulario = str(fila.get("formulario") or md.get("formulario") or "").strip()
    identificador = fila.get("id") if fila.get("id") is not None else fid
    # Mismo esquema de chunk tag que ingest_bateria_ff.py: BAT-<form_code>-<number>
    # (el id de la fila de entrada coincide con el numero de la Bateria FF).
    chunk_tag = f"BAT-{formulario}-{identificador}"
    nivel = _map_hierarchy(
        str(md.get("nivel_verificacion") or ""),
        str(md.get("norma_base") or ""),
    )
    context = construir_contexto(fila, md, nivel, chunk_tag)
    cuerpo = quitar_emojis(quitar_lineas_fuente(texto))

    md["chunk_id"] = chunk_tag
    md["estilo"] = "profesional"
    md["generado_por"] = f"{prov}/{modelo}"
    md["fila_id"] = fid

    norma_base = str(md.get("norma_base") or "").strip()
    return {
        "instruction": fila["messages"][1]["content"].strip(),
        "context": context,
        "response": cuerpo,
        "legal_citations": [norma_base] if norma_base else [],
        "hierarchy_levels": [nivel],
        "source_origin": "official_normative",
        "metadata": md,
    }


def cargar_hechos(ruta: Path) -> dict:
    hechos = {}
    if not ruta.exists():
        return hechos
    with ruta.open(encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            try:
                r = json.loads(linea)
                # Ignorar filas de formato antiguo (messages) al calcular idempotencia.
                if "instruction" not in r or "response" not in r:
                    continue
                hechos[r["metadata"]["fila_id"]] = r
            except Exception:
                continue  # linea corrupta se ignora (no bloquea el pipeline)
    return hechos


def main() -> int:
    ap = argparse.ArgumentParser(description="Engordador de dataset (TaxConFe)")
    ap.add_argument("--input", type=Path, default=None,
                    help="ruta del JSONL de entrada en formato messages (obligatorio)")
    ap.add_argument("--output", type=Path, default=RUTA_OUTPUT_DEF)
    ap.add_argument("--limite", type=int, default=0, help="procesar como maximo N filas (0 = todas)")
    ap.add_argument("--reprocesar", action="store_true", help="ignora lo ya procesado y re-engorda todo")
    ap.add_argument("--dry-run", action="store_true", help="valida y muestra el plan sin llamar APIs")
    args = ap.parse_args()
    if args.input is None:
        ap.error("falta --input: indica la ruta del JSONL de entrada (formato messages)")

    cargar_env(AQUI / ".env")

    # ---- Cloudflare: si hay clave pero falta account ID, intentar autodetectarlo
    if os.environ.get("CLOUDFLARE_API_KEY") and not os.environ.get("CLOUDFLARE_ACCOUNT_ID"):
        aid = descubrir_account_cf(os.environ["CLOUDFLARE_API_KEY"])
        if aid:
            os.environ["CLOUDFLARE_ACCOUNT_ID"] = aid
            print("Cloudflare: account ID autodetectado (...{}).".format(aid[-4:]))
        else:
            print("Cloudflare: clave presente pero NO pude autodetectar el account ID "
                  "(permisos de la clave o error de red). Queda deshabilitado; no es bloqueante.")

    # ---- validar entrada
    if not args.input.exists():
        print(f"[X] No existe el dataset de entrada: {args.input}")
        return 1
    filas = [json.loads(l) for l in args.input.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(f"Entrada: {args.input} ({len(filas)} filas)")

    # ---- proveedores con clave configurada (solo nombres, nunca valores)
    activos = []
    for prov in PROVEEDORES:
        tiene = bool(os.environ.get(prov["clave_env"]))
        extra = " (+ACCOUNT_ID)" if prov["nombre"] == "cloudflare" and os.environ.get("CLOUDFLARE_ACCOUNT_ID") else ""
        print(f"  {'[SI]' if tiene else '[no]'} {prov['nombre']}{extra}")
        if tiene:
            activos.append(prov)
    if not activos and not args.dry_run:
        print("[X] Ninguna API key configurada. Crea scripts/.env (ver .env.example).")
        return 1

    # ---- idempotencia
    hechos = {} if args.reprocesar else cargar_hechos(args.output)
    pendientes = [f for f in filas if fila_id(f) not in hechos]
    objetivo = pendientes if not args.limite else pendientes[: args.limite]
    print(f"Ya procesadas: {len(filas) - len(pendientes)} | Pendientes: {len(pendientes)} "
          f"| A procesar ahora: {len(objetivo)}")

    if args.dry_run:
        n_ph = sum(1 for f in filas if "{{" in json.dumps(f["messages"], ensure_ascii=False))
        con_cifras = sum(1 for f in filas if numeros(f["messages"][2]["content"]))
        print(f"[DRY-RUN] Filas con placeholders: {n_ph} | con cifras (vigilancia activa): {con_cifras}")
        print("[DRY-RUN] Validacion OK. No se llamo a ninguna API.")
        return 0
    if not objetivo:
        print("Nada pendiente. Dataset gordo al dia.")
        return 0

    # ---- procesar
    salida = args.output.open("a", encoding="utf-8")
    ok, fuga, fallos = 0, 0, 0
    t0 = time.time()
    for n, fila in enumerate(objetivo, 1):
        fid = fila_id(fila)
        user = fila["messages"][1]["content"]
        try:
            texto, prov, modelo = engordar_una(fila, activos)
            # guarda de cifras: reintenta una vez si falta alguna cifra del original
            faltan = numeros(fila["messages"][2]["content"]) - numeros(texto)
            if faltan:
                fila2 = dict(fila)
                fila2["messages"] = list(fila["messages"])  # copia para reintentar
                try:
                    texto2, prov2, modelo2 = engordar_una(fila, activos)
                    if not (numeros(fila["messages"][2]["content"]) - numeros(texto2)):
                        texto, prov, modelo = texto2, prov2, modelo2
                        faltan = set()
                except Exception:
                    pass
            gordo = construir_gordo(fila, texto, prov, modelo)
            if faltan:
                gordo["metadata"]["fuga_cifras"] = True
                fuga += 1
                print(f"  [{n}/{len(objetivo)}] AVISO cifras posiblemente alteradas {fid}: {sorted(faltan)[:5]}")
            salida.write(json.dumps(gordo, ensure_ascii=False) + "\n")
            salida.flush()
            ok += 1
            print(f"  [{n}/{len(objetivo)}] OK {fid} via {prov} "
                  f"({time.time() - t0:.0f}s acumulados) :: {user[:60]}")
        except Exception as e:
            fallos += 1
            print(f"  [{n}/{len(objetivo)}] FALLO {fid} :: {e} :: {user[:60]}")
        time.sleep(1.5)  # cortesia con cuotas gratuitas

    salida.close()
    print(f"LISTO: {ok} engordadas, {fuga} con aviso de cifras, {fallos} fallos -> {args.output}")
    print(f"Consumo de APIs: {USO['llamadas']} llamadas | "
          f"prompt {USO['prompt_tokens']} + respuesta {USO['completion_tokens']} "
          f"= {USO['total_tokens']} tokens")
    if fallos:
        print("Repite el mismo comando para reintentar solo las que fallaron (idempotente).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
