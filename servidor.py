import os
import uuid
import shutil
import subprocess
import time
import json
import threading
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename

# Inicialização do Flask
app = Flask(__name__)
CORS(app)

# Lock para evitar conflitos de execução simultânea
processing_lock = threading.Lock()

# Pastas
INPUT_IMAGES_FOLDER = "images"
OPENPOSE_MEDIA_FOLDER = os.path.join("openpose", "examples", "media")
SHAPY_KEYPOINTS_FOLDER = os.path.join("shapy", "samples", "openpose")
SHAPY_OUTPUT_FOLDER = "shapy/samples/shapy_fit_for_virtual_measurements"
SHAPY_MEASUREMENTS_FOLDER = "shapy/samples/virtual_measurements"

# Criação de pastas
os.makedirs(INPUT_IMAGES_FOLDER, exist_ok=True)
os.makedirs(OPENPOSE_MEDIA_FOLDER, exist_ok=True)
os.makedirs(SHAPY_KEYPOINTS_FOLDER, exist_ok=True)

# Extensões permitidas
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "bmp"}

# Medidas padrão
DEFAULT_MEASUREMENTS = {
    "mass":           {"value": 0, "unit": "kg"},
    "height":         {"value": 0, "unit": "m"},
    "chest":          {"value": 0, "unit": "m"},
    "waist":          {"value": 0, "unit": "m"},
    "hips":           {"value": 0, "unit": "m"},
    "under_bust":     {"value": 0, "unit": "m"},
    "head":           {"value": 0, "unit": "m"},
    "body_length":    {"value": 0, "unit": "m"},
    "arm_length":     {"value": 0, "unit": "m"},
    "shoulder_width": {"value": 0, "unit": "m"},
    "leg_length":     {"value": 0, "unit": "m"},
    "sleeve_length":  {"value": 0, "unit": "m"}
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def clear_folder(folder_path):
    if not os.path.exists(folder_path):
        return
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        try:
            if os.path.isfile(file_path) or os.path.islink(file_path):
                os.unlink(file_path)
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path)
        except Exception as e:
            print(f"Erro ao limpar {file_path}: {e}")

def process_image_file(image_path):
    destination = os.path.join(OPENPOSE_MEDIA_FOLDER, os.path.basename(image_path))
    shutil.move(image_path, destination)
    time.sleep(1)

    process = subprocess.run(
        ["python3.10", "process_pipeline_scaled.py"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )

    with open("pipeline_stdout.txt", "w", encoding="utf-8") as out_file:
        out_file.write(process.stdout.strip())
    with open("pipeline_stderr.txt", "w", encoding="utf-8") as err_file:
        err_file.write(process.stderr.strip())

    print("[STDOUT]", process.stdout)
    print("[STDERR]", process.stderr)

    if process.returncode != 0:
        raise Exception(process.stderr.strip())

    return json.loads(process.stdout)

@app.route("/process_image", methods=["POST"])
def process_image_endpoint():
    client_id = request.form.get("client_id")
    file = request.files.get("image")

    if not client_id or not file or file.filename == "" or not allowed_file(file.filename):
        return jsonify({
            "error": "Imagem inválida ou client_id ausente.",
            "measurements": DEFAULT_MEASUREMENTS
        })

    filename = secure_filename(f"{client_id}_{uuid.uuid4().hex}.jpg")
    image_path = os.path.join(INPUT_IMAGES_FOLDER, filename)

    try:
        file.save(image_path)
    except Exception as e:
        return jsonify({
            "error": f"Erro ao salvar imagem: {str(e)}",
            "measurements": DEFAULT_MEASUREMENTS
        })

    try:
        with processing_lock:
            clear_folder(SHAPY_MEASUREMENTS_FOLDER)
            clear_folder(SHAPY_OUTPUT_FOLDER)
            clear_folder(SHAPY_KEYPOINTS_FOLDER)

            measurements = process_image_file(image_path)

            clear_folder(SHAPY_MEASUREMENTS_FOLDER)
            clear_folder(SHAPY_OUTPUT_FOLDER)
            clear_folder(SHAPY_KEYPOINTS_FOLDER)
            clear_folder(OPENPOSE_MEDIA_FOLDER)
            clear_folder('shapy/samples/images')
            clear_folder('openpose/examples/media')
            print(measurements)
            return jsonify(measurements)

    except Exception as e:
        print(f"[ERRO]: {str(e)}")
        return jsonify({
            "error": f"Erro no processamento: {str(e)}",
            "measurements": DEFAULT_MEASUREMENTS
        })

@app.route("/", methods=["GET"])
def index():
    return "🧵 API de medição corporal com IA está online."

@app.route("/status", methods=["GET"])
def status():
    return {"status": "ok"}

if __name__ == "__main__":
    try:
        subprocess.Popen(["/usr/local/bin/ngrok", "http", "--domain=virfi.ngrok.app", "5000"])
        time.sleep(3)
    except Exception as e:
        print(f"[NGROK ERRO]: {e}")

    app.run(host="0.0.0.0", port=5000)
