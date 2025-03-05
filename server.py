import os
import asyncio
import GPUtil
from flask import Flask, request, jsonify
from concurrent.futures import ThreadPoolExecutor

app = Flask(__name__)

# Obtém todas as GPUs disponíveis
gpus = GPUtil.getGPUs()
gpu_count = len(gpus)
gpu_locks = [asyncio.Semaphore(1) for _ in range(gpu_count)]  # Permite 1 processo por GPU

executor = ThreadPoolExecutor(max_workers=gpu_count)  # Controla subprocessos

memory_limit_gb = 4  # Limite de memória disponível para cada requisição


def find_available_gpu():
    """Encontra uma GPU que tenha pelo menos 4GB de memória disponível."""
    available_gpus = GPUtil.getAvailable(order="memory", limit=gpu_count, maxMemory=memory_limit_gb)
    return available_gpus[0] if available_gpus else None


async def run_pipeline_on_gpu(gpu_id):
    """Executa `process_pipeline.py` na GPU especificada."""
    command = (
        f"CUDA_VISIBLE_DEVICES={gpu_id} PYTORCH_CUDA_ALLOC_CONF=garbage_collection_threshold:0.9,max_split_size_mb:512 "
        "python3.10 process_pipeline.py"
    )
    process = await asyncio.create_subprocess_shell(command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    stdout, stderr = await process.communicate()
    return stdout.decode(), stderr.decode()


async def async_run_pipeline():
    """Executa o pipeline em uma GPU disponível."""
    while True:
        gpu_id = find_available_gpu()
        if gpu_id is not None:
            break
        await asyncio.sleep(1)  # Aguarda uma GPU liberar memória

    async with gpu_locks[gpu_id]:  # Bloqueia a GPU até o fim do processamento
        stdout, stderr = await run_pipeline_on_gpu(gpu_id)

    return {"gpu_used": gpu_id, "output": stdout, "error": stderr}


@app.route("/run", methods=["POST"])
def run_pipeline():
    """Inicia o processamento de forma assíncrona."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    result = loop.run_until_complete(async_run_pipeline())  # Executa a versão assíncrona
    return jsonify(result)


@app.route("/teste", methods=["POST"])
def teste():
    """Recebe uma imagem e retorna um JSON fixo com medidas antropométricas simuladas."""
    if "file" not in request.files:
        return jsonify({"error": "Nenhuma imagem enviada"}), 400

    file = request.files["file"]
    
    # Simulação de resposta fixa com medidas antropométricas
    response_data = {
        "mass": {"value": 108.0360336303711, "unit": "kg"},
        "height": {"value": 1.8122096061706543, "unit": "m"},
        "chest": {"value": 0.9620274305343628, "unit": "m"},
        "waist": {"value": 0.8182743191719055, "unit": "m"},
        "hips": {"value": 0.9570677876472473, "unit": "m"},
        "under_bust": {"value": 0.9620274305343628, "unit": "m"},
        "head": {"value": 0.05361111834645271, "unit": "m"},
        "body_length": {"value": 0.654809296131134, "unit": "m"},
        "arm_length": {"value": 0.5211310386657715, "unit": "m"},
        "shoulder_width": {"value": 0.36820197105407715, "unit": "m"},
        "leg_length": {"value": 0.853194534778595, "unit": "m"},
        "sleeve_length": {"value": 0.5211310386657715, "unit": "m"}
    }

    return jsonify(response_data)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
