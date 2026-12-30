import ast
from datetime import date
from decimal import Decimal
from pathlib import Path

from tax_engine.canonical.schemas import AlertSeverity, CanonicalPurchaseRecord
from tax_engine.rules import (
    ALL_RULE_CATALOG,
    INITIAL_RULE_CATALOG,
    RULE_REGISTRY,
    SIRE_CONTANET_RULES_CATALOG,
    all_registered_rules,
    get_rule,
)
from tax_engine.rules.comp_duplicado import CompDuplicadoRule
from tax_engine.rules.cruce_erp_sin_sire import CruceErpSinSireRule
from tax_engine.rules.cruce_importe_diferente import CruceImporteDiferenteRule
from tax_engine.rules.cruce_sire_sin_erp import CruceSireSinErpRule
from tax_engine.rules.igv_inconsistente import IgvInconsistenteRule
from tax_engine.rules.ruc_invalido import RucInvalidoRule
from tax_engine.ruc import digito_verificador_ruc, ruc_valido

VALID_RUC = "20100000009"  # 2010000000 + DV 9 (modulo 11)
INVALID_RUC = "20100000001"  # DV incorrecto


def make_purchase(
    *,
    source_layer: str = "erp",
    supplier_ruc: str = VALID_RUC,
    doc_type: str = "01",
    series: str = "F001",
    number: str = "00000001",
    issue_date: date = date(2026, 9, 15),
    taxable_base: Decimal = Decimal("100.00"),
    igv_amount: Decimal = Decimal("18.00"),
    non_taxable_base: Decimal = Decimal("0.00"),
    total_amount: Decimal = Decimal("118.00"),
) -> CanonicalPurchaseRecord:
    return CanonicalPurchaseRecord(
        tenant_id="tenant-demo",
        company_ruc="20100000009",
        period="2026-09",
        source_layer=source_layer,
        supplier_ruc=supplier_ruc,
        supplier_name="Proveedor SAC",
        doc_type=doc_type,
        series=series,
        number=number,
        issue_date=issue_date,
        annotation_period="2026-09",
        taxable_base=taxable_base,
        igv_amount=igv_amount,
        non_taxable_base=non_taxable_base,
        total_amount=total_amount,
    )


def test_ruc_helper_modulo_11() -> None:
    assert digito_verificador_ruc("2010000000") == "9"
    assert ruc_valido(VALID_RUC) is True
    assert ruc_valido(INVALID_RUC) is False
    assert ruc_valido("123") is False


def test_ruc_invalido_rule() -> None:
    rule = RucInvalidoRule()
    assert rule.evaluate({"purchases": [make_purchase(supplier_ruc=VALID_RUC)]}) == []

    findings = rule.evaluate({"purchases": [make_purchase(supplier_ruc=INVALID_RUC)]})
    assert len(findings) == 1
    finding = findings[0]
    assert finding.rule_id == "R-15"
    assert finding.rule_version == "1.0"
    assert finding.severity == AlertSeverity.ROJO
    assert finding.counterparty_ruc == INVALID_RUC
    assert finding.doc_key_4 == f"{INVALID_RUC}|01|F001|00000001"
    assert finding.working_paper_ref == "PT-02"
    assert "RUC" in finding.description and "invalido" in finding.description.lower()
    assert finding.amount_pen == Decimal("118.00")


def test_comp_duplicado_mismo_origen_y_no_entre_fuentes() -> None:
    rule = CompDuplicadoRule()
    dup_erp = [
        make_purchase(source_layer="erp", number="00000001"),
        make_purchase(source_layer="erp", number="00000001"),
    ]
    findings = rule.evaluate({"purchases": dup_erp})
    assert len(findings) == 1
    assert findings[0].rule_id == "R-16"
    assert findings[0].severity == AlertSeverity.ROJO
    assert findings[0].doc_key_4 == f"{VALID_RUC}|01|F001|00000001"
    assert findings[0].working_paper_ref == "PT-02"

    same_key_other_source = [
        make_purchase(source_layer="erp", number="00000001"),
        make_purchase(source_layer="sire_rce", number="00000001"),
    ]
    assert rule.evaluate({"purchases": same_key_other_source}) == []

    dup_sire = [
        make_purchase(source_layer="sire_rce", number="00000001"),
        make_purchase(source_layer="sire_rce", number="00000001"),
    ]
    assert len(rule.evaluate({"purchases": dup_sire})) == 1


