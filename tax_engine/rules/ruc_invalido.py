"""R-15 RUC_INVALIDO: valida el RUC de la contraparte con modulo 11.

Portado desde la logica de PROYECTO_IA/backend/app/engine/rules/ruc_invalido.py,
adaptado al contrato RuleDefinition/RuleFinding/BaseTaxRule de TaxConFe.
"""

from __future__ import annotations

from tax_engine.canonical.schemas import AlertSeverity
from tax_engine.rules.base import BaseTaxRule, RuleFinding
from tax_engine.rules.catalog import get_rule_definition
from tax_engine.rules.common import build_finding, get_purchases, purchase_key_4, to_decimal
from tax_engine.rules.registry import register_rule
from tax_engine.ruc import digito_verificador_ruc, ruc_valido


class RucInvalidoRule(BaseTaxRule):
    """Emite finding rojo por cada compra cuyo supplier_ruc no supera modulo 11."""

    definition = get_rule_definition("R-15")

    def evaluate(self, context: dict) -> list[RuleFinding]:
        findings: list[RuleFinding] = []
        for record in get_purchases(context):
            ruc = (record.supplier_ruc or "").strip()
            if ruc_valido(ruc):
                continue

            expected_dv = None
            if len(ruc) == 11 and ruc.isdigit():
                expected_dv = digito_verificador_ruc(ruc[:10])
            found_dv = ruc[10] if len(ruc) == 11 and ruc.isdigit() else None

            description = (
                f"RUC de contraparte invalido: '{ruc}' (longitud {len(ruc)}). "
                f"Se esperaba longitud 11 y digito verificador modulo 11 "
                f"{expected_dv if expected_dv is not None else 'no calculable'}; "
                f"digito verificador encontrado: "
                f"{found_dv if found_dv is not None else 'no disponible'}."
            )
            findings.append(
                build_finding(
                    self.definition,
                    severity=AlertSeverity.ROJO,
                    description=description,
                    amount_pen=to_decimal(record.total_amount),
                    counterparty_ruc=record.supplier_ruc,
                    doc_key_4=purchase_key_4(record),
                )
            )
        return findings


RucInvalido = RucInvalidoRule
RUCInvalido = RucInvalidoRule
register_rule(RucInvalidoRule)
