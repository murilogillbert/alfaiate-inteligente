import os
import shutil
import asyncio
import aiofiles
import time
import sys
import json
import numpy as np
import trimesh

async def run_command(command):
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
    async with semaphore:
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            await asyncio.to_thread(shutil.move, src, dest)
        except Exception as e:
            print(f"Erro ao mover {src} para {dest}: {e}", file=sys.stderr)
            raise

async def apply_real_scale_to_mesh(ply_path, json_path, eye_cm=2.4):
    try:
        with open(json_path) as f:
            keypoints = json.load(f)['people'][0]['pose_keypoints_2d']

        x1, y1 = keypoints[15*3], keypoints[15*3 + 1]
        x2, y2 = keypoints[16*3], keypoints[16*3 + 1]

        eye_pixel_dist = np.hypot(x2 - x1, y2 - y1)
        cm_per_unit = eye_cm / eye_pixel_dist

        mesh = trimesh.load(ply_path, process=False)
        mesh.vertices *= cm_per_unit

        mesh.export(ply_path)
        print(f"Malha escalada sobrescrita em: {ply_path}")
    except Exception as e:
        print(f"Erro ao aplicar escala realista: {e}", file=sys.stderr)

async def process_pipeline():
    try:
        start_time = time.perf_counter()
        semaphore = asyncio.Semaphore(5)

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

        script_path = os.path.join("keypoints_and_scale.py")
        await run_command(f'python3.10 "{script_path}"')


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

        npz_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".npz")]
        ply_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".ply")]
        move_tasks = [
            move_file(os.path.join(shapy_output_dir, file), os.path.join(virtual_meas_dir, file), semaphore)
            for file in npz_files + ply_files
        ]
        await asyncio.gather(*move_tasks)

        os.chdir(os.path.join(shapy_dir, "measurements"))
        await run_command(
            f"python3.10 virtual_measurements.py --input-folder ../samples/shapy_fit_for_virtual_measurements/ "
            f"--output-folder ../samples/virtual_measurements/"
        )
        os.chdir(current_dir)

        result_content = None
        if file_mapping:
            base_name = os.path.splitext(file_mapping[0][0])[0]
            json_path = os.path.join(shapy_json_dir, f"{base_name}.json")
            ply_path = os.path.join(virtual_meas_dir, f"{base_name}.ply")
            try:
                await apply_real_scale_to_mesh(ply_path, json_path)
            except Exception as e:
                print(f"Erro ao aplicar escala na malha: {e}", file=sys.stderr)

            target_file = os.path.join(virtual_meas_json_dir, f"{base_name}.json")
            try:
                async with aiofiles.open(target_file, mode='r') as f:
                    result_content = await f.read()
            except Exception as e:
                print(f"Erro ao ler resultados: {e}", file=sys.stderr)

        if result_content is None:
            result_content = "{}"

        total_time = time.perf_counter() - start_time
        print(f"Processamento concluído em {total_time:.2f} segundos.", file=sys.stderr)

        sys.stdout.write(result_content)
        sys.stdout.flush()

    except Exception as e:
        error_response = json.dumps({"error": str(e)})
        sys.stdout.write(error_response)
        sys.stdout.flush()

if __name__ == "__main__":
    asyncio.run(process_pipeline())