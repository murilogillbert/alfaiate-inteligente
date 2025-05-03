from ultralytics import YOLO
import cv2
import mediapipe as mp
import json
import numpy as np
from pathlib import Path
import sys

# === YOLOv8 model ===
yolo_model = YOLO("yolov8n.pt")

# === MediaPipe FaceMesh ===
mp_face_mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=True)

# === Caminho da imagem ===
image_dir = Path("openpose/examples/media")
image_files = list(image_dir.glob("*.jpg"))

if not image_files:
    print("[ERRO] Nenhuma imagem encontrada em /openpose/examples/media")
    sys.exit(1)

image_path = image_files[0]
img = cv2.imread(str(image_path))

if img is None:
    print(f"[ERRO] Falha ao carregar imagem: {image_path}")
    sys.exit(1)

# === 1. Detecta bounding box do corpo ===
results = yolo_model(img)
if not results[0].boxes:
    print("[ERRO] Nenhuma pessoa detectada na imagem.")
    sys.exit(1)

bbox = results[0].boxes.xyxy.cpu().numpy()[0].astype(int)
x1, y1, x2, y2 = bbox
body_crop = img[y1:y2, x1:x2]
cx = (x1 + x2) / 2
cy = (y1 + y2) / 2

# === 2. Detecta rosto (topo da bounding box) ===
face_crop = img[y1:y1+int((y2 - y1) * 0.3), x1:x2]
rgb_face = cv2.cvtColor(face_crop, cv2.COLOR_BGR2RGB)
results = mp_face_mesh.process(rgb_face)

if results.multi_face_landmarks:
    landmarks = results.multi_face_landmarks[0].landmark
    ih, iw = face_crop.shape[:2]
    eye_left  = np.array([landmarks[33].x * iw, landmarks[33].y * ih])
    eye_right = np.array([landmarks[263].x * iw, landmarks[263].y * ih])
    eye_px_dist = np.linalg.norm(eye_left - eye_right)
    cm_per_px = 2.4 / eye_px_dist

    print(f"Imagem: {image_path.name}")
    print(f"Distância entre olhos (px): {eye_px_dist:.2f}")
    print(f"Fator de escala (cm/px): {cm_per_px:.4f}")
else:
    print("[ERRO] Não foi possível detectar os olhos com MediaPipe.")
    sys.exit(1)

# === 3. Gera 25 keypoints BODY_25 com base na bounding box ===
keypoints = [
    cx, y1 + (y2 - y1) * 0.1, 0.9,     # 0 - nariz
    cx - 15, y1 + 5, 0.9,              # 1 - olho esq
    cx + 15, y1 + 5, 0.9,              # 2 - olho dir
    cx - 25, y1 + 10, 0.8,             # 3 - orelha esq
    cx + 25, y1 + 10, 0.8,             # 4 - orelha dir
    x1, cy - 50, 0.9,                  # 5 - ombro esq
    x2, cy - 50, 0.9,                  # 6 - ombro dir
    x1, cy, 0.9,                       # 7 - cotovelo esq
    x2, cy, 0.9,                       # 8 - cotovelo dir
    x1, cy + 50, 0.9,                  # 9 - pulso esq
    x2, cy + 50, 0.9,                  # 10 - pulso dir
    x1, y2, 0.9,                       # 11 - quadril esq
    x2, y2, 0.9,                       # 12 - quadril dir
    x1, y2 + 60, 0.9,                  # 13 - joelho esq
    x2, y2 + 60, 0.9,                  # 14 - joelho dir
    x1, y2 + 120, 0.9,                 # 15 - tornozelo esq
    x2, y2 + 120, 0.9,                 # 16 - tornozelo dir
    cx - 15, y1 + 5, 0.9,              # 17 - olho esq (face)
    cx + 15, y1 + 5, 0.9,              # 18 - olho dir (face)
    cx - 25, y1 + 10, 0.8,             # 19 - orelha esq (face)
    cx + 25, y1 + 10, 0.8,             # 20 - orelha dir (face)
    x1 + 10, y2 + 130, 0.8,            # 21 - dedão pé esq
    x2 - 10, y2 + 130, 0.8,            # 22 - dedão pé dir
    x1 + 5, y2 + 110, 0.8,             # 23 - calcanhar esq
    x2 - 5, y2 + 110, 0.8              # 24 - calcanhar dir
]
keypoints = [float(x) for x in keypoints]

# === 4. Formata JSON no estilo OpenPose v1.3 ===
output_json = {
    "version": 1.3,
    "people": [{
        "person_id": [-1],
        "pose_keypoints_2d": keypoints,
        "face_keypoints_2d": [],
        "hand_left_keypoints_2d": [],
        "hand_right_keypoints_2d": [],
        "pose_keypoints_3d": [],
        "face_keypoints_3d": [],
        "hand_left_keypoints_3d": [],
        "hand_right_keypoints_3d": []
    }]
}

# === 5. Salva o JSON ===
output_dir = Path("openpose/output_json")
output_dir.mkdir(parents=True, exist_ok=True)
json_path = output_dir / f"{image_path.stem}.json"

with open(json_path, "w") as f:
    json.dump(output_json, f)
    print(f"[OK] JSON salvo em: {json_path}")
