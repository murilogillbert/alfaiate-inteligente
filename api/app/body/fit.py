"""Ajusta o modelo de corpo às silhuetas (frente e, se houver, lado), à altura e ao peso."""
import json
import os
from pathlib import Path

import torch

from . import prior, rede, silhouette
from .model import FIT_LEVELS, LOCAL_CHANGES, get_body

ITERATIONS = 90
RELEVEL_EVERY = 30
# Distância suposta entre câmera e pessoa (a instrução de captura pede cerca de 3 m)
CAMERA_DISTANCE = 3.0
# Peso de cada parâmetro contra se afastar do corpo médio. Músculo e proporções quase
# não aparecem na silhueta: soltos, saturam para compensar erros de leitura.
PRIOR = {"muscle": 0.15, "proportions": 0.08, "weight": 0.01, "height": 0.01}
LOCAL_PRIOR = 0.004
# Sem peso informado, puxa de leve para um IMC típico
TYPICAL_BMI = 22.5
# Níveis intermediários do tronco, para comparar o contorno em mais pontos além dos quatro
# das medidas: nome -> (de, para, fração do caminho)
BETWEEN = {
    "crotch_hips": ("crotch", "hips", 0.5),
    "hips_waist_1": ("hips", "waist", 0.33),
    "hips_waist_2": ("hips", "waist", 0.66),
    "waist_under_bust": ("waist", "under_bust", 0.5),
    "under_bust_chest": ("under_bust", "chest", 0.5),
}


# Caimento informado pela pessoa. A roupa alarga a silhueta: a largura lida é descontada
# (folga) e, se a peça é larga, a foto pesa menos e a fórmula de altura e peso pesa mais.
# Valores arbitrados, ainda não calibrados com fita métrica.
EASE = {"justa": 0.0, "normal": 0.03, "larga": 0.07}
TRUST = {"justa": 1.0, "normal": 1.0, "larga": 0.5}
FORMULA_SHARE = {"justa": prior.WEIGHT, "normal": prior.WEIGHT, "larga": 0.7}
# Níveis e medidas cobertos pela peça de baixo; os demais, pela de cima
BOTTOM = ("crotch_hips", "hips", "hips_waist_1", "thigh")


def _project(points, axis, stature_m):
    """Câmera pinhole na meia altura. Vista 0 = frente, 1 = lado."""
    horizontal = points[:, axis]
    depth = points[:, 1] if axis == 0 else -points[:, 0]
    zc = CAMERA_DISTANCE + depth
    return horizontal / zc, (points[:, 2] - stature_m / 2) / zc


def _image_extent(body, v, stature_m, axis):
    """(topo, base) da pessoa na imagem projetada."""
    _, height = _project(v, axis, stature_m)
    return height.max(), height.min()


def _mesh_width(body, v, z, axis, stature_m):
    """Largura do tronco no nível z como a câmera a veria, em frações da altura na imagem."""
    u, _ = _project(body.slice(v, z), axis, stature_m)
    top, bottom = _image_extent(body, v, stature_m, axis)
    return (u.max() - u.min()) / (top - bottom)


def _mesh_row(body, v, z, axis, stature_m):
    """Altura relativa (0 = chão na imagem) em que o nível z aparece."""
    _, h = _project(body.slice(v, z), axis, stature_m)
    top, bottom = _image_extent(body, v, stature_m, axis)
    return float((h.mean() - bottom) / (top - bottom))


def _levels(body, v, joints):
    levels = body.levels(v, joints)
    between = {n: levels[a] + t * (levels[b] - levels[a]) for n, (a, b, t) in BETWEEN.items()}
    return {**levels, **between}


def _observe(body, v, levels, stature_m, view, photo):
    axis = 0 if view == "front" else 1
    rel = {n: _mesh_row(body, v.detach(), levels[n], axis, stature_m) for n in (*FIT_LEVELS, *BETWEEN)}
    # De frente, os níveis perto da axila podem incluir os braços; de lado, o braço fica dentro do contorno
    need_gap = ("chest", "under_bust", "under_bust_chest") if view == "front" else ()
    return silhouette.widths(photo[0], photo[1], rel, need_gap)


def _residuals(body, v, levels, stature_m, observed):
    """Pares (vista, nível, largura da malha, largura observada)."""
    for view, axis in (("front", 0), ("side", 1)):
        for name, value in observed.get(view, {}).items():
            yield view, name, _mesh_width(body, v, levels[name], axis, stature_m), value


