import sys
import os
import os.path as osp
import json  # Import json module

os.environ['PYOPENGL_PLATFORM'] = 'egl'

from tqdm import tqdm
import torch
import argparse
import trimesh
from loguru import logger
import numpy as np
import smplx
from body_measurements import BodyMeasurements
from attributes.utils.renderer import Renderer
from PIL import ImageDraw, ImageFont


@torch.no_grad()
def main(
    demo_input_folder: os.PathLike = 'demo_input',
    demo_output_folder: os.PathLike = 'demo_output',
    meas_definition_path: os.PathLike = '',
    meas_vertices_path: os.PathLike = '',
    smpl_model_path: os.PathLike = 'data/body_models/smpl',
    gender: str = 'neutral',
    num_betas: int = 10,
    render: bool = True,
) -> None:
    device = torch.device('cuda') if torch.cuda.is_available() else torch.device('cpu')
    if not torch.cuda.is_available():
        logger.warning('CUDA is not available. Using CPU instead.')

    os.makedirs(demo_output_folder, exist_ok=True)

    # Load input files
    npz_files = sorted(os.listdir(demo_input_folder))
    npz_files = [x for x in npz_files if x.endswith('.npz')]

    # Initialize BodyMeasurements and SMPL-X models
    body_measurements = BodyMeasurements(
        {'meas_definition_path': meas_definition_path,
         'meas_vertices_path': meas_vertices_path},
    ).to(device)

    smpl = smplx.create(
        model_path=smpl_model_path,
        gender=gender,
        num_betas=num_betas,
        model_type='smplx'
    ).to(device)

    if render:
        renderer = Renderer(is_registration=False)

    for npz_file in tqdm(npz_files, desc="Processing Files"):
        print(f'Processing: {npz_file}')

        # Load body shape parameters (betas) from input files
        data = np.load(osp.join(demo_input_folder, npz_file))
        betas = torch.from_numpy(data['betas']).to(device).unsqueeze(0)

        # Generate shaped body mesh
        body = smpl(betas=betas)
        shaped_vertices = body['v_shaped']
        shaped_triangles = shaped_vertices[:, smpl.faces_tensor]

        # Compute measurements
        measurements = body_measurements(
            shaped_triangles,
            peripheries_to_compute={
                'chest': True,
                'waist': True,
                'hips': True,
                'under_bust': True,  # If implemented
                'head': True,  # Enable head circumference
            },
            compute_mass=True,
            compute_height=True
        )['measurements']

        # Save measurements to a JSON file
        measurements_dict = {
            key: {
                'value': value['tensor'].item(),
                'unit': 'kg' if key == 'mass' else 'm'
            } for key, value in measurements.items()
        }
        json_output_path = osp.join(demo_output_folder, npz_file.replace('.npz', '.json'))
        with open(json_output_path, 'w') as json_file:
            json.dump(measurements_dict, json_file, indent=4)

        # Render the 3D body mesh
        if render:
            pred_mesh = trimesh.Trimesh(shaped_vertices.cpu().numpy()[0], smpl.faces)
            pred_img = renderer.render(pred_mesh)

        # Print all measurements
        mmts_str = 'Virtual Measurements:\n'
        for k, v in measurements.items():
            value = v['tensor'].item()
            unit = 'kg' if k == 'mass' else 'm'
            mmts_str += f'  - {k}: {value:.2f} {unit}\n'
        print(mmts_str)

        # Annotate measurements on rendered image
        if render:
            font = ImageFont.truetype("../samples/OpenSans-Regular.ttf", size=24)
            ImageDraw.Draw(pred_img).text(
                (10, 10), mmts_str, fill=(0, 0, 0), font=font
            )
            pred_img.save(osp.join(demo_output_folder, npz_file.replace('.npz', '.png')))


if __name__ == '__main__':
    torch.backends.cudnn.benchmark = True
    torch.backends.cudnn.deterministic = False

    arg_formatter = argparse.ArgumentDefaultsHelpFormatter
    description = 'PyTorch SMPL-X Regressor Demo'
    parser = argparse.ArgumentParser(formatter_class=arg_formatter,
                                     description=description)

    parser.add_argument('--output-folder', dest='output_folder',
                        default='demo_output', type=str,
                        help='The folder where the demo renderings will be saved')
    parser.add_argument('--input-folder', dest='input_folder',
                        default='demo_input', type=str,
                        help='The folder where the demo npz files are stored')
    parser.add_argument('--meas_definition_path', dest='meas_definition_path',
                        default='../data/utility_files/measurements/measurement_defitions.yaml',
                        type=str, help='Path to measurement definitions')
    parser.add_argument('--meas_vertices_path', dest='meas_vertices_path',
                        default='../data/utility_files/measurements/smplx_measurements.yaml', type=str,
                        help='Path to measurement vertices')
    parser.add_argument('--smpl_model_path', dest='smpl_model_path',
                        default='../data/body_models', type=str,
                        help='Path to smpl model folder')
    parser.add_argument('--num_betas', dest='num_betas',
                        default=10, type=int,
                        help='Number of betas SMPL model uses')
    parser.add_argument('--gender', dest='gender',
                        default='neutral', type=str,
                        help='Gender of SMPL model')

    args = parser.parse_args()

    main(
        demo_input_folder=args.input_folder,
        demo_output_folder=args.output_folder,
        meas_definition_path=args.meas_definition_path,
        meas_vertices_path=args.meas_vertices_path,
        smpl_model_path=args.smpl_model_path,
        gender=args.gender,
        num_betas=args.num_betas
    )
