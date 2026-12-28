import io
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps

from . import config

Image.MAX_IMAGE_PIXELS = 40_000_000


def save_image(upload: UploadFile, target: Path | BinaryIO, max_side: int = 1600) -> None:
    """Valida e regrava como JPEG: descarta EXIF (localização, aparelho) e conteúdo estranho."""
    data = upload.file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Imagem maior que 12 MB.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((max_side, max_side))
            img.save(target, "JPEG", quality=92)
    except Exception as exc:
        raise HTTPException(400, "Arquivo de imagem inválido.") from exc