def fit(
    sex: str,
    stature_m: float,
    front: tuple,
    side: tuple | None = None,
    weight_kg: float | None = None,
    top_fit: str = "justa",
    bottom_fit: str = "justa",
) -> dict:
    """front e side são (máscara booleana, coluna do centro do tronco)."""
    clothing = lambda name: bottom_fit if name in BOTTOM else top_fit
    body = get_body(sex)
    keys = list(body.defaults())
    x = torch.tensor([body.defaults()[k] for k in keys], dtype=torch.float32, requires_grad=True)
    lo = torch.tensor([-1.0 if k in LOCAL_CHANGES else 0.0 for k in keys])
    hi = torch.ones(len(keys))
    start = x.detach().clone()
    penalty = torch.tensor([PRIOR.get(k, LOCAL_PRIOR) for k in keys])
    opt = torch.optim.Adam([x], lr=0.04)
    huber = torch.nn.functional.smooth_l1_loss
    levels, observed, used = None, {}, set()

    for step in range(ITERATIONS):
        params = {k: x[i] for i, k in enumerate(keys)}
        v, joints = body.mesh(params, stature_m)
        if step % RELEVEL_EVERY == 0:
            levels = _levels(body, v, joints)
            observed = {"front": _observe(body, v, levels, stature_m, "front", front)}
            if side is not None:
                observed["side"] = _observe(body, v, levels, stature_m, "side", side)
            observed = {
                view: {n: w / (1 + EASE[clothing(n)]) for n, w in widths.items()}
                for view, widths in observed.items()
            }

        loss = (penalty * (x - start) ** 2).sum()
        for view, name, got, value in _residuals(body, v, levels, stature_m, observed):
            loss = loss + TRUST[clothing(name)] * huber(got / value, torch.ones_like(got), beta=0.05)
            used.add((view, name))
        mass = body.anthro.mass(v[None].float())[0]
        target, strength = (weight_kg, 2.0) if weight_kg else (TYPICAL_BMI * stature_m**2, 0.15)
        loss = loss + strength * huber(mass / target, torch.ones_like(mass), beta=0.05)

        opt.zero_grad()
        loss.backward()
        opt.step()
        with torch.no_grad():
            x.clamp_(lo, hi)

    params = dict(zip(keys, x.detach().tolist()))
    share = {name: FORMULA_SHARE[clothing(name)] for name in prior.COEFFICIENTS[sex]}
    measures = prior.blend(body.measurements(params, stature_m), sex, stature_m, weight_kg, share)
    measures = rede.apply(measures, sex, stature_m, weight_kg, front, side, top_fit, bottom_fit)
    measures = _calibrate(measures, sex)

    # Resíduo: quanto as larguras da malha ainda diferem das observadas
    with torch.no_grad():
        v, joints = body.mesh(params, stature_m)
    levels = _levels(body, v, joints)
    errors = [abs(float(got) / value - 1) for _, _, got, value in _residuals(body, v, levels, stature_m, observed)]
    residual = sum(errors) / len(errors) if errors else 1.0

    warnings = []
    read = sum(name in FIT_LEVELS for _, name in used)
    if read < (6 if side is not None else 3):
        warnings.append("Parte do contorno não pôde ser lida. Use roupa justa e braços afastados do corpo.")
    if side is None:
        warnings.append("Só a foto de frente: a profundidade do corpo foi estimada. Envie também a de lado.")
    if residual > 0.08:
        warnings.append("O corpo não se ajustou bem à silhueta. Vale tirar a foto novamente.")
    loose = "larga" in (top_fit, bottom_fit)
    if loose:
        warnings.append("Roupa larga reduz a precisão. Para um resultado melhor, refaça com roupa justa.")
    confidence = "baixa" if residual > 0.08 or read < 3 else ("média" if side is None or loose else "boa")

    return {
        "measurements": {
            k: {"value": round(val, 1 if k == "mass" else 3), "unit": "kg" if k == "mass" else "m"}
            for k, val in measures.items()
        },
        "confidence": confidence,
        "residual": round(residual, 4),
        "warnings": warnings,
    }


def _calibrate(measures: dict, sex: str) -> dict:
    """Correção linear por medida, aprendida com fita métrica (scripts de calibração)."""
    path = Path(os.getenv("DATA_DIR", "data")) / "calibration.json"
    if not path.exists():
        return measures
    table = json.loads(path.read_text(encoding="utf-8")).get(sex, {})
    return {
        k: v * table[k]["scale"] + table[k]["offset"] if k in table else v
        for k, v in measures.items()
    }
