"""Validación determinista de citas y referencias legales de la respuesta del LLM.

Adaptado a TaxConFe desde ``PROYECTO_IA/backend/app/rag/validate.py``. En lugar
de ``Fragmento`` y citas en JSON, trabaja con la respuesta limpia, los
``NormativeChunk`` recuperados, los ``cited_chunk_ids`` del generador y las
banderas de conflicto del modelo.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from data_pipeline.schemas import NormativeChunk

MARCADOR_RE = re.compile(r"\[(F\d+)\]", re.I)
MARKER_ID_RE = re.compile(r"\[(CHUNK|DOC|REF):([^\]]*)\]", re.I)
FUENTE_MARKER_RE = re.compile(r"\[\s*Fuente\s+(\d+)\s*\]", re.I)
QUOTE_RE = re.compile(r'"([^"]+)"|“([^”]+)”|«([^»]+)»|‘([^’]+)’')
REFERENCIAS_RE = re.compile(
    r"\b(articulo|art\.?|ley|d\.?\s*s\.?|decreto\s+legislativo|informe|rtf|resolucion)"
    r"\s+(?:n(?:ro|umero|um|o)?\.?\s*)?(?:[°ºª]\s*)?"
    r"([0-9]+[a-z]?(?:[-/][a-z0-9.-]+)*)",
    re.I,
)
LONGITUD_MINIMA_CITA = 20


def normalizar(texto: str) -> str:
    sin_tildes = "".join(
        caracter
        for caracter in unicodedata.normalize("NFD", texto.lower())
        if unicodedata.category(caracter) != "Mn"
    )
    return re.sub(r"\s+", " ", sin_tildes).strip()


def _normalizar_referencia(valor: str) -> str:
    return re.sub(r"\s+", " ", normalizar(valor)).strip()


def _tipo_referencia(valor: str) -> str:
    compacto = re.sub(r"[.\s]", "", valor).lower()
    if compacto in {"articulo", "art"}:
        return "articulo"
    if compacto == "ds":
        return "ds"
    return compacto


def referencias_legales(texto: str) -> set[tuple[str, str]]:
    normalizado = normalizar(texto)
    return {
        (_tipo_referencia(coincidencia.group(1)), coincidencia.group(2).rstrip("."))
        for coincidencia in REFERENCIAS_RE.finditer(normalizado)
    }


def _texto_contexto_chunk(chunk: NormativeChunk) -> str:
    return " ".join(
        parte or ""
        for parte in (chunk.content, chunk.norm_number, chunk.article_ref, chunk.source_url)
    )


def _es_citable(chunk: NormativeChunk) -> bool:
    """Nivel 5 y los chunks marcados ``is_citable=false`` nunca son citables."""
    return bool(chunk.is_citable) and int(chunk.hierarchy_level) <= 4


def _coincide_chunk(valor: str, chunk: NormativeChunk, indice: int) -> bool:
    objetivo = _normalizar_referencia(valor)
    if not objetivo:
        return False
    if objetivo == str(indice):
        return True
    for campo in (chunk.chunk_id, chunk.document_id, chunk.norm_number, chunk.article_ref):
        if campo and _normalizar_referencia(str(campo)) == objetivo:
            return True
    return False


def _citas_textuales(texto: str) -> list[str]:
    citas: list[str] = []
    for coincidencia in QUOTE_RE.finditer(texto):
        cita = next(grupo for grupo in coincidencia.groups() if grupo is not None)
        citas.append(cita)
    return citas


def validar_respuesta(
    answer: str,
    retrieved_chunks: Sequence[NormativeChunk],
    cited_chunk_ids: Sequence[str] | None = None,
    has_conflict: bool = False,
    conflicts: Sequence[object] | None = None,
    insufficient_evidence: bool = False,
) -> list[str]:
    """Devuelve todos los motivos de invalidación; una lista vacía es válida."""
    errores: list[str] = []
    if not isinstance(answer, str) or not answer.strip():
        errores.append("answer debe ser texto no vacío.")
        answer = "" if not isinstance(answer, str) else answer

    if isinstance(retrieved_chunks, (list, tuple)):
        chunks = list(retrieved_chunks)
    else:
        errores.append("retrieved_chunks debe ser una lista.")
        chunks = []

    if cited_chunk_ids is None:
        cited_ids: list[object] = []
    elif isinstance(cited_chunk_ids, (list, tuple)):
        cited_ids = list(cited_chunk_ids)
    else:
        errores.append("cited_chunk_ids debe ser una lista.")
        cited_ids = []

    if type(has_conflict) is not bool:
        errores.append("has_conflict debe ser booleano.")
        has_conflict = bool(has_conflict)
    if conflicts is None:
        conflictos: list[object] = []
    elif isinstance(conflicts, (list, tuple)):
        conflictos = list(conflicts)
    else:
        errores.append("conflicts debe ser una lista.")
        conflictos = []
    if type(insufficient_evidence) is not bool:
        errores.append("insufficient_evidence debe ser booleano.")
        insufficient_evidence = bool(insufficient_evidence)

    citados: set[int] = set()
    citables = {
        indice
        for indice, chunk in enumerate(chunks, start=1)
        if _es_citable(chunk)
    }

    def _registrar_indices(
        indices: set[int], descripcion: str
    ) -> None:
        """Registra citas válidas y rechaza las que apuntan a chunks no citables."""
        if not indices:
            return
        validos = indices & citables
        no_citables = indices - citables
        if no_citables and not validos:
            errores.append(
                f"{descripcion} referencia un chunk no citable "
                "(nivel 5 o is_citable=false)."
            )
            return
        if no_citables:
            errores.append(f"{descripcion} coincide con chunks no citables.")
        citados.update(validos)

    # Marcadores [CHUNK:...], [DOC:...] y [REF:...].
    for coincidencia in MARKER_ID_RE.finditer(answer):
        tipo = coincidencia.group(1).upper()
        valor = coincidencia.group(2).strip()
        if not valor:
            errores.append(f"El marcador [{tipo}:] está vacío.")
            continue
        indices = {
            indice
            for indice, chunk in enumerate(chunks, start=1)
            if _coincide_chunk(valor, chunk, indice)
        }
        if not indices:
            errores.append(
                f"El marcador [{tipo}:{valor}] no existe en los chunks recuperados."
            )
            continue
        _registrar_indices(indices, f"El marcador [{tipo}:{valor}]")

    # Marcadores [Fuente N] (índice 1-based de los chunks recuperados).
    for numero_texto in FUENTE_MARKER_RE.findall(answer):
        numero = int(numero_texto)
        if 1 <= numero <= len(chunks):
            _registrar_indices({numero}, f"El marcador [Fuente {numero}]")
        else:
            errores.append(f"El marcador [Fuente {numero}] no existe en el contexto.")

    # Marcadores [F#] (índice 1-based o identificador de chunk).
    for marcador in MARCADOR_RE.findall(answer):
        numero = int(marcador[1:])
        if 1 <= numero <= len(chunks):
            _registrar_indices({numero}, f"El marcador [{marcador}]")
            continue
        coincidencias = {
            indice
            for indice, chunk in enumerate(chunks, start=1)
            if _coincide_chunk(marcador, chunk, indice)
        }
        if coincidencias:
            _registrar_indices(coincidencias, f"El marcador [{marcador}]")
        else:
            errores.append(f"El marcador [{marcador}] no existe en el contexto.")

    # IDs citados extraídos por el generador.
    for posicion, valor in enumerate(cited_ids, start=1):
        if not isinstance(valor, str) or not valor.strip():
            errores.append(
                f"cited_chunk_ids contiene un identificador vacío en la posición {posicion}."
            )
            continue
        valor_limpio = valor.strip()
        coincidencias = {
            indice
            for indice, chunk in enumerate(chunks, start=1)
            if _coincide_chunk(valor_limpio, chunk, indice)
        }
        if not coincidencias:
            errores.append(
                f"cited_chunk_ids contiene un identificador inexistente: {valor_limpio}."
            )
            continue
        _registrar_indices(
            coincidencias,
            f"cited_chunk_ids contiene un identificador no citable: {valor_limpio}",
        )

    # Citas textuales entre comillas de 20 caracteres normalizados o más.
    contenidos_normalizados = [
        normalizar(chunk.content or "")
        for indice, chunk in enumerate(chunks, start=1)
        if indice in citables
    ]
    for cita in _citas_textuales(answer):
        normalizada = normalizar(cita)
        if len(normalizada) < LONGITUD_MINIMA_CITA:
            continue
        if not any(normalizada in contenido for contenido in contenidos_normalizados):
            errores.append(
                f"La cita textual «{cita}» no aparece en el contenido de los chunks recuperados."
            )

    # Referencias legales: todas las de la respuesta deben existir en chunks citables.
    referencias_por_chunk: list[tuple[int, set[tuple[str, str]]]] = []
    permitidas: set[tuple[str, str]] = set()
    for indice, chunk in enumerate(chunks, start=1):
        if indice not in citables:
            continue
        referencias_chunk = referencias_legales(_texto_contexto_chunk(chunk))
        referencias_por_chunk.append((indice, referencias_chunk))
        permitidas.update(referencias_chunk)
    refs_respuesta = referencias_legales(answer)
    inventadas = sorted(refs_respuesta - permitidas)
    if inventadas:
        errores.append(
            "Referencias legales ausentes de los chunks recuperados: "
            + ", ".join(f"{tipo} {numero}" for tipo, numero in inventadas)
            + "."
        )
    for indice, referencias_chunk in referencias_por_chunk:
        if refs_respuesta & referencias_chunk:
            citados.add(indice)

    # Sin evidencia declarada debe haber al menos una cita válida.
    if not insufficient_evidence and not citados:
        errores.append(
            "Una respuesta con insufficient_evidence=false necesita al menos una cita "
            "válida (marcador o referencia)."
        )

    # Conflicto: se requieren al menos dos fuentes o niveles distintos citados.
    if has_conflict or bool(conflictos):
        fuentes = {chunks[indice - 1].document_id for indice in citados}
        niveles = {chunks[indice - 1].hierarchy_level for indice in citados}
        if len(fuentes) < 2 and len(niveles) < 2:
            errores.append(
                "Un conflicto requiere citas de al menos dos fuentes o niveles distintos."
            )

    return errores
