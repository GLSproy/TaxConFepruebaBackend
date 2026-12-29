"""Pruebas de la normalización determinista y acotada de consultas."""

import logging
from pathlib import Path

import pytest

from backend.core.config import get_settings
from backend.services.normalizer import (
    normalizar_consulta,
    recargar_diccionario,
    sinonimos_enlace,
)


@pytest.fixture
def usar_yaml_normalizacion(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()

    def _configurar(contenido: str | bytes | None) -> Path:
        ruta = tmp_path / "normalizacion.yaml"
        if isinstance(contenido, bytes):
            ruta.write_bytes(contenido)
        elif contenido is not None:
            ruta.write_text(contenido, encoding="utf-8")
        monkeypatch.setattr(settings, "normalizacion_yaml_path", ruta)
        recargar_diccionario()
        return ruta

    yield _configurar
    recargar_diccionario()


def test_minusculas_y_tildes_para_comparar_sin_marcar_cambio() -> None:
    resultado = normalizar_consulta("¿QUÉ ES EL IGV?")

    assert resultado.normalizado == "¿que es el igv?"
    assert resultado.texto == "¿QUÉ ES EL IGV?"
    assert resultado.cambio is False
    assert resultado.mostrar_entendimiento is False


def test_separa_palabra_pegada_con_vocabulario_frecuente() -> None:
    resultado = normalizar_consulta("CONESTE formulario se declara")

    assert resultado.texto == "con este formulario se declara"
    assert resultado.cambio is True
    assert resultado.confianza == "alta"
    assert resultado.requiere_confirmacion is False
    assert resultado.mostrar_entendimiento is True


def test_no_corrompe_palabras_normales_con_restos_cortos() -> None:
    """Caso real de producción: «detalles» no se parte en «de tal les»."""
    consulta = "y ya? no hay mas detalles de sunat?"
    resultado = normalizar_consulta(consulta)

    assert resultado.texto == consulta
    assert resultado.cambio is False
    assert resultado.requiere_confirmacion is False
    assert resultado.mostrar_entendimiento is False


@pytest.mark.parametrize(
    ("original", "esperado"),
    [
        ("dame la lwy", "dame la ley"),
        ("dame el lonk", "dame el link"),
        ("dame la delarscion", "dame la declaración"),
    ],
)
def test_diccionario_aprobado(original: str, esperado: str) -> None:
    resultado = normalizar_consulta(original)

    assert resultado.texto == esperado
    assert resultado.cambio is True
    assert resultado.mostrar_entendimiento is True
    assert resultado.requiere_confirmacion is False


def test_equivalencia_no_aprobada_no_se_aplica_y_pide_confirmacion() -> None:
    resultado = normalizar_consulta("declarasion jurada")

    assert resultado.texto == "declarasion jurada"
    assert resultado.cambio is False
    assert resultado.requiere_confirmacion is True
    assert resultado.confianza == "baja"
    assert resultado.sugerencia == "declaración jurada"
    assert resultado.mostrar_entendimiento is True
    assert "declarasion" in resultado.candidatas


def test_similitud_respeta_umbral_alto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "normalizacion_umbral_similitud", 1.0)

    resultado = normalizar_consulta("declarasion jurada")

    assert resultado.sugerencia is None
    assert resultado.requiere_confirmacion is False


def test_palabra_irreconocible_no_inventa_equivalencia() -> None:
    resultado = normalizar_consulta("stribytps")

    assert resultado.texto == "stribytps"
    assert resultado.sugerencia is None
    assert resultado.requiere_confirmacion is True
    assert resultado.confianza == "baja"
    assert resultado.no_reconocidas == ("stribytps",)
    assert resultado.candidatas == ("stribytps",)
    assert resultado.mostrar_entendimiento is False


def test_texto_sin_cambios_no_muestra_entendimiento_aunque_haya_desconocidas() -> None:
    resultado = normalizar_consulta("Dime los stribytps")

    assert resultado.texto == resultado.original
    assert resultado.cambio is False
    assert resultado.requiere_confirmacion is True
    assert resultado.sugerencia is None
    assert resultado.mostrar_entendimiento is False


def test_candidatas_se_registran_sin_el_texto_completo(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="backend.services.normalizer"):
        normalizar_consulta("consulta stribytps con RUC 20123456789")

    assert "stribytps" in caplog.text
    assert "20123456789" not in caplog.text
    assert "consulta stribytps con RUC" not in caplog.text


def test_sinonimos_de_enlace_sembrados() -> None:
    assert {"link", "enlace", "url", "hipervinculo", "pagina", "web"}.issubset(
        set(sinonimos_enlace())
    )


def test_yaml_de_normalizacion_resuelve_a_backend_data() -> None:
    ruta = get_settings().normalizacion_yaml_path

    assert ruta.exists()
    assert ruta.parts[-2:] == ("data", "normalizacion.yaml")


@pytest.mark.parametrize(
    "consulta",
    [
        "tipo de cambio",
        "dólar hoy",
        "¿Cuál es el tipo de cambio del dólar hoy?",
    ],
)
def test_consultas_frecuentes_de_tipo_de_cambio_no_piden_confirmacion(
    consulta: str,
) -> None:
    resultado = normalizar_consulta(consulta)

    assert resultado.requiere_confirmacion is False


def test_yaml_invalido_usa_fallback_sin_romper_normalizacion(
    usar_yaml_normalizacion,
) -> None:
    usar_yaml_normalizacion("reemplazos: [sin cerrar\n")

    resultado = normalizar_consulta("dame la lwy")

    assert resultado.texto == "dame la lwy"
    assert {"link", "enlace", "url", "hipervinculo", "pagina", "web"}.issubset(
        set(sinonimos_enlace())
    )


def test_yaml_ausente_usa_fallback(usar_yaml_normalizacion) -> None:
    usar_yaml_normalizacion(None)

    resultado = normalizar_consulta("coneste formulario")

    assert resultado.texto == "con este formulario"
    assert "link" in sinonimos_enlace()


@pytest.mark.parametrize(
    "contenido",
    [
        "",
        "- uno\n- dos\n",
        "solo texto\n",
        "reemplazos: []\nvocabulario_tributario: nope\nsinonimos_enlace: 5\n",
    ],
)
def test_yaml_vacio_o_no_dict_usa_fallback(
    usar_yaml_normalizacion,
    contenido: str,
) -> None:
    usar_yaml_normalizacion(contenido)

    resultado = normalizar_consulta("dame la lwy")

    assert resultado.texto == "dame la lwy"
    assert "link" in sinonimos_enlace()


def test_yaml_con_bytes_invalidos_usa_fallback(usar_yaml_normalizacion) -> None:
    usar_yaml_normalizacion(b"\xff\xfe\x00\x01")

    resultado = normalizar_consulta("dame la lwy")

    assert resultado.texto == "dame la lwy"
    assert resultado.requiere_confirmacion is False


def test_yaml_parcial_ignora_entradas_invalidas_y_deduplica(
    usar_yaml_normalizacion,
) -> None:
    usar_yaml_normalizacion(
        """
reemplazos:
  lwy: ley
  "": vacio
  123: numero
  roto: [no, texto]
sinonimos_enlace:
  - link
  - LINK
  - "   "
vocabulario_tributario:
  - Declaración
  - declaracion
  - "   "
  - 42
"""
    )

    assert normalizar_consulta("dame la lwy").texto == "dame la ley"
    assert sinonimos_enlace() == ("link",)
    resultado = normalizar_consulta("declarasion jurada")
    assert resultado.sugerencia == "declaración jurada"
    assert resultado.requiere_confirmacion is True
