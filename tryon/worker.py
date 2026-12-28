"""Worker da prova virtual (GPU). Só usa pessoa sem máscara + peça em flat-lay."""
import logging
import os
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download
from PIL import Image

from app import config, queue, storage
from fashn_vton import TryOnPipeline

WEIGHTS = Path(os.getenv("FASHN_WEIGHTS", "/models/fashn"))
CATEGORIES = {"top": "tops", "bottom": "bottoms", "one-piece": "one-pieces"}
STEPS = int(os.getenv("TRYON_STEPS", "30"))
log = logging.getLogger("tryon")


def download_weights() -> None:
    files = [
        ("fashn-ai/fashn-vton-1.5", "model.safetensors", WEIGHTS),
        ("fashn-ai/DWPose", "yolox_l.onnx", WEIGHTS / "dwpose"),
        ("fashn-ai/DWPose", "dw-ll_ucoco_384.onnx", WEIGHTS / "dwpose"),
    ]
    for repo, name, folder in files:
        if not (folder / name).exists():
            log.info("baixando %s/%s", repo, name)
            hf_hub_download(repo_id=repo, filename=name, local_dir=folder)


def make_handler(pipeline):
    def handle(inputs: dict) -> dict:
        with Image.open(config.UPLOADS / inputs["photos"]["front"]) as person, Image.open(
            storage.path(inputs["garment"])
        ) as garment:
            output = pipeline(
                person_image=person.convert("RGB"),
                garment_image=garment.convert("RGB"),
                category=CATEGORIES[inputs["category"]],
                garment_photo_type="flat-lay",
                segmentation_free=True,
                num_timesteps=STEPS,
            )
        name = f"{Path(inputs['photos']['front']).stem}-tryon.jpg"
        output.images[0].save(config.RESULTS / name, "JPEG", quality=92)
        log.info("pico de VRAM: %.1f GB", torch.cuda.max_memory_allocated() / 2**30)
        return {"image": name}

    return handle


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if not torch.cuda.is_available():
        raise SystemExit("GPU NVIDIA não encontrada no contêiner")
    # Deixa VRAM livre para o Windows: estourar o limite falha o pedido, não trava a tela
    torch.cuda.set_per_process_memory_fraction(float(os.getenv("VRAM_FRACTION", "0.8")))
    torch.set_num_threads(4)
    download_weights()
    queue.run("tryon", make_handler(TryOnPipeline(weights_dir=str(WEIGHTS), device="cuda")))
