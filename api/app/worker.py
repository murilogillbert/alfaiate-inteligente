"""Worker de medidas (CPU)."""
import os

import torch

from . import config, queue
from .body.fit import fit
from .body.model import get_body
from .body.vision import PhotoError, analyze, warm_up


def measure(inputs: dict) -> dict:
    photos = inputs["photos"]
    front = analyze(config.UPLOADS / photos["front"], "front")
    side = analyze(config.UPLOADS / photos["side"], "side") if "side" in photos else None
    return fit(
        inputs["sex"],
        inputs["height_cm"] / 100,
        front,
        side,
        inputs.get("weight_kg"),
        inputs.get("top_fit", "justa"),
        inputs.get("bottom_fit", "justa"),
    )


if __name__ == "__main__":
    torch.set_num_threads(int(os.getenv("OMP_NUM_THREADS", "4")))
    # Carrega os modelos antes de aceitar pedidos: o primeiro cliente não paga por isso
    warm_up()
    for sex in ("female", "male"):
        get_body(sex)
    queue.run("measure", measure, user_errors=(PhotoError,))
