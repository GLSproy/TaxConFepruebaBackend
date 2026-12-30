"""R-16 COMP_DUPLICADO: misma clave 4 repetida dentro de un mismo source_layer.

Portado desde la logica de PROYECTO_IA/backend/app/engine/rules/comp_duplicado.py,
adaptado al contrato RuleDefinition/RuleFinding/BaseTaxRule de TaxConFe.
No compara entre fuentes distintas (erp / sire_rce / xml_cdr).
"""

from __future__ import annotations

from tax_engine.canonical.schemas import AlertSeverity, CanonicalPurchaseRecord
from tax_engine.rules.base import BaseTaxRule, RuleFinding
from tax_engine.rules.catalog import get_rule_definition
from tax_engine.rules.common import build_finding, get_purchases, purchase_key_4, to_decimal
from tax_engine.rules.registry import register_rule


class CompDuplicadoRule(BaseTaxRule):
    """Emite finding rojo por grupo (source_layer, key_4) con dos o mas registros."""

    definition = get_rule_definition("R-16")

    def evaluate(self, context: dict) -> list[RuleFinding]:
        groups: dict[tuple[str, str], list[CanonicalPurchaseRecord]] = {}
        for record in get_purchases(context):
            source_layer = (record.source_layer or "").strip().lower()
            key_4 = purchase_key_4(record)
            groups.setdefault((source_layer, key_4), []).append(record)

        findings: list[RuleFinding] = []
        for (source_layer, key_4), records in groups.items():
            if len(records) < 2:
                continue
            first = records[0]
            involved_amount = max(to_decimal(record.total_amount) for record in records)
            description = (
                f"Comprobante duplicado en el origen '{source_layer}': la clave {key_4} "
                f"aparece {len(records)} veces dentro del mismo origen."
            )
            findings.append(
                build_finding(
                    self.definition,
                    severity=AlertSeverity.ROJO,
                    description=description,
                    amount_pen=involved_amount,
                    counterparty_ruc=first.supplier_ruc,
                    doc_key_4=key_4,
                )
            )
        return findings


CompDuplicado = CompDuplicadoRule
COMPDuplicado = CompDuplicadoRule
register_rule(CompDuplicadoRule)
