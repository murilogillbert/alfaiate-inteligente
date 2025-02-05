from typing import Optional
import sys
import os
import os.path as osp
import pickle

import numpy as np

import torch
import torch.nn as nn
import torch.nn.functional as F
import kornia  # Caso esteja sendo utilizado em outros trechos

from loguru import logger

from .utils import get_reduction_method
from human_shape.utils import Tensor, StringList

__all__ = [
    'build_prior',
    'MeanPrior',
    'IdentityPrior',
    'PenaltyPrior',
    'BarrierPrior',
    'L1Prior',
    'L2Prior',
    'GMMPrior',
    'ThresholdPrior'
]


def build_prior(prior_type: str, rho: float = 100, reduction: str = 'mean', size_average: bool = True, **kwargs) -> nn.Module:
    logger.debug(f'Building prior: {prior_type}')
    if prior_type == 'l2':
        return L2Prior(reduction=reduction, **kwargs)
    elif prior_type == 'l1':
        return L1Prior(reduction=reduction, **kwargs)
    elif prior_type == 'identity':
        return IdentityPrior(reduction=reduction, **kwargs)
    elif prior_type == 'mean':
        return MeanPrior(reduction=reduction, **kwargs)
    elif prior_type == 'penalty':
        return PenaltyPrior(reduction=reduction, **kwargs)
    elif prior_type == 'barrier':
        return BarrierPrior(reduction=reduction, **kwargs)
    elif prior_type == 'threshold':
        return ThresholdPrior(reduction=reduction, **kwargs)
    elif prior_type == 'gmm':
        return GMMPrior(reduction=reduction, **kwargs)
    elif prior_type == 'gender-shape':
        gender_shape_cfg = kwargs.get('gender_shape', {})
        return GenderShapePrior(reduction=reduction, **gender_shape_cfg)
    else:
        raise ValueError(f'Unknown prior type: {prior_type}')


class MeanPrior(nn.Module):
    def __init__(self, mean, reduction: str = 'mean', **kwargs) -> None:
        """
        Penaliza a distância quadrática em relação a uma média.
        """
        super().__init__()
        if not isinstance(mean, torch.Tensor):
            mean = torch.tensor(mean, dtype=torch.float32)
        self.register_buffer('mean', mean.view(1, *list(mean.shape)))
        self.reduction_str = reduction
        self.reduction = get_reduction_method(reduction)

    def extra_repr(self) -> str:
        return f'Mean: {self.mean.shape}'

    def forward(self, module_input: Tensor, *args, **kwargs) -> Tensor:
        # Calcula a soma dos quadrados da diferença em relação à média e a média por batch
        return (module_input - self.mean).pow(2).sum() / module_input.shape[0]


class IdentityPrior(nn.Module):
    def __init__(self, reduction: str = 'mean', **kwargs) -> None:
        """
        Penaliza entradas para que fiquem próximas da matriz identidade.
        """
        super().__init__()
        self.reduction_str = reduction
        self.reduction = get_reduction_method(reduction)
        identity = torch.eye(3, dtype=torch.float32).unsqueeze(dim=0)
        self.register_buffer('identity', identity)

    def forward(self, module_input: Tensor, *args, **kwargs) -> Tensor:
        x = module_input.view(-1, 3, 3)
        batch_size = module_input.shape[0]
        return (x - self.identity).pow(2).sum() / batch_size


class ThresholdPrior(nn.Module):
    def __init__(self, reduction: str = 'mean', margin: float = 1, norm: str = 'l2', epsilon: float = 1e-7, **kwargs) -> None:
        super().__init__()
        self.reduction_str = reduction
        self.reduction = get_reduction_method(reduction)
        self.margin = margin
        assert norm in ['l1', 'l2'], 'Norm must be "l1" or "l2"'
        self.norm = norm
        self.epsilon = epsilon

    def extra_repr(self) -> str:
        return f'Reduction: {self.reduction_str}\nMargin: {self.margin}\nNorm: {self.norm}'

    def forward(self, module_input: Tensor, *args, **kwargs) -> Tensor:
        batch_size = module_input.shape[0]
        abs_values = module_input.abs()
        mask = abs_values.gt(self.margin)
        invalid_values = torch.masked_select(module_input, mask)
        if self.norm == 'l1':
            return invalid_values.abs().sum() / (mask.to(dtype=module_input.dtype).sum() + self.epsilon)
        elif self.norm == 'l2':
            return invalid_values.pow(2).sum() / (mask.to(dtype=module_input.dtype).sum() + self.epsilon)


