from flask import Flask, Response, request, jsonify
from flask_cors import CORS
import os
import time
import json
from process_pipeline import process_pipeline as run_pipeline  # Importa o pipeline existente

app = Flask(__name__)

# Ativando o CORS para todas as rotas
CORS(app)

# Caminho da pasta para salvar as imagens recebidas
UPLOAD_FOLDER = os.path.join(os.getcwd(), "openpose/examples/media")
JSON_OUTPUT_FOLDER = os.path.join(os.getcwd(), "shapy/samples/virtual_measurements")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.route('/process', methods=['POST'])
def process_image():
    """Recebe uma imagem, salva, executa o pipeline e retorna o JSON gerado."""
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

        # Localizar o JSON gerado
        json_filename = os.path.splitext(file.filename)[0] + ".json"
        json_path = os.path.join(JSON_OUTPUT_FOLDER, json_filename)
        
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"JSON de saída não encontrado: {json_path}")
        
        # Ler o conteúdo do JSON gerado
        with open(json_path, 'r') as json_file:
            json_data = json.load(json_file)

        # Retornar o JSON como resposta
        return jsonify({
            "message": "Processamento concluído com sucesso!",
            "execution_time": f"{elapsed_time:.2f} segundos",
            "processed_image": file.filename,
            "measurements": json_data
        }), 200
    except Exception as e:
        print(f"Erro durante o processamento: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/javascript", methods=["GET"])
