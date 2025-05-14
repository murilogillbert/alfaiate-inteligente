from ultralytics import YOLO
import cv2
import mediapipe as mp
import json
import numpy as np
from pathlib import Path
import sys
import os

def main():
    try:
        # === Redirect MediaPipe initialization logs ===
        # This helps reduce the noise in the console output
        os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'  # Suppress TensorFlow logging
        
        # === YOLOv8 model ===
        print("[INFO] Loading YOLOv8 model...")
        yolo_model = YOLO("yolov8n.pt")

        # === MediaPipe FaceMesh ===
        print("[INFO] Initializing MediaPipe FaceMesh...")
        mp_face_mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=True,
                                                      max_num_faces=1,
                                                      refine_landmarks=True,
                                                      min_detection_confidence=0.5)

        # === Caminho da imagem ===
        image_dir = Path("openpose/examples/media")
        print(f"[INFO] Procurando imagens em: {image_dir}")
        
        # Verificar se o diretório existe
        if not image_dir.exists():
            print(f"[ERRO] Diretório não encontrado: {image_dir}")
            return 1
            
        image_files = list(image_dir.glob("*.jpg"))

        if not image_files:
            print("[ERRO] Nenhuma imagem encontrada em /openpose/examples/media")
            return 1

        image_path = image_files[0]
        print(f"[INFO] Processando imagem: {image_path}")
        img = cv2.imread(str(image_path))

        if img is None:
            print(f"[ERRO] Falha ao carregar imagem: {image_path}")
            return 1

        # === 1. Detecta bounding box do corpo ===
        print("[INFO] Detectando pessoa com YOLOv8...")
        results = yolo_model(img, classes=0)  # Classe 0 é pessoa
        
        if not results[0].boxes:
            print("[ERRO] Nenhuma pessoa detectada na imagem.")
            return 1

        # Pegue a caixa com maior confiança
        confidences = results[0].boxes.conf.cpu().numpy()
        boxes = results[0].boxes.xyxy.cpu().numpy()
        best_idx = np.argmax(confidences)
        
        bbox = boxes[best_idx].astype(int)
        x1, y1, x2, y2 = bbox
        
        # Garantir que a bounding box não está fora da imagem
        height, width = img.shape[:2]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(width, x2), min(height, y2)
        
        body_crop = img[y1:y2, x1:x2]
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2

        # === 2. Detecta rosto (topo da bounding box) ===
        print("[INFO] Detectando pontos faciais com MediaPipe...")
        face_height = int((y2 - y1) * 0.3)
        face_crop = img[max(0, y1):min(height, y1+face_height), max(0, x1):min(width, x2)]
        
        if face_crop.size == 0:
            print("[ERRO] Recorte facial inválido - ajuste a bounding box.")
            return 1
            
        rgb_face = cv2.cvtColor(face_crop, cv2.COLOR_BGR2RGB)
        results = mp_face_mesh.process(rgb_face)

        if results.multi_face_landmarks:
            landmarks = results.multi_face_landmarks[0].landmark
            ih, iw = face_crop.shape[:2]
            
            # Usando pontos específicos para os olhos (índices do MediaPipe FaceMesh)
            eye_left = np.array([landmarks[33].x * iw, landmarks[33].y * ih])
            eye_right = np.array([landmarks[263].x * iw, landmarks[263].y * ih])
            eye_px_dist = np.linalg.norm(eye_left - eye_right)
            cm_per_px = 2.4 / eye_px_dist

            print(f"[INFO] Imagem: {image_path.name}")
            print(f"[INFO] Distância entre olhos (px): {eye_px_dist:.2f}")
            print(f"[INFO] Fator de escala (cm/px): {cm_per_px:.4f}")
        else:
            print("[ERRO] Não foi possível detectar os olhos com MediaPipe.")
            return 1

        # === 3. Gera 25 keypoints BODY_25 com base na bounding box ===
        print("[INFO] Gerando keypoints no formato BODY_25...")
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
            
        # === 6. Opcionalmente, visualize os resultados ===
        # Descomente para visualizar
        """
        viz_img = img.copy()
        # Desenhe a bounding box
        cv2.rectangle(viz_img, (x1, y1), (x2, y2), (0, 255, 0), 2)
        
        # Desenhe os keypoints
        for i in range(0, len(keypoints), 3):
            x, y, conf = keypoints[i], keypoints[i+1], keypoints[i+2]
            if conf > 0.5:
                cv2.circle(viz_img, (int(x), int(y)), 5, (0, 0, 255), -1)
                
        cv2.imwrite("debug_keypoints.jpg", viz_img)
        print("[INFO] Imagem de debug salva como debug_keypoints.jpg")
        """
        
        return 0
        
    except Exception as e:
        print(f"[ERRO] Ocorreu uma exceção: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)