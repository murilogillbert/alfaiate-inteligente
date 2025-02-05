from typing import List, Tuple, Union
import sys
import os.path as osp
import time
import numpy as np
import functools
import torch
import torch.utils.data as dutils
from omegaconf import DictConfig
from copy import deepcopy
from loguru import logger

# Importa os módulos internos (datasets, samplers, estruturas, transforms, etc.)
from . import datasets
from .samplers import EqualSampler, ShapeSampler
from .structures import (AbstractStructure, StructureList, to_image_list,
                         ImageList, ImageListPacked)
from .transforms import build_transforms
from human_shape.utils import Tensor, TensorList

# Número padrão de workers por split
DEFAULT_NUM_WORKERS = {
    'train': 4,  # valor sugerido; ajuste conforme sua máquina
    'val': 2,
    'test': 2
}


def wif(worker_id: int):
    """
    Função de inicialização dos workers para garantir que cada um use uma seed diferente.
    """
    process_seed = torch.initial_seed()
    base_seed = process_seed - worker_id
    ss = np.random.SeedSequence([worker_id, base_seed])
    np.random.seed(ss.generate_state(4))


def build_data_sampler(
    dataset: dutils.Dataset,
    is_train: bool = True,
    shuffle: bool = True,
    is_distributed: bool = False,
):
    """
    Cria um sampler simples: aleatório para treinamento e sequencial para validação/teste.
    """
    if is_train:
        sampler = dutils.RandomSampler(dataset)
    else:
        sampler = dutils.SequentialSampler(dataset)
    return sampler


def build_pose_dataset(name: str, dataset_cfg: DictConfig, transforms, **kwargs):
    """
    Cria e retorna um dataset para estimativa de pose com base no nome.
    """
    if name == 'ehf':
        obj = datasets.EHF
    elif name == 'totalcapture':
        obj = datasets.TotalCapture
    elif name == 'curated_fits':
        obj = datasets.CuratedFittings
    elif name == 'eft':
        obj = datasets.EFTDataset
    elif name == 'coco':
        obj = datasets.COCO
    elif name == 'agora':
        obj = datasets.Agora
    elif name == 'threedpw':
        obj = datasets.ThreeDPW
    elif name == 'human36m':
        obj = datasets.Human36M
    elif name == 'human36mx':
        obj = datasets.Human36MX
    elif name == 'spin':
        obj = datasets.SPIN
    elif name == 'spinx':
        obj = datasets.SPINX
    elif name == 'lsp_test':
        obj = datasets.LSPTest
    elif name == 'openpose':
        obj = datasets.OpenPose
    elif name == 'tracks':
        obj = datasets.OpenPoseTracks
    else:
        raise ValueError(f'Unknown pose dataset: {name}')

    # Atualiza argumentos conforme a configuração e kwargs adicionais
    args = dict(**dataset_cfg[name])
    args.update(kwargs)
    vertex_flip_correspondences = osp.expandvars(dataset_cfg.get('vertex_flip_correspondences', ''))
    dset_obj = obj(transforms=transforms,
                   vertex_flip_correspondences=vertex_flip_correspondences,
                   **args)
    logger.info('Created pose dataset: {}', dset_obj.name())
    return dset_obj


def build_shape_dataset(name: str, dataset_cfg: DictConfig, transforms, **kwargs):
    """
    Cria e retorna um dataset para estimativa de shape com base no nome.
    """
    if name == 'model_agencies':
        obj = datasets.ModelAgency
    elif name == 'weight_height':
        obj = datasets.WeightHeightDataset
    elif name == 'ssp3d':
        obj = datasets.SSP3D
    elif name == 'hbw':
        obj = datasets.HumanBodyInTheWild
    else:
        raise ValueError(f'Unknown shape dataset: {name}')

    args = dict(**dataset_cfg[name])
    args.update(kwargs)
    vertex_flip_correspondences = osp.expandvars(dataset_cfg.get('vertex_flip_correspondences', ''))
    dset_obj = obj(transforms=transforms,
                   vertex_flip_correspondences=vertex_flip_correspondences,
                   **args)
    logger.info('Created shape dataset: {}', dset_obj.name())
    return dset_obj


