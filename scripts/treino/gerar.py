"""Gera corpos sintéticos com o Anny e suas silhuetas "fotografadas" (frente e lado).

Uso, dentro da imagem virfi-api: python gerar.py SAIDA QUANTIDADE [PROCESSOS]
Grava em lotes; se for interrompido, rodar de novo continua de onde parou.
"""
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np
import torch

sys.path.insert(0, "/srv")
import features  # noqa: E402
from app.body.model import LOCAL_CHANGES, SEX_VALUE, ADULT_AGE, get_body  # noqa: E402

CHUNK = 250
TARGETS = ("chest", "under_bust", "waist", "hips", "thigh", "neck", "shoulder_width", "arm_length", "inseam")
STATURE = {"male": (1.75, 0.08), "female": (1.62, 0.075)}
IMAGE_STATURE_PX = 560
SHIFT = 4  # o OpenCV recebe coordenadas em ponto fixo


# Rotações do ombro que deixam o braço como nas fotos (abertura de 8 a 38 graus, quase sem
# ir para a frente). Obtidas testando combinações: os eixos do osso não coincidem com os do mundo.
ARMS = {
    -0.8: {-0.8: (-0.2,)},
    -0.6: {-0.8: (-0.4, -0.2, 0.0), -0.6: (-0.4, -0.2), -0.4: (-0.4, -0.2), -0.2: (-0.4, -0.2), 0.0: (-0.4,)},
    -0.4: {
        -0.8: (-0.4, -0.2, 0.0), -0.6: (-0.4, -0.2, 0.0), -0.4: (-0.6, -0.4, -0.2), -0.2: (-0.4, -0.2),
        0.0: (-0.4, -0.2), 0.2: (-0.4, -0.2), 0.4: (-0.4, -0.2), 0.6: (-0.4, -0.2), 0.8: (-0.2,),
    },
    -0.2: {
        -0.4: (-0.2,), -0.2: (-0.2,), 0.0: (-0.4, -0.2), 0.2: (-0.4, -0.2), 0.4: (-0.4, -0.2, 0.0),
        0.6: (-0.4, -0.2, 0.0), 0.8: (-0.4, -0.2, 0.0),
    },
    0.0: {0.4: (-0.4,), 0.6: (-0.4,), 0.8: (-0.4, -0.2)},
}
ARM_CHOICES = [(a0, a1, a2) for a0, row in ARMS.items() for a1, col in row.items() for a2 in col]


def _rotation(axis: int, angle: float) -> torch.Tensor:
    c, s = np.cos(angle), np.sin(angle)
    j, k = [(1, 2), (2, 0), (0, 1)][axis]
    m = torch.eye(4)
    m[j, j] = m[k, k] = c
    m[j, k], m[k, j] = -s, s
    return m[None]


def _pose(rng) -> dict:
    """Braços baixos com abertura variada e pernas de quase juntas a um pouco afastadas."""
    pose = {}
    base = ARM_CHOICES[rng.integers(len(ARM_CHOICES))]
    stance = rng.uniform(-0.08, 0.13)
    for side, sign in (("L", 1), ("R", -1)):
        a0, a1, a2 = np.array(base) + rng.normal(0, 0.06, 3)
        pose[f"upperarm01.{side}"] = _rotation(1, sign * a1) @ _rotation(2, sign * a2) @ _rotation(0, a0)
        pose[f"upperleg01.{side}"] = _rotation(2, sign * (stance + rng.normal(0, 0.015)))
    return pose


def _clothing(mask: np.ndarray, rng) -> np.ndarray:
    """Shorts e roupa de baixo fecham parte do vão entre as pernas."""
    rows = np.flatnonzero(mask.any(axis=1))
    bottom, stature = rows[-1], rows[-1] - rows[0] + 1
    low, high = (int(bottom - rel * stature) for rel in (0.52, rng.uniform(0.34, 0.48)))
    kernel = np.ones((1, max(int(rng.uniform(0.01, 0.06) * stature), 1)), np.uint8)
    center, reach = int(np.nonzero(mask)[1].mean()), int(0.09 * stature)  # não alcança as mãos
    band = mask[low:high, max(center - reach, 0) : center + reach]
    band[:] = cv2.morphologyEx(band, cv2.MORPH_CLOSE, kernel)
    return mask


