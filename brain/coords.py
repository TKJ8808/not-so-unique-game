"""Client <-> brain coordinate conversion.

Brain frame: meters, y up, ground plane (x, z). Yaw in degrees with forward =
(sin yaw, -cos yaw) on (x, z), matching the Pygame client.

Each client declares its frame in `hello.world`:
  Pygame: {"units_per_meter": 1.0, "up_axis": "y"}
  UE5:    {"units_per_meter": 100.0, "up_axis": "z"}   (centimeters, Z up)
For Z-up clients: x_b = X/u, z_b = Y/u, y_b = Z/u. UE yaw psi (0 = +X, 90 = +Y)
maps to brain yaw psi + 90. Ground-plane distances and perpendiculars are
preserved, so meter offsets convert by a single scale factor.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorldFrame:
    units_per_meter: float = 1.0
    up_axis: str = "y"

    def __post_init__(self):
        if self.up_axis not in ("y", "z"):
            raise ValueError("up_axis must be 'y' or 'z'")
        if not (1e-3 <= self.units_per_meter <= 1e5):
            raise ValueError("units_per_meter out of range")

    # ------------------------------------------------------------ to brain
    def to_brain(self, p) -> tuple[float, float, float]:
        u = self.units_per_meter
        x, a, b = float(p[0]), float(p[1]), float(p[2])
        if self.up_axis == "y":
            return x / u, a / u, b / u
        return x / u, b / u, a / u          # (X, Y, Z) -> (x, y=Z, z=Y)

    def ground_to_brain(self, p) -> tuple[float, float]:
        x, _y, z = self.to_brain(p)
        return x, z

    def vel_to_brain(self, v) -> tuple[float, float]:
        return self.ground_to_brain(v)

    def yaw_to_brain(self, yaw: float) -> float:
        return float(yaw) % 360.0 if self.up_axis == "y" else (float(yaw) + 90.0) % 360.0

    # ---------------------------------------------------------- from brain
    def from_brain(self, x: float, y: float, z: float) -> list[float]:
        u = self.units_per_meter
        if self.up_axis == "y":
            return [x * u, y * u, z * u]
        return [x * u, z * u, y * u]        # (x, y, z) -> (X=x, Y=z, Z=y)

    def ground_from_brain(self, x: float, z: float, up_client: float = 0.0) -> list[float]:
        """Ground target in client units, keeping the client's own up coordinate."""
        u = self.units_per_meter
        if self.up_axis == "y":
            return [x * u, up_client, z * u]
        return [x * u, z * u, up_client]

    def up_of(self, p) -> float:
        return float(p[1]) if self.up_axis == "y" else float(p[2])


PYGAME = WorldFrame(1.0, "y")
UE5 = WorldFrame(100.0, "z")
