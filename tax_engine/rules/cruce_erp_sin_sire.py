"""R-19 CRUCE_ERP_SIN_SIRE: compra presente en ERP y ausente en SIRE RCE.

Portado desde la logica de PROYECTO_IA/backend/app/engine/rules/cruce_erp_sin_sire.py,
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


class CruceErpSinSireRule(BaseTaxRule):
    """Emite finding ambar por cada clave de ERP que no existe en SIRE RCE."""

    definition = get_rule_definition("R-19")

    def evaluate(self, context: dict) -> list[RuleFinding]:
        purchases = get_purchases(context)
        erp = _first_by_key([record for record in purchases if record.source_layer == "erp"])
        sire = _first_by_key([record for record in purchases if record.source_layer == "sire_rce"])

        findings: list[RuleFinding] = []
        for key_4, record in sorted(erp.items()):
            if key_4 in sire:
                continue
            description = (
                f"Comprobante de compras presente en ERP (Contanet) y ausente en SIRE RCE: {key_4}."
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


CruceErpSinSire = CruceErpSinSireRule
CruceERPSinSIRE = CruceErpSinSireRule
register_rule(CruceErpSinSireRule)
