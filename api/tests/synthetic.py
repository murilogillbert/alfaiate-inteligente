"""Renderiza silhuetas de corpos conhecidos para testar o ajuste sem fotos reais."""
import numpy as np
import cv2
import torch

from app.body.model import get_body


def render(sex: str, params: dict, stature: float, view: str, distance: float = 3.0):
    body = get_body(sex)
    with torch.no_grad():
        v, _ = body.mesh(params, stature)
    v = v.numpy()
    faces = body.model.faces.numpy()
    if view == "side":
        # Na foto de lado os braços ficam junto ao corpo, dentro do contorno do tronco
        torso = set(body.torso_vertices.tolist())
        faces = [f for f in faces if all(int(i) in torso for i in f)]
    horizontal, depth = (v[:, 0], v[:, 1]) if view == "front" else (v[:, 1], -v[:, 0])
    size, focal, cam_z = 1600, 2400.0, stature / 2
    zc = distance + depth
    u = size / 2 + focal * horizontal / zc
    w = size / 2 - focal * (v[:, 2] - cam_z) / zc
    pts = np.stack([u, w], axis=1)
    mask = np.zeros((size, size), np.uint8)
    for face in faces:
        cv2.fillConvexPoly(mask, pts[face].astype(np.int32), 1)
    return mask.astype(bool), size / 2