class MemoryPinning(object):
    """
    Classe auxiliar para pin memory dos dados (imagens e targets) quando solicitado.
    """
    def __init__(
        self,
        full_img_list: Union[ImageList, List[Tensor]],
        images: torch.Tensor,
        targets: StructureList
    ):
        self.img_list = full_img_list
        self.images = images
        self.targets = targets

    def pin_memory(self) -> Tuple[Union[ImageList, ImageListPacked, TensorList],
                                    torch.Tensor, StructureList]:
        if self.img_list is not None:
            if isinstance(self.img_list, (ImageList, ImageListPacked)):
                self.img_list.pin_memory()
            elif isinstance(self.img_list, (list, tuple)):
                self.img_list = [x.pin_memory() for x in self.img_list]
        return (
            self.img_list,
            self.images.pin_memory(),
            self.targets,
        )


def collate_batch(
    batch,
    use_shared_memory: bool = False,
    return_full_imgs: bool = False,
    pin_memory: bool = False
):
    """
    Função de collate customizada para agregar os elementos do batch.
    Se 'return_full_imgs' for True, também retorna as imagens em resolução total.
    """
    if return_full_imgs:
        images, cropped_images, targets, _ = zip(*batch)
    else:
        _, cropped_images, targets, _ = zip(*batch)

    # Agrega os targets
    out_targets = []
    for t in targets:
        if t is None:
            continue
        if isinstance(t, list):
            out_targets.extend(t)
        else:
            out_targets.append(t)

    # Agrega as imagens recortadas, garantindo que elas tenham 4 dimensões
    out_cropped_images = []
    for img in cropped_images:
        if img is None:
            continue
        if torch.is_tensor(img):
            if len(img.shape) < 4:
                img = img.unsqueeze(dim=0)
            out_cropped_images.append(img)
        elif isinstance(img, (list, tuple)):
            for d in img:
                d = d.unsqueeze(dim=0)
                out_cropped_images.append(d)

    if len(out_cropped_images) < 1:
        return None, None, None

    full_img_list = images if return_full_imgs else None
    out_cropped_images = torch.cat(out_cropped_images, dim=0)

    if pin_memory:
        return MemoryPinning(full_img_list, out_cropped_images, out_targets)
    else:
        return full_img_list, out_cropped_images, out_targets


def build_sampler(
    datasets_list: List[dutils.Dataset],
    part_key: str = 'pose',
    batch_size: int = 32,
    shuffle: bool = True,
    ratio_2d: float = 0.5,
    importance_key: str = 'weight',
    balance_genders: bool = True,
    use_equal_sampling: bool = True,
    is_train: bool = True,
):
    """
    Constrói um sampler para os datasets.
    Para 'pose', se is_train e use_equal_sampling forem verdadeiros, utiliza o EqualSampler;
    caso contrário, retorna o dataset concatenado com sampler padrão.
    Para 'shape', se is_train, utiliza o ShapeSampler; senão, usa os datasets sem sampler.
    """
    if part_key == 'pose':
        if use_equal_sampling and is_train:
            batch_sampler = EqualSampler(
                datasets_list, batch_size=batch_size, shuffle=shuffle,
                ratio_2d=ratio_2d)
            # Se houver mais de um dataset, concatena; caso contrário, usa o único dataset
            out_dsets_lst = [dutils.ConcatDataset(datasets_list) if len(datasets_list) > 1 else datasets_list[0]]
        else:
            batch_sampler = None
            out_dsets_lst = datasets_list
    else:
        if is_train:
            batch_sampler = ShapeSampler(
                datasets_list,
                batch_size=batch_size,
                shuffle=shuffle,
                importance_key=importance_key,
                balance_genders=balance_genders,
            )
            out_dsets_lst = [dutils.ConcatDataset(datasets_list) if len(datasets_list) > 1 else datasets_list[0]]
        else:
            batch_sampler = None
            out_dsets_lst = datasets_list

    return batch_sampler, out_dsets_lst


def build_data_loader(dataset: dutils.Dataset,
                      batch_size: int = 32,
                      num_workers: int = 0,
                      is_train: bool = True,
                      sampler=None,
                      collate_fn=None,
                      shuffle: bool = True,
                      is_distributed: bool = False,
                      batch_sampler=None,
                      pin_memory: bool = False):
    """
    Cria o DataLoader para um dataset, usando ou não um batch_sampler.
    """
    if batch_sampler is None:
        sampler = build_data_sampler(
            dataset, is_train=is_train, shuffle=shuffle, is_distributed=is_distributed
        )
        data_loader = dutils.DataLoader(
            dataset,
            batch_size=batch_size,
            num_workers=num_workers,
            sampler=sampler,
            collate_fn=collate_fn,
            drop_last=is_train,  # Drop no treinamento para batches completos
            pin_memory=pin_memory,
            worker_init_fn=wif,
        )
    else:
        data_loader = dutils.DataLoader(
            dataset,
            num_workers=num_workers,
            collate_fn=collate_fn,
            batch_sampler=batch_sampler,
            pin_memory=pin_memory,
            worker_init_fn=wif,
        )
    return data_loader


