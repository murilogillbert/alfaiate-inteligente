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

    # The density of the human body is 985 kg / m^3
    DENSITY = 985

    def __init__(self, cfg, **kwargs):
        '''
        Computes body measurements based on input mesh and predefined configurations.
        Loads measurement definitions and mesh vertices from YAML files.
        '''
        super(BodyMeasurements, self).__init__()

        meas_definition_path = cfg.get('meas_definition_path', '')
        meas_definition_path = osp.expanduser(
            osp.expandvars(meas_definition_path))
        meas_vertices_path = cfg.get('meas_vertices_path', '')
        meas_vertices_path = osp.expanduser(
            osp.expandvars(meas_vertices_path))

        with open(meas_definition_path, 'r') as f:
            measurements_definitions = yaml.safe_load(f)

        with open(meas_vertices_path, 'r') as f:
            meas_vertices = yaml.safe_load(f)

        # Define vertices for height computation (head top and left heel)
        head_top = meas_vertices['HeadTop']
        left_heel = meas_vertices['HeelLeft']

        self.head_top_face_idx = head_top['face_idx']
        self.left_heel_face_idx = left_heel['face_idx']

        head_top_bc = torch.tensor(head_top['bc'], dtype=torch.float32)
        self.register_buffer('head_top_bc', head_top_bc)

        left_heel_bc = torch.tensor(left_heel['bc'], dtype=torch.float32)
        self.register_buffer('left_heel_bc', left_heel_bc)

        # Define periphery (circumference) measurements
        self.periphery_data = {}
        for name, action_key in [('chest', 'CW_p'), ('waist', 'BW_p'), ('hips', 'IW_p'),
                                 ('under_bust', 'UB_p'), ('head', 'Head_p')]:
            action = measurements_definitions.get(action_key, None)
            if action is None:
                continue
            periphery_data = meas_vertices[action[0]]
            self.periphery_data[name] = {
                'face_idx': periphery_data['face_idx'],
                'bcs': torch.tensor(periphery_data['bc'], dtype=torch.float32)
            }
            self.register_buffer(f'{name}_bcs', self.periphery_data[name]['bcs'])

        max_collisions = cfg.get('max_collisions', 256)
        self.isect_module = MeshMeshIntersection(max_collisions=max_collisions)

    def extra_repr(self) -> str:
        return f'Human Body Density: {self.DENSITY}'

    def _get_plane_at_heights(self, height: Tensor) -> Tuple[Tensor, Tensor, Tensor]:
        '''
        Generates a horizontal plane at a specified height for collision detection.
        '''
        device = height.device
        batch_size = height.shape[0]

        verts = torch.tensor(
            [[-1., 0, -1], [1, 0, -1], [1, 0, 1], [-1, 0, 1]],
            device=device).unsqueeze(dim=0).expand(batch_size, -1, -1).clone()
        verts[:, :, 1] = height.reshape(batch_size, -1)
        faces = torch.tensor([[0, 1, 2], [0, 2, 3]], device=device, dtype=torch.long)

        return verts, faces, verts[:, faces]

    def compute_peripheries(
        self,
        triangles: Tensor,
        peripheries_to_compute: Dict[str, bool]
    ) -> Dict[str, Tensor]:
        '''
        Computes circumferences (peripheries) such as chest, waist, hips, under-bust, and head.
        '''
        output = {}
        for name, data in self.periphery_data.items():
            if not peripheries_to_compute.get(name, False):
                continue

            face_index = data['face_idx']
            bcs = data['bcs']

            vertex = (triangles[:, face_index] * bcs.reshape(1, 3, 1)).sum(axis=1)
            _, _, plane_tris = self._get_plane_at_heights(vertex[:, 1])

            with torch.no_grad():
                collision_faces, collision_bcs = self.isect_module(plane_tris, triangles)

            selected_triangles = triangles.view(-1, 3, 3)[
                (collision_faces + torch.arange(triangles.shape[0]).view(-1, 1).to(triangles.device) * triangles.shape[1]).reshape(-1)
            ].reshape(triangles.shape[0], -1, 3, 3)

            points = (selected_triangles[:, :, None] * collision_bcs[:, :, :, :, None]).sum(
                dim=-2).reshape(triangles.shape[0], -1, 2, 3)

            np_points = points.detach().cpu().numpy()
            collision_faces = collision_faces.detach().cpu().numpy()

            output[name] = {'tensor': []}
            for ii in range(triangles.shape[0]):
                valid_face_idxs = np.where(collision_faces[ii] > 0)[0]
                points_in_plane = np_points[ii, valid_face_idxs, :, :, [0, 2]].reshape(-1, 2)
                hull = ConvexHull(points_in_plane)
                meas_value = sum(np.sqrt(((hull.points[hull.simplices[:, 1]] - hull.points[hull.simplices[:, 0]]) ** 2).sum(axis=1)))
                output[name]['tensor'].append(meas_value)

            output[name]['tensor'] = torch.tensor(output[name]['tensor'], dtype=torch.float32)

        return output

    def compute_height(self, shaped_triangles: Tensor) -> Tensor:
        '''
        Computes the height by finding the vertical distance between the head top and the heel.
        '''
        head_top_tri = shaped_triangles[:, self.head_top_face_idx]
        head_top = (head_top_tri * self.head_top_bc.reshape(1, 3, 1)).sum(dim=1)

        left_heel_tri = shaped_triangles[:, self.left_heel_face_idx]
        left_heel = (left_heel_tri * self.left_heel_bc.reshape(1, 3, 1)).sum(dim=1)

        return torch.abs(head_top[:, 1] - left_heel[:, 1])

    def compute_mass(self, tris: Tensor) -> Tensor:
        '''
        Computes mass based on volume and density.
        '''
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

    def forward(
        self,
        triangles: Tensor,
        compute_mass: bool = True,
        compute_height: bool = True,
        peripheries_to_compute: Dict[str, bool] = None,
        **kwargs
    ):
        '''
        Computes all requested measurements and returns a structured dictionary.
        '''
        measurements = {}
        if compute_mass:
            measurements['mass'] = {'tensor': self.compute_mass(triangles)}

        if compute_height:
            measurements['height'] = {'tensor': self.compute_height(triangles)}

        if peripheries_to_compute is None:
            peripheries_to_compute = {}

        periphery_results = self.compute_peripheries(triangles, peripheries_to_compute)
        measurements.update(periphery_results)

        return {'measurements': measurements}