class PenaltyPrior(nn.Module):
    def __init__(self, reduction: str = 'mean', margin: float = 1, norm: str = 'l2', epsilon: float = 1e-7, use_vector: bool = True, **kwargs) -> None:
        """
        Penaliza suavemente para evitar que os parâmetros saiam do conjunto viável.
        """
        super().__init__()
        self.reduction_str = reduction
        self.reduction = get_reduction_method(reduction)
        self.margin = margin
        assert norm in ['l1', 'l2'], 'Norm must be "l1" or "l2"'
        self.norm = norm
        self.epsilon = epsilon
        self.use_vector = use_vector

    def extra_repr(self) -> str:
        return f'Reduction: {self.reduction_str}\nMargin: {self.margin}\nNorm: {self.norm}'

    def forward(self, module_input: Tensor, *args, **kwargs) -> Tensor:
        batch_size = module_input.shape[0]
        if self.use_vector:
            if self.norm == 'l1':
                param_norm = module_input.abs().view(batch_size, -1).sum(dim=-1)
                margin = self.margin
            elif self.norm == 'l2':
                param_norm = module_input.pow(2).view(batch_size, -1).sum(dim=-1)
                margin = self.margin ** 2
            thresholded_vals = F.relu(param_norm - margin)
            non_zeros = (thresholded_vals.gt(0).to(torch.float32).sum() + self.epsilon)
            return thresholded_vals.sum() / non_zeros
        else:
            upper_margin = F.relu(module_input - self.margin)
            lower_margin = F.relu(-(module_input + self.margin))
            with torch.no_grad():
                upper_non_zeros = (upper_margin.gt(0).to(torch.float32).sum() + self.epsilon)
                lower_non_zeros = (lower_margin.gt(0).to(torch.float32).sum() + self.epsilon)
            if self.norm == 'l1':
                return upper_margin.abs().sum() / upper_non_zeros + lower_margin.abs().sum() / lower_non_zeros
            elif self.norm == 'l2':
                return upper_margin.pow(2).sum() / upper_non_zeros + lower_margin.pow(2).sum() / lower_non_zeros


class BarrierPrior(nn.Module):
    def __init__(self, reduction: str = 'mean', margin: float = 1, barrier: str = 'log', epsilon: float = 1e-7, symmetric: bool = True, **kwargs) -> None:
        """
        Penaliza os parâmetros para que fiquem afastados da fronteira do conjunto viável.
        """
        super().__init__()
        self.reduction_str = reduction
        self.reduction = get_reduction_method(reduction)
        assert barrier in ['log', 'inv'], 'Barrier must be "log" or "inv"'
        self.barrier = barrier
        self.epsilon = epsilon
        self.symmetric = symmetric
        self.register_buffer('margin', torch.tensor(margin))

    def extra_repr(self) -> str:
        return f'Reduction: {self.reduction_str}\nMargin: {self.margin.item()}\nBarrier: {self.barrier}\nSymmetric: {self.symmetric}'

    def forward(self, module_input: Tensor, *args, **kwargs) -> Tensor:
        if self.barrier == 'log':
            loss = -torch.log(self.margin) - torch.log(-(module_input - self.margin) + self.epsilon).mean()
            if self.symmetric:
                loss += -torch.log(self.margin) - torch.log((module_input + self.margin) + self.epsilon).mean()
        elif self.barrier == 'inv':
            loss = -1 / (module_input - self.margin + self.epsilon).mean()
            if self.symmetric:
                loss += 1 / (module_input + self.margin)
                loss -= 1  # Ajuste para zerar o mínimo
        return loss


