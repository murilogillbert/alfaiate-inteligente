from flask import Flask, Response, request, jsonify
from flask_cors import CORS
import os
import time
from process_pipeline import process_pipeline as run_pipeline  # Importa o pipeline existente

app = Flask(__name__)

# Ativando o CORS para todas as rotas
CORS(app)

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

@app.route("/api/javascript", methods=["GET"])
def get_javascript():
    js_code = """
    (function() {
        // Add a floating button to the page
        const button = document.createElement('button');
        button.innerText = 'Open Modal';
        button.style.position = 'fixed';
        button.style.bottom = '20px';
        button.style.right = '20px';
        button.style.padding = '10px 20px';
        button.style.backgroundColor = '#007bff';
        button.style.color = '#fff';
        button.style.border = 'none';
        button.style.borderRadius = '5px';
        button.style.cursor = 'pointer';
        document.body.appendChild(button);

        // Create modal structure
        const modal = document.createElement('div');
        modal.style.position = 'fixed';
        modal.style.top = '50%';
        modal.style.left = '50%';
        modal.style.transform = 'translate(-50%, -50%)';
        modal.style.backgroundColor = '#fff';
        modal.style.padding = '20px';
        modal.style.boxShadow = '0 4px 8px rgba(0, 0, 0, 0.1)';
        modal.style.borderRadius = '8px';
        modal.style.display = 'none';
        modal.style.zIndex = '1000';
        modal.innerHTML = `
            <h2>Upload your image</h2>
            <input type="file" id="imageInput" />
            <button id="submitImage">Submit</button>
            <div id="response" style="margin-top: 20px; color: #333;"></div>
        `;
        document.body.appendChild(modal);

        // Open modal on button click
        button.addEventListener('click', () => {
            modal.style.display = 'block';
        });

        // Handle image submission
        const submitButton = modal.querySelector('#submitImage');
        submitButton.addEventListener('click', async () => {
            const imageInput = modal.querySelector('#imageInput');
            const responseDiv = modal.querySelector('#response');
            
            if (imageInput.files.length > 0) {
                const formData = new FormData();
                formData.append('image', imageInput.files[0]);

                try {
                    const response = await fetch('http://127.0.0.1:5000/process', {
                        method: 'POST',
                        body: formData
                    });

                    if (response.ok) {
                        const jsonResponse = await response.json();
                        responseDiv.innerText = JSON.stringify(jsonResponse, null, 2);
                    } else {
                        const errorResponse = await response.json();
                        responseDiv.innerText = `Error: ${errorResponse.error}`;
                    }
                } catch (error) {
                    responseDiv.innerText = `Error: ${error.message}`;
                }
            } else {
                alert('Please select an image!');
            }
        });

        // Close modal on outside click
        window.addEventListener('click', (e) => {
            if (e.target === modal) {
                modal.style.display = 'none';
            }
        });
    })();
    """
    return Response(js_code, mimetype="application/javascript")

if __name__ == '__main__':
    app.run(debug=True)
