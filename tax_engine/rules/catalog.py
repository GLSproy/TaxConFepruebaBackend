"""Catalogo versionado de reglas de TaxConFe.

R-01..R-14 son el catalogo inicial y no se modifican.
R-15..R-20 portan las 6 reglas deterministas SIRE vs Contanet (sin Redis):
    R-15 RUC_INVALIDO           (ruc_invalido.py)
    R-16 COMP_DUPLICADO         (comp_duplicado.py)
    R-17 CRUCE_IMPORTE_DIFERENTE (cruce_importe_diferente.py)
    R-18 CRUCE_SIRE_SIN_ERP     (cruce_sire_sin_erp.py)
    R-19 CRUCE_ERP_SIN_SIRE     (cruce_erp_sin_sire.py)
    R-20 IGV_INCONSISTENTE      (igv_inconsistente.py)
"""

from datetime import date
from tax_engine.canonical.schemas import AlertTypology
from tax_engine.rules.base import RuleDefinition, RuleFinding


INITIAL_RULE_CATALOG: list[RuleDefinition] = [
    RuleDefinition(
        rule_id="R-01",
        version="1.0",
        typology=AlertTypology.DEVENGO,
        origin_case="Facturas del mes registradas por el receptor con fecha de otro mes",
        detection_check="Confirmar fecha de todo comprobante de periodo anterior",
        source="Propuesta RCE o RVIE del emisor",
        threshold_criteria="Todo comprobante con fecha de otro mes",
        working_papers=["PT-02", "PT-10"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-02",
        version="1.0",
        typology=AlertTypology.CONCEPTO,
        origin_case="Comprobantes de restaurantes y hoteles con IGV de 10.5%",
        detection_check="Tasa efectiva por comprobante",
        source="RCE",
        threshold_criteria="Tasa distinta de 18%; confirmar regimen aplicable",
        working_papers=["PT-02"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-03",
        version="1.0",
        typology=AlertTypology.FORMAL,
        origin_case="Registro de compras identico al archivo cargado sin propuesta SIRE",
        detection_check="Propuesta descargada como capa obligatoria del cruce",
        source="SIRE",
        threshold_criteria="Sin propuesta: informacion requerida",
        working_papers=["PT-02", "PT-03"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-04",
        version="1.0",
        typology=AlertTypology.CAUSALIDAD,
        origin_case="Glosas de inmuebles de recreo y reembolsos a accionistas",
        detection_check="Busqueda de palabras clave en glosas",
        source="RCE y estados de cuenta",
        threshold_criteria="casa de playa, reembolso, vehiculo, personal, familiar",
        working_papers=["PT-02", "PT-09"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-05",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="Saldo de detracciones menor que el pago programado",
        detection_check="Saldo del Banco de la Nacion vs plan de pagos",
        source="Estado de cuenta BN",
        threshold_criteria="Saldo menor que el pago previsto",
        working_papers=["PT-09"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-06",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="Nota de credito en USD con tipo de cambio distinto entre capas",
        detection_check="Tipo de cambio de la nota en sistema operativo, ERP y SIRE",
        source="Sistema operativo, ERP y SIRE",
        threshold_criteria="Diferencia mayor a S/ 1",
        working_papers=["PT-03"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-07",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="Comprobantes de la propuesta sin anotar codigo 341",
        detection_check="Tratamiento uno por uno del reporte de inconsistencias SIRE",
        source="Reporte de inconsistencias SIRE",
        threshold_criteria="Todo codigo en rojo; codigo 341 con decision documentada",
        working_papers=["PT-02"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-08",
        version="1.0",
        typology=AlertTypology.FORMAL,
        origin_case="Plantillas con rotulos de otra empresa o de anos anteriores",
        detection_check="Control de plantilla al abrir el mes",
        source="Plantilla de liquidacion",
        threshold_criteria="Nombre, RUC y periodo correctos en todas las hojas",
        working_papers=["PT-01"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-09",
        version="1.0",
        typology=AlertTypology.CONTRAPARTE_RIESGO,
        origin_case="Publicacion mensual de la relacion de SSCO",
        detection_check="Cruce del padron completo de proveedores incluido el historico",
        source="Relacion de SSCO de SUNAT",
        threshold_criteria="Cualquier coincidencia",
        working_papers=["PT-02", "PT-12"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-10",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="Operaciones entre empresas del grupo",
        detection_check="Matriz emisor por receptor",
        source="RVIE y RCE de las empresas del grupo",
        threshold_criteria="Toda diferencia de fecha, base o IGV",
        working_papers=["PT-10"],
        effective_from=date(2026, 10, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-11",
        version="1.0",
        typology=AlertTypology.CONTRAPARTE_RIESGO,
        origin_case="Proveedores no habidos o SSCO",
        detection_check="Filtro obligatorio antes de declarar",
        source="Consulta RUC y relacion de SSCO",
        threshold_criteria="Ningun comprobante pasa sin alerta y decision documentada",
        working_papers=["PT-02", "PT-12"],
        effective_from=date(2026, 11, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-12",
        version="1.0",
        typology=AlertTypology.CONCEPTO,
        origin_case="Servicios del exterior con convenio posible",
        detection_check="Protocolo de convenios: residencia, instrumento, calificacion, nacion mas favorecida",
        source="CDI vigentes, Decision 578, certificado de residencia",
        threshold_criteria="Tasa distinta de la Ley sin certificado vigente",
        working_papers=["PT-06"],
        effective_from=date(2026, 11, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-13",
        version="1.0",
        typology=AlertTypology.CONCEPTO,
        origin_case="Proveedores o cliente con tasa especial de IGV",
        detection_check="Calificacion del emisor y exclusion por grupo economico",
        source="Consulta de Restaurantes y Hoteles de SUNAT",
        threshold_criteria="Todo comprobante con tasa especial",
        working_papers=["PT-02"],
        effective_from=date(2026, 11, 1),
        approved_by="FF Asesoria Fiscal",
    ),
    RuleDefinition(
        rule_id="R-14",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="Saldos y creditos arrastrados entre periodos",
        detection_check="Cadena de saldos de IGV, percepciones, retenciones, Renta e ITAN",
        source="PDT previos, constancias y SOL",
        threshold_criteria="Cualquier diferencia con el periodo anterior",
        working_papers=["PT-05"],
        effective_from=date(2026, 11, 1),
        approved_by="FF Asesoria Fiscal",
    ),
]


# Reglas deterministas SIRE vs Contanet portadas desde PROYECTO_IA (R-15..R-20).
# No reutilizan R-01..R-14 porque aquellas definen otros casos de negocio.
SIRE_CONTANET_RULES_CATALOG: list[RuleDefinition] = [
    RuleDefinition(
        rule_id="R-15",
        version="1.0",
        typology=AlertTypology.FORMAL,
        origin_case="RUC de contraparte invalido (longitud distinta de 11 o digito verificador incorrecto)",
        detection_check="Validacion modulo 11 del RUC del proveedor en compras",
        source="Contanet (ERP), SIRE RCE y XML/CDR",
        threshold_criteria="RUC de 11 digitos con digito verificador modulo 11 valido",
        working_papers=["PT-02"],
        effective_from=date(2026, 12, 30),
        approved_by="TaxConFe (portado desde PROYECTO_IA)",
        active=True,
    ),
    RuleDefinition(
        rule_id="R-16",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="Comprobante repetido con la misma clave 4 dentro de un mismo origen",
        detection_check="Agrupar compras por source_layer y clave supplier_ruc|doc_type|series|number",
        source="Contanet (ERP), SIRE RCE y XML/CDR",
        threshold_criteria="Dos o mas comprobantes con la misma clave 4 en el mismo source_layer",
        working_papers=["PT-02"],
        effective_from=date(2026, 12, 30),
        approved_by="TaxConFe (portado desde PROYECTO_IA)",
        active=True,
    ),
    RuleDefinition(
        rule_id="R-17",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="Base gravada, IGV o total difieren entre ERP y SIRE RCE para la misma clave 4",
        detection_check="Comparar taxable_base, igv_amount y total_amount por clave 4 ERP vs SIRE RCE",
        source="Contanet (ERP) y SIRE RCE",
        threshold_criteria="Diferencia absoluta mayor a 0.01 en base gravada, IGV o total",
        working_papers=["PT-02"],
        effective_from=date(2026, 12, 30),
        approved_by="TaxConFe (portado desde PROYECTO_IA)",
        active=True,
    ),
    RuleDefinition(
        rule_id="R-18",
        version="1.0",
        typology=AlertTypology.FORMAL,
        origin_case="Comprobante de compras presente en SIRE RCE y ausente en ERP",
        detection_check="Clave 4 presente en sire_rce y ausente en erp",
        source="SIRE RCE y Contanet (ERP)",
        threshold_criteria="Toda clave 4 de SIRE RCE sin coincidencia en ERP",
        working_papers=["PT-02"],
        effective_from=date(2026, 12, 30),
        approved_by="TaxConFe (portado desde PROYECTO_IA)",
        active=True,
    ),
    RuleDefinition(
        rule_id="R-19",
        version="1.0",
        typology=AlertTypology.FORMAL,
        origin_case="Comprobante de compras presente en ERP y ausente en SIRE RCE",
        detection_check="Clave 4 presente en erp y ausente en sire_rce",
        source="Contanet (ERP) y SIRE RCE",
        threshold_criteria="Toda clave 4 de ERP sin coincidencia en SIRE RCE",
        working_papers=["PT-02"],
        effective_from=date(2026, 12, 30),
        approved_by="TaxConFe (portado desde PROYECTO_IA)",
        active=True,
    ),
    RuleDefinition(
        rule_id="R-20",
        version="1.0",
        typology=AlertTypology.VALOR,
        origin_case="IGV negativo, IGV mayor que el total o suma base+IGV+no gravada inconsistente",
        detection_check="Comprobacion aritmetica conservadora sobre campos del registro canonico",
        source="Contanet (ERP), SIRE RCE y XML/CDR",
        threshold_criteria="IGV negativo o IGV mayor al total o diferencia mayor a 0.01 respecto del total",
        working_papers=["PT-02"],
        effective_from=date(2026, 12, 30),
        approved_by="TaxConFe (portado desde PROYECTO_IA)",
        active=True,
    ),
]

ALL_RULE_CATALOG: list[RuleDefinition] = INITIAL_RULE_CATALOG + SIRE_CONTANET_RULES_CATALOG
_RULE_DEFINITIONS_BY_ID: dict[str, RuleDefinition] = {
    rule.rule_id: rule for rule in ALL_RULE_CATALOG
}


def get_rule_definition(rule_id: str) -> RuleDefinition:
    """Devuelve la definicion de catalogo por rule_id (R-01..R-20)."""
    return _RULE_DEFINITIONS_BY_ID[rule_id]


class RuleCatalogEngine:
    def __init__(self, rules: list[RuleDefinition] | None = None) -> None:
        self.rules = rules if rules is not None else INITIAL_RULE_CATALOG

    def active_rules_for_period(self, period_date: date) -> list[RuleDefinition]:
        raise NotImplementedError

    def execute_all(self, period_date: date, context: dict) -> list[RuleFinding]:
        raise NotImplementedError
