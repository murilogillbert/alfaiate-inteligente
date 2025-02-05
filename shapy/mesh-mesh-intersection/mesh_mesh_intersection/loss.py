# -*- coding: utf-8 -*-

# Max-Planck-Gesellschaft zur Förderung der Wissenschaften e.V. (MPG) is
# holder of all proprietary rights on this computer program.
# You can only use this computer program if you have closed
# a license agreement with MPG or you get the right to use the computer
# program from someone who is authorized to grant you that right.
# Any use of the computer program without a valid license is prohibited and
# liable to prosecution.
#
# Copyright©2019 Max-Planck-Gesellschaft zur Förderung der Wissenschaften e.V.
# (MPG). acting on behalf of its Max Planck Institute for Intelligent Systems and the
# Max Planck Institute for Biological Cybernetics. All rights reserved.
#
# Contact: ps-license@tuebingen.mpg.de

from __future__ import absolute_import, print_function, division

import sys
import time
import torch
import torch.nn as nn
import torch.nn.functional as F

def calc_circumcircle(triangles, edge_cross_prod, idx=None):
    ''' Calculate the circumscribed circle for the given triangles

        Args:
            - triangles (torch.tensor BxTx3x3): The tensor that contains the
              coordinates of the triangle vertices
            - edge_cross_prod (torch.tensor BxCx3): Contains the unnormalized
              perpendicular vector to the surface of the triangle.
        Returns:
            - circumradius (torch.tensor BxTx1): The radius of the circumscribed circle
            - circumcenter (torch.tensor BxTx3): The center of the circumscribed circle
    '''
    alpha = triangles[:, :, 0] - triangles[:, :, 2]
    beta = triangles[:, :, 1] - triangles[:, :, 2]

    # Compute circumradius using a stable formulation
    eps = 1e-6
    numerator = torch.norm(alpha - beta, dim=2, keepdim=True)
    denom = 2 * (torch.norm(edge_cross_prod, dim=2, keepdim=True) + eps)
    # Multiplicadores para alpha e beta:
    norm_alpha = torch.norm(alpha, dim=2, keepdim=True)
    norm_beta = torch.norm(beta, dim=2, keepdim=True)
    circumradius = (numerator / denom) * norm_alpha * norm_beta

    # Calculate circumcenter using cross products and normalize by squared norm of cross product
    cross_alpha_beta = torch.cross(alpha, beta, dim=-1)
    circumcenter = torch.cross(
        torch.sum(alpha ** 2, dim=2, keepdim=True) * beta -
        torch.sum(beta ** 2, dim=2, keepdim=True) * alpha,
        cross_alpha_beta, dim=2)
    circumcenter /= (2 * torch.sum(edge_cross_prod ** 2, dim=2, keepdim=True) + eps)
    circumcenter = circumcenter + triangles[:, :, 2]
    return circumradius, circumcenter

def repulsion_intensity(x, sigma=0.5, penalize_outside=True, linear_max=1000):
    ''' Penalizer function '''
    quad_penalty = (-(1.0 - 2.0 * sigma) / (4.0 * sigma ** 2) *
                    x ** 2 - 1 / (2.0 * sigma) * x +
                    0.25 * (3 - 2 * sigma))
    linear_region_mask = (x.le(-sigma) & x.gt(-linear_max)).to(x.dtype)
    if penalize_outside:
        quad_region_mask = ((x > -sigma) & (x < sigma)).to(x.dtype)
    else:
        quad_region_mask = ((x > -sigma) & (x < 0)).to(x.dtype)

    return linear_region_mask * (-x + 1 - sigma) + quad_region_mask * quad_penalty

def dist_to_cone_axis(points_rel, dot_prod, cone_axis, cone_radius,
                      sigma=0.5, epsilon=1e-6, vectorized=True):
    ''' Computes the distance of each point to the cone axis

        Projects points onto the base plane of the cone and computes
        the normalized distance to the cone axis.
    '''
    if vectorized:
        numerator = torch.norm(points_rel - dot_prod.unsqueeze(dim=-1) * cone_axis.unsqueeze(dim=-2),
                               p=2, dim=-1)
        denominator = -cone_radius / sigma * dot_prod + cone_radius
    else:
        numerator = torch.norm(points_rel - dot_prod.unsqueeze(-1) * cone_axis, p=2, dim=-1)
        denominator = -cone_radius.view(-1) / sigma * dot_prod + cone_radius.view(-1)
    return numerator / (denominator + epsilon)

