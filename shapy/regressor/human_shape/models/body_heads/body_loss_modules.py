import sys
import time
from typing import Dict, Optional, Union, List, Any
import numpy as np
import torch
import torch.nn as nn
from torch.nn import functional as F
from collections import defaultdict

from loguru import logger

from human_shape.losses import build_loss, build_prior
from human_shape.data.structures import StructureList
from human_shape.utils import Tensor, TensorList, IntList, StringList

PARAM_KEYS = ['betas', 'expression', 'global_rot', 'body_pose', 'hand_pose', 'jaw_pose']


class SMPLLossModule(nn.Module):
    def __init__(self, loss_cfg: Any) -> None:
        super().__init__()
        self.stages_to_penalize: List[int] = loss_cfg.get('stages_to_penalize', [-1])
        logger.info(f'Stages to penalize: {self.stages_to_penalize}')

        self.loss_enabled = defaultdict(lambda: True)
        self.loss_activ_step = {}

        shape_loss_cfg = loss_cfg.get('shape', {})
        self.shape_weight: float = shape_loss_cfg.get('weight', 0.0)
        if self.shape_weight > 0:
            self.shape_loss = build_loss(**shape_loss_cfg)
            self.loss_activ_step['shape'] = shape_loss_cfg.enable

        global_rot_cfg = loss_cfg.get('global_rot', {})
        self.global_rot_weight: float = global_rot_cfg.weight
        if self.global_rot_weight > 0:
            self.global_rot_loss_type = global_rot_cfg.type
            self.global_rot_loss = build_loss(**global_rot_cfg)
            logger.debug(f'Global pose weight: {self.global_rot_weight}, loss: {self.global_rot_loss}')
            self.loss_activ_step['global_rot'] = global_rot_cfg.enable

        body_pose_loss_cfg = loss_cfg.get('body_pose', {})
        self.body_pose_weight: float = body_pose_loss_cfg.weight
        if self.body_pose_weight > 0:
            self.body_pose_loss_type = body_pose_loss_cfg.type
            self.body_pose_loss = build_loss(**body_pose_loss_cfg)
            logger.debug(f'Body pose weight: {self.body_pose_weight}, loss: {self.body_pose_loss}')
            self.loss_activ_step['body_pose'] = body_pose_loss_cfg.enable

    def is_active(self) -> bool:
        return any(self.loss_enabled.values())

    def toggle_losses(self, step: int) -> None:
        for key in self.loss_activ_step:
            self.loss_enabled[key] = step >= self.loss_activ_step[key]

    def extra_repr(self) -> str:
        msg = [
            f'Shape weight: {self.shape_weight}',
            f'Global pose weight: {self.global_rot_weight}',
            f'Body pose weight: {self.body_pose_weight}',
        ]
        return '\n'.join(msg)

    def single_loss_step(
        self,
        parameters: Dict[str, Tensor],
        target_params: Dict[str, Tensor],
        target_param_idxs: Dict[str, Tensor],
        device: torch.device,
        gt_confs: Optional[Tensor] = None,
        keypoint_part_indices: Optional[Union[TensorList, IntList]] = None,
        penalize_only_parts: bool = False,
    ) -> Dict[str, Tensor]:
        losses = defaultdict(lambda: torch.tensor(0, device=device, dtype=torch.float32))

        # Shape loss
        compute_shape_loss = (
            self.shape_weight > 0 and self.loss_enabled['betas'] and
            'betas' in parameters and 'betas' in target_params and not penalize_only_parts
        )
        if compute_shape_loss:
            shape_common_dim = min(parameters['betas'].shape[-1], target_params['betas'].shape[-1])
            gt_shape_idxs = target_param_idxs['betas']
            losses['shape_loss'] = (self.shape_loss(
                parameters['betas'][gt_shape_idxs, :shape_common_dim],
                target_params['betas'][:, :shape_common_dim]
            ) * self.shape_weight)

        # Global rotation loss
        compute_global_rot_loss = (
            self.global_rot_weight > 0 and self.loss_enabled['betas'] and
            'global_rot' in target_params and not penalize_only_parts
        )
        if compute_global_rot_loss:
            global_rot_idxs = target_param_idxs['global_rot']
            losses['global_rot_loss'] = (self.global_rot_loss(
                parameters['global_rot'][global_rot_idxs],
                target_params['global_rot']
            ) * self.global_rot_weight)

        # Body pose loss
        compute_body_pose_loss = (
            self.body_pose_weight > 0 and self.loss_enabled['betas'] and
            'body_pose' in target_params and not penalize_only_parts
        )
        if compute_body_pose_loss:
            body_pose_idxs = target_param_idxs['body_pose']
            est_body_pose = parameters['body_pose'][body_pose_idxs]
            losses['body_pose_loss'] = (self.body_pose_loss(
                est_body_pose, target_params['body_pose']
            ) * self.body_pose_weight)

        return losses

    def forward(
        self,
        network_params: Dict[str, Dict[str, Tensor]],
        targets: StructureList,
        gt_confs: Optional[Tensor] = None,
        keypoint_part_indices: Optional[Union[TensorList, IntList]] = None,
        device: torch.device = None,
    ) -> Dict[str, Tensor]:
        start_idxs = defaultdict(lambda: 0)
        in_target_param_idxs = defaultdict(list)
        in_target_params = defaultdict(list)

        for idx, target in enumerate(targets):
            if len(target) < 1:
                continue
            for param_key in PARAM_KEYS:
                if not target.has_field(param_key):
                    start_idxs[param_key] += len(target)
                    continue
                end_idx = start_idxs[param_key] + 1
                in_target_param_idxs[param_key] += list(range(start_idxs[param_key], end_idx))
                start_idxs[param_key] += 1
                in_target_params[param_key].append(target.get_field(param_key))

        target_params = {}
        for key, val in in_target_params.items():
            if key == 'hand_pose':
                target_params['left_hand_pose'] = torch.stack([t.left_hand_pose for t in val])
                target_params['right_hand_pose'] = torch.stack([t.right_hand_pose for t in val])
            elif key in ['betas', 'expression']:
                data_lst = [getattr(t, key) for t in val]
                common_dim = min(len(v) for v in data_lst)
                target_params[key] = torch.stack([v.reshape(-1)[:common_dim] for v in data_lst])
            else:
                target_params[key] = torch.stack([getattr(t, key) for t in val])

        target_param_idxs = {}
        for key, idx_list in in_target_param_idxs.items():
            if key == 'hand_pose':
                t_idx = torch.tensor(np.asarray(idx_list), device=device, dtype=torch.long)
                target_param_idxs['left_hand_pose'] = t_idx
                target_param_idxs['right_hand_pose'] = t_idx.clone()
            else:
                target_param_idxs[key] = torch.tensor(np.asarray(idx_list), device=device, dtype=torch.long)

        output_losses = {}
        stages_to_penalize = self.stages_to_penalize.copy()
        num_stages = network_params.get('num_stages', 1)
        for curr_key in stages_to_penalize:
            curr_params = network_params.get(curr_key, None)
            if curr_params is None:
                logger.warning(f'Network output for {curr_key} is None')
                continue
            curr_losses = self.single_loss_step(
                curr_params, target_params, target_param_idxs, device=device,
                gt_confs=gt_confs, keypoint_part_indices=keypoint_part_indices
            )
            for key, loss_val in curr_losses.items():
                output_losses[f'{curr_key}_{key}'] = loss_val

        return output_losses


