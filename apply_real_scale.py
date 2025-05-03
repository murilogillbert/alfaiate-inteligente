import json
import numpy as np
import trimesh
from pathlib import Path
import sys

# === Diretórios de entrada ===
json_dir = Path("shapy/samples/openpose")
ply_dir  = Path("shapy/samples/shapy_fit_for_virtual_measurements")

# === Distância real média entre olhos (em cm) ===
eye_real_cm = 2.4

# === Processa todos os JSONs da pasta de keypoints ===
for json_path in json_dir.glob("*.json"):
    base_name = json_path.stem
    ply_path = ply_dir / f"{base_name}.ply"

    if not ply_path.exists():
        print(f"[IGNORADO] PLY não encontrado para: {base_name}")
        continue

    try:
        # Carrega keypoints
        with open(json_path) as f:
            keypoints = json.load(f)['people'][0]['pose_keypoints_2d']

        # Extrai posição dos olhos (BODY_25: 15 = olho dir., 16 = olho esq.)
        x1, y1 = keypoints[15*3], keypoints[15*3 + 1]
        x2, y2 = keypoints[16*3], keypoints[16*3 + 1]

        # Calcula distância e fator de escala
        eye_pixel_dist = np.hypot(x2 - x1, y2 - y1)
        if eye_pixel_dist < 1e-3:
            print(f"[ERRO] Distância entre olhos inválida para {base_name}")
            continue

        cm_per_unit = eye_real_cm / eye_pixel_dist

        # Aplica a escala na malha
        mesh = trimesh.load(ply_path, process=False)
        mesh.vertices *= cm_per_unit
        mesh.export(ply_path)

        print(f"[OK] Escalado: {base_name} — fator: {cm_per_unit:.4f} cm/u")

    except Exception as e:
        print(f"[ERRO] Falha ao processar {base_name}: {e}")
