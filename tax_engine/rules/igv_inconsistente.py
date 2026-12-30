"""R-20 IGV_INCONSISTENTE: comprobacion aritmetica conservadora del IGV.

Portado conceptualmente desde PROYECTO_IA/backend/app/engine/rules/igv_inconsistente.py.
Adaptacion a TaxConFe: CanonicalPurchaseRecord no tiene extra["invariantes_fallidas"]
ni marcador del parser. Se revisan solo los campos disponibles y se emite finding
ambar si:
  - igv_amount < 0, o
  - igv_amount > total_amount, o
  - |taxable_base + igv_amount + non_taxable_base - total_amount| > tolerancia
    (tolerancia opcional del contexto o 0.01 por defecto).
No se asume ni se inventa ninguna tasa de IGV.
"""

from __future__ import annotations

from decimal import Decimal

from tax_engine.canonical.schemas import AlertSeverity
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

_ZERO = Decimal("0.00")


class IgvInconsistenteRule(BaseTaxRule):
    """Emite finding ambar ante IGV negativo o suma base+IGV+no gravada != total."""

    definition = get_rule_definition("R-20")

    def evaluate(self, context: dict) -> list[RuleFinding]:
        tolerance = tolerance_from_context(context, self.definition)
        findings: list[RuleFinding] = []
        for record in get_purchases(context):
            taxable_base = to_decimal(record.taxable_base)
            igv_amount = to_decimal(record.igv_amount)
            non_taxable_base = to_decimal(record.non_taxable_base)
            total_amount = to_decimal(record.total_amount)

            reasons: list[str] = []
            discrepancies: list[Decimal] = []

            if igv_amount < _ZERO:
                reasons.append(f"IGV negativo ({igv_amount:.2f})")
                discrepancies.append(abs(igv_amount))

            if igv_amount > total_amount:
                reasons.append(
                    f"IGV ({igv_amount:.2f}) mayor que el total ({total_amount:.2f})"
                )
                discrepancies.append(igv_amount - total_amount)

            components_sum = taxable_base + igv_amount + non_taxable_base
            sum_diff = abs(components_sum - total_amount)
            if sum_diff > tolerance:
                reasons.append(
                    f"base gravada + IGV + base no gravada ({components_sum:.2f}) "
                    f"difiere del total ({total_amount:.2f}) en {sum_diff:.2f} "
                    f"(tolerancia {tolerance})"
                )
                discrepancies.append(sum_diff)

            if not reasons:
                continue

            key_4 = purchase_key_4(record)
            description = (
                f"Inconsistencia de IGV en la clave {key_4}: " + "; ".join(reasons) + "."
            )
            findings.append(
                build_finding(
                    self.definition,
                    severity=AlertSeverity.AMBAR,
                    description=description,
                    amount_pen=max(discrepancies),
                    counterparty_ruc=record.supplier_ruc,
                    doc_key_4=key_4,
                )
            )
        return findings


IgvInconsistente = IgvInconsistenteRule
IGVInconsistente = IgvInconsistenteRule
register_rule(IgvInconsistenteRule)
