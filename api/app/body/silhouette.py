"""Larguras e profundidades lidas da máscara de silhueta."""
import numpy as np

MAX_TORSO_RATIO = 0.30  # largura de tronco acima disso (em alturas) indica braço colado


def extent(mask: np.ndarray) -> tuple[int, int]:
    rows = np.flatnonzero(mask.sum(axis=1) > 2)
    if len(rows) == 0:
        raise ValueError("silhueta vazia")
    return int(rows[0]), int(rows[-1])


def run_width(row: np.ndarray, center: int) -> int:
    """Comprimento do trecho contínuo da máscara que contém a coluna central."""
    if not (0 <= center < len(row)) or not row[center]:
        return 0
    off = np.flatnonzero(~row)
    left = off[off < center]
    right = off[off > center]
    start = left[-1] + 1 if len(left) else 0
    end = right[0] if len(right) else len(row)
    return int(end - start)


def arms_apart(row: np.ndarray, center: int) -> bool:
    """True se, dos dois lados do tronco, há um vão e depois algo (o braço)."""
    if not (0 <= center < len(row)) or not row[center]:
        return False
    for side in (row[center:], row[center::-1]):
        gap = np.flatnonzero(~side)
        if len(gap) == 0 or not side[gap[0] :].any():
            return False
    return True


def widths(mask: np.ndarray, center_x: float, rel_levels: dict, need_gap: tuple = ()) -> dict:
    """rel_levels: nome -> altura relativa (0 = chão, 1 = topo). Retorna larguras relativas à altura.

    Os níveis em need_gap ficam na altura da axila: só valem onde os braços estão soltos do tronco.
    """
    top, bottom = extent(mask)
    stature_px = bottom - top + 1
    out = {}
    for name, rel in rel_levels.items():
        y = int(round(bottom - rel * (stature_px - 1)))
        rows = range(max(y - 2, 0), min(y + 3, len(mask)))
        if name in need_gap:
            rows = [r for r in rows if arms_apart(mask[r], int(round(center_x)))]
            if len(rows) < 3:
                continue
        band = [run_width(mask[r], int(round(center_x))) for r in rows]
        w = float(np.median(band)) / stature_px
        if 0 < w <= MAX_TORSO_RATIO:
            out[name] = w
    return out