class L1Prior(nn.Module):
    def __init__(self, dtype: torch.dtype = torch.float32, reduction: str = 'mean', **kwargs) -> None:
        super().__init__()
        self.reduction = get_reduction_method(reduction)
        self.reduction_str = reduction

    def extra_repr(self) -> str:
        return f'Reduction: {self.reduction_str}'

    def forward(self, module_input: Tensor, *args, **kwargs) -> Tensor:
        return self.reduction(module_input.abs().sum(dim=-1))


class L2Prior(nn.Module):
    def __init__(self, dtype: torch.dtype = torch.float32, reduction: str = 'mean', **kwargs) -> None:
        super().__init__()
        self.reduction = get_reduction_method(reduction)
        self.reduction_str = reduction

    def extra_repr(self) -> str:
        return f'Reduction: {self.reduction_str}'

    def forward(self, module_input: Tensor, *args, **kwargs) -> Tensor:
        return self.reduction(module_input.pow(2)) * 0.5


class GMMPrior(nn.Module):
    def __init__(self, path: str, num_gaussians: int = 6, dtype: torch.dtype = torch.float32, epsilon: float = 1e-16, reduction: str = 'mean', use_max: bool = False, **kwargs) -> None:
        super().__init__()
        logger.debug(f'Loading GMMPrior from {path}')
        np_dtype = {torch.float32: np.float32, torch.float64: np.float64}.get(dtype)
        if np_dtype is None:
            raise ValueError(f'Unknown dtype {dtype}')
        self.num_gaussians = num_gaussians
        self.epsilon = epsilon
        self.reduction = get_reduction_method(reduction)
        self.use_max = use_max
        self.dtype = dtype

        path = osp.expanduser(osp.expandvars(path))
        with open(path, 'rb') as f:
            gmm = pickle.load(f, encoding='latin1')

        if isinstance(gmm, dict):
            means = gmm['means']
            covs = gmm['covars']
            weights = gmm['weights']
        elif 'sklearn.mixture.gmm.GMM' in str(type(gmm)):
            means = gmm.means_
            covs = gmm.covars_
            weights = gmm.weights_
        else:
            raise ValueError(f'Unknown type for the prior: {type(gmm)}')

        self.register_buffer('means', torch.tensor(means, dtype=dtype))
        self.register_buffer('covs', torch.tensor(covs, dtype=dtype))
        precisions = np.stack([np.linalg.inv(cov) for cov in covs])
        self.register_buffer('precisions', torch.tensor(precisions, dtype=dtype))
        nll_weights = torch.tensor(gmm['weights'], dtype=dtype).unsqueeze(dim=0)
        self.register_buffer('nll_weights', torch.log(nll_weights))
        weights = torch.tensor(gmm['weights'], dtype=dtype).unsqueeze(dim=0)
        self.register_buffer('weights', weights)
        self.register_buffer('pi_term', torch.log(torch.tensor(2 * np.pi, dtype=dtype)))
        cov_dets = [np.log(np.linalg.det(covs[idx])) for idx in range(covs.shape[0])]
        self.register_buffer('cov_dets', torch.tensor(cov_dets, dtype=dtype))
        self.random_var_dim = self.means.shape[1]

    def extra_repr(self) -> str:
        msg = [
            f'Mean: {self.means.shape}',
            f'Covariance: {self.covs.shape}'
        ]
        return '\n'.join(msg)

    def get_mean(self) -> Tensor:
        mean_pose = torch.matmul(self.weights, self.means)
        return mean_pose

    def max_log_likelihood(self, pose: Tensor, *args) -> Tensor:
        diff_from_mean = pose.unsqueeze(dim=1) - self.means
        prec_diff_prod = torch.einsum('mij,bmj->bmi', [self.precisions, diff_from_mean])
        diff_prec_quadratic = (prec_diff_prod * diff_from_mean).sum(dim=-1)
        curr_loglikelihood = -0.5 * (diff_prec_quadratic + self.cov_dets + self.random_var_dim * self.pi_term)
        curr_loglikelihood += -self.nll_weights
        min_likelihood, _ = torch.min(curr_loglikelihood, dim=1)
        return self.reduction(min_likelihood)

    def logsumexp_likelihood(self, pose: Tensor, *args, **kwargs) -> Tensor:
        diff_from_mean = pose.unsqueeze(dim=1) - self.means
        prec_diff_prod = torch.einsum('mij,bmj->bmi', [self.precisions, diff_from_mean])
        diff_prec_quadratic = (prec_diff_prod * diff_from_mean).sum(dim=-1)
        exponent = (self.nll_weights - 0.5 * self.random_var_dim * self.pi_term -
                    0.5 * self.cov_dets - 0.5 * diff_prec_quadratic)
        logsumexp = -torch.logsumexp(exponent, dim=-1)
        return self.reduction(logsumexp)

    def forward(self, pose: Tensor, *args) -> Tensor:
        if len(pose.shape) == 4:
            raise NotImplementedError("Batch of rotations in 4D not supported.")
        if self.use_max:
            return self.max_log_likelihood(pose, *args)
        else:
            return self.logsumexp_likelihood(pose, *args)


