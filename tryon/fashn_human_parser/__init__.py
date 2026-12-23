"""Substituto do pacote fashn-human-parser, que NÃO é instalado.

O parser original deriva do SegFormer (licença NVIDIA, uso não comercial). O
pipeline do FASHN VTON o chama sempre, mas ignora o resultado quando
segmentation_free=True e a peça é "flat-lay" - os únicos modos usados aqui
(ver worker.py). Este módulo só satisfaz os imports; não contém código nem
pesos do original. Não use em nenhum outro modo.
"""
import numpy as np

CATEGORY_TO_BODY_COVERAGE = {"tops": "upper", "bottoms": "lower", "one-pieces": "full"}
BODY_COVERAGE_TO_LABELS = {"upper": [], "lower": [], "full": []}
LABELS_TO_IDS: dict = {}
IDENTITY_LABELS: tuple = ()


class FashnHumanParser:
    def __init__(self, *args, **kwargs):
        pass

    def predict(self, image: np.ndarray) -> np.ndarray:
        return np.zeros(image.shape[:2], dtype=np.uint8)