def conical_distance_field(triangle_points, cone_center, cone_radius,
                           cone_axis, sigma=0.5, vectorized=True,
                           penalize_outside=True, linear_max=1000):
    ''' Distance field calculation for a cone '''
    eps = 1e-6
    if vectorized:
        # Compute relative coordinates
        points_rel = triangle_points - cone_center.unsqueeze(dim=-2)
        dot_prod = torch.sum(points_rel * cone_axis.unsqueeze(dim=-2), dim=-1)
        axis_dist = dist_to_cone_axis(points_rel, dot_prod, cone_axis, cone_radius,
                                      sigma=sigma, epsilon=eps, vectorized=True)
        circumcenter_dist = repulsion_intensity(dot_prod, sigma=sigma,
                                                penalize_outside=penalize_outside,
                                                linear_max=linear_max)
        mask = (axis_dist < 1).to(triangle_points.dtype)
        distance_field = mask * ((1 - axis_dist) * circumcenter_dist).pow(2)
    else:
        batch_size, num_collisions, num_points = triangle_points.shape[:3]
        distance_field = torch.zeros([batch_size, num_collisions, 3],
                                     dtype=triangle_points.dtype,
                                     device=triangle_points.device)
        for idx in range(num_points):
            points_rel = triangle_points[:, :, idx, :] - cone_center
            dot_prod = torch.sum(points_rel * cone_axis, dim=-1)
            axis_dist = dist_to_cone_axis(points_rel, dot_prod, cone_axis, cone_radius,
                                          sigma=sigma, epsilon=eps, vectorized=False)
            circumcenter_dist = repulsion_intensity(dot_prod, sigma=sigma,
                                                    penalize_outside=penalize_outside)
            mask = (axis_dist < 1).to(triangle_points.dtype)
            distance_field[:, :, idx] = (1 - axis_dist) * mask * circumcenter_dist
    return torch.pow(distance_field, 2)

class DistanceFieldPenetrationLoss(nn.Module):
    def __init__(self, sigma=0.5, point2plane=False, vectorized=True,
                 penalize_outside=True, linear_max=1000):
        super(DistanceFieldPenetrationLoss, self).__init__()
        self.sigma = sigma
        self.point2plane = point2plane
        self.vectorized = vectorized
        self.penalize_outside = penalize_outside
        self.linear_max = linear_max

    def forward(self, triangles, collision_idxs):
        '''
        Args:
            - triangles: Tensor of size BxFx3x3 containing triangle vertices.
            - collision_idxs: Tensor of size Bx(-1)x2 with indices of colliding pairs.
        Returns:
            A tensor of size B with the self-penetration loss per mesh.
        '''
        coll_idxs = collision_idxs[:, :, 0].ge(0).nonzero()
        if coll_idxs.numel() == 0:
            return torch.zeros(triangles.shape[0],
                               dtype=triangles.dtype,
                               device=triangles.device,
                               requires_grad=triangles.requires_grad)

        receiver_faces = collision_idxs[coll_idxs[:, 0], coll_idxs[:, 1], 0]
        intruder_faces = collision_idxs[coll_idxs[:, 0], coll_idxs[:, 1], 1]

        batch_idxs = coll_idxs[:, 0]
        num_collisions = coll_idxs.shape[0]
        batch_size = triangles.shape[0]

        if intruder_faces.numel() == 0:
            return torch.tensor(0.0, dtype=triangles.dtype,
                                device=triangles.device,
                                requires_grad=triangles.requires_grad)

        # Calculate triangle edges and cross product to obtain normals
        edge0 = triangles[:, :, 1] - triangles[:, :, 0]
        edge1 = triangles[:, :, 2] - triangles[:, :, 0]
        aCrossb = torch.cross(edge0, edge1, dim=2)

        circumradius, circumcenter = calc_circumcircle(triangles, aCrossb)
        normals = aCrossb / (torch.norm(aCrossb, 2, dim=2, keepdim=True) + 1e-6)

        recv_triangles = triangles[batch_idxs, receiver_faces]
        intr_triangles = triangles[batch_idxs, intruder_faces]
        
        recv_normals = normals[batch_idxs, receiver_faces]
        recv_circumradius = circumradius[batch_idxs, receiver_faces]
        recv_circumcenter = circumcenter[batch_idxs, receiver_faces]

        intr_normals = normals[batch_idxs, intruder_faces]
        intr_circumradius = circumradius[batch_idxs, intruder_faces]
        intr_circumcenter = circumcenter[batch_idxs, intruder_faces]

        # Compute conical distance fields for collision pairs
        phi_receivers = conical_distance_field(
            intr_triangles,
            recv_circumcenter, recv_circumradius,
            recv_normals,
            sigma=self.sigma,
            vectorized=self.vectorized,
            penalize_outside=self.penalize_outside,
            linear_max=self.linear_max)

        phi_intruders = conical_distance_field(
            recv_triangles,
            intr_circumcenter, intr_circumradius,
            intr_normals,
            sigma=self.sigma,
            vectorized=self.vectorized,
            penalize_outside=self.penalize_outside,
            linear_max=self.linear_max)

        # Compute losses; use mean over collisions for stability
        if self.point2plane:
            receiver_loss = (-phi_receivers).pow(2).mean(dim=-1)
            intruder_loss = (-phi_intruders).pow(2).mean(dim=-1)
        else:
            receiver_loss = torch.norm(-phi_receivers.unsqueeze(-1) * intr_normals.unsqueeze(-2),
                                       p=2, dim=-1).pow(2).mean(dim=-1)
            intruder_loss = torch.norm(-phi_intruders.unsqueeze(-1) * recv_normals.unsqueeze(-2),
                                       p=2, dim=-1).pow(2).mean(dim=-1)

        # Create a batch mask and compute final loss as sum over collisions normalized per batch
        batch_ind = torch.arange(0, batch_size, dtype=batch_idxs.dtype,
                                 device=triangles.device).unsqueeze(1)
        batch_mask = batch_ind.repeat(1, num_collisions).eq(batch_idxs).to(receiver_loss.dtype)

        loss = (batch_mask * receiver_loss).sum() + (batch_mask * intruder_loss).sum()
        loss = loss / (num_collisions + 1e-6)  # Normaliza pela quantidade de colisões
        return loss
