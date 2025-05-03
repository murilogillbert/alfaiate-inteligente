import os
import uuid
import shutil
import subprocess
import time
import json
import threading
from flask import Flask, request, jsonify
from werkzeug.utils import secure_filename
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # Abre o CORS para todas as origens

# Lock global para enfileirar os processamentos
processing_lock = threading.Lock()

# Configurações e paths para o sistema
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "bmp"}
INPUT_IMAGES_FOLDER = "images"
OPENPOSE_MEDIA_FOLDER = os.path.join("openpose", "examples", "media")
SHAAPY_OPENPOSE_FOLDER = os.path.join("shapy", "samples", "openpose")

# Resposta padrão com valores zerados (fallback)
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

# Cria as pastas necessárias, se elas não existirem
os.makedirs(INPUT_IMAGES_FOLDER, exist_ok=True)
os.makedirs(OPENPOSE_MEDIA_FOLDER, exist_ok=True)
os.makedirs(SHAAPY_OPENPOSE_FOLDER, exist_ok=True)

def allowed_file(filename):
    """Verifica se o arquivo possui extensão permitida."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def clear_folder(folder_path):
    """Remove todos os arquivos e subpastas do diretório especificado."""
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
            print(f"Falha ao excluir {file_path}: {e}")


def process_image_file(image_path):
    """
    Processa a imagem conforme a fila:
      1. Move a imagem para a pasta de entrada do OpenPose.
      2. Aguarda atualização do sistema de arquivos.
      3. Executa o process_pipeline.py via subprocess.
      4. Limpa a pasta de saída do Shapy.
      5. Retorna o JSON de resultado.
    """
    destination = os.path.join(OPENPOSE_MEDIA_FOLDER, os.path.basename(image_path))
    shutil.move(image_path, destination)
    time.sleep(1)

    process = subprocess.run(
        ["python3.10", "process_pipeline.py"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    if process.returncode != 0:
        raise Exception(process.stderr)

    clear_folder(SHAAPY_OPENPOSE_FOLDER)
    return json.loads(process.stdout)


@app.route("/process_image", methods=["POST"])
def process_image_endpoint():
    """
    Endpoint para processar imagem.
    Retorna apenas o dicionário de medições, ou valores zerados em fallback.
    """
    client_id = request.form.get("client_id")
    file = request.files.get("image")

    # Fallback: retorna valores zerados se faltar client_id ou imagem inválida
    if not client_id or not file or file.filename == "" or not allowed_file(file.filename):
        return jsonify(DEFAULT_MEASUREMENTS), 200

    # Salva a imagem com nome único
    unique_filename = f"{client_id}_{uuid.uuid4().hex}.jpg"
    input_path = os.path.join(INPUT_IMAGES_FOLDER, unique_filename)
    try:
        file.save(input_path)
    except Exception as e:
        print(f"Erro ao salvar a imagem: {e}")
        return jsonify(DEFAULT_MEASUREMENTS), 200

    # Processamento com fila (lock)
    try:
        with processing_lock:
            clear_folder(SHAAPY_OPENPOSE_FOLDER)
            measurements = process_image_file(input_path)
            clear_folder('shapy/samples/virtual_measurements')
            clear_folder('shapy/samples/shapy_fit_for_virtual_measurements')
    except Exception as e:
        print(f"Erro durante o processamento: {e}")
        return jsonify(DEFAULT_MEASUREMENTS), 200

    # Sucesso: retorna medições reais
    return jsonify(measurements), 200


@app.route("/", methods=["GET"])
def index():
    return "Iterator API is running."


@app.route("/hello", methods=['GET'])
def hello():
    return jsonify({"result": "Hello milord!"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
