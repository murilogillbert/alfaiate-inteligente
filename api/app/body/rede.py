"""Rede opcional sobre o contorno inteiro.

Age quando há um arquivo de pesos: DATA_DIR/rede.pt ou o que veio na imagem (api/pesos/rede.pt).
"""
import os
from functools import lru_cache
from pathlib import Path

import torch
from torch import nn

from . import features

# Parte do resultado que vem da rede; o resto continua vindo do ajuste
SHARE = 0.75
BUNDLED = Path(__file__).parents[2] / "pesos" / "rede.pt"
OUTPUTS = ("chest", "waist", "hips", "thigh")


@lru_cache(maxsize=1)
def _load(path: str):
    saved = torch.load(path, weights_only=True)
    width = saved["cfg"]["width"]
    models = []
    for state in saved["models"]:
        net = nn.Sequential(
            nn.Linear(saved["mean"].numel(), width), nn.SiLU(), nn.Dropout(0.1),
            nn.Linear(width, width), nn.SiLU(), nn.Dropout(0.1), nn.Linear(width, len(OUTPUTS)),
        )
        net.load_state_dict(state)
        models.append(net.eval())
    return saved, models


def apply(measures: dict, sex, stature_m, weight_kg, front, side, top_fit, bottom_fit) -> dict:
    """measures em metros. Precisa de lado e peso, e só vale para a parte com roupa justa:
    as pessoas do treino foram fotografadas assim."""
    path = Path(os.getenv("DATA_DIR", "data")) / "rede.pt"
    if not path.exists():
        path = BUNDLED
    if side is None or not weight_kg or not path.exists():
        return measures
    saved, models = _load(str(path))
    x = torch.from_numpy(features.vector(front, side, sex, stature_m, weight_kg)).float()
    with torch.no_grad():
        x = (x - saved["mean"]) / saved["std"]
        y = torch.stack([net(x) for net in models]).mean(0) * saved["ystd"] + saved["ymean"]
    out = dict(measures)
    for name, cm in zip(OUTPUTS, y.tolist()):
        clothing = bottom_fit if name in ("hips", "thigh") else top_fit
        if clothing == "justa":
            out[name] = (1 - SHARE) * measures[name] + SHARE * cm / 100
    return out
