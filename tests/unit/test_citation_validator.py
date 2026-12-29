import pytest

from backend.services.citation_validator import validar_respuesta
from data_pipeline.schemas import NormativeChunk, SourceHierarchyLevel


def _chunk(
    chunk_id: str = "CH-1",
    document_id: str = "DOC-1",
    norm_number: str = "TUO Ley del IGV",
    article_ref: str = "Art. 18",
    content: str = "El Impuesto General a las Ventas grava las ventas con una tasa del 18%.",
    hierarchy_level: SourceHierarchyLevel = SourceHierarchyLevel.NORMA_VIGENTE,
    source_url: str = "https://www.sunat.gob.pe/legislacion/igv",
    is_citable: bool = True,
) -> NormativeChunk:
    return NormativeChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        chunk_index=0,
        article_ref=article_ref,
        content=content,
        source_name="sunat",
        source_url=source_url,
        norm_number=norm_number,
        hierarchy_level=hierarchy_level,
        is_citable=is_citable,
    )


def test_referencia_legal_presente_en_chunk_es_valida() -> None:
    chunk = _chunk()
    errores = validar_respuesta(
        "La tasa del IGV es 18% según el Art. 18 del TUO Ley del IGV [Fuente 1].",
        [chunk],
        ["CH-1"],
    )
    assert errores == []


def test_referencia_legal_inventada_es_invalida() -> None:
    chunk = _chunk()
    errores = validar_respuesta(
        "La tasa del IGV es 18% según la Ley 99999 [Fuente 1].",
        [chunk],
        ["CH-1"],
    )
    assert any("Referencias legales ausentes" in e and "ley 99999" in e for e in errores)


def test_marcadores_validos_por_indice_chunk_id_documento_norma_y_referencia() -> None:
    chunk = _chunk()
    answer = (
        "Según el Art. 18 [CHUNK:1] [CHUNK:CH-1] [CHUNK:TUO Ley del IGV] "
        "[DOC:DOC-1] [REF:Art. 18] [Fuente 1] [F1], la tasa es 18%."
    )
    errores = validar_respuesta(answer, [chunk], ["CH-1"])
    assert errores == []


def test_marcadores_invalidos_son_reportados() -> None:
    chunk = _chunk()
    answer = "Texto [CHUNK:NO-EXISTE] [DOC:OTRO-DOC] [REF:Art. 99] [Fuente 9] [F9]."
    errores = validar_respuesta(answer, [chunk], [])

    assert any("CHUNK:NO-EXISTE" in e for e in errores)
    assert any("DOC:OTRO-DOC" in e for e in errores)
    assert any("REF:Art. 99" in e for e in errores)
    assert any("Fuente 9" in e for e in errores)
    assert any("F9" in e for e in errores)


def test_cited_chunk_ids_inexistentes_son_invalidos() -> None:
    chunk = _chunk()
    errores = validar_respuesta(
        "La tasa es 18% [Fuente 1].",
        [chunk],
        ["CH-1", "CH-INEXISTENTE"],
    )
    assert any("CH-INEXISTENTE" in e for e in errores)
    assert (
        validar_respuesta(
            "La tasa es 18% [Fuente 1].",
            [chunk],
            ["CH-1", "1", "DOC-1", "TUO Ley del IGV", "Art. 18"],
        )
        == []
    )


def test_cita_textual_corta_no_se_valida() -> None:
    chunk = _chunk()
    errores = validar_respuesta(
        'La norma dice "texto ajeno" y la tasa es 18% [Fuente 1].',
        [chunk],
        ["CH-1"],
    )
    assert errores == []


def test_cita_textual_larga_ausente_del_chunk_es_invalida() -> None:
    chunk = _chunk()
    cita = "esta frase no aparece en ningun extracto recuperado"
    errores = validar_respuesta(
        f'La norma dice "{cita}" y la tasa es 18% [Fuente 1].',
        [chunk],
        ["CH-1"],
    )
    assert any("cita textual" in e.lower() for e in errores)


def test_cita_textual_presente_en_chunk_es_valida() -> None:
    chunk = _chunk()
    cita = "EL IMPUESTO GENERAL A LAS VENTAS GRAVA LAS VENTAS"
    errores = validar_respuesta(
        f'La norma establece: "{cita}" [Fuente 1].',
        [chunk],
        ["CH-1"],
    )
    assert errores == []


def test_respuesta_sin_evidencia_declarada_requiere_cita() -> None:
    chunk = _chunk()
    errores = validar_respuesta("La tasa del IGV es 18%.", [chunk], [])
    assert any("al menos una cita" in e for e in errores)
    assert (
        validar_respuesta(
            "La tasa del IGV es 18%.",
            [chunk],
            [],
            insufficient_evidence=True,
        )
        == []
    )


