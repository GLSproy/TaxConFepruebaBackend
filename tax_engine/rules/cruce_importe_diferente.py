"""R-17 CRUCE_IMPORTE_DIFERENTE: diferencias de base, IGV o total ERP vs SIRE RCE.

Portado desde la logica de PROYECTO_IA/backend/app/engine/rules/cruce_importe_diferente.py,
adaptado al contrato RuleDefinition/RuleFinding/BaseTaxRule de TaxConFe.
Empareja por key_4 (supplier_ruc|doc_type|series|number) y usa Decimal.
"""

from __future__ import annotations

from tax_engine.canonical.schemas import AlertSeverity, CanonicalPurchaseRecord
from tax_engine.rules.base import BaseTaxRule, RuleFinding
from tax_engine.rules.catalog import get_rule_definition
from tax_engine.rules.common import (
    build_finding,
    get_purchases,
    purchase_key_4,
    to_decimal,
    tolerance_from_context,
)
from tax_engine.rules.registry import register_rule

_COMPARED_FIELDS = ("taxable_base", "igv_amount", "total_amount")


def _first_by_key(records: list[CanonicalPurchaseRecord]) -> dict[str, CanonicalPurchaseRecord]:
    grouped: dict[str, CanonicalPurchaseRecord] = {}
    for record in records:
        grouped.setdefault(purchase_key_4(record), record)
    return grouped


class CruceImporteDiferenteRule(BaseTaxRule):
    """Emite finding rojo si base, IGV o total difieren mas alla de la tolerancia."""

    definition = get_rule_definition("R-17")

    def evaluate(self, context: dict) -> list[RuleFinding]:
        purchases = get_purchases(context)
        erp = _first_by_key([record for record in purchases if record.source_layer == "erp"])
        sire = _first_by_key([record for record in purchases if record.source_layer == "sire_rce"])
        tolerance = tolerance_from_context(context, self.definition)

        findings: list[RuleFinding] = []
        for key_4 in sorted(erp.keys() & sire.keys()):
            record_erp = erp[key_4]
            record_sire = sire[key_4]
            differences: dict[str, object] = {}
            for field_name in _COMPARED_FIELDS:
                value_erp = to_decimal(getattr(record_erp, field_name))
                value_sire = to_decimal(getattr(record_sire, field_name))
                absolute_diff = abs(value_erp - value_sire)
                if absolute_diff > tolerance:
                    differences[field_name] = (value_erp, value_sire, absolute_diff)
            if not differences:
                continue

            max_diff = max(item[2] for item in differences.values())
            detail = "; ".join(
                f"{field_name}: ERP={values[0]:.2f} vs SIRE={values[1]:.2f} (diferencia {values[2]:.2f})"
                for field_name, values in differences.items()
            )
            description = (
                f"Diferencia de importes entre ERP y SIRE RCE para la clave {key_4} "
                f"(tolerancia {tolerance}): {detail}."
            )
            findings.append(
                build_finding(
                    self.definition,
                    severity=AlertSeverity.ROJO,
                    description=description,
                    amount_pen=max_diff,
                    counterparty_ruc=record_erp.supplier_ruc or record_sire.supplier_ruc,
                    doc_key_4=key_4,
                )
            )
        return findings


CruceImporteDiferente = CruceImporteDiferenteRule
register_rule(CruceImporteDiferenteRule)
