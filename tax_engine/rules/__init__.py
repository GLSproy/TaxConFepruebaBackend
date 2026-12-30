from tax_engine.rules.base import BaseTaxRule, RuleDefinition, RuleFinding
from tax_engine.rules.catalog import (
    ALL_RULE_CATALOG,
    INITIAL_RULE_CATALOG,
    SIRE_CONTANET_RULES_CATALOG,
    RuleCatalogEngine,
    get_rule_definition,
)
from tax_engine.rules.casuistica import CasuisticaCode, CasuisticaEvaluator
from tax_engine.rules.registry import RULE_REGISTRY, all_registered_rules, get_rule, register_rule
from tax_engine.rules.comp_duplicado import CompDuplicado, CompDuplicadoRule
from tax_engine.rules.cruce_erp_sin_sire import CruceErpSinSire, CruceErpSinSireRule
from tax_engine.rules.cruce_importe_diferente import (
    CruceImporteDiferente,
    CruceImporteDiferenteRule,
)
from tax_engine.rules.cruce_sire_sin_erp import CruceSireSinErp, CruceSireSinErpRule
from tax_engine.rules.igv_inconsistente import IgvInconsistente, IgvInconsistenteRule
from tax_engine.rules.ruc_invalido import RucInvalido, RucInvalidoRule

__all__ = [
    "RuleDefinition",
    "RuleFinding",
    "BaseTaxRule",
    "INITIAL_RULE_CATALOG",
    "SIRE_CONTANET_RULES_CATALOG",
    "ALL_RULE_CATALOG",
    "RuleCatalogEngine",
    "get_rule_definition",
    "CasuisticaCode",
    "CasuisticaEvaluator",
    "RULE_REGISTRY",
    "register_rule",
    "get_rule",
    "all_registered_rules",
    "RucInvalido",
    "RucInvalidoRule",
    "CompDuplicado",
    "CompDuplicadoRule",
    "CruceImporteDiferente",
    "CruceImporteDiferenteRule",
    "CruceSireSinErp",
    "CruceSireSinErpRule",
    "CruceErpSinSire",
    "CruceErpSinSireRule",
    "IgvInconsistente",
    "IgvInconsistenteRule",
]
