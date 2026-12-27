"""Pose e silhueta com MediaPipe, e validação da foto antes de medir."""
from functools import lru_cache

import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision as mp_vision
from PIL import Image, ImageOps

MODEL_PATH = "/opt/models/pose_landmarker_heavy.task"
MAX_SIDE = 1600
# Vão entre os ombros / altura do tronco. Perfil fica perto de 0,1; três quartos, de 0,4
MAX_SIDE_RATIO = 0.25

NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST = 0, 11, 12, 15, 16
L_HIP, R_HIP, L_ANKLE, R_ANKLE = 23, 24, 27, 28


class PhotoError(ValueError):
    """Problema na foto, com mensagem para o usuário final."""


@lru_cache(maxsize=1)
def _landmarker():
    options = mp_vision.PoseLandmarkerOptions(
        base_options=mp_tasks.BaseOptions(model_asset_path=MODEL_PATH),
        output_segmentation_masks=True,
        num_poses=2,
    )
    return mp_vision.PoseLandmarker.create_from_options(options)


def warm_up() -> None:
    _landmarker()


def load_image(path) -> np.ndarray:
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        return np.ascontiguousarray(np.array(img))


def analyze(path, view: str) -> tuple[np.ndarray, float]:
    """view: 'front' ou 'side'. Retorna (máscara, coluna central do tronco)."""
    label = "de frente" if view == "front" else "de lado"
    rgb = load_image(path)
    result = _landmarker().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    if not result.pose_landmarks:
        raise PhotoError(f"Não encontramos uma pessoa na foto {label}.")
    if len(result.pose_landmarks) > 1:
        raise PhotoError(f"A foto {label} deve ter só uma pessoa.")
    lm = result.pose_landmarks[0]
    h, w = rgb.shape[:2]
    for i in (NOSE, L_ANKLE, R_ANKLE):
        inside = 0 <= lm[i].x <= 1 and 0 <= lm[i].y <= 1
        if not inside or (i == NOSE and lm[i].visibility < 0.5):
            raise PhotoError(f"A foto {label} precisa mostrar o corpo inteiro, da cabeça aos pés.")

    torso_height = abs((lm[L_HIP].y + lm[R_HIP].y - lm[L_SHOULDER].y - lm[R_SHOULDER].y) / 2 * h)
    shoulder_span = abs(lm[L_SHOULDER].x - lm[R_SHOULDER].x) * w
    ratio = shoulder_span / max(torso_height, 1)
    if view == "front":
        if ratio < 0.45:
            raise PhotoError("Na primeira foto, fique de frente para a câmera.")
        hip_left = min(lm[L_HIP].x, lm[R_HIP].x)
        hip_right = max(lm[L_HIP].x, lm[R_HIP].x)
        wrists = sorted((lm[L_WRIST].x, lm[R_WRIST].x))
        if wrists[0] > hip_left or wrists[1] < hip_right:
            raise PhotoError("Afaste um pouco os braços do corpo na foto de frente.")
    elif ratio > MAX_SIDE_RATIO:
        raise PhotoError("Na segunda foto, vire completamente de lado: só um ombro deve aparecer.")

    mask = result.segmentation_masks[0].numpy_view()
    mask = np.squeeze(mask) > 0.5
    center = sum(lm[i].x for i in (L_SHOULDER, R_SHOULDER, L_HIP, R_HIP)) / 4 * w
    return mask, float(center)
