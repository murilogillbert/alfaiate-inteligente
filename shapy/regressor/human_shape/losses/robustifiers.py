from __future__ import print_function, absolute_import, division

import sys
import time
from typing import Callable, Iterator, Union, Optional, List

import os.path as osp
import yaml
from loguru import logger

import pickle

import numpy as np

import torch
import torch.autograd as autograd
import torch.nn as nn
import torch.nn.functional as F


def build_robustifier(robustifier_type: Optional[str] = None, **kwargs) -> Optional[nn.Module]:
    """
    Cria e retorna um módulo robustificador com base no tipo especificado.
    Se robustifier_type for None ou 'none', retorna None.
    """
    if robustifier_type is None or robustifier_type == 'none':
        return None
    elif robustifier_type == 'gmof':
        return GMOF(**kwargs)
    elif robustifier_type == 'charbonnier':
        return Charbonnier(**kwargs)
    elif robustifier_type == 'wing':
        return Wing(**kwargs)
    else:
        raise ValueError(f'Unknown robustifier: {robustifier_type}')


class GMOF(nn.Module):
    def __init__(self, rho: float = 100, **kwargs) -> None:
        """
        Robustificador baseado no GMof loss.
        """
        super().__init__()
        self.rho = rho

    def extra_repr(self) -> str:
        return f'Rho = {self.rho}'

    def forward(self, residual: torch.Tensor) -> torch.Tensor:
        squared_residual = residual.pow(2)
        # Retorna a fração (squared_residual / (squared_residual + rho^2))
        return torch.div(squared_residual, squared_residual + self.rho ** 2)


class Charbonnier(nn.Module):
    def __init__(self, epsilon: float = 1e-6, **kwargs) -> None:
        """
        Robustificador baseado na Charbonnier loss.
        """
        super().__init__()
        self.epsilon = epsilon

    def extra_repr(self) -> str:
        return f'Epsilon = {self.epsilon}'

    def forward(self, residual: torch.Tensor) -> torch.Tensor:
        return torch.sqrt(residual.pow(2) + self.epsilon ** 2)


class Wing(nn.Module):
    """
    Implementa a Wing loss, conforme descrita em:
    Feng, Zhen-Hua et al. "Wing loss for robust facial landmark localisation with convolutional neural networks." CVPR 2018.
    """
    def __init__(self, threshold: float = 0.1, scale: float = 1.0, epsilon: float = 2.0, **kwargs) -> None:
        super().__init__()
        self.threshold = threshold
        self.scale = scale
        # A constante é definida para garantir a continuidade da função
        self.constant = self.threshold - self.threshold * np.log(1 + self.threshold / self.scale)

    def extra_repr(self) -> str:
        return f'Threshold: {self.threshold}\nConstant: {self.constant}\nScale: {self.scale}'

    def forward(self, residual: torch.Tensor) -> torch.Tensor:
        abs_residual = residual.abs()
        # Condição: se a magnitude for menor que o threshold
        cond = abs_residual < self.threshold
        # Se menor, aplica a função logarítmica; caso contrário, função linear com compensação pela constante
        loss = torch.where(
            cond,
            self.threshold * torch.log(1 + abs_residual / self.scale),
            abs_residual - self.constant
        )
        return loss