@app.route("/api/javascript", methods=["GET"])
def get_javascript():
    js_code = """
    (function () {
        const state = {
            currentPage: 1,
        };

        // Cria o botão flutuante
        const createButton = () => {
            const button = document.createElement('div');
            button.id = 'floatingButton';
            button.innerText = '+';
            button.style.cssText = ''
                + 'position: fixed;'
                + 'bottom: 20px;'
                + 'right: 20px;'
                + 'width: 60px;'
                + 'height: 60px;'
                + 'background-color: #007bff;'
                + 'color: #fff;'
                + 'border-radius: 50%;'
                + 'display: flex;'
                + 'align-items: center;'
                + 'justify-content: center;'
                + 'cursor: pointer;'
                + 'font-size: 24px;'
                + 'box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);';
            button.addEventListener('click', toggleWidget);
            return button;
        };

        // Cria a janela expansível
        const createWidget = () => {
            const widget = document.createElement('div');
            widget.id = 'floatingWidget';
            widget.style.cssText = ''
                + 'position: fixed;'
                + 'bottom: 90px;'
                + 'right: 20px;'
                + 'width: 350px;'
                + 'background-color: #fff;'
                + 'border-radius: 8px;'
                + 'box-shadow: 0 4px 8px rgba(0, 0, 0, 0.2);'
                + 'display: none;'
                + 'z-index: 1000;';
            widget.innerHTML = `
                <div id="widgetContent" style="padding: 20px; font-family: Arial, sans-serif;">
                    <!-- Página 1 -->
                    <div class="page" data-page="1">
                        <h2>Alfaiate Inteligente</h2>
                        <p>Uma foto sua, uma roupa perfeita!</p>
                        <img src="https://via.placeholder.com/300" alt="Demonstração" style="width: 100%; border-radius: 5px;" />
                        <button id="startButton" style="margin-top: 10px; padding: 10px 15px; background-color: #007bff; color: #fff; border: none; border-radius: 5px; cursor: pointer;">Começar</button>
                    </div>
                    <!-- Página 2 -->
                    <div class="page" data-page="2" style="display: none;">
                        <h3>Instruções para a Foto</h3>
                        <p>Tire uma foto em um lugar bem iluminado, com roupas ajustadas.</p>
                        <img src="https://via.placeholder.com/300" alt="Demonstração de Pose" style="width: 100%; border-radius: 5px;" />
                        <button id="nextToPhotoButton" style="margin-top: 10px; padding: 10px 15px; background-color: #007bff; color: #fff; border: none; border-radius: 5px; cursor: pointer;">Vamos tirar a foto</button>
                    </div>
                    <!-- Página 3 -->
                    <div class="page" data-page="3" style="display: none;">
                        <h3>Envie sua Foto</h3>
                        <input type="file" id="photoInput" style="margin: 10px 0; display: block;" accept="image/*" />
                        <button id="sendPhotoButton" style="padding: 10px 15px; background-color: #007bff; color: #fff; border: none; border-radius: 5px; cursor: pointer;">Enviar Imagem</button>
                    </div>
                    <!-- Página 4 -->
                    <div class="page" data-page="4" style="display: none;">
                        <h3>Processando...</h3>
                        <div id="loadingAnimation" style="text-align: center; margin-top: 20px;">
                            <span style="font-size: 24px;">⏳</span>
                        </div>
                    </div>
                    <!-- Página 5 -->
                    <div class="page" data-page="5" style="display: none;">
                        <h3>Resultados</h3>
                        <div id="results" style="margin: 10px 0; font-size: 14px; color: #333;"></div>
                        <button id="bestClothesButton" style="margin-top: 10px; padding: 10px 15px; background-color: #007bff; color: #fff; border: none; border-radius: 5px; cursor: pointer;">Melhores Roupas</button>
                    </div>
                </div>
            `;
            document.body.appendChild(widget);
            return widget;
        };

        // Alterna entre expandir/retrair o widget
        const toggleWidget = () => {
            const widget = document.querySelector('#floatingWidget');
            if (widget) {
                widget.style.display = widget.style.display === 'none' ? 'block' : 'none';
            }
        };

        // Troca de página
        const switchPage = (pageNumber) => {
            const pages = document.querySelectorAll('.page');
            pages.forEach((page) => {
                page.style.display = page.getAttribute('data-page') === String(pageNumber) ? 'block' : 'none';
            });
            state.currentPage = pageNumber;
        };

        // Lida com o envio da imagem para a API
        const handleImageSubmission = async () => {
            const imageInput = document.querySelector('#photoInput');
            const responseDiv = document.querySelector('#results');

            if (imageInput && imageInput.files.length > 0) {
                const formData = new FormData();
                formData.append('image', imageInput.files[0]);

                switchPage(4); // Página de Loading

                try {
                    const response = await fetch('http://127.0.0.1:5000/process', {
                        method: 'POST',
                        body: formData,
                    });

                    if (response.ok) {
                        const jsonResponse = await response.json();

                        // Formata os resultados
                        const measurements = jsonResponse.measurements;
                        responseDiv.innerHTML = `
                            <p><strong>Tempo de Execução:</strong> ${jsonResponse.execution_time}</p>
                            <p><strong>Imagem Processada:</strong> ${jsonResponse.processed_image}</p>
                            <p><strong>Medidas:</strong></p>
                            <ul>
                                <li>Altura: ${(measurements.height.value * 100).toFixed(2)} cm</li>
                                <li>Peito: ${(measurements.chest.value * 100).toFixed(2)} cm</li>
                                <li>Cintura: ${(measurements.waist.value * 100).toFixed(2)} cm</li>
                                <li>Quadril: ${(measurements.hips.value * 100).toFixed(2)} cm</li>
                                <li>Massa: ${measurements.mass.value.toFixed(2)} kg</li>
                            </ul>
                        `;

                        switchPage(5); // Página de Resultados
                    } else {
                        responseDiv.innerText = `Erro ao processar a imagem.`;
                    }
                } catch (error) {
                    responseDiv.innerText = `Erro: ${error.message}`;
                }
            } else {
                alert('Por favor, selecione uma imagem!');
            }
        };

        // Inicializa o widget
        const initWidget = () => {
            const button = createButton();
            document.body.appendChild(button);

            const widget = createWidget();

            // Eventos de navegação
            document.querySelector('#startButton').addEventListener('click', () => switchPage(2));
            document.querySelector('#nextToPhotoButton').addEventListener('click', () => switchPage(3));
            document.querySelector('#sendPhotoButton').addEventListener('click', handleImageSubmission);
        };

        // Garante que o script execute após o carregamento da página
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', initWidget);
        } else {
            initWidget();
        }
    })();
    """
    return Response(js_code, mimetype="application/javascript")

if __name__ == '__main__':
    app.run(debug=True)
