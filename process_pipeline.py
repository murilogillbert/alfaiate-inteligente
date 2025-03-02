import os
import shutil
import asyncio
import aiofiles
import time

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
        print(f"Erro ao executar comando: {e}")
        return None

async def move_file(src, dest, semaphore):
    """Move um arquivo de forma assíncrona com controle de concorrência."""
    async with semaphore:
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            await asyncio.to_thread(shutil.move, src, dest)
        except Exception as e:
            print(f"Erro ao mover {src} para {dest}: {e}")

async def process_pipeline():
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
    
    # Executar OpenPose de forma assíncrona
    await run_command(f"python3.10 {os.path.join(openpose_dir, 'examples/tutorial_api_python/04_keypoints_from_images.py')} "
                      f"--image_dir {openpose_image_dir} --output_dir {openpose_output_json} --no_display")
    
    json_files = {os.path.splitext(f)[0]: f for f in os.listdir(openpose_output_json) if f.endswith('.json')}
    image_files = {os.path.splitext(f)[0]: f for f in os.listdir(openpose_image_dir) if f.endswith('.jpg')}
    
    file_mapping = [(json_files[key], image_files[key]) for key in json_files.keys() & image_files.keys()]
    
    move_tasks = [
        move_file(os.path.join(openpose_output_json, json_file), os.path.join(shapy_json_dir, json_file), semaphore)
        for json_file, _ in file_mapping
    ] + [
        move_file(os.path.join(openpose_image_dir, image_file), os.path.join(shapy_image_dir, image_file), semaphore)
        for _, image_file in file_mapping
    ]
    
    await asyncio.gather(*move_tasks)
    
    # Executar Shapy
    os.chdir(os.path.join(shapy_dir, "regressor"))
    await run_command(
        f"python3.10 demo.py --split test --datasets openpose --output-folder samples/shapy_fit/ "
        f"--exp-cfg configs/b2a_expose_hrnet_demo.yaml --exp-opts output_folder=../data/trained_models/shapy/SHAPY_A "
        f"part_key=pose datasets.pose.openpose.data_folder=../samples "
        f"datasets.pose.openpose.img_folder=images datasets.pose.openpose.keyp_folder=openpose "
        f"datasets.batch_size=1 datasets.pose_shape_ratio=1.0"
    )
    os.chdir(base_dir)
    
    npz_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".npz")]
    ply_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".ply")]
    
    move_tasks = [
        move_file(os.path.join(shapy_output_dir, file), os.path.join(virtual_meas_dir, file), semaphore)
        for file in npz_files + ply_files
    ]
    await asyncio.gather(*move_tasks)
    
    # Executar medições virtuais
    os.chdir(os.path.join(shapy_dir, "measurements"))
    await run_command(
        f"python3.10 virtual_measurements.py --input-folder ../samples/shapy_fit_for_virtual_measurements/ "
        f"--output-folder ../samples/virtual_measurements/"
    )
    os.chdir(base_dir)
    
    print(f"Processamento concluído em {time.perf_counter() - start_time:.2f} segundos.")

if __name__ == "__main__":
    asyncio.run(process_pipeline())
