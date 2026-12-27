"""Perfil do contorno inteiro: o que o regressor enxerga de cada silhueta.

Precisa ser idêntico no treino (silhuetas sintéticas) e no teste.
Só entram larguras, em frações da altura, então não importa o lado para o qual a pessoa está virada.
"""
import numpy as np

from app.body import silhouette

LEVELS = np.linspace(0.01, 0.99, 80)  # altura relativa (0 = chão, 1 = topo)


def profile(mask: np.ndarray, center_x: float) -> np.ndarray:
    """Por nível: trecho central (tronco), total preenchido (tronco + pernas + braços) e envergadura."""
    top, bottom = silhouette.extent(mask)
    stature_px = bottom - top + 1
    half = max(int(round(stature_px * 0.004)), 1)
    center = int(round(center_x))
    out = np.zeros((3, len(LEVELS)), dtype=np.float32)
    for i, rel in enumerate(LEVELS):
        y = int(round(bottom - rel * (stature_px - 1)))
        rows = mask[max(y - half, 0) : y + half + 1]
        if len(rows) == 0:
            continue
        spans = [np.flatnonzero(r) for r in rows]
        out[0, i] = np.median([silhouette.run_width(r, center) for r in rows])
        out[1, i] = np.median([len(s) for s in spans])
        out[2, i] = np.median([s[-1] - s[0] + 1 if len(s) else 0 for s in spans])
    return (out / stature_px).ravel()


def vector(front: tuple, side: tuple, sex: str, stature_m: float, weight_kg: float) -> np.ndarray:
    scalars = [stature_m, weight_kg / 100, weight_kg / stature_m**2 / 25, float(sex == "female")]
    return np.concatenate([profile(*front), profile(*side), np.array(scalars, dtype=np.float32)])
