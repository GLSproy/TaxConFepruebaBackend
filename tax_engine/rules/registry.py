"""Registro en memoria de las reglas deterministas portadas (sin Redis ni workers)."""

from __future__ import annotations

from tax_engine.rules.base import BaseTaxRule

RULE_REGISTRY: dict[str, type[BaseTaxRule]] = {}


def register_rule(rule_cls: type[BaseTaxRule]) -> type[BaseTaxRule]:
    """Registra una clase de regla por el rule_id de su RuleDefinition."""
    rule_id = rule_cls.definition.rule_id
    RULE_REGISTRY[rule_id] = rule_cls
    return rule_cls


def get_rule(rule_id: str) -> BaseTaxRule:
    """Devuelve una instancia nueva de la regla registrada para `rule_id`."""
    return RULE_REGISTRY[rule_id]()


def all_registered_rules() -> list[BaseTaxRule]:
    """Instancias de todas las reglas registradas, ordenadas por rule_id."""
    return [RULE_REGISTRY[rule_id]() for rule_id in sorted(RULE_REGISTRY)]
