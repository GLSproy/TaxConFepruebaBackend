"""Validacion del digito verificador de RUC peruano (modulo 11).

Solo valida longitud y checksum; no valida prefijos ni situacion del contribuyente.
"""

from __future__ import annotations

PESOS_RUC = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def digito_verificador_ruc(base10: str) -> str:
    """Calcula el digito verificador de los 10 primeros digitos de un RUC."""
    base = str(base10).strip()
    if len(base) != 10 or not base.isdigit():
        raise ValueError("la base del RUC debe tener exactamente 10 digitos")

    total = sum(int(digito) * peso for digito, peso in zip(base, PESOS_RUC))
    resultado = 11 - (total % 11)
    if resultado == 10:
        return "0"
    if resultado == 11:
        return "1"
    return str(resultado)


def ruc_con_digito_verificador(base10: str) -> str:
    """Devuelve el RUC de 11 digitos a partir de sus 10 primeros digitos."""
    base = str(base10).strip()
    return base + digito_verificador_ruc(base)


def ruc_valido(ruc: object) -> bool:
    """True si `ruc` tiene 11 digitos y el digito verificador modulo 11 coincide."""
    texto = str(ruc or "").strip()
    if len(texto) != 11 or not texto.isdigit():
        return False
    return digito_verificador_ruc(texto[:10]) == texto[10]