class NormalPrior(nn.Module):
    def __init__(self, stats_path: str, reduction: str = 'mean', **kwargs) -> None:
        super().__init__()
        self.reduction = get_reduction_method(reduction)
        stats_path = osp.expandvars(stats_path)
        assert osp.exists(stats_path), f'Statistics path does not exist: {stats_path}'
        stats_data = np.load(stats_path)
        mean = stats_data['mean'][np.newaxis]
        covariance = stats_data['covariance'][np.newaxis]
        self.register_buffer('mean', torch.tensor(mean, dtype=torch.float32))
        precision = np.linalg.pinv(stats_data['covariance'])
        self.register_buffer('covariance', torch.tensor(covariance, dtype=torch.float32))
        self.register_buffer('precision', torch.tensor(precision, dtype=torch.float32)[None])
    def forward(self, module_input: Tensor, *args, **kwargs) -> float:
        if len(module_input) < 1:
            return torch.tensor(0, dtype=module_input.dtype, device=module_input.device)
        num_betas = module_input.shape[-1]
        diff = (module_input - self.mean[:, :num_betas]).unsqueeze(dim=-1)
        prec = self.precision[:, :num_betas, :num_betas].expand(module_input.shape[0], -1, -1)
        dist = torch.bmm(diff.permute(0, 2, 1), torch.bmm(prec, diff)).reshape(module_input.shape[0], -1)
        return self.reduction(dist)


class GenderShapePrior(nn.Module):
    def __init__(self, female_stats_path: str, male_stats_path: str, reduction: str = 'mean', prior_type: str = 'normal', **kwargs) -> None:
        super().__init__()
        self.reduction_str = reduction
        self.reduction = get_reduction_method(reduction)
        if prior_type == 'normal':
            self.female_prior = NormalPrior(female_stats_path, reduction='none')
            self.male_prior = NormalPrior(male_stats_path, reduction='none')
        elif prior_type == 'gmm':
            raise NotImplementedError
        else:
            raise ValueError(f'Unknown prior type: {prior_type}')

    def extra_repr(self) -> str:
        return f'Reduction: {self.reduction_str}'

    def forward(self, module_input: Tensor, genders: Optional[StringList] = None, *args, **kwargs) -> Tensor:
        batch_size = module_input.shape[0]
        if genders is None:
            return module_input.pow(2) / batch_size
        female_indices = []
        male_indices = []
        neutral_indices = []
        for ii, gender in enumerate(genders):
            if gender.lower() in ['f', 'female']:
                female_indices.append(ii)
            elif gender.lower() in ['m', 'male']:
                male_indices.append(ii)
            else:
                neutral_indices.append(ii)
        female_prior_loss = self.female_prior(module_input[female_indices])
        male_prior_loss = self.male_prior(module_input[male_indices])
        neutral_prior_loss = module_input[neutral_indices].pow(2)
        loss = female_prior_loss.sum() + male_prior_loss.sum() + neutral_prior_loss.sum()
        return loss / batch_size
