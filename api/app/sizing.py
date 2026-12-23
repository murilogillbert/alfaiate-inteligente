"""Compatibilidade entre as medidas do cliente e a tabela de cada tamanho.

Os valores da tabela são medidas do CORPO em centímetros (ex.: tamanho P veste
busto de 70 a 75 cm).
"""

WEIGHTS = {
    "top": {"chest": 0.6, "waist": 0.25, "hips": 0.15},
    "bottom": {"waist": 0.45, "hips": 0.55},
    "one-piece": {"chest": 0.34, "waist": 0.33, "hips": 0.33},
}
# Quantos cm fora da faixa zeram a nota: (apertado, folgado)
TOLERANCE = {"slim": (4.0, 6.0), "regular": (5.0, 9.0), "loose": (7.0, 14.0)}
NAMES = {"chest": "busto/tórax", "waist": "cintura", "hips": "quadril"}
MIN_COMPATIBILITY = 50
# Diferenças menores que isto (cm) estão dentro do erro da medida: não viram aviso
NOTE_MARGIN = 1.0


def recommend(measures_m: dict, category: str, fit: str, sizes: list) -> list:
    """Tamanhos com compatibilidade acima de 50%, do melhor para o pior."""
    tight_tol, loose_tol = TOLERANCE.get(fit, TOLERANCE["regular"])
    results = []
    for size in sizes:
        total, weight_sum, notes, worst = 0.0, 0.0, [], 1.0
        for key, weight in WEIGHTS[category].items():
            bounds = size.get(key)
            if not bounds or key not in measures_m:
                continue
            low, high = bounds
            value = measures_m[key] * 100
            if value > high:
                score = max(0.0, 1 - (value - high) / tight_tol)
                if value - high > NOTE_MARGIN:
                    notes.append(f"{NAMES[key]} justo")
            elif value < low:
                score = max(0.0, 1 - (low - value) / loose_tol)
                if low - value > NOTE_MARGIN:
                    notes.append(f"{NAMES[key]} folgado")
            else:
                score = 1.0
            total += weight * score
            weight_sum += weight
            worst = min(worst, score)
        if not weight_sum:
            continue
        # Uma medida que não serve pesa mais que a média sugere
        compatibility = round(100 * (0.7 * total / weight_sum + 0.3 * worst))
        if compatibility > MIN_COMPATIBILITY:
            results.append({"size": size["label"], "compatibility": compatibility, "notes": notes})
    return sorted(results, key=lambda r: -r["compatibility"])