def test_cruce_importe_diferente_tolerancia() -> None:
    rule = CruceImporteDiferenteRule()
    base = make_purchase(source_layer="erp", total_amount=Decimal("118.00"))

    # Diferencia de 0.01: no supera la tolerancia por defecto (> 0.01).
    sire_ok = make_purchase(source_layer="sire_rce", total_amount=Decimal("118.01"))
    assert rule.evaluate({"purchases": [base, sire_ok]}) == []

    # Diferencia > 0.01 en total: finding rojo con la mayor diferencia.
    sire_diff = make_purchase(source_layer="sire_rce", total_amount=Decimal("118.02"))
    findings = rule.evaluate({"purchases": [base, sire_diff]})
    assert len(findings) == 1
    finding = findings[0]
    assert finding.rule_id == "R-17"
    assert finding.severity == AlertSeverity.ROJO
    assert finding.amount_pen == Decimal("0.02")
    assert finding.doc_key_4 == f"{VALID_RUC}|01|F001|00000001"
    assert finding.counterparty_ruc == VALID_RUC

    # Diferencia en IGV y base: amount_pen es la mayor diferencia.
    sire_igv = make_purchase(
        source_layer="sire_rce",
        taxable_base=Decimal("100.00"),
        igv_amount=Decimal("18.50"),
        total_amount=Decimal("118.50"),
    )
    findings = rule.evaluate({"purchases": [base, sire_igv]})
    assert len(findings) == 1
    assert findings[0].amount_pen == Decimal("0.50")

    # Tolerancia opcional en contexto.
    assert rule.evaluate({"purchases": [base, sire_diff], "tolerance": Decimal("0.05")}) == []


def test_cruce_sire_sin_erp_y_erp_sin_sire() -> None:
    key_only_sire = make_purchase(source_layer="sire_rce", number="00000010")
    key_only_erp = make_purchase(source_layer="erp", number="00000020")
    key_common_erp = make_purchase(source_layer="erp", number="00000030")
    key_common_sire = make_purchase(source_layer="sire_rce", number="00000030")
    purchases = [key_only_sire, key_only_erp, key_common_erp, key_common_sire]

    sire_sin_erp = CruceSireSinErpRule().evaluate({"purchases": purchases})
    assert len(sire_sin_erp) == 1
    assert sire_sin_erp[0].rule_id == "R-18"
    assert sire_sin_erp[0].severity == AlertSeverity.AMBAR
    assert sire_sin_erp[0].doc_key_4 == f"{VALID_RUC}|01|F001|00000010"
    assert sire_sin_erp[0].working_paper_ref == "PT-02"

    erp_sin_sire = CruceErpSinSireRule().evaluate({"purchases": purchases})
    assert len(erp_sin_sire) == 1
    assert erp_sin_sire[0].rule_id == "R-19"
    assert erp_sin_sire[0].severity == AlertSeverity.AMBAR
    assert erp_sin_sire[0].doc_key_4 == f"{VALID_RUC}|01|F001|00000020"

    # Claves comunes no generan findings.
    common_only = [key_common_erp, key_common_sire]
    assert CruceSireSinErpRule().evaluate({"purchases": common_only}) == []
    assert CruceErpSinSireRule().evaluate({"purchases": common_only}) == []


