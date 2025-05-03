import os
import shutil
import asyncio
import aiofiles
import time
import sys
import json

async def run_command(command):
    """Executa um comando assíncrono no terminal com tratamento de erros."""
    try:
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        if process.returncode != 0:
            raise RuntimeError(f"Erro ao executar {command}: {stderr.decode()}")
        return stdout.decode()
    except Exception as e:
        print(f"Erro ao executar comando: {e}", file=sys.stderr)
        raise

async def move_file(src, dest, semaphore):
    """Move um arquivo de forma assíncrona com controle de concorrência."""
    async with semaphore:
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            await asyncio.to_thread(shutil.move, src, dest)
        except Exception as e:
            print(f"Erro ao mover {src} para {dest}: {e}", file=sys.stderr)
            raise

async def process_pipeline():
    try:
        start_time = time.perf_counter()
        semaphore = asyncio.Semaphore(5)  # Limita a concorrência para evitar sobrecarga

        base_dir = os.getcwd()
        openpose_dir = os.path.join(base_dir, "openpose")
        shapy_dir = os.path.join(base_dir, "shapy")
        openpose_output_json = os.path.join(openpose_dir, "output_json")
        openpose_image_dir = os.path.join(openpose_dir, "examples/media")
        shapy_json_dir = os.path.join(shapy_dir, "samples/openpose")
        shapy_image_dir = os.path.join(shapy_dir, "samples/images")
        shapy_output_dir = os.path.join(shapy_dir, "regressor/samples/shapy_fit")
        virtual_meas_dir = os.path.join(shapy_dir, "samples/shapy_fit_for_virtual_measurements")
        virtual_meas_json_dir = os.path.join(shapy_dir, "samples/virtual_measurements")

        # Executa o OpenPose para extrair keypoints
        await run_command(
            f"python3.10 {os.path.join(openpose_dir, 'examples/tutorial_api_python/04_keypoints_from_images.py')} "
            f"--image_dir {openpose_image_dir} --output_dir {openpose_output_json} --no_display"
        )

        # Mapeia os arquivos JSON e as imagens (chave: nome base do arquivo)
        json_files = {os.path.splitext(f)[0]: f for f in os.listdir(openpose_output_json) if f.endswith('.json')}
        image_files = {os.path.splitext(f)[0]: f for f in os.listdir(openpose_image_dir) if f.endswith('.jpg')}
        file_mapping = [(json_files[key], image_files[key]) for key in json_files.keys() & image_files.keys()]

        # Move os arquivos para as pastas do Shapy
        move_tasks = [
            move_file(os.path.join(openpose_output_json, json_file),
                      os.path.join(shapy_json_dir, json_file), semaphore)
            for json_file, _ in file_mapping
        ] + [
            move_file(os.path.join(openpose_image_dir, image_file),
                      os.path.join(shapy_image_dir, image_file), semaphore)
            for _, image_file in file_mapping
        ]
        await asyncio.gather(*move_tasks)

        # Executa o Shapy para regressão e ajuste
        current_dir = os.getcwd()
        os.chdir(os.path.join(shapy_dir, "regressor"))
        await run_command(
            f"python3.10 demo.py --split test --datasets openpose --output-folder samples/shapy_fit/ "
            f"--exp-cfg configs/b2a_expose_hrnet_demo.yaml --exp-opts output_folder=../data/trained_models/shapy/SHAPY_A "
            f"part_key=pose datasets.pose.openpose.data_folder=../samples "
            f"datasets.pose.openpose.img_folder=images datasets.pose.openpose.keyp_folder=openpose "
            f"datasets.batch_size=1 datasets.pose_shape_ratio=1.0"
        )
        os.chdir(current_dir)

        # Move arquivos de saída (.npz e .ply) para a pasta de medições virtuais
        npz_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".npz")]
        ply_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".ply")]
        move_tasks = [
            move_file(os.path.join(shapy_output_dir, file),
                      os.path.join(virtual_meas_dir, file), semaphore)
            for file in npz_files + ply_files
        ]
        await asyncio.gather(*move_tasks)

        # Executa as medições virtuais para gerar o JSON com os resultados
        os.chdir(os.path.join(shapy_dir, "measurements"))
        await run_command(
            f"python3.10 virtual_measurements.py --input-folder ../samples/shapy_fit_for_virtual_measurements/ "
            f"--output-folder ../samples/virtual_measurements/"
        )
        os.chdir(current_dir)

        # Busca o arquivo JSON gerado na pasta de medições virtuais
        result_content = None
        for file_name in os.listdir(virtual_meas_json_dir):
            if file_name.endswith(".json"):
                target_file = os.path.join(virtual_meas_json_dir, file_name)
                try:
                    async with aiofiles.open(target_file, mode='r') as f:
                        result_content = await f.read()
                    break  # Utiliza o primeiro arquivo encontrado
                except Exception as e:
                    print(f"Erro ao ler o arquivo {target_file}: {e}", file=sys.stderr)

        if result_content is None:
            result_content = "{}"  # Se nenhum JSON foi encontrado, retorna um JSON vazio

        total_time = time.perf_counter() - start_time
        print(f"Processamento concluído em {total_time:.2f} segundos.", file=sys.stderr)

        # Emite somente o conteúdo JSON para stdout
        sys.stdout.write(result_content)
        sys.stdout.flush()

    except Exception as e:
        # Caso ocorra um erro inesperado, emite um JSON com a mensagem do erro
        error_response = json.dumps({"error": str(e)})
        sys.stdout.write(error_response)
        sys.stdout.flush()

if __name__ == "__main__":
    asyncio.run(process_pipeline())
