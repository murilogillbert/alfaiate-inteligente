# From Python
# It requires OpenCV installed for Python
import sys
import cv2
import os
from sys import platform
import argparse
import time
import json

try:
    # Import OpenPose (Windows/Ubuntu/OSX)
    dir_path = os.path.dirname(os.path.realpath(__file__))
    try:
        if platform == "win32":
            sys.path.append(dir_path + '/../../python/openpose/Release')
            os.environ['PATH'] = os.environ['PATH'] + ';' + dir_path + '/../../x64/Release;' + dir_path + '/../../bin;'
            import pyopenpose as op # type: ignore
        else:
            sys.path.append('../../python')
            from openpose import pyopenpose as op
    except ImportError as e:
        print('Error: OpenPose library could not be found. Did you enable BUILD_PYTHON in CMake and have this Python script in the right folder?')
        raise e

    # Flags
    parser = argparse.ArgumentParser()
    parser.add_argument("--image_dir", default="/home/murilo/openpose/examples/media/",
                        help="Process a directory of images. Read all standard formats (jpg, png, bmp, etc.).")
    parser.add_argument("--output_dir", default="/home/murilo/openpose/output_json/",
                        help="Directory to save the output JSON files.")
    parser.add_argument("--no_display", default=False, action="store_true",
                        help="Disable the visual display.")
    parser.add_argument("--batch_size", type=int, default=4,
                        help="Number of images to process in batch.")
    args = parser.parse_known_args()[0]

    # Custom Params (refer to include/openpose/flags.hpp for more parameters)
    params = dict()
    params["model_folder"] = "/home/murilo/openpose/models/"
    params["net_resolution"] = "256x128"  # Reduz a resolução para economizar memória
    params["hand_net_resolution"] = "128x128"
    params["face_net_resolution"] = "128x128"
    params["hand"] = False  # Desativa extração de mãos
    params["face"] = False  # Desativa extração de faces
    params["num_gpu"] = 1  # Usa apenas uma GPU
    params["num_gpu_start"] = 0  # Começa pela GPU 0
    print("Model folder path:", params["model_folder"])

    # Adiciona outros parâmetros passados na linha de comando
    for i in range(len(sys.argv)):
        curr_item = sys.argv[i]
        if curr_item.startswith("--"):
            key = curr_item.lstrip("-")
            # Se houver um valor que não seja outra flag
            if i+1 < len(sys.argv) and not sys.argv[i+1].startswith("--"):
                params[key] = sys.argv[i+1]
            else:
                params[key] = "1"

    # Remover flags não suportadas pelo OpenPose
    for flag in ["no_display", "output_dir"]:
        if flag in params:
            del params[flag]

    # Starting OpenPose
    opWrapper = op.WrapperPython()
    opWrapper.configure(params)
    opWrapper.start()

    # Obter os caminhos de todas as imagens na pasta
    imagePaths = op.get_images_on_directory(args.image_dir)
    if not imagePaths:
        print("No images found in directory", args.image_dir)
        sys.exit(-1)

    start = time.time()
    batch_size = args.batch_size
    num_batches = (len(imagePaths) + batch_size - 1) // batch_size

    # Processamento em lote das imagens
    for b in range(num_batches):
        batch_paths = imagePaths[b * batch_size : (b+1) * batch_size]
        datumList = []
        for imagePath in batch_paths:
            datum = op.Datum()
            imageToProcess = cv2.imread(imagePath)
            if imageToProcess is None:
                print(f"Error reading image: {imagePath}")
                continue
            datum.cvInputData = imageToProcess
            datumList.append(datum)

        # Processa o lote de imagens usando a GPU
        opWrapper.emplaceAndPop(op.VectorDatum(datumList))

        # Para cada imagem processada, salva o JSON e exibe a imagem, se não estiver desabilitada a exibição
        for datum, imagePath in zip(datumList, batch_paths):
            output_json = {
                "version": 1.3,
                "people": [{
                    "person_id": [-1],
                    "pose_keypoints_2d": datum.poseKeypoints.flatten().tolist() if datum.poseKeypoints is not None else [],
                    "face_keypoints_2d": [],
                    "hand_left_keypoints_2d": [],
                    "hand_right_keypoints_2d": [],
                    "pose_keypoints_3d": [],
                    "face_keypoints_3d": [],
                    "hand_left_keypoints_3d": [],
                    "hand_right_keypoints_3d": []
                }]
            }
            output_file = os.path.join(args.output_dir, os.path.basename(imagePath).split('.')[0] + ".json")
            with open(output_file, 'w') as f:
                json.dump(output_json, f, indent=4)
            print(f"Saved JSON output to: {output_file}")

            if not args.no_display:
                cv2.imshow("OpenPose - Batch Processing", datum.cvOutputData)
                key = cv2.waitKey(1)
                if key == 27:  # Esc to exit
                    break

    end = time.time()
    print("OpenPose demo successfully finished. Total time: {:.2f} seconds".format(end - start))

except Exception as e:
    print(e)
    sys.exit(-1)
