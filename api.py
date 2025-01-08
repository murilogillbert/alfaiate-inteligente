from flask import Flask, request, jsonify
import os
import time
from process_pipeline import process_pipeline as run_pipeline  # Importa o pipeline existente

app = Flask(__name__)

# Caminho da pasta para salvar as imagens recebidas
UPLOAD_FOLDER = os.path.join(os.getcwd(), "openpose/examples/media")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.route('/process', methods=['POST'])
def process_image():
    """Recebe uma imagem, salva e inicia o pipeline de processamento."""
    if 'image' not in request.files:
        return jsonify({"error": "Nenhuma imagem foi enviada."}), 400

    file = request.files['image']
    
    if file.filename == '':
        return jsonify({"error": "Nome do arquivo inválido."}), 400
    
    # Salvar imagem na pasta de entrada do OpenPose
    file_path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(file_path)
    print(f"Imagem salva em: {file_path}")
    
    try:
        # Executar o pipeline principal
        start_time = time.time()
        run_pipeline()
        elapsed_time = time.time() - start_time

        return jsonify({
            "message": "Processamento concluído com sucesso!",
            "execution_time": f"{elapsed_time:.2f} segundos",
            "processed_image": file.filename,
            "output_folder": "openpose/examples/media"
        }), 200
    except Exception as e:
        print(f"Erro durante o processamento: {str(e)}")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
<<<<<<< HEAD
    app.run(debug=True)
=======
    app.run(debug=True)
>>>>>>> 0787530660b1a3ac0519743e4dd7794b4681eed2