def _render(vertices: np.ndarray, faces: np.ndarray, side: bool, rng) -> tuple[np.ndarray, float]:
    """Câmera pinhole com distância, altura, inclinação e giro da pessoa variados."""
    x, y, z = vertices[:, 0], vertices[:, 1], vertices[:, 2]
    yaw = rng.normal(0, 0.07) + (np.pi / 2 if side else 0.0)
    horizontal = x * np.cos(yaw) - y * np.sin(yaw)
    depth = x * np.sin(yaw) + y * np.cos(yaw)
    distance = rng.uniform(2.2, 4.0)
    stature = z.max()
    camera_z = rng.uniform(0.35, 0.85) * stature
    pitch = np.arctan2(stature / 2 - camera_z, distance) + rng.normal(0, 0.03)
    forward, up = depth + distance, z - camera_z
    d = forward * np.cos(pitch) + up * np.sin(pitch)
    h = up * np.cos(pitch) - forward * np.sin(pitch)
    u, v = horizontal / d, -h / d
    roll = rng.normal(0, 0.012)
    u, v = u * np.cos(roll) - v * np.sin(roll), u * np.sin(roll) + v * np.cos(roll)

    scale = IMAGE_STATURE_PX * rng.uniform(0.85, 1.15) / (v.max() - v.min())
    px = (u - u.min()) * scale + 4
    py = (v - v.min()) * scale + 4
    mask = np.zeros((int(py.max()) + 8, int(px.max()) + 8), dtype=np.uint8)
    triangles = np.round(np.stack([px, py], axis=1)[faces] * (1 << SHIFT)).astype(np.int32)
    for tri in triangles:
        cv2.fillConvexPoly(mask, tri, 255, cv2.LINE_8, SHIFT)

    if rng.random() < 0.7:
        mask = _clothing(mask, rng)

    # Imita o erro de borda de um segmentador: contorno um pouco gordo, magro ou serrilhado
    grow = rng.integers(-2, 3)
    if grow:
        kernel = np.ones((3, 3), np.uint8)
        mask = (cv2.dilate if grow > 0 else cv2.erode)(mask, kernel, iterations=int(abs(grow)))
    mask = mask > 127
    return mask, float(np.nonzero(mask)[1].mean())


def _sample(sex: str, rng):
    body = get_body(sex)
    mean, sd = STATURE[sex]
    stature = float(np.clip(rng.normal(mean, sd), 1.45, 2.05))
    params = {
        "muscle": float(rng.beta(2, 2)),
        "weight": float(rng.beta(1.6, 1.6)),
        "proportions": float(rng.uniform(0, 1)),
        "height": float(rng.beta(2, 2)),
    }
    params.update({k: float(np.clip(rng.normal(0, 0.35), -1, 1)) for k in LOCAL_CHANGES})

    with torch.no_grad():
        measures = body.measurements(params, stature)
    weight = measures["mass"]
    if not 16 <= weight / stature**2 <= 42:
        return None

    phen = {k: params[k] for k in ("muscle", "weight", "proportions", "height")}
    phen.update(gender=SEX_VALUE[sex], age=ADULT_AGE)
    local = {k: params[k] for k in LOCAL_CHANGES}
    faces = body.model.faces.numpy()
    views = []
    for side in (False, True):
        with torch.no_grad():
            v = body.model(
                pose_parameters=_pose(rng),
                phenotype_kwargs=phen,
                local_changes_kwargs=local,
                pose_parameterization="local-bone-world",
            )["vertices"][0].numpy()
        v = v - np.array([0, 0, v[:, 2].min()])
        v = v * (stature / v[:, 2].max())
        views.append(_render(v, faces, side, rng))

    # Peso informado pelo cliente nunca é exato
    x = features.vector(views[0], views[1], sex, stature, weight * rng.normal(1, 0.025))
    return x, np.array([measures[t] for t in TARGETS], dtype=np.float32)


def chunk(args) -> int:
    out, index = args
    path = out / f"lote-{index:05d}.npz"
    if path.exists():
        return index
    rng = np.random.default_rng(1000 + index)
    xs, ys = [], []
    while len(xs) < CHUNK:
        sample = _sample("female" if rng.random() < 0.5 else "male", rng)
        if sample:
            xs.append(sample[0])
            ys.append(sample[1])
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, x=np.stack(xs), y=np.stack(ys))
    tmp.replace(path)
    return index


def _init():
    os.nice(10)
    torch.set_num_threads(1)
    cv2.setNumThreads(1)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    count = int(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    chunks = [(out, i) for i in range(-(-count // CHUNK))]
    with Pool(workers, initializer=_init) as pool:
        for done, _ in enumerate(pool.imap_unordered(chunk, chunks), 1):
            print(f"{done}/{len(chunks)} lotes", flush=True)
