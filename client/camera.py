# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-d516ffeefef885954aaf
"""Camera math matching renderer_3d.Renderer3D.set_camera, with a CPU projection.

Used for HUD markers above bots and by the software renderer. World frame: meters, y up,
forward for yaw 0 is -z (forward = (sin yaw, -cos yaw) on x, z), as in player.py.
"""
from __future__ import annotations

import math

from settings import CAMERA_OFFSET_DIST, CAMERA_OFFSET_HEIGHT, FOV, NEAR_PLANE

EYE_HEIGHT = 1.4   # FPS eye height above the player's feet (renderer_3d.py)


def _norm(v):
    m = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / m, v[1] / m, v[2] / m)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class Camera:
    def __init__(self, width: int, height: int, fov_deg: float = FOV, near: float = NEAR_PLANE):
        self.w, self.h = width, height
        self.aspect = width / float(height)
        self.f = 1.0 / math.tan(math.radians(fov_deg) / 2.0)   # gluPerspective: cot(fovy / 2)
        self.near = near
        self.eye = (0.0, 0.0, 0.0)
        self.fwd = (0.0, 0.0, -1.0)
        self.right = (1.0, 0.0, 0.0)
        self.up = (0.0, 1.0, 0.0)

    def look(self, pos, yaw: float, pitch: float, mode: str = "FPS") -> None:
        """Same eye and target as Renderer3D.set_camera (gluLookAt with up = +y)."""
        px, py, pz = pos
        ry, rp = math.radians(yaw), math.radians(pitch)
        if mode == "FPS":
            eye = (px, py + EYE_HEIGHT, pz)
            d = (math.cos(rp) * math.sin(ry), math.sin(rp), -math.cos(rp) * math.cos(ry))
            target = (eye[0] + d[0], eye[1] + d[1], eye[2] + d[2])
        else:
            dist, h = CAMERA_OFFSET_DIST, CAMERA_OFFSET_HEIGHT
            eye = (px - math.sin(ry) * math.cos(rp) * dist, py + h + math.sin(rp) * dist,
                   pz + math.cos(ry) * math.cos(rp) * dist)
            target = (px, py + 1.2, pz)
        f = _norm((target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]))
        s = _norm(_cross(f, (0.0, 1.0, 0.0)))
        self.eye, self.fwd, self.right, self.up = eye, f, s, _cross(s, f)

    def to_view(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        """(right, up, depth) of a world point in camera space; depth > 0 is in front."""
        vx, vy, vz = x - self.eye[0], y - self.eye[1], z - self.eye[2]
        s, u, f = self.right, self.up, self.fwd
        return (vx * s[0] + vy * s[1] + vz * s[2], vx * u[0] + vy * u[1] + vz * u[2],
                vx * f[0] + vy * f[1] + vz * f[2])

    def view_to_screen(self, cx: float, cy: float, depth: float) -> tuple[float, float]:
        sx = (1.0 + (self.f / self.aspect) * cx / depth) * 0.5 * self.w
        sy = (1.0 - self.f * cy / depth) * 0.5 * self.h
        return sx, sy

    def project(self, x: float, y: float, z: float):
        """Screen (x, y, depth) of a world point, or None when it is behind the near plane."""
        cx, cy, depth = self.to_view(x, y, z)
        if depth <= self.near:
            return None
        sx, sy = self.view_to_screen(cx, cy, depth)
        return sx, sy, depth