def build_all_data_loaders(
    exp_cfg: DictConfig,
    split: str = 'train',
    start_iter: int = 0,
    rank: int = 0,
    distributed: bool = False,
    return_full_imgs: bool = False,
    shuffle: bool = True,
    enable_augment: bool = True,
    **kwargs
):
    """
    Constrói e retorna um dicionário contendo os DataLoaders para os datasets de 'pose' e 'shape'.
    Utiliza os parâmetros de configuração, criando os datasets, aplicando transforms, samplers e DataLoaders.
    """
    is_train = 'train' in split
    dataset_cfg = exp_cfg.get('datasets', {})

    # Se for inferência distribuída e não for o rank principal, retorna loaders vazios
    if not is_train and distributed and rank > 0:
        logger.info("Modo distribuído: rank > 0 retorna loaders vazios para inferência.")
        return {'pose': {}, 'shape': {}}

    logger.info(f'Return full resolution images: {return_full_imgs}')

    # Definir shuffle apenas para treinamento
    shuffle = is_train and shuffle
    is_distributed = distributed

    global_batch_size = dataset_cfg.batch_size
    logger.info(f'Total global batch size: {global_batch_size}')
    pose_shape_ratio = dataset_cfg.pose_shape_ratio
    logger.info(f'Pose shape ratio: {pose_shape_ratio}')

    # Define os batch sizes locais para cada parte
    local_batch_sizes = {
        'pose': int(round(global_batch_size * pose_shape_ratio)),
        'shape': int(round(global_batch_size * (1 - pose_shape_ratio))),
    }

    data_loaders = {'pose': [], 'shape': []}
    build_dset_foo = {'pose': build_pose_dataset, 'shape': build_shape_dataset}

    for part_key in ['pose', 'shape']:
        dsets_cfg = dataset_cfg.get(part_key, {})
        dset_names = dsets_cfg.get('splits', {}).get(split, [])
        if len(dset_names) < 1:
            logger.warning(f"Nenhum dataset configurado para {part_key} no split '{split}'.")
            continue

        transfs_cfg = dsets_cfg.get('transforms', {})
        transforms = build_transforms(
            transfs_cfg,
            is_train=is_train,
            enable_augment=enable_augment,
            return_full_imgs=return_full_imgs
        )
        logger.info(f'{part_key.upper()} - Transformations applied:\n' + "\n".join(list(map(str, transforms))))

        datasets_list = []
        for dataset_name in dset_names:
            dset = build_dset_foo[part_key](
                dataset_name,
                dsets_cfg,
                transforms=transforms,
                is_train=is_train,
                split=split,
                **kwargs
            )
            datasets_list.append(dset)

        if len(datasets_list) < 1:
            continue

        local_batch_size = local_batch_sizes[part_key]
        num_workers = dsets_cfg.get('num_workers', {}).get(split, DEFAULT_NUM_WORKERS.get(split, 0))
        logger.info(f'{split.upper()} {part_key} - num_workers: {num_workers}')

        collate_fn = functools.partial(
            collate_batch,
            use_shared_memory=(num_workers > 0),
            return_full_imgs=return_full_imgs
        )

        sampling_cfg = dsets_cfg.get('sampler', {})
        logger.info(f"{part_key.upper()} sampler config: {sampling_cfg}")
        batch_sampler, out_dsets_lst = build_sampler(
            datasets_list,
            part_key=part_key,
            batch_size=local_batch_size,
            is_train=is_train,
            **sampling_cfg
        )

        for dataset in out_dsets_lst:
            loader = build_data_loader(
                dataset,
                batch_size=local_batch_size,
                num_workers=num_workers,
                is_train=is_train,
                batch_sampler=batch_sampler,
                collate_fn=collate_fn,
                shuffle=shuffle,
                is_distributed=is_distributed,
                pin_memory=True  # Ativa pin_memory para acelerar transferência para GPU
            )
            data_loaders[part_key].append(loader)

    return data_loaders
