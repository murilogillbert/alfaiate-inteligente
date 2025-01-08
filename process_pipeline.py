import os
import shutil
import subprocess
import time


def run_command(command):
    """Executa um comando no terminal e verifica erros."""
    result = subprocess.run(command, shell=True)
    if result.returncode != 0:
        raise RuntimeError(f"Erro ao executar o comando: {command}")


def move_file(src, dest):
    """Move um arquivo para outro diretório."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(src, dest)


def process_pipeline():
    """Automatiza o fluxo de processamento completo e mede o tempo de execução."""
    start_time = time.time()  # Início do timer

    base_dir = os.getcwd()
    openpose_dir = os.path.join(base_dir, "openpose")
    shapy_dir = os.path.join(base_dir, "shapy")

    # Diretórios OpenPose
    openpose_image_dir = os.path.join(openpose_dir, "examples/media")
    openpose_output_json = os.path.join(openpose_dir, "output_json")

    # Diretórios Shapy
    shapy_image_dir = os.path.join(shapy_dir, "samples/images")
    shapy_json_dir = os.path.join(shapy_dir, "samples/openpose")
    shapy_output_dir = os.path.join(shapy_dir, "regressor/samples/shapy_fit")
    virtual_meas_dir = os.path.join(shapy_dir, "samples/shapy_fit_for_virtual_measurements")

    # Passo 1: Processar as imagens no OpenPose
    openpose_script = os.path.join(openpose_dir, "examples/tutorial_api_python/04_keypoints_from_images.py")
    run_command(
        f"python3.10 {openpose_script} --image_dir {openpose_image_dir} "
        f"--output_dir {openpose_output_json} --no_display 1"
    )

    # Identificar arquivos gerados pelo OpenPose
    json_files = [f for f in os.listdir(openpose_output_json) if f.endswith('.json')]
    if not json_files:
        raise FileNotFoundError("Nenhum arquivo JSON foi gerado pelo OpenPose!")

    # Identificar arquivos de imagem correspondentes
    image_files = [f for f in os.listdir(openpose_image_dir) if f.endswith('.jpg')]
    print("Imagens encontradas:", image_files)

    # Verificar mapeamento entre imagens e JSONs
    file_mapping = []
    for json_file in json_files:
        matching_image = next((img for img in image_files if os.path.splitext(img)[0] == os.path.splitext(json_file)[0]), None)
        if not matching_image:
            raise FileNotFoundError(f"Nenhuma imagem correspondente encontrada para o JSON {json_file}!")
        file_mapping.append((json_file, matching_image))

    # Mover os arquivos para os diretórios finais
    for json_file, matching_image in file_mapping:
        # Caminho do JSON
        json_src = os.path.join(openpose_output_json, json_file)
        if not os.path.exists(json_src):
            raise FileNotFoundError(f"O arquivo JSON {json_src} não foi encontrado!")

        # Caminho da imagem correspondente
        image_src = os.path.join(openpose_image_dir, matching_image)
        if not os.path.exists(image_src):
            raise FileNotFoundError(f"A imagem {matching_image} não existe no caminho {image_src}!")

        # Mover arquivos para os diretórios do Shapy
        print(f"Moving JSON: {json_src} -> {os.path.join(shapy_json_dir, json_file)}")
        move_file(json_src, os.path.join(shapy_json_dir, json_file))

        print(f"Moving Image: {image_src} -> {os.path.join(shapy_image_dir, matching_image)}")
        move_file(image_src, os.path.join(shapy_image_dir, matching_image))

    # Passo 3: Executar o regressor do Shapy
    original_cwd = os.getcwd()
    os.chdir(os.path.join(shapy_dir, "regressor"))
    try:
        run_command(
            f"python3.10 demo.py --save-vis true --save-params true --save-mesh true "
            f"--split test --datasets openpose --output-folder samples/shapy_fit/ "
            f"--exp-cfg configs/b2a_expose_hrnet_demo.yaml --exp-opts output_folder=../data/trained_models/shapy/SHAPY_A "
            f"part_key=pose datasets.pose.openpose.data_folder=../samples "
            f"datasets.pose.openpose.img_folder=images datasets.pose.openpose.keyp_folder=openpose "
            f"datasets.batch_size=1 datasets.pose_shape_ratio=1.0"
        )
    finally:
        os.chdir(original_cwd)

    # Passo 4: Transferir arquivos gerados para a pasta final
    npz_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".npz")]
    ply_files = [f for f in os.listdir(shapy_output_dir) if f.endswith(".ply")]

    if not npz_files or not ply_files:
        raise FileNotFoundError("Arquivos NPZ ou PLY não encontrados na saída do Shapy!")

    for npz_file in npz_files:
        move_file(os.path.join(shapy_output_dir, npz_file), os.path.join(virtual_meas_dir, npz_file))

    for ply_file in ply_files:
        move_file(os.path.join(shapy_output_dir, ply_file), os.path.join(virtual_meas_dir, ply_file))

    # Passo 5: Executar as medições virtuais
    meas_script_dir = os.path.join(shapy_dir, "measurements")
    meas_script = os.path.join(meas_script_dir, "virtual_measurements.py")

    os.chdir(meas_script_dir)
    try:
        run_command(
            f"python3.10 virtual_measurements.py "
            f"--input-folder ../samples/shapy_fit_for_virtual_measurements/ "
            f"--output-folder ../samples/virtual_measurements/"
        )
    finally:
        os.chdir(original_cwd)

    # Fim do timer
    end_time = time.time()
    elapsed_time = end_time - start_time
    print(f"Tempo total de execução: {elapsed_time:.2f} segundos")
    return elapsed_time


if __name__ == "__main__":
    try:
        process_pipeline()
    except Exception as e:
<<<<<<< HEAD
        print(f"Erro durante o processamento: {str(e)}")
=======
        print(f"Erro durante o processamento: {str(e)}")
>>>>>>> 0787530660b1a3ac0519743e4dd7794b4681eed2
