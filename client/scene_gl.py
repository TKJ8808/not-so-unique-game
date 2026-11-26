# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0b6ffd90cadd974ba503
"""OpenGL scene for the desktop client, drawn with the game's own Renderer3D.

Fighters and bots use the box models in client/models.py (the same ones the software renderer
draws), with a soft shadow under each, a shield bubble and a muzzle flash.
"""
from __future__ import annotations

import math

import pygame

from client.models import CROUCH_SQUASH, FIGHTER_MUZZLE, bot_parts, fighter_parts
from settings import NEON_CYAN, NEON_ORANGE, NEON_RED, NEON_YELLOW


def gl_yaw(fx: float, fz: float) -> float:
    """glRotatef angle about +y that turns a model's local -z axis toward (fx, fz)."""
    return math.degrees(math.atan2(-fx, -fz))


class GLScene:
    flags = pygame.OPENGL | pygame.DOUBLEBUF

    def __init__(self, width: int, height: int):
        from client.camera import Camera
        from renderer_3d import Renderer3D
        self.r = Renderer3D(width, height)
        self.cam = Camera(width, height)        # same eye as Renderer3D.set_camera, for distance checks
        self.rot = 0.0

    # Commander mode: GameSim with one player and a squad of bots.
    def draw(self, sim, view, overlay, camera_mode: str, fire_held: bool, dt: float) -> None:
        p = sim.player
        actors = []
        if camera_mode == "TPS":
            actors.append({"kind": "fighter", "pos": view["player"], "yaw": view["yaw"], "color": NEON_CYAN,
                           "flash": getattr(p, "hit_flash", 0.0), "shield": p.shield_timer})
        for b, (x, z, fx, fz) in zip(sim.bots, view["bots"]):
            if b.alive:
                actors.append({"kind": "bot", "pos": (x, 0.0, z), "face": (fx, fz), "color": NEON_RED,
                               "hp": b.health / b.max_health})
        a = view["alpha"] * 0.05
        bullets = [((bl.x + bl.vx * a, bl.y + bl.vy * a, bl.z + bl.vz * a), NEON_CYAN if bl.owner == "player" else NEON_ORANGE)
                   for bl in sim.bullets]
        cam = {"pos": view["player"], "yaw": view["yaw"], "pitch": view["pitch"]}
        self.draw_world(sim.arena, actors, bullets, cam, overlay, camera_mode,
                        gun=(p.fire_timer, fire_held) if camera_mode == "FPS" else None, dt=dt)

    # Any mode: a list of actors and bullets.
    def draw_world(self, arena, actors, bullets, cam, overlay, camera_mode: str, gun=None, dt: float = 0.016) -> None:
        r = self.r
        self.rot = (self.rot + 90.0 * dt) % 360.0
        r.begin_frame()
        r.set_camera(cam["pos"], cam["yaw"], cam["pitch"], camera_mode=camera_mode)
        arena.draw_3d(r, self.rot)
        self._shadows(actors)
        for act in actors:
            if act["kind"] == "bot":
                fx, fz = act["face"]
                self._model(act["pos"], gl_yaw(fx, fz), bot_parts(act["color"], act.get("hp", 1.0)))
            else:
                yr = math.radians(act["yaw"])
                fx, fz = math.sin(yr), -math.cos(yr)
                crouch = act.get("crouch", False)
                self._model(act["pos"], gl_yaw(fx, fz),
                            fighter_parts(act["color"], act.get("flash", 0.0), act.get("walk", 0.0),
                                          crouch, act.get("parry", 0.0)))
                x, y, z = act["pos"]
                if act.get("muzzle", 0.0) > 0:
                    mx, my, mz = FIGHTER_MUZZLE
                    my *= CROUCH_SQUASH if crouch else 1.0
                    tip = (x + fx * mz - fz * mx, y + my, z + fz * mz + fx * mx)
                    r.draw_particle(tip, NEON_YELLOW, 0.26)
                if act.get("shield", 0.0) > 0:
                    self._bubble((x, y + 0.95, z), 1.1)
        self.cam.look(cam["pos"], cam["yaw"], cam["pitch"], camera_mode)
        ex, ey, ez = self.cam.eye
        for b in bullets:                       # (pos, colour[, velocity])
            x, y, z = b[0]
            if (x - ex) ** 2 + (y - ey) ** 2 + (z - ez) ** 2 > 4.0:     # not the shot leaving your own gun
                r.draw_bullet(b[0], b[1], 0.12)
        if gun is not None:
            r.draw_fps_gun(gun[0], is_firing=gun[1])
        r.render_2d_overlay(overlay)
        pygame.display.flip()

    def _model(self, pos, yaw_deg: float, parts) -> None:
        from OpenGL.GL import glPopMatrix, glPushMatrix, glRotatef, glTranslatef
        glPushMatrix()
        glTranslatef(*pos)
        glRotatef(yaw_deg, 0, 1, 0)
        for (cx, cy, cz), (hx, hy, hz), color, edge in parts:
            # model forward (+z in client/models.py) is local -z here
            self.r.draw_cuboid(cx - hx, cy - hy, -cz - hz, 2 * hx, 2 * hy, 2 * hz, color, edge)
        glPopMatrix()

    @staticmethod
    def _shadows(actors) -> None:
        from OpenGL.GL import (GL_LIGHTING, GL_TRIANGLE_FAN, glBegin, glColor4f, glDepthMask, glDisable, glEnable,
                               glEnd, glVertex3f)
        glDisable(GL_LIGHTING)
        glDepthMask(False)                      # blended decal: walls still hide it, it hides nothing
        for act in actors:
            x, _y, z = act["pos"]
            rad = 0.55 if act["kind"] == "bot" else 0.5
            glBegin(GL_TRIANGLE_FAN)
            glColor4f(0.0, 0.0, 0.0, 0.55)
            glVertex3f(x, 0.03, z)
            glColor4f(0.0, 0.0, 0.0, 0.0)
            for k in range(13):
                a = k * math.pi / 6
                glVertex3f(x + math.cos(a) * rad, 0.03, z + math.sin(a) * rad)
            glEnd()
        glDepthMask(True)
        glEnable(GL_LIGHTING)

    @staticmethod
    def _bubble(center, radius: float) -> None:
        from OpenGL.GL import GL_LIGHTING, glColor4f, glDepthMask, glDisable, glEnable, glPopMatrix, glPushMatrix, glTranslatef
        from OpenGL.GLU import gluDeleteQuadric, gluNewQuadric, gluSphere
        glDisable(GL_LIGHTING)
        glDepthMask(False)
        glPushMatrix()
        glTranslatef(*center)
        glColor4f(0.0, 1.0, 1.0, 0.22)
        q = gluNewQuadric()
        gluSphere(q, radius, 16, 12)
        gluDeleteQuadric(q)
        glPopMatrix()
        glDepthMask(True)
        glEnable(GL_LIGHTING)
