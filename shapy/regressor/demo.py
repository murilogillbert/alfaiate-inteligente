import sys
import os
import os.path as osp
import time
import argparse
import numpy as np
import torch
from tqdm import tqdm
from loguru import logger
from collections import defaultdict, OrderedDict

from omegaconf import OmegaConf, DictConfig

from human_shape.config.defaults import conf as default_conf
from human_shape.models.build import build_model
from human_shape.models.body_models import KeypointTensor
from human_shape.data import build_all_data_loaders
from human_shape.data.structures.image_list import to_image_list
from human_shape.utils import Checkpointer
import trimesh
from torch.cuda.amp import autocast  # Para mixed precision

import resource
rlimit = resource.getrlimit(resource.RLIMIT_NOFILE)
resource.setrlimit(resource.RLIMIT_NOFILE, (rlimit[1], rlimit[1]))

def weak_persp_to_blender(
        targets,
        camera_scale,
        camera_transl,
        H, W,
        sensor_width=36,
        focal_length=5000):
    # Exemplo de possível vetorização (dependendo da estrutura de targets)
    # Se não for viável, mantenha o loop atual.
    if torch.is_tensor(camera_scale):
        camera_scale = camera_scale.detach().cpu().numpy()
    if torch.is_tensor(camera_transl):
        camera_transl = camera_transl.detach().cpu().numpy()
    output = defaultdict(lambda: [])
    for ii, target in enumerate(targets):
        orig_bbox_size = target.get_field('orig_bbox_size')
        bbox_center = target.get_field('orig_center')
        z = 2 * focal_length / (camera_scale[ii] * orig_bbox_size)
        transl = [
            camera_transl[ii, 0].item(), camera_transl[ii, 1].item(),
            z.item()]
        shift_x = - (bbox_center[0] / W - 0.5)
        shift_y = (bbox_center[1] - 0.5 * H) / W
        focal_length_in_mm = focal_length / W * sensor_width
        output['shift_x'].append(shift_x)
        output['shift_y'].append(shift_y)
        output['transl'].append(transl)
        output['focal_length_in_mm'].append(focal_length_in_mm)
        output['focal_length_in_px'].append(focal_length)
        output['center'].append(bbox_center)
        output['sensor_width'].append(sensor_width)
    for key in output:
        output[key] = np.array(output[key])
    return output

@torch.no_grad()
def main(
    exp_cfg: DictConfig,
    demo_output_folder: os.PathLike = 'demo_output',
    focal_length: float = 5000,
    sensor_width: float = 36,
    split: str = 'test',
    save_vis: bool = False,
    save_mesh: bool = True,
    save_params: bool = True,
) -> None:
    device = torch.device('cuda')
    if not torch.cuda.is_available():
        logger.error('CUDA is not available!')
        sys.exit(3)

    logger.remove()
    logger.add(lambda x: tqdm.write(x, end=''),
               level=exp_cfg.logger_level.upper(), colorize=True)

    output_folder = osp.expandvars(exp_cfg.output_folder)
    os.makedirs(demo_output_folder, exist_ok=True)
    # Cria o diretório de saída apenas uma vez, fora do loop:
    os.makedirs(demo_output_folder, exist_ok=True)

    log_file = osp.join(output_folder, 'info.log')
    logger.add(log_file, level=exp_cfg.logger_level.upper(), colorize=True)

    model_dict = build_model(exp_cfg)
    model = model_dict['network']
    try:
        model = model.to(device=device)
    except RuntimeError:
        sys.exit(3)

    checkpoint_folder = osp.join(output_folder, exp_cfg.checkpoint_folder)
    if not osp.exists(checkpoint_folder):
        os.makedirs(checkpoint_folder)

    checkpointer = Checkpointer(model, save_dir=checkpoint_folder,
                                pretrained=exp_cfg.pretrained)
    arguments = {'iteration': 0, 'epoch_number': 0}
    extra_checkpoint_data = checkpointer.load_checkpoint()
    for key in arguments:
        if key in extra_checkpoint_data:
            arguments[key] = extra_checkpoint_data[key]

    model = model.eval()

    part_key = exp_cfg.get('part_key', 'pose')
    dataloaders = build_all_data_loaders(
        exp_cfg, split=split, shuffle=False, enable_augment=False,
        return_full_imgs=True, num_workers=4, pin_memory=True,  # Parâmetros adicionados
    )
    if isinstance(dataloaders[part_key], list):
        assert len(dataloaders[part_key]) == 1
        body_dloader = dataloaders[part_key][0]
    else:
        body_dloader = dataloaders[part_key]

    total_time = 0
    cnt = 0

    for bidx, batch in enumerate(tqdm(body_dloader, dynamic_ncols=True)):
        full_imgs_list, body_imgs, body_targets = batch

        if body_imgs is None:
            continue

        full_imgs = to_image_list(full_imgs_list) if full_imgs_list is not None else None
        body_imgs = body_imgs.to(device=device)
        body_targets = [target.to(device) for target in body_targets]
        if full_imgs is not None:
            full_imgs = full_imgs.to(device=device)

        torch.cuda.synchronize()
        start = time.perf_counter()
        # Utiliza mixed precision para acelerar a inferência
        with autocast():
            model_output = model(body_imgs, body_targets, full_imgs=full_imgs, device=device)
        torch.cuda.synchronize()
        elapsed = time.perf_counter() - start
        cnt += 1
        total_time += elapsed

        stage_n_out = model_output.get('stage_02', {})
        _, _, H, W = full_imgs.shape if full_imgs is not None else (1, 1, 0, 0)
        camera_parameters = model_output.get('camera_parameters', {})
        camera_scale = camera_parameters.get('scale', None)
        camera_transl = camera_parameters.get('translation', None)
        if camera_scale is not None and camera_transl is not None:
            hd_params = weak_persp_to_blender(
                body_targets,
                camera_scale=camera_scale.detach(),
                camera_transl=camera_transl.detach(),
                H=H, W=W,
                sensor_width=sensor_width,
                focal_length=focal_length,
            )
        else:
            hd_params = {}

        for idx in range(len(body_targets)):
            fname = body_targets[idx].get_field('fname')
            imgfname = fname.split('.')[0]
            # Diretório já criado anteriormente
            curr_out_path = demo_output_folder

            if save_mesh:
                model_vertices = stage_n_out.get('vertices', None)
                if model_vertices is not None:
                    model_vertices = model_vertices.detach().cpu().numpy()
                    faces = stage_n_out.get('faces')
                    if hd_params and 'transl' in hd_params:
                        mesh = trimesh.Trimesh(model_vertices[idx] + hd_params['transl'][idx],
                                               faces, process=False)
                    else:
                        mesh = trimesh.Trimesh(model_vertices[idx], faces, process=False)
                    mesh_fname = osp.join(curr_out_path, f'{imgfname}.ply')
                    mesh.export(mesh_fname)

            if save_params:
                npz_output_path = osp.join(curr_out_path, f'{imgfname}.npz')
                out_params = dict(fname=fname)
                for key, val in stage_n_out.items():
                    if torch.is_tensor(val):
                        out_params[key] = val.detach().cpu().numpy()[idx]
                    elif isinstance(val, KeypointTensor):
                        out_params[key] = val._t[idx].detach().cpu().numpy()
                for key, val in hd_params.items():
                    if torch.is_tensor(val):
                        val = val.detach().cpu().numpy()
                    if np.isscalar(val[idx]):
                        out_params[key] = val[idx].item()
                    else:
                        out_params[key] = val[idx]
                np.savez_compressed(npz_output_path, **out_params)

    logger.info(f'Average inference time: {total_time / cnt:.4f} sec')


