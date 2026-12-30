from ai_model_core.config import GenerationRequest, GenerationResult
from backend.services import rag_service as rag_module
from backend.services.rag_service import (
    ABSTENTION_ANSWER,
    ConsultationRequest,
    RagConsultationService,
)
from data_pipeline.schemas import NormativeChunk, SourceHierarchyLevel


def _chunk(
    chunk_id: str = "CH-1",
    document_id: str = "DOC-1",
    article_ref: str = "Art. 18",
    norm_number: str = "TUO Ley del IGV",
    hierarchy_level: SourceHierarchyLevel = SourceHierarchyLevel.NORMA_VIGENTE,
    is_citable: bool = True,
) -> NormativeChunk:
    return NormativeChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        chunk_index=0,
        article_ref=article_ref,
        content="El Impuesto General a las Ventas grava las ventas con una tasa del 18%.",
        source_name="sunat",
        source_url="https://www.sunat.gob.pe/legislacion/igv",
        norm_number=norm_number,
        hierarchy_level=hierarchy_level,
        is_citable=is_citable,
    )


class _FakeSupabase:
    def __init__(self) -> None:
        self.inserted: list[tuple[str, dict]] = []

    def select(self, table: str, params: dict | None = None) -> list[dict]:
        return []

    def insert(self, table: str, payload: dict) -> list[dict]:
        self.inserted.append((table, payload))
        return [payload]

    def update(self, table: str, match_params: dict, payload: dict) -> list[dict]:
        return [payload]


class _FakeGenerator:
    def __init__(self, result: GenerationResult | None = None) -> None:
        self.result = result
        self.requests: list[GenerationRequest] = []

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.requests.append(request)
        if self.result is None:
            raise AssertionError("El generador no debía ser llamado")
        return self.result