def test_igv_inconsistente_adaptado() -> None:
    rule = IgvInconsistenteRule()

    # Registro coherente: 100 + 18 + 0 = 118.
    assert rule.evaluate({"purchases": [make_purchase()]}) == []

    # IGV negativo.
    neg = make_purchase(
        taxable_base=Decimal("100.00"),
        igv_amount=Decimal("-1.00"),
        total_amount=Decimal("99.00"),
    )
    findings = rule.evaluate({"purchases": [neg]})
    assert len(findings) == 1
    assert findings[0].rule_id == "R-20"
    assert findings[0].severity == AlertSeverity.AMBAR
    assert findings[0].working_paper_ref == "PT-02"
    assert "IGV negativo" in findings[0].description

    # Suma base + IGV + no gravada distinta del total.
    bad_sum = make_purchase(total_amount=Decimal("120.00"))
    findings = rule.evaluate({"purchases": [bad_sum]})
    assert len(findings) == 1
    assert findings[0].severity == AlertSeverity.AMBAR
    assert findings[0].amount_pen == Decimal("2.00")

    # IGV mayor que el total.
    igv_gt_total = make_purchase(
        taxable_base=Decimal("0.00"),
        igv_amount=Decimal("20.00"),
        total_amount=Decimal("15.00"),
    )
    findings = rule.evaluate({"purchases": [igv_gt_total]})
    assert len(findings) == 1
    assert "mayor que el total" in findings[0].description

    # Diferencia exacta igual a tolerancia (0.01) no genera finding.
    boundary = make_purchase(total_amount=Decimal("118.01"))
    assert rule.evaluate({"purchases": [boundary]}) == []

    # Base no gravada se incluye en la suma.
    non_taxable_ok = make_purchase(
        taxable_base=Decimal("100.00"),
        igv_amount=Decimal("18.00"),
        non_taxable_base=Decimal("10.00"),
        total_amount=Decimal("128.00"),
    )
    assert rule.evaluate({"purchases": [non_taxable_ok]}) == []


def test_catalogo_y_registro_sin_romper_r01_r14() -> None:
    initial_ids = [rule.rule_id for rule in INITIAL_RULE_CATALOG]
    assert initial_ids == [f"R-{i:02d}" for i in range(1, 15)]

    new_ids = [rule.rule_id for rule in SIRE_CONTANET_RULES_CATALOG]
    assert new_ids == ["R-15", "R-16", "R-17", "R-18", "R-19", "R-20"]
    assert [rule.rule_id for rule in ALL_RULE_CATALOG] == [
        f"R-{i:02d}" for i in range(1, 21)
    ]

    assert sorted(RULE_REGISTRY) == ["R-15", "R-16", "R-17", "R-18", "R-19", "R-20"]
    assert len(all_registered_rules()) == 6
    for rule_id in sorted(RULE_REGISTRY):
        rule = get_rule(rule_id)
        assert rule.definition.rule_id == rule_id
        assert rule.definition.active is True
        assert rule.definition.working_papers == ["PT-02"]
        assert rule.evaluate({"purchases": []}) == []


def test_reglas_no_importan_redis_ni_workers() -> None:
    rules_dir = Path(__file__).resolve().parents[2] / "tax_engine" / "rules"
    modules = [
        rules_dir / "ruc_invalido.py",
        rules_dir / "comp_duplicado.py",
        rules_dir / "cruce_importe_diferente.py",
        rules_dir / "cruce_sire_sin_erp.py",
        rules_dir / "cruce_erp_sin_sire.py",
        rules_dir / "igv_inconsistente.py",
        rules_dir / "common.py",
        rules_dir / "registry.py",
        rules_dir.parent / "ruc.py",
    ]
    forbidden_roots = {"redis", "arq", "rq", "celery", "kombu", "workers", "queue"}
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        for name in imported:
            parts = name.lower().split(".")
            assert not any(
                part in forbidden_roots or "worker" in part or "redis" in part
                for part in parts
            ), f"{path.name} importa {name}"
