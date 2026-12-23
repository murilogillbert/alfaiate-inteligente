"""Aprende a correção por medida a partir de um CSV de fita métrica x sistema.

Colunas: sex,measure,predicted_cm,tape_cm
Uso: python -m app.calibrate medicoes.csv
"""
import csv
import json
import sys
from collections import defaultdict

import numpy as np

from . import config

MIN_SAMPLES = 5


def build(rows) -> dict:
    groups = defaultdict(list)
    for row in rows:
        groups[(row["sex"], row["measure"])].append((float(row["predicted_cm"]) / 100, float(row["tape_cm"]) / 100))
    table: dict = {}
    for (sex, measure), pairs in groups.items():
        if len(pairs) < MIN_SAMPLES:
            continue
        predicted, tape = np.array(pairs).T
        # Com poucas amostras só o deslocamento é confiável
        if len(pairs) >= 30:
            scale, offset = np.polyfit(predicted, tape, 1)
        else:
            scale, offset = 1.0, float(np.mean(tape - predicted))
        table.setdefault(sex, {})[measure] = {"scale": float(scale), "offset": float(offset), "n": len(pairs)}
    return table


if __name__ == "__main__":
    with open(sys.argv[1], newline="", encoding="utf-8") as handle:
        table = build(csv.DictReader(handle))
    target = config.DATA_DIR / "calibration.json"
    target.write_text(json.dumps(table, indent=2), encoding="utf-8")
    print(f"Calibração gravada em {target}")