def test_normaliza_antes_de_recuperar_y_generar(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    monkeypatch.setenv("ENABLE_LIVE_WEB_FALLBACK", "false")
    chunk = _chunk()
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text="La tasa del IGV es 18% según el Art. 18 de la Ley del IGV [Fuente 1].",
            cited_chunk_ids=["CH-1"],
            has_conflict=False,
            insufficient_evidence=False,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    retrieved_questions: list[str] = []

    def fake_retrieve(question: str, top_k: int) -> list[NormativeChunk]:
        retrieved_questions.append(question)
        return [chunk]

    monkeypatch.setattr(service, "_retrieve_ranked_chunks", fake_retrieve)

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert retrieved_questions == ["dame la ley del igv"]
    assert len(generator.requests) == 1
    assert generator.requests[0].prompt == "dame la ley del igv"
    assert response.insufficient_evidence is False
    assert response.answer.startswith("La tasa del IGV es 18%")
    assert response.retrieved_chunks == [chunk]
    assert client.inserted[0][1]["question"] == "dame la lwy del igv"


def test_requiere_confirmacion_no_recupera_ni_llama_generador(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    client = _FakeSupabase()
    generator = _FakeGenerator(result=None)
    service = RagConsultationService(supabase_client=client, generator=generator)

    def no_retrieve(*_args, **_kwargs):
        raise AssertionError("No debe recuperar con baja confianza")

    monkeypatch.setattr(service, "_retrieve_ranked_chunks", no_retrieve)

    response = service.answer_question(ConsultationRequest(question="declarasion jurada"))

    assert response.insufficient_evidence is True
    assert response.retrieved_chunks == []
    assert response.conflicts == []
    assert "¿Quisiste decir" in response.answer
    assert "declaración jurada" in response.answer
    assert generator.requests == []
    table, payload = client.inserted[0]
    assert table == "dataset_entrenamiento"
    assert payload["question"] == "declarasion jurada"
    assert payload["model_response"] == response.answer
    assert payload["retrieved_chunk_ids"] == []
    assert payload["status"] == "pending"


def test_consulta_no_entendida_no_llama_generador(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    client = _FakeSupabase()
    generator = _FakeGenerator(result=None)
    service = RagConsultationService(supabase_client=client, generator=generator)

    response = service.answer_question(ConsultationRequest(question="stribytps"))

    assert response.insufficient_evidence is True
    assert response.retrieved_chunks == []
    assert "no se entendió" in response.answer
    assert "stribytps" in response.answer
    assert generator.requests == []


def test_respuesta_con_citas_invalidas_abstiene(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    chunk = _chunk()
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text="La tasa del IGV es 18% según la Ley 99999 [Fuente 9].",
            cited_chunk_ids=["CH-INEXISTENTE"],
            has_conflict=False,
            insufficient_evidence=False,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    monkeypatch.setattr(service, "_retrieve_ranked_chunks", lambda question, top_k: [chunk])

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert response.insufficient_evidence is True
    assert response.answer == ABSTENTION_ANSWER
    assert client.inserted[0][1]["model_response"] == ABSTENTION_ANSWER


def test_ruta_directa_de_portal_usa_texto_normalizado_sin_generador(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    client = _FakeSupabase()
    generator = _FakeGenerator(result=None)
    service = RagConsultationService(supabase_client=client, generator=generator)

    response = service.answer_question(ConsultationRequest(question="dame el lonk de sunat"))

    assert response.insufficient_evidence is False
    assert "https://www.sunat.gob.pe/" in response.answer
    assert generator.requests == []
    assert client.inserted[0][1]["model_response"] == response.answer


def test_ruta_directa_de_tipo_de_cambio_no_pasa_por_generador(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    client = _FakeSupabase()
    generator = _FakeGenerator(result=None)
    service = RagConsultationService(supabase_client=client, generator=generator)

    response = service.answer_question(
        ConsultationRequest(question="¿Cuál es el tipo de cambio del euro hoy?")
    )

    assert response.insufficient_evidence is False
    assert "sbs.gob.pe" in response.answer
    assert generator.requests == []


def test_contexto_y_fuentes_devueltas_se_limitan_a_dos_y_coinciden(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    monkeypatch.setenv("ENABLE_LIVE_WEB_FALLBACK", "false")
    chunks = [
        _chunk(),
        _chunk(chunk_id="CH-2", document_id="DOC-2", article_ref="Art. 19"),
        _chunk(chunk_id="CH-3", document_id="DOC-3", article_ref="Art. 20"),
    ]
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text="La tasa del IGV es 18% según el Art. 18 de la Ley del IGV [Fuente 1].",
            cited_chunk_ids=["CH-1"],
            has_conflict=False,
            insufficient_evidence=False,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    monkeypatch.setattr(
        service, "_retrieve_ranked_chunks", lambda question, top_k: chunks
    )

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert len(generator.requests[0].context_chunks) == 2
    assert generator.requests[0].context_chunks[0].startswith("[Fuente 1]")
    assert generator.requests[0].context_chunks[1].startswith("[Fuente 2]")
    assert [chunk.chunk_id for chunk in response.retrieved_chunks] == ["CH-1", "CH-2"]
    assert response.insufficient_evidence is False
    assert response.answer == "La tasa del IGV es 18% según el Art. 18 de la Ley del IGV."


def test_recorta_a_dos_los_chunks_devueltos_por_el_fake(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    monkeypatch.setenv("ENABLE_LIVE_WEB_FALLBACK", "false")
    chunks = [
        _chunk(chunk_id="CH-1", document_id="DOC-1", article_ref="Art. 18"),
        _chunk(chunk_id="CH-2", document_id="DOC-2", article_ref="Art. 19"),
        _chunk(chunk_id="CH-3", document_id="DOC-3", article_ref="Art. 20"),
    ]
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text="La tasa del IGV es 18% según el Art. 18 [Fuente 1].",
            cited_chunk_ids=["CH-1"],
            has_conflict=False,
            insufficient_evidence=False,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    monkeypatch.setattr(
        service, "_retrieve_ranked_chunks", lambda question, top_k: chunks
    )

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert len(response.retrieved_chunks) == 2
    assert [chunk.chunk_id for chunk in response.retrieved_chunks] == ["CH-1", "CH-2"]


def test_cita_a_fuente_fuera_del_contexto_devuelto_abstiene(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    monkeypatch.setenv("ENABLE_LIVE_WEB_FALLBACK", "false")
    chunks = [
        _chunk(),
        _chunk(chunk_id="CH-2", document_id="DOC-2", article_ref="Art. 19"),
        _chunk(chunk_id="CH-3", document_id="DOC-3", article_ref="Art. 20"),
    ]
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text="La tasa del IGV es 18% según el Art. 18 [Fuente 3].",
            cited_chunk_ids=["CH-3"],
            has_conflict=False,
            insufficient_evidence=False,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    monkeypatch.setattr(
        service, "_retrieve_ranked_chunks", lambda question, top_k: chunks
    )

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert response.insufficient_evidence is True
    assert response.answer == ABSTENTION_ANSWER
    assert [chunk.chunk_id for chunk in response.retrieved_chunks] == ["CH-1", "CH-2"]


def test_marcadores_de_cita_se_retiran_del_texto_visible(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    monkeypatch.setenv("ENABLE_LIVE_WEB_FALLBACK", "false")
    chunk = _chunk()
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text=(
                "La tasa del IGV es 18% [CHUNK:CH-1] según el Art. 18 [Fuente 1] [F1].\n"
                "Base legal citada: Art. 18 [CHUNK:CH-1]"
            ),
            cited_chunk_ids=["CH-1"],
            has_conflict=False,
            insufficient_evidence=False,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    monkeypatch.setattr(service, "_retrieve_ranked_chunks", lambda question, top_k: [chunk])

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert response.insufficient_evidence is False
    assert response.answer == "La tasa del IGV es 18% según el Art. 18."
    assert "Base legal citada" not in response.answer
    assert "[CHUNK" not in response.answer
    assert "[Fuente" not in response.answer
    assert "[F1]" not in response.answer
    assert [chunk.chunk_id for chunk in response.retrieved_chunks] == ["CH-1"]


def test_respuesta_insuficiente_con_cita_inventada_se_reemplaza_por_abstencion(
    monkeypatch,
) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    monkeypatch.setenv("ENABLE_LIVE_WEB_FALLBACK", "false")
    chunk = _chunk()
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text="No hay información suficiente según la Ley N° 99999 [Fuente 1].",
            cited_chunk_ids=["CH-1"],
            has_conflict=False,
            insufficient_evidence=True,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    monkeypatch.setattr(service, "_retrieve_ranked_chunks", lambda question, top_k: [chunk])

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert response.insufficient_evidence is True
    assert response.answer == ABSTENTION_ANSWER
    assert client.inserted[0][1]["model_response"] == ABSTENTION_ANSWER


def test_chunk_no_citable_se_excluye_de_contexto_y_fuentes(monkeypatch) -> None:
    monkeypatch.setattr(rag_module, "_RESPONSE_CACHE", {})
    monkeypatch.setenv("ENABLE_LIVE_WEB_FALLBACK", "false")
    citable = _chunk()
    no_citable = _chunk(
        chunk_id="CH-2",
        document_id="DOC-2",
        hierarchy_level=SourceHierarchyLevel.SENAL_ESPECIALISTA_NO_CITABLE,
        is_citable=False,
    )
    client = _FakeSupabase()
    generator = _FakeGenerator(
        GenerationResult(
            text="La tasa del IGV es 18% según el Art. 18 [Fuente 1].",
            cited_chunk_ids=["CH-1"],
            has_conflict=False,
            insufficient_evidence=False,
            adapter_version="v0.1",
        )
    )
    service = RagConsultationService(supabase_client=client, generator=generator)
    monkeypatch.setattr(
        service, "_retrieve_ranked_chunks", lambda question, top_k: [citable, no_citable]
    )

    response = service.answer_question(ConsultationRequest(question="dame la lwy del igv"))

    assert len(generator.requests[0].context_chunks) == 1
    assert [chunk.chunk_id for chunk in response.retrieved_chunks] == ["CH-1"]
    assert response.insufficient_evidence is False