def test_conflicto_requiere_dos_fuentes_o_niveles() -> None:
    chunk_a = _chunk(
        chunk_id="CH-A",
        document_id="DOC-A",
        norm_number="Ley 100",
        article_ref="Art. 1",
        hierarchy_level=SourceHierarchyLevel.NORMA_VIGENTE,
    )
    chunk_b = _chunk(
        chunk_id="CH-B",
        document_id="DOC-B",
        norm_number="RTF 200",
        article_ref="Art. 2",
        hierarchy_level=SourceHierarchyLevel.RTF_OBSERVANCIA_OBLIGATORIA,
    )
    answer_un_solo = "Según el Art. 1 la tasa es 18% [Fuente 1]."
    errores = validar_respuesta(
        answer_un_solo,
        [chunk_a, chunk_b],
        ["CH-A"],
        has_conflict=True,
    )
    assert any("dos fuentes" in e for e in errores)

    errores_conflicts = validar_respuesta(
        answer_un_solo,
        [chunk_a, chunk_b],
        ["CH-A"],
        conflicts=[{"topic": "tasa"}],
    )
    assert any("dos fuentes" in e for e in errores_conflicts)

    answer_dos = (
        "Según el Art. 1 y el Art. 2 hay posturas distintas "
        "[Fuente 1] [Fuente 2]."
    )
    assert (
        validar_respuesta(
            answer_dos,
            [chunk_a, chunk_b],
            ["CH-A", "CH-B"],
            has_conflict=True,
        )
        == []
    )
    assert (
        validar_respuesta(
            answer_dos,
            [chunk_a, chunk_b],
            ["CH-A", "CH-B"],
            conflicts=[{"topic": "tasa"}],
        )
        == []
    )


def test_conflicto_con_citas_de_la_misma_fuente_y_nivel_es_invalido() -> None:
    chunk_a = _chunk(chunk_id="CH-A", document_id="DOC-A", norm_number="Ley 100", article_ref="Art. 1")
    chunk_b = _chunk(chunk_id="CH-B", document_id="DOC-A", norm_number="Ley 100", article_ref="Art. 2")
    answer = "Según el Art. 1 y el Art. 2 hay posturas distintas [Fuente 1] [Fuente 2]."

    errores = validar_respuesta(
        answer,
        [chunk_a, chunk_b],
        ["CH-A", "CH-B"],
        has_conflict=True,
    )

    assert any("dos fuentes" in e for e in errores)


@pytest.mark.parametrize("mencion", ["Ley N° 99999", "Ley Nº 99999", "Ley N.° 99999", "Ley Nro. 99999"])
def test_referencia_legal_con_numero_inventada_es_invalida(mencion: str) -> None:
    chunk = _chunk()

    errores = validar_respuesta(
        f"La tasa del IGV es 18% según la {mencion} [Fuente 1].",
        [chunk],
        ["CH-1"],
    )

    assert any(
        "Referencias legales ausentes" in e and ("99999" in e)
        for e in errores
    )


def test_referencia_legal_con_numero_existente_en_chunk_es_valida() -> None:
    chunk = _chunk(norm_number="D.S. N° 055-99-EF")

    errores = validar_respuesta(
        "La tasa del IGV es 18% según el D.S. N° 055-99-EF [Fuente 1].",
        [chunk],
        ["CH-1"],
    )

    assert errores == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"is_citable": False},
        {"hierarchy_level": SourceHierarchyLevel.SENAL_ESPECIALISTA_NO_CITABLE},
    ],
)
def test_chunk_no_citable_nunca_puede_citarse(kwargs: dict) -> None:
    chunk = _chunk(**kwargs)

    errores_marcador = validar_respuesta(
        "La tasa es 18% [Fuente 1].",
        [chunk],
        [],
        insufficient_evidence=True,
    )
    errores_id = validar_respuesta(
        "La tasa es 18%.",
        [chunk],
        ["CH-1"],
        insufficient_evidence=True,
    )

    assert any("no citable" in e for e in errores_marcador)
    assert any("no citable" in e for e in errores_id)


def test_chunk_no_citable_no_aporta_referencias_legales_ni_citas_textuales() -> None:
    chunk = _chunk(
        content="La Ley 99999 regula la tasa del 18% de operaciones gravadas.",
        hierarchy_level=SourceHierarchyLevel.SENAL_ESPECIALISTA_NO_CITABLE,
        is_citable=False,
    )
    cita = "La Ley 99999 regula la tasa del 18%"

    errores = validar_respuesta(
        f'Según la Ley 99999, "{cita}" [Fuente 1].',
        [chunk],
        [],
        insufficient_evidence=True,
    )

    assert any("no citable" in e for e in errores)
    assert any("Referencias legales ausentes" in e and "99999" in e for e in errores)
    assert any("cita textual" in e.lower() for e in errores)


def test_cita_a_chunk_no_citable_se_rechaza_aunque_haya_otros_citables() -> None:
    citable = _chunk()
    no_citable = _chunk(
        chunk_id="CH-2",
        document_id="DOC-2",
        hierarchy_level=SourceHierarchyLevel.SENAL_ESPECIALISTA_NO_CITABLE,
        is_citable=False,
    )

    assert (
        validar_respuesta(
            "La tasa es 18% [Fuente 1].",
            [citable, no_citable],
            ["CH-1"],
        )
        == []
    )
    errores = validar_respuesta(
        "La tasa es 18% [Fuente 2].",
        [citable, no_citable],
        ["CH-2"],
        insufficient_evidence=True,
    )
    assert any("no citable" in e for e in errores)