class SMPLHLossModule(SMPLLossModule):
    def __init__(self, loss_cfg: Any) -> None:
        super().__init__(loss_cfg)

        left_hand_pose_cfg = loss_cfg.get('left_hand_pose', {})
        left_hand_pose_loss_type = loss_cfg.left_hand_pose.type
        self.lhand_use_conf = left_hand_pose_cfg.get('use_conf_weight', False)
        self.left_hand_pose_weight = loss_cfg.left_hand_pose.weight
        if self.left_hand_pose_weight > 0:
            self.left_hand_pose_loss_type = left_hand_pose_loss_type
            self.left_hand_pose_loss = build_loss(**loss_cfg.left_hand_pose)
            self.loss_activ_step['left_hand_pose'] = loss_cfg.left_hand_pose.enable
            logger.debug(f'Left hand pose weight: {self.left_hand_pose_weight}, loss: {self.left_hand_pose_loss}')

        right_hand_pose_cfg = loss_cfg.get('right_hand_pose', {})
        right_hand_pose_loss_type = loss_cfg.right_hand_pose.type
        self.right_hand_pose_weight = loss_cfg.right_hand_pose.weight
        if self.right_hand_pose_weight > 0:
            self.rhand_use_conf = right_hand_pose_cfg.get('use_conf_weight', False)
            self.right_hand_pose_loss_type = right_hand_pose_loss_type
            self.right_hand_pose_loss = build_loss(**loss_cfg.right_hand_pose)
            self.loss_activ_step['right_hand_pose'] = loss_cfg.right_hand_pose.enable
            logger.debug(f'Right hand pose weight: {self.right_hand_pose_weight}, loss: {self.right_hand_pose_loss}')

    def extra_repr(self) -> str:
        desc = super().extra_repr()
        msg = [
            desc,
            f'Left hand pose weight: {self.left_hand_pose_weight}',
            f'Right hand pose weight: {self.right_hand_pose_weight}',
        ]
        return '\n'.join(msg)

    def single_loss_step(
        self,
        parameters: Dict[str, Tensor],
        target_params: Dict[str, Tensor],
        target_param_idxs: Dict[str, Tensor],
        device: torch.device,
        gt_confs: Optional[Tensor] = None,
        keypoint_part_indices: Optional[Union[TensorList, IntList]] = None,
        penalize_only_parts: bool = False,
    ) -> Dict[str, Tensor]:
        losses = super().single_loss_step(
            parameters, target_params, target_param_idxs,
            device=device, gt_confs=gt_confs, keypoint_part_indices=keypoint_part_indices,
            penalize_only_parts=penalize_only_parts,
        )

        # Left hand pose loss
        if (self.left_hand_pose_weight > 0 and self.loss_enabled['left_hand_pose'] and
                'left_hand_pose' in parameters and 'left_hand_pose' in target_param_idxs):
            est_left_hand_pose = parameters['left_hand_pose']
            batch_size, num_left_hand_joints = est_left_hand_pose.shape[:2]
            left_hand_indices = keypoint_part_indices['left_hand']
            if not torch.is_tensor(left_hand_indices):
                left_hand_indices = torch.tensor(left_hand_indices, device=device, dtype=torch.long)
            has_left_hand = target_param_idxs['left_hand_pose']
            if self.lhand_use_conf:
                left_hand_conf = gt_confs[:, left_hand_indices]
                weights = left_hand_conf.mean(dim=1, keepdim=True).expand(-1, num_left_hand_joints)
            else:
                weights = torch.ones([batch_size, num_left_hand_joints],
                                     dtype=est_left_hand_pose.dtype,
                                     device=est_left_hand_pose.device)
            weights = weights[has_left_hand]
            losses['left_hand_pose_loss'] = (self.left_hand_pose_loss(
                parameters['left_hand_pose'][has_left_hand],
                target_params['left_hand_pose'],
                weights=weights
            ) * self.left_hand_pose_weight)

        # Right hand pose loss
        if (self.right_hand_pose_weight > 0 and self.loss_enabled['right_hand_pose'] and
                'right_hand_pose' in parameters and 'right_hand_pose' in target_param_idxs):
            est_right_hand_pose = parameters['right_hand_pose']
            batch_size, num_right_hand_joints = est_right_hand_pose.shape[:2]
            right_hand_indices = keypoint_part_indices['right_hand']
            if not torch.is_tensor(right_hand_indices):
                right_hand_indices = torch.tensor(right_hand_indices, device=device, dtype=torch.long)
            has_right_hand = target_param_idxs['right_hand_pose']
            if self.lhand_use_conf:
                right_hand_conf = gt_confs[:, right_hand_indices]
                weights = right_hand_conf.mean(dim=1, keepdim=True).expand(-1, num_right_hand_joints)
            else:
                weights = torch.ones([batch_size, num_right_hand_joints],
                                     dtype=est_right_hand_pose.dtype,
                                     device=est_right_hand_pose.device)
            weights = weights[has_right_hand]
            losses['right_hand_pose_loss'] = (self.right_hand_pose_loss(
                parameters['right_hand_pose'][has_right_hand],
                target_params['right_hand_pose'],
                weights=weights
            ) * self.right_hand_pose_weight)

        return losses