if __name__ == '__main__':
    torch.backends.cudnn.benchmark = True
    torch.backends.cudnn.deterministic = False

    arg_formatter = argparse.ArgumentDefaultsHelpFormatter
    description = 'PyTorch SMPL-X Regressor Demo - Only NPZ and PLY output (no images)'
    parser = argparse.ArgumentParser(formatter_class=arg_formatter,
                                     description=description)

    parser.add_argument('--exp-cfg', type=str, dest='exp_cfgs',
                        nargs='+',
                        help='The configuration of the experiment')
    parser.add_argument('--output-folder', dest='output_folder',
                        default='demo_output', type=str,
                        help='The folder where the NPZ and PLY files will be saved')
    parser.add_argument('--datasets', nargs='+',
                        default=['openpose'], type=str,
                        help='Datasets to process')
    parser.add_argument('--split', default='test', type=str,
                        choices=['train', 'test', 'val'],
                        help='Which split to use')
    parser.add_argument('--exp-opts', default=[], dest='exp_opts',
                        nargs='*',
                        help='Additional experiment options')
    parser.add_argument('--focal-length', dest='focal_length', type=float,
                        default=5000,
                        help='Focal length')

    parser.add_argument('--save-vis', dest='save_vis', default=False,
                        type=lambda x: x.lower() in ['true'],
                        help='(Not used) Whether to save visualizations (default: False)')
    parser.add_argument('--save-mesh', dest='save_mesh', default=True,
                        type=lambda x: x.lower() in ['true'],
                        help='Save mesh (.ply) files (default: True)')
    parser.add_argument('--save-params', dest='save_params', default=True,
                        type=lambda x: x.lower() in ['true'],
                        help='Save parameter (.npz) files (default: True)')

    cmd_args = parser.parse_args()

    cfg = default_conf.copy()
    for exp_cfg in cmd_args.exp_cfgs:
        if exp_cfg:
            cfg.merge_with(OmegaConf.load(exp_cfg))
    if cmd_args.exp_opts:
        cfg.merge_with(OmegaConf.from_cli(cmd_args.exp_opts))

    cfg.is_training = False
    for part_key in ['pose', 'shape']:
        splits = cfg.datasets.get(part_key, {}).get('splits', {})
        if splits:
            splits['train'] = []
            splits['val'] = []
            splits['test'] = []
    part_key = cfg.get('part_key', 'pose')
    cfg.datasets[part_key].splits[cmd_args.split] = cmd_args.datasets

    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        main(cfg, demo_output_folder=cmd_args.output_folder,
             focal_length=cmd_args.focal_length, split=cmd_args.split,
             save_vis=cmd_args.save_vis, save_mesh=cmd_args.save_mesh,
             save_params=cmd_args.save_params)
