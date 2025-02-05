import sys
import os
import os.path as osp
import json
import torch
import argparse
import trimesh
import numpy as np
import smplx

from tqdm import tqdm
from loguru import logger
from PIL import ImageDraw, ImageFont
from torch.cuda.amp import autocast  # Importa autocast para mixed precision

# Configuração do OpenGL para usar EGL
os.environ['PYOPENGL_PLATFORM'] = 'egl'

from body_measurements import BodyMeasurements
from attributes.utils.renderer import Renderer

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
    # Seleciona o dispositivo: GPU se disponível
    device = torch.device('cuda') if torch.cuda.is_available() else torch.device('cpu')
    if not torch.cuda.is_available():
        logger.warning('CUDA is not available. Using CPU instead.')

    os.makedirs(demo_output_folder, exist_ok=True)

    # Lista e filtra os arquivos .npz de entrada
    npz_files = sorted(f for f in os.listdir(demo_input_folder) if f.endswith('.npz'))

    # Inicializa os módulos de medições e do modelo SMPL-X (já enviados para GPU)
    body_measurements = BodyMeasurements({
        'meas_definition_path': meas_definition_path,
        'meas_vertices_path': meas_vertices_path,
    }).to(device)

    smpl = smplx.create(
        model_path=smpl_model_path,
        gender=gender,
        num_betas=num_betas,
        model_type='smplx'
    ).to(device)

    # Inicializa o renderer, se necessário
    if render:
        renderer = Renderer(is_registration=False)
        font_path = osp.join("..", "samples", "OpenSans-Regular.ttf")
        try:
            font = ImageFont.truetype(font_path, size=24)
        except Exception as e:
            logger.error(f"Error loading font from {font_path}: {e}")
            font = None
    else:
        font = None

    # Processa cada arquivo de forma sequencial
    for npz_file in tqdm(npz_files, desc="Processing Files"):
        logger.info(f'Processing: {npz_file}')

        # Carrega os parâmetros de shape (betas) e envia para a GPU
        data = np.load(osp.join(demo_input_folder, npz_file))
        betas = torch.from_numpy(data['betas']).to(device).unsqueeze(0)

        # Utilize autocast para acelerar a inferência com mixed precision
        with autocast():
            body = smpl(betas=betas)
            shaped_vertices = body['v_shaped']
            # A operação abaixo pode já estar em FP16; se necessário, converta para FP32 para medições precisas
            shaped_triangles = shaped_vertices[:, smpl.faces_tensor]
            measurements_out = body_measurements(
                shaped_triangles,
                peripheries_to_compute={
                    'chest': True,
                    'waist': True,
                    'hips': True,
                    'under_bust': True,
                    'head': True
                },
                compute_mass=True,
                compute_height=True
            )
            measurements = measurements_out['measurements']

        # Constrói um dicionário com as medições (é necessário transferir valores para CPU)
        measurements_dict = {
            key: {
                'value': value['tensor'].cpu().item(),
                'unit': 'kg' if key == 'mass' else 'm'
            }
            for key, value in measurements.items()
        }

        # Salva as medições em um arquivo JSON
        json_output_path = osp.join(demo_output_folder, npz_file.replace('.npz', '.json'))
        with open(json_output_path, 'w') as json_file:
            json.dump(measurements_dict, json_file, indent=4)

        # Renderiza a malha 3D (necessita converter para CPU, pois o renderer trabalha com NumPy)
        if render:
            pred_mesh = trimesh.Trimesh(shaped_vertices.cpu().numpy()[0], smpl.faces)
            pred_img = renderer.render(pred_mesh)

        # Monta uma string com as medições para exibição
        mmts_str = 'Virtual Measurements:\n'
        for k, v in measurements.items():
            value = v['tensor'].cpu().item()
            unit = 'kg' if k == 'mass' else 'm'
            mmts_str += f'  - {k}: {value:.2f} {unit}\n'
        logger.info(mmts_str)

        # Se renderização estiver habilitada, sobrepõe as medições na imagem renderizada
        if render:
            draw = ImageDraw.Draw(pred_img)
            draw.text((10, 10), mmts_str, fill=(0, 0, 0), font=font)
            img_output_path = osp.join(demo_output_folder, npz_file.replace('.npz', '.png'))
            pred_img.save(img_output_path)


if __name__ == '__main__':
    torch.backends.cudnn.benchmark = True
    torch.backends.cudnn.deterministic = False

    arg_formatter = argparse.ArgumentDefaultsHelpFormatter
    description = 'PyTorch SMPL-X Regressor Demo for Virtual Measurements'
    parser = argparse.ArgumentParser(formatter_class=arg_formatter, description=description)

    parser.add_argument('--output-folder', dest='output_folder',
                        default='demo_output', type=str,
                        help='Folder where the output renderings and measurements will be saved')
    parser.add_argument('--input-folder', dest='input_folder',
                        default='demo_input', type=str,
                        help='Folder where the input npz files are stored')
    parser.add_argument('--meas_definition_path', dest='meas_definition_path',
                        default='../data/utility_files/measurements/measurement_defitions.yaml',
                        type=str, help='Path to measurement definitions YAML')
    parser.add_argument('--meas_vertices_path', dest='meas_vertices_path',
                        default='../data/utility_files/measurements/smplx_measurements.yaml', type=str,
                        help='Path to measurement vertices YAML')
    parser.add_argument('--smpl_model_path', dest='smpl_model_path',
                        default='../data/body_models', type=str,
                        help='Path to SMPL model folder')
    parser.add_argument('--num_betas', dest='num_betas',
                        default=10, type=int,
                        help='Number of betas used by the SMPL model')
    parser.add_argument('--gender', dest='gender',
                        default='neutral', type=str,
                        help='Gender of the SMPL model')
    parser.add_argument('--render', dest='render',
                        default=True, type=bool,
                        help='Enable rendering of the 3D mesh')

    args = parser.parse_args()
    logger.info(args)

    main(
        demo_input_folder=args.input_folder,
        demo_output_folder=args.output_folder,
        meas_definition_path=args.meas_definition_path,
        meas_vertices_path=args.meas_vertices_path,
        smpl_model_path=args.smpl_model_path,
        gender=args.gender,
        num_betas=args.num_betas,
        render=args.render
    )
