"""Utilidades puras compartidas por las reglas SIRE vs Contanet.

Sin acceso a BD, red, Redis ni colas. Los montos se manejan siempre con Decimal.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from tax_engine.canonical.schemas import AlertSeverity, CanonicalPurchaseRecord
from tax_engine.rules.base import RuleDefinition, RuleFinding

DEFAULT_TOLERANCE = Decimal("0.01")
_ZERO = Decimal("0.00")
_DECIMAL_RE = re.compile(r"\d+(?:[.,]\d+)?")
_PURCHASE_WORKING_PAPER = "PT-02"


def normalize_component(value: object) -> str:
    """Normaliza un componente textual de clave (trim + mayusculas)."""
    return str(value or "").strip().upper()


def purchase_key_4(record: CanonicalPurchaseRecord) -> str:
    """Clave 4 derivada: supplier_ruc|doc_type|series|number (normalizada)."""
    return "|".join(
        (
            normalize_component(record.supplier_ruc),
            normalize_component(record.doc_type),
            normalize_component(record.series),
            normalize_component(record.number),
        )
    )


def purchase_key_6(record: CanonicalPurchaseRecord) -> str:
    """Clave 6 derivada: key_4|issue_date|total_amount (2 decimales)."""
    issue_date = record.issue_date.isoformat() if hasattr(record.issue_date, "isoformat") else str(record.issue_date)
    return f"{purchase_key_4(record)}|{issue_date}|{to_decimal(record.total_amount):.2f}"


def to_decimal(value: object) -> Decimal:
    """Convierte un valor monetario a Decimal sin pasar por aritmetica float."""
    if value is None or value == "":
        return _ZERO
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return _ZERO


def get_purchases(context: dict | None) -> list[CanonicalPurchaseRecord]:
    """Extrae `context['purchases']` como lista de CanonicalPurchaseRecord."""
    if not isinstance(context, dict):
        return []
    raw = context.get("purchases") or []
    records: list[CanonicalPurchaseRecord] = []
    for item in raw:
        if isinstance(item, CanonicalPurchaseRecord):
            records.append(item)
        elif isinstance(item, dict):
            records.append(CanonicalPurchaseRecord.model_validate(item))
    return records


def tolerance_from_context(
    context: dict | None,
    definition: RuleDefinition,
    default: Decimal = DEFAULT_TOLERANCE,
) -> Decimal:
    """Tolerancia opcional del contexto o extraida de threshold_criteria; default 0.01."""
    if isinstance(context, dict):
        for key in ("tolerance", "tolerancia", "rounding_tolerance"):
            raw = context.get(key)
            if raw is not None and raw != "":
                return abs(to_decimal(raw))
    match = _DECIMAL_RE.search(definition.threshold_criteria or "")
    if match:
        return abs(to_decimal(match.group(0).replace(",", ".")))
    return default


def build_finding(
    definition: RuleDefinition,
    *,
    severity: AlertSeverity,
    description: str,
    amount_pen: Decimal | None,
    counterparty_ruc: str | None,
    doc_key_4: str,
) -> RuleFinding:
    """Construye un RuleFinding con el contrato de TaxConFe y PT-02."""
    return RuleFinding(
        rule_id=definition.rule_id,
        rule_version=definition.version,
        typology=definition.typology,
        severity=severity,
        description=description,
        amount_pen=amount_pen,
        working_paper_ref=_PURCHASE_WORKING_PAPER,
        counterparty_ruc=counterparty_ruc,
        doc_key_4=doc_key_4,
    )
