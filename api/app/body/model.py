"""Modelo de corpo Anny (Apache-2.0) e medição geométrica na malha.

Convenções da malha: metros, Z para cima, X lateral, frente em -Y.
"""
from functools import lru_cache

import numpy as np
import torch
from scipy.spatial import ConvexHull

import anny
from anny.anthropometry import Anthropometry

SEX_VALUE = {"male": 0.0, "female": 1.0}
ADULT_AGE = 2 / 3
SHAPE_PHENOTYPES = ("muscle", "weight", "proportions")
LOCAL_CHANGES = (
    "measure-bust-circ-incr",
    "measure-underbust-circ-incr",
    "measure-waist-circ-incr",
    "measure-hips-circ-incr",
    "measure-thigh-circ-incr",
    "torso-scale-depth-incr",
    "torso-scale-horiz-incr",
    "hip-scale-depth-incr",
    "hip-scale-horiz-incr",
)
ARM_BONES = ("upperarm", "lowerarm", "wrist", "finger", "metacarpal")
# Níveis usados para comparar a silhueta da foto com a da malha
FIT_LEVELS = ("chest", "under_bust", "waist", "hips")


class Body:
    def __init__(self, sex: str):
        self.sex = sex
        self.model = anny.create_fullbody_model(local_changes="default", triangulate_faces=True)
        self.anthro = Anthropometry(self.model)
        labels = self.model.bone_labels
        weights = self.model.vertex_bone_weights
        ids = self.model.vertex_bone_indices
        dominant = ids.gather(1, weights.argmax(1, keepdim=True))[:, 0].numpy()
        arm_ids = [i for i, n in enumerate(labels) if n.startswith(ARM_BONES)]
        is_arm = np.isin(dominant, arm_ids)
        faces = self.model.faces.numpy()
        torso = faces[~is_arm[faces].any(axis=1)]
        edges = np.sort(np.concatenate([torso[:, [0, 1]], torso[:, [1, 2]], torso[:, [2, 0]]]), axis=1)
        self.edges = torch.from_numpy(np.unique(edges, axis=0))
        self.torso_vertices = torch.from_numpy(np.unique(torso))
        self.bone = {n: i for i, n in enumerate(labels)}

    def defaults(self) -> dict:
        p = {name: 0.5 for name in SHAPE_PHENOTYPES}
        p["height"] = 0.5
        p.update({name: 0.0 for name in LOCAL_CHANGES})
        return p

    def mesh(self, params: dict, stature_m: float):
        """Vértices e articulações em pose neutra, escalados para a altura informada."""
        phen = {k: params[k] for k in (*SHAPE_PHENOTYPES, "height")}
        phen["gender"] = SEX_VALUE[self.sex]
        phen["age"] = ADULT_AGE
        out = self.model(
            phenotype_kwargs=phen,
            local_changes_kwargs={k: params[k] for k in LOCAL_CHANGES},
            return_bone_ends=True,
        )
        v = out["rest_vertices"][0]
        joints = out["rest_bone_heads"][0]
        floor = v[:, 2].min()
        scale = stature_m / (v[:, 2].max() - floor)
        offset = torch.stack([floor * 0, floor * 0, floor])
        return (v - offset) * scale, (joints - offset) * scale

    def slice(self, v: torch.Tensor, z: float, leg_only: bool = False) -> torch.Tensor:
        """Pontos onde o plano horizontal z corta o tronco (sem braços). Diferenciável."""
        a, b = v[self.edges[:, 0]], v[self.edges[:, 1]]
        cross = (a[:, 2] - z) * (b[:, 2] - z) < 0
        a, b = a[cross], b[cross]
        t = (z - a[:, 2]) / (b[:, 2] - a[:, 2])
        pts = a + t[:, None] * (b - a)
        if leg_only:
            pts = pts[pts[:, 0] > 0]
        return pts

    def girth(self, v: torch.Tensor, z: float, leg_only: bool = False) -> float:
        """Perímetro do contorno convexo, como uma fita métrica esticada."""
        pts = self.slice(v, z, leg_only)[:, :2].detach().numpy()
        if len(pts) < 3:
            return 0.0
        return float(ConvexHull(pts).area)  # em 2D, "area" é o perímetro

    def levels(self, v: torch.Tensor, joints: torch.Tensor) -> dict:
        """Alturas anatômicas (m a partir do chão) de cada circunferência."""
        v, joints = v.detach(), joints.detach()
        stature = float(v[:, 2].max())
        jz = lambda name: float(joints[self.bone[name], 2])
        torso = v[self.torso_vertices]

        hip_joint = jz("upperleg01.L")
        candidates = np.linspace(hip_joint - 0.06 * stature, hip_joint + 0.02 * stature, 9)
        hips = float(max(candidates, key=lambda z: self.girth(v, z)))

        mid = torso[torso[:, 0].abs() < 0.008 * stature]
        mid = mid[(mid[:, 2] > hip_joint - 0.12 * stature) & (mid[:, 2] < hip_joint)]
        crotch = float(mid[:, 2].min())

        # Tórax e sob o busto em fração fixa da estatura: a circunferência cresce
        # continuamente até a axila, então um nível "pelo máximo" seria instável.
        necks = np.linspace(jz("neck01"), jz("neck01") + 0.02 * stature, 5)
        return {
            "chest": 0.72 * stature,
            "under_bust": 0.68 * stature,
            "waist": float(v[self.anthro.waist_vertex_indices, 2].mean()),
            "hips": hips,
            "thigh": crotch - 0.02 * stature,
            "neck": float(min(necks, key=lambda z: self.girth(v, z) or 9.0)),
            "crotch": crotch,
        }

    def measurements(self, params: dict, stature_m: float) -> dict:
        with torch.no_grad():
            v, joints = self.mesh(params, stature_m)
        lv = self.levels(v, joints)
        j = lambda name: joints[self.bone[name]]
        dist = lambda a, b: float(torch.linalg.norm(j(a) - j(b)))
        return {
            "height": stature_m,
            "chest": self.girth(v, lv["chest"]),
            "under_bust": self.girth(v, lv["under_bust"]),
            "waist": self.girth(v, lv["waist"]),
            "hips": self.girth(v, lv["hips"]),
            "thigh": self.girth(v, lv["thigh"], leg_only=True),
            "neck": self.girth(v, lv["neck"]),
            "shoulder_width": dist("upperarm01.L", "upperarm01.R"),
            "arm_length": dist("upperarm01.L", "lowerarm01.L") + dist("lowerarm01.L", "wrist.L"),
            "inseam": lv["crotch"],
            "mass": float(self.anthro.mass(v[None].float()).item()),
        }


@lru_cache(maxsize=2)
def get_body(sex: str) -> Body:
    return Body(sex)