class SMPLXLossModule(SMPLHLossModule):
    def __init__(self, loss_cfg: Any) -> None:
        super().__init__(loss_cfg)

        expression_cfg = loss_cfg.get('expression', {})
        self.expr_use_conf_weight = expression_cfg.get('use_conf_weight', False)
        self.expression_weight = expression_cfg.weight
        if self.expression_weight > 0:
            self.expression_loss = build_loss(**expression_cfg)
            self.loss_activ_step['expression'] = expression_cfg.enable
            logger.debug(f'Expression weight: {self.expression_weight}, loss: {self.expression_loss}')

        jaw_pose_cfg = loss_cfg.get('jaw_pose', {})
        self.jaw_pose_weight = jaw_pose_cfg.get('weight', 0.0)
        self.jaw_use_conf_weight = jaw_pose_cfg.get('use_conf_weight', False)
        if self.jaw_pose_weight > 0:
            self.jaw_pose_loss_type = jaw_pose_cfg.type
            self.jaw_pose_loss = build_loss(**loss_cfg.jaw_pose)
            self.loss_activ_step['jaw_pose'] = loss_cfg.jaw_pose.enable
            logger.debug(f'Jaw pose weight: {self.jaw_pose_weight}, loss: {self.jaw_pose_loss}')

    def extra_repr(self) -> str:
        desc = super().extra_repr()
        msg = [
            desc,
            f'Expression weight: {self.expression_weight}',
            f'Jaw pose prior weight: {self.jaw_pose_weight}',
        ]
        return '\n'.join(msg)

    def single_loss_step(
        self,
        parameters: Dict[str, Tensor],
        target_params: Dict[str, Tensor],
        target_param_idxs: Dict[str, Tensor],
        device: torch.device,
        gt_confs: Optional[Tensor] = None,
        keypoint_part_indices: Optional[Union[TensorList, IntList]] = None,
        penalize_only_parts: bool = False,
    ) -> Dict[str, Tensor]:
        losses = super().single_loss_step(
            parameters, target_params, target_param_idxs,
            device=device, gt_confs=gt_confs, keypoint_part_indices=keypoint_part_indices,
            penalize_only_parts=penalize_only_parts,
        )

        # Expression loss
        compute_expr_loss = (
            self.expression_weight > 0 and self.loss_enabled['expression'] and
            'expression' in parameters and 'expression' in target_param_idxs
        )
        if compute_expr_loss:
            est_expression = parameters['expression']
            batch_size = est_expression.shape[0]
            has_expression = target_param_idxs['expression']
            if self.expr_use_conf_weight:
                face_indices = keypoint_part_indices['face']
                face_conf = gt_confs[:, face_indices]
                weights = face_conf.mean(dim=1).view(-1)
            else:
                weights = torch.ones([batch_size], dtype=est_expression.dtype, device=est_expression.device)
            weights = weights[has_expression]
            expr_common_dim = min(est_expression.shape[-1], target_params['expression'].shape[-1])
            losses['expression_loss'] = (self.expression_loss(
                est_expression[has_expression, :expr_common_dim],
                target_params['expression'][:, :expr_common_dim],
                weights=weights
            ) * self.expression_weight)

        # Jaw pose loss
        if (self.jaw_pose_weight > 0 and self.loss_enabled['jaw_pose'] and
                'jaw_pose' in parameters and 'jaw_pose' in target_param_idxs):
            has_jaw_pose = target_param_idxs['jaw_pose']
            est_jaw_pose = parameters['jaw_pose']
            batch_size = est_jaw_pose.shape[0]
            if self.jaw_use_conf_weight:
                face_indices = keypoint_part_indices['face']
                face_conf = gt_confs[:, face_indices]
                weights = face_conf.mean(dim=1).view(batch_size, 1)
            else:
                weights = torch.ones([batch_size], dtype=est_jaw_pose.dtype, device=est_jaw_pose.device)
            weights = weights[has_jaw_pose]
            losses['jaw_pose_loss'] = (self.jaw_pose_loss(
                est_jaw_pose[has_jaw_pose],
                target_params['jaw_pose'],
                weights=weights
            ) * self.jaw_pose_weight)

        return losses


