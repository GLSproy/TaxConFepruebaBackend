"""R-18 CRUCE_SIRE_SIN_ERP: compra presente en SIRE RCE y ausente en ERP.

Portado desde la logica de PROYECTO_IA/backend/app/engine/rules/cruce_sire_sin_erp.py,
adaptado al contrato RuleDefinition/RuleFinding/BaseTaxRule de TaxConFe.
"""

from __future__ import annotations

from tax_engine.canonical.schemas import AlertSeverity, CanonicalPurchaseRecord
from tax_engine.rules.base import BaseTaxRule, RuleFinding
from tax_engine.rules.catalog import get_rule_definition
from tax_engine.rules.common import build_finding, get_purchases, purchase_key_4, to_decimal
from tax_engine.rules.registry import register_rule


def _first_by_key(records: list[CanonicalPurchaseRecord]) -> dict[str, CanonicalPurchaseRecord]:
    grouped: dict[str, CanonicalPurchaseRecord] = {}
    for record in records:
        grouped.setdefault(purchase_key_4(record), record)
    return grouped


class CruceSireSinErpRule(BaseTaxRule):
    """Emite finding ambar por cada clave de SIRE RCE que no existe en ERP."""

    definition = get_rule_definition("R-18")

    def evaluate(self, context: dict) -> list[RuleFinding]:
        purchases = get_purchases(context)
        erp = _first_by_key([record for record in purchases if record.source_layer == "erp"])
        sire = _first_by_key([record for record in purchases if record.source_layer == "sire_rce"])

        findings: list[RuleFinding] = []
        for key_4, record in sorted(sire.items()):
            if key_4 in erp:
                continue
            description = (
                f"Comprobante de compras presente en SIRE RCE y ausente en ERP (Contanet): {key_4}."
            )
            findings.append(
                build_finding(
                    self.definition,
                    severity=AlertSeverity.AMBAR,
                    description=description,
                    amount_pen=to_decimal(record.total_amount),
                    counterparty_ruc=record.supplier_ruc,
                    doc_key_4=key_4,
                )
            )
        return findings


CruceSireSinErp = CruceSireSinErpRule
CruceSIREsinERP = CruceSireSinErpRule
register_rule(CruceSireSinErpRule)
