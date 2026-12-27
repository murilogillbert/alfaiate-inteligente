"""Treina o regressor nos corpos sintéticos (experimental, fora do produto).

Uso, dentro da imagem virfi-api: python treinar.py PASTA_DOS_LOTES SAIDA.npz
Só usa dados sintéticos (Anny, Apache-2.0): nada de bases com licença não comercial.
"""
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn

from gerar import TARGETS

EPOCHS, BATCH, MEMBERS = 60, 256, 3


def network(inputs: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Linear(inputs, 192), nn.SiLU(), nn.Dropout(0.05),
        nn.Linear(192, 192), nn.SiLU(), nn.Dropout(0.05),
        nn.Linear(192, len(TARGETS)),
    )


def load(folder: Path):
    parts = [np.load(p) for p in sorted(folder.glob("lote-*.npz")) if ".tmp" not in p.name]
    x = torch.from_numpy(np.concatenate([p["x"] for p in parts])).float()
    y = torch.from_numpy(np.concatenate([p["y"] for p in parts])).float()
    return x, y


def main(x, y, out, keep=None) -> None:
    """keep: quais entradas a rede pode ver (as outras ficam zeradas no treino e no uso)."""
    torch.set_num_threads(3)
    order = torch.randperm(len(x), generator=torch.Generator().manual_seed(0))
    held, train = order[:2000], order[2000:]
    x_mean, x_std = x[train].mean(0), x[train].std(0).clamp(min=0.01)
    y_mean, y_std = y[train].mean(0), y[train].std(0)
    if keep is not None:
        x_std[~torch.from_numpy(keep)] = float("inf")
    xn, yn = (x - x_mean) / x_std, (y - y_mean) / y_std
    print(f"{len(train)} para treino, {len(held)} separados", flush=True)

    saved = {"x_mean": x_mean, "x_std": x_std, "y_mean": y_mean, "y_std": y_std}
    predictions = []
    for member in range(MEMBERS):
        torch.manual_seed(member)
        net = network(x.shape[1])
        opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=0.05)
        plan = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=EPOCHS * (len(train) // BATCH))
        for _ in range(EPOCHS):
            net.train()
            shuffled = train[torch.randperm(len(train))]
            for i in range(len(train) // BATCH):
                batch = shuffled[i * BATCH : (i + 1) * BATCH]
                noisy = xn[batch] + 0.05 * torch.randn_like(xn[batch])
                loss = torch.nn.functional.smooth_l1_loss(net(noisy), yn[batch], beta=0.3)
                opt.zero_grad()
                loss.backward()
                opt.step()
                plan.step()
        net.eval()
        with torch.no_grad():
            predictions.append(net(xn[held]) * y_std + y_mean)
        saved.update({f"m{member}.{k}": v for k, v in net.state_dict().items()})
        print(f"modelo {member + 1}/{MEMBERS} treinado", flush=True)

    error = (torch.stack(predictions).mean(0) - y[held]).abs().mean(0) * 100
    for name, value in zip(TARGETS, error.tolist()):
        print(f"  erro em sintéticos separados, {name}: {value:.2f} cm")
    np.savez_compressed(out, **{k: v.numpy().astype(np.float32) for k, v in saved.items()})


if __name__ == "__main__":
    main(*load(Path(sys.argv[1])), Path(sys.argv[2]))
