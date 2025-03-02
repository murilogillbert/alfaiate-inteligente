import sys
import cv2
import os
import json
import time
import argparse
import asyncio
import concurrent.futures
from sys import platform

try:
    # Import OpenPose (Windows/Ubuntu/OSX)
    dir_path = os.path.dirname(os.path.realpath(__file__))
    try:
        if platform == "win32":
            sys.path.append(dir_path + '/../../python/openpose/Release')
            os.environ['PATH'] += ';' + dir_path + '/../../x64/Release;' + dir_path + '/../../bin;'
            import pyopenpose as op  # type: ignore
        else:
            sys.path.append('../../python')
            from openpose import pyopenpose as op
    except ImportError as e:
        print('Error: OpenPose library could not be found. Check if BUILD_PYTHON is enabled in CMake.')
        raise e

    # Flags
    parser = argparse.ArgumentParser()
    parser.add_argument("--image_dir", default="/home/murilo/openpose/examples/media/",
                        help="Directory containing images.")
    parser.add_argument("--output_dir", default="/home/murilo/openpose/output_json/",
                        help="Directory to save JSON outputs.")
    parser.add_argument("--no_display", default=False, action="store_true",
                        help="Disable display.")
    parser.add_argument("--batch_size", type=int, default=8,  # Aumentado para aproveitar mais a GPU
                        help="Number of images per batch.")
    args = parser.parse_args()

    # OpenPose Params
    params = {
        "model_folder": "/home/murilo/openpose/models/",
        "net_resolution": "320x176",  # Ajustado para maior precisão sem consumir muita VRAM
        "hand_net_resolution": "128x128",
        "face_net_resolution": "128x128",
        "hand": False,
        "face": False,
        "num_gpu": 1,
        "num_gpu_start": 0
    }

    # Starting OpenPose
    opWrapper = op.WrapperPython()
    opWrapper.configure(params)
    opWrapper.start()

    # Obtém lista de imagens
    imagePaths = op.get_images_on_directory(args.image_dir)
    if not imagePaths:
        print("No images found in directory", args.image_dir)
        sys.exit(-1)

    start_time = time.time()
    batch_size = args.batch_size
    num_batches = (len(imagePaths) + batch_size - 1) // batch_size

    # Processamento de imagens com asyncio
    async def process_images():
        loop = asyncio.get_running_loop()
        with concurrent.futures.ThreadPoolExecutor() as executor:
            for b in range(num_batches):
                batch_paths = imagePaths[b * batch_size: (b + 1) * batch_size]
                datumList = []

                # Lendo imagens em paralelo
                image_futures = [loop.run_in_executor(executor, cv2.imread, imagePath) for imagePath in batch_paths]
                images = await asyncio.gather(*image_futures)

                for imagePath, imageToProcess in zip(batch_paths, images):
                    if imageToProcess is None:
                        print(f"Error reading image: {imagePath}")
                        continue
                    datum = op.Datum()
                    datum.cvInputData = imageToProcess
                    datumList.append(datum)

                # Processando lote na GPU
                opWrapper.emplaceAndPop(op.VectorDatum(datumList))

                # Salvando resultados em JSON em paralelo
                json_futures = []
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
                    json_futures.append(loop.run_in_executor(executor, save_json, output_json, output_file))

                await asyncio.gather(*json_futures)

    def save_json(data, file_path):
        """Função para salvar JSON."""
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=4)
        print(f"Saved JSON output to: {file_path}")

    asyncio.run(process_images())

    end_time = time.time()
    print(f"OpenPose demo finished in {end_time - start_time:.2f} seconds")

except Exception as e:
    print(e)
    sys.exit(-1)
