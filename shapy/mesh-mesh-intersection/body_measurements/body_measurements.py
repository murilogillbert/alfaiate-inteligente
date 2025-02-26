from typing import NewType, Dict, Tuple
import os.path as osp
import yaml
import numpy as np

from mesh_mesh_intersection import MeshMeshIntersection
import torch
import torch.nn as nn
from scipy.spatial import ConvexHull
from loguru import logger

Tensor = NewType('Tensor', torch.Tensor)

class BodyMeasurements(nn.Module):
    # A densidade do corpo humano: 985 kg/m^3
    DENSITY = 985

    def __init__(self, cfg, **kwargs):
        """
        Inicializa o módulo que computa medições do corpo a partir de uma malha.
        Carrega as definições e os vértices dos YAMLs.
        """
        super(BodyMeasurements, self).__init__()

        # Caminhos dos arquivos YAML
        meas_definition_path = cfg.get('meas_definition_path', '')
        meas_definition_path = osp.expanduser(osp.expandvars(meas_definition_path))
        meas_vertices_path = cfg.get('meas_vertices_path', '')
        meas_vertices_path = osp.expanduser(osp.expandvars(meas_vertices_path))

        with open(meas_definition_path, 'r') as f:
            self.measurements_definitions = yaml.safe_load(f)

        with open(meas_vertices_path, 'r') as f:
            meas_vertices = yaml.safe_load(f)
        self.meas_vertices = meas_vertices

        # Define vértices para o cálculo da altura (topo da cabeça e calcanhar esquerdo)
        head_top = self.meas_vertices['HeadTop']
        left_heel = self.meas_vertices['HeelLeft']
        self.head_top_face_idx = head_top['face_idx']
        self.left_heel_face_idx = left_heel['face_idx']

        head_top_bc = torch.tensor(head_top['bc'], dtype=torch.float32)
        self.register_buffer('head_top_bc', head_top_bc)
        left_heel_bc = torch.tensor(left_heel['bc'], dtype=torch.float32)
        self.register_buffer('left_heel_bc', left_heel_bc)

        # Define as medidas de perímetro (usando a notação *_p para perímetro)
        # Inclui as medidas já existentes e as novas: UpperArm, Forearm, Thigh e Calf.
        periphery_keys = [
            ('chest', 'CW_p'),
            ('waist', 'BW_p'),
            ('hips', 'IW_p'),
            ('under_bust', 'UB_p'),
            ('head', 'Head_p'),
            ('UpperArm', 'UpperArm_p'),
            ('Forearm', 'Forearm_p'),
            ('Thigh', 'Thigh_p'),
            ('Calf', 'Calf_p')
        ]
        self.periphery_data = {}
        for name, action_key in periphery_keys:
            action = self.measurements_definitions.get(action_key, None)
            if action is None:
                continue
            periphery_data = self.meas_vertices[action[0]]
            self.periphery_data[name] = {
                'face_idx': periphery_data['face_idx'],
                'bcs': torch.tensor(periphery_data['bc'], dtype=torch.float32)
            }
            self.register_buffer(f'{name}_bcs', self.periphery_data[name]['bcs'])

        max_collisions = cfg.get('max_collisions', 256)
        self.isect_module = MeshMeshIntersection(max_collisions=max_collisions)

        # Pré-computa o plano base (vértices e faces) para _get_plane_at_heights.
        base_plane = torch.tensor(
            [[-1., 0, -1],
             [ 1., 0, -1],
             [ 1., 0,  1],
             [-1., 0,  1]],
            dtype=torch.float32
        )
        self.register_buffer('base_plane', base_plane)
        base_faces = torch.tensor([[0, 1, 2], [0, 2, 3]], dtype=torch.long)
        self.register_buffer('base_faces', base_faces)

    def extra_repr(self) -> str:
        return f'Human Body Density: {self.DENSITY}'

    def _get_plane_at_heights(self, height: Tensor) -> Tuple[Tensor, Tensor, Tensor]:
        """
        Gera um plano horizontal para cada amostra usando o buffer pré-computado.
        
        Args:
            height: Tensor de shape (batch_size,) com a altura desejada para o plano.
        
        Returns:
            Tuple (verts, faces, verts_faces)
        """
        device = height.device
        batch_size = height.shape[0]
        verts = self.base_plane.unsqueeze(0).expand(batch_size, -1, -1).clone()
        verts[:, :, 1] = height.view(-1, 1)
        faces = self.base_faces
        verts_faces = verts[:, faces]  # Shape: (batch_size, 2, 3, 3)
        return verts, faces, verts_faces

    def compute_peripheries(self, triangles: Tensor, peripheries_to_compute: Dict[str, bool]) -> Dict[str, Tensor]:
        """
        Computa as medidas de perímetro (circunferências) para as regiões configuradas.
        """
        output = {}
        for name, data in self.periphery_data.items():
            if not peripheries_to_compute.get(name, False):
                continue

            face_index = data['face_idx']
            bcs = data['bcs'].to(triangles.device)
            # Calcula a posição do vértice ponderado pelos coeficientes baricêntricos
            vertex = (triangles[:, face_index] * bcs.reshape(1, 3, 1)).sum(dim=1)
            # Gera o plano na altura do vértice (usa apenas a coordenada Y)
            _, _, plane_tris = self._get_plane_at_heights(vertex[:, 1])

            with torch.no_grad():
                collision_faces, collision_bcs = self.isect_module(plane_tris, triangles)

            # Seleciona os triângulos que colidiram
            selected_triangles = triangles.view(-1, 3, 3)[
                (collision_faces + torch.arange(triangles.shape[0]).view(-1, 1).to(triangles.device) * triangles.shape[1]).reshape(-1)
            ].reshape(triangles.shape[0], -1, 3, 3)

            # Calcula os pontos de interseção usando os coeficientes baricêntricos
            points = (selected_triangles[:, :, None] * collision_bcs[:, :, :, :, None]).sum(dim=-2)
            # Redimensiona para (batch_size, num_points, 2, 3) e extrai as coordenadas X e Z
            points = points.reshape(triangles.shape[0], -1, 2, 3)

            # Converte para CPU/NumPy para calcular o convex hull
            np_points = points.detach().cpu().numpy()
            collision_faces_np = collision_faces.detach().cpu().numpy()

            output[name] = {'tensor': []}
            for ii in range(triangles.shape[0]):
                valid_face_idxs = np.where(collision_faces_np[ii] > 0)[0]
                points_in_plane = np_points[ii, valid_face_idxs, :, :][:, :, [0, 2]].reshape(-1, 2)
                if points_in_plane.shape[0] < 3:
                    meas_value = 0.0
                else:
                    hull = ConvexHull(points_in_plane)
                    diffs = hull.points[hull.simplices[:, 1]] - hull.points[hull.simplices[:, 0]]
                    meas_value = np.sum(np.linalg.norm(diffs, axis=1))
                output[name]['tensor'].append(meas_value)
            output[name]['tensor'] = torch.tensor(output[name]['tensor'], dtype=torch.float32, device=triangles.device)
        return output

    def compute_height(self, shaped_triangles: Tensor) -> Tensor:
        """
        Computa a altura como a distância vertical entre o topo da cabeça e o calcanhar esquerdo.
        """
        head_top_tri = shaped_triangles[:, self.head_top_face_idx]
        head_top = (head_top_tri * self.head_top_bc.reshape(1, 3, 1)).sum(dim=1)
        left_heel_tri = shaped_triangles[:, self.left_heel_face_idx]
        left_heel = (left_heel_tri * self.left_heel_bc.reshape(1, 3, 1)).sum(dim=1)
        return torch.abs(head_top[:, 1] - left_heel[:, 1])

    def compute_mass(self, tris: Tensor) -> Tensor:
        """
        Computa a massa com base no volume da malha e na densidade.
        """
        x, y, z = tris[:, :, :, 0], tris[:, :, :, 1], tris[:, :, :, 2]
        volume = (torch.abs(
            -x[:, :, 2] * y[:, :, 1] * z[:, :, 0] +
            x[:, :, 1] * y[:, :, 2] * z[:, :, 0] +
            x[:, :, 2] * y[:, :, 0] * z[:, :, 1] -
            x[:, :, 0] * y[:, :, 2] * z[:, :, 1] -
            x[:, :, 1] * y[:, :, 0] * z[:, :, 2] +
            x[:, :, 0] * y[:, :, 1] * z[:, :, 2]
        ).sum(dim=1) / 6.0)
        return volume * self.DENSITY

    def compute_linear_distance(self, triangles: Tensor, landmark1: dict, landmark2: dict) -> Tensor:
        """
        Computa a distância euclidiana entre dois marcos definidos nos vértices.
        """
        device = triangles.device
        face_idx1 = landmark1['face_idx']
        bc1 = torch.tensor(landmark1['bc'], dtype=torch.float32, device=device)
        face_idx2 = landmark2['face_idx']
        bc2 = torch.tensor(landmark2['bc'], dtype=torch.float32, device=device)
        point1 = (triangles[:, face_idx1] * bc1.reshape(1, 3, 1)).sum(dim=1)
        point2 = (triangles[:, face_idx2] * bc2.reshape(1, 3, 1)).sum(dim=1)
        return torch.norm(point1 - point2, dim=1)

    def forward(self,
                triangles: Tensor,
                compute_mass: bool = True,
                compute_height: bool = True,
                peripheries_to_compute: Dict[str, bool] = None,
                **kwargs) -> Dict[str, Tensor]:
        """
        Computa todas as medições solicitadas e retorna um dicionário estruturado.
        """
        measurements = {}
        if compute_mass:
            measurements['mass'] = {'tensor': self.compute_mass(triangles)}
        if compute_height:
            measurements['height'] = {'tensor': self.compute_height(triangles)}
        if peripheries_to_compute is None:
            peripheries_to_compute = {
                # Ativa todas as medidas de perímetro definidas
                'chest': True,
                'waist': True,
                'hips': True,
                'under_bust': True,
                'head': True,
                'UpperArm': True,
                'Forearm': True,
                'Thigh': True,
                'Calf': True
            }

        # Calcula as medidas de perímetro (incluindo as novas)
        periphery_results = self.compute_peripheries(triangles, peripheries_to_compute)
        measurements.update(periphery_results)

        # Medidas lineares adicionais
        if 'ShoulderApose' in self.meas_vertices and 'Crotch' in self.meas_vertices:
            body_length = self.compute_linear_distance(triangles,
                                                       self.meas_vertices['ShoulderApose'],
                                                       self.meas_vertices['Crotch'])
            measurements['body_length'] = {'tensor': body_length}
        if 'ShoulderRight' in self.meas_vertices and 'WristRight' in self.meas_vertices:
            arm_length = self.compute_linear_distance(triangles,
                                                      self.meas_vertices['ShoulderRight'],
                                                      self.meas_vertices['WristRight'])
            measurements['arm_length'] = {'tensor': arm_length}
        if 'ShoulderLeft' in self.meas_vertices and 'ShoulderRight' in self.meas_vertices:
            shoulder_width = self.compute_linear_distance(triangles,
                                                           self.meas_vertices['ShoulderLeft'],
                                                           self.meas_vertices['ShoulderRight'])
            measurements['shoulder_width'] = {'tensor': shoulder_width}
        if 'Crotch' in self.meas_vertices and 'HeelLeft' in self.meas_vertices:
            leg_length = self.compute_linear_distance(triangles,
                                                      self.meas_vertices['Crotch'],
                                                      self.meas_vertices['HeelLeft'])
            measurements['leg_length'] = {'tensor': leg_length}
        # Novas medidas lineares:
        if 'Inseam' in self.meas_vertices:
            inseam = self.compute_linear_distance(triangles,
                                                  self.meas_vertices['Crotch'],
                                                  self.meas_vertices['LeftAnkle'])
            measurements['inseam'] = {'tensor': inseam}
        if 'SleeveLength' in self.meas_vertices:
            sleeve_length = self.compute_linear_distance(triangles,
                                                         self.meas_vertices['ShoulderRight'],
                                                         self.meas_vertices['WristRight'])
            measurements['sleeve_length'] = {'tensor': sleeve_length}

        return {'measurements': measurements}
