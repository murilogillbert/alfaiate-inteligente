"""Estimativa a partir de altura e peso, combinada com o que se lê na foto.

Regressão linear por sexo sobre a ANSUR II (pesquisa antropométrica do Exército dos EUA,
2012, divulgação pública). População militar: pode representar mal outros públicos.
"""
# medida: (constante, por cm de altura, por kg de peso) -> cm
COEFFICIENTS = {
    "female": {
        "chest": (99.03412, -0.32916, 0.72692),
        "waist": (101.41237, -0.47172, 0.90758),
        "hips": (84.68920, -0.17841, 0.68609),
        "thigh": (58.40136, -0.19423, 0.51423),
    },
    "male": {
        "chest": (103.64342, -0.29094, 0.62349),
        "waist": (102.49061, -0.43577, 0.79624),
        "hips": (80.84111, -0.14014, 0.53462),
        "thigh": (59.47446, -0.18359, 0.41254),
    },
}
# Quanto do resultado vem da fórmula quando o peso é informado (0 = só a foto)
WEIGHT = 0.5


def blend(
    measures: dict, sex: str, stature_m: float, weight_kg: float | None, share: dict | None = None
) -> dict:
    """measures em metros. Sem peso, devolve a leitura da foto como está.

    share: medida -> quanto vem da fórmula (padrão: WEIGHT).
    """
    if not weight_kg:
        return measures
    out = dict(measures)
    for name, (a, b, c) in COEFFICIENTS[sex].items():
        formula_m = (a + b * stature_m * 100 + c * weight_kg) / 100
        part = (share or {}).get(name, WEIGHT)
        out[name] = (1 - part) * measures[name] + part * formula_m
    return out