class RegularizerModule(nn.Module):
    def __init__(
        self,
        loss_cfg: Any,
        body_pose_mean: Optional[Tensor] = None,
        left_hand_pose_mean: Optional[Tensor] = None,
        right_hand_pose_mean: Optional[Tensor] = None,
        jaw_pose_mean: Optional[Tensor] = None
    ) -> None:
        """
        Regularizer para parâmetros do SMPL/SMPL+H/SMPL-X.
        """
        super().__init__()
        self.stages_to_regularize: List[int] = loss_cfg.get('stages_to_penalize', [])
        logger.info(f'Stages to regularize: {self.stages_to_regularize}')

        # Prior para shape
        shape_prior_type = loss_cfg.shape.prior.type
        self.shape_prior_weight: float = loss_cfg.shape.prior.weight
        if self.shape_prior_weight > 0:
            self.shape_prior = build_prior(shape_prior_type, **loss_cfg.shape.prior)
            logger.debug(f'Shape prior: {self.shape_prior}')

        # Prior para expression
        expression_prior_cfg = loss_cfg.expression.prior
        expression_prior_type = expression_prior_cfg.type
        self.expression_prior_weight: float = expression_prior_cfg.weight
        if self.expression_prior_weight > 0:
            self.expression_prior = build_prior(expression_prior_type, **expression_prior_cfg)
            logger.debug(f'Expression prior: {self.expression_prior}')

        # Prior para body pose
        body_pose_prior_cfg = loss_cfg.body_pose.prior
        body_pose_prior_type = body_pose_prior_cfg.type
        self.body_pose_prior_weight: float = body_pose_prior_cfg.weight
        if self.body_pose_prior_weight > 0:
            self.body_pose_prior = build_prior(body_pose_prior_type, mean=body_pose_mean, **body_pose_prior_cfg)
            logger.debug(f'Body pose prior: {self.body_pose_prior}')

        # Prior para left hand pose
        left_hand_prior_cfg = loss_cfg.left_hand_pose.prior
        left_hand_pose_prior_type = left_hand_prior_cfg.type
        self.left_hand_pose_prior_weight: float = left_hand_prior_cfg.weight
        if self.left_hand_pose_prior_weight > 0:
            self.left_hand_pose_prior = build_prior(left_hand_pose_prior_type, mean=left_hand_pose_mean, **left_hand_prior_cfg)
            logger.debug(f'Left hand pose prior: {self.left_hand_pose_prior}')

        # Prior para right hand pose
        right_hand_prior_cfg = loss_cfg.right_hand_pose.prior
        right_hand_pose_prior_type = right_hand_prior_cfg.type
        self.right_hand_pose_prior_weight: float = right_hand_prior_cfg.weight
        if self.right_hand_pose_prior_weight > 0:
            self.right_hand_pose_prior = build_prior(right_hand_pose_prior_type, mean=right_hand_pose_mean, **right_hand_prior_cfg)
            logger.debug(f'Right hand pose prior: {self.right_hand_pose_prior}')

        # Prior para jaw pose
        jaw_pose_prior_cfg = loss_cfg.jaw_pose.prior
        jaw_pose_prior_type = jaw_pose_prior_cfg.type
        self.jaw_pose_prior_weight: float = jaw_pose_prior_cfg.weight
        if self.jaw_pose_prior_weight > 0:
            self.jaw_pose_prior = build_prior(jaw_pose_prior_type, mean=jaw_pose_mean, **jaw_pose_prior_cfg)
            logger.debug(f'Jaw pose prior: {self.jaw_pose_prior}')

        logger.debug(self)

    def extra_repr(self) -> str:
        msgs = []
        if self.shape_prior_weight > 0:
            msgs.append(f'Shape prior weight: {self.shape_prior_weight}')
        if self.expression_prior_weight > 0:
            msgs.append(f'Expression prior weight: {self.expression_prior_weight}')
        if self.body_pose_prior_weight > 0:
            msgs.append(f'Body pose prior weight: {self.body_pose_prior_weight}')
        if self.left_hand_pose_prior_weight > 0:
            msgs.append(f'Left hand pose prior weight: {self.left_hand_pose_prior_weight}')
        if self.right_hand_pose_prior_weight > 0:
            msgs.append(f'Right hand pose prior weight: {self.right_hand_pose_prior_weight}')
        if self.jaw_pose_prior_weight > 0:
            msgs.append(f'Jaw pose prior weight: {self.jaw_pose_prior_weight}')
        return '\n'.join(msgs)

    def single_regularization_step(
        self,
        parameters: Dict[str, Tensor],
        penalize_only_parts: bool = False,
        genders: Optional[StringList] = None,
        **kwargs
    ) -> Dict[str, Tensor]:
        prior_losses = {}
        betas = parameters.get('betas', None)
        reg_shape = self.shape_prior_weight > 0 and betas is not None and not penalize_only_parts
        if reg_shape:
            prior_losses['shape_prior'] = self.shape_prior_weight * self.shape_prior(betas, genders=genders)

        expression = parameters.get('expression', None)
        reg_expression = self.expression_prior_weight > 0 and expression is not None
        if reg_expression:
            prior_losses['expression_prior'] = self.expression_prior(expression) * self.expression_prior_weight

        body_pose = parameters.get('body_pose', None)
        reg_body_pose = self.body_pose_prior_weight > 0 and body_pose is not None and not penalize_only_parts
        if reg_body_pose:
            prior_losses['body_pose_prior'] = self.body_pose_prior(body_pose) * self.body_pose_prior_weight

        left_hand_pose = parameters.get('left_hand_pose', None)
        if self.left_hand_pose_prior_weight > 0 and left_hand_pose is not None:
            prior_losses['left_hand_pose_prior'] = self.left_hand_pose_prior(left_hand_pose) * self.left_hand_pose_prior_weight

        right_hand_pose = parameters.get('right_hand_pose', None)
        if self.right_hand_pose_prior_weight > 0 and right_hand_pose is not None:
            prior_losses['right_hand_pose_prior'] = self.right_hand_pose_prior(right_hand_pose) * self.right_hand_pose_prior_weight

        jaw_pose = parameters.get('jaw_pose', None)
        if self.jaw_pose_prior_weight > 0 and jaw_pose is not None:
            prior_losses['jaw_pose_prior'] = self.jaw_pose_prior(jaw_pose) * self.jaw_pose_prior_weight

        return prior_losses

    def forward(
        self,
        network_params: Dict,
        targets: Optional[StructureList] = None,
        **kwargs
    ) -> Dict[str, Tensor]:
        prior_losses = defaultdict(lambda: 0)
        if len(self.stages_to_regularize) < 1:
            return prior_losses

        genders = [t.get_field('gender') if t.has_field('gender') else '' for t in targets]

        for curr_key in self.stages_to_regularize:
            curr_params = network_params.get(curr_key, None)
            if curr_params is None:
                logger.warning(f'Network output for {curr_key} is None')
                continue

            curr_losses = self.single_regularization_step(curr_params, genders=genders)
            for key, loss_val in curr_losses.items():
                prior_losses[f'{curr_key}_{key}'] = loss_val

        return prior_losses
