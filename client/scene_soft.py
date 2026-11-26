# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-08261a851e7c40b92a49
"""Software 3D renderer: plain pygame drawing, no OpenGL.

Used where OpenGL is not available, in particular the browser build (pygbag runs pygame-ce on a
2D canvas), and as the "soft" renderer on the desktop. Walls, platforms and logs are axis-aligned
boxes; fighters, bots and pickups are small models made of oriented boxes. Faces are lit by a key
and a fill light, outlined, back-face culled, clipped at the near plane, drawn far to near
(painter's algorithm) and faded into distance fog. Sky and ground are gradients that meet at the
horizon in the fog colour, so distant walls melt into it.

Two entry points with the same signature as client/scene_gl.py:
- draw(sim, view, ...): commander mode (GameSim with a player and bots)
- draw_world(arena, actors, bullets, cam, ...): any mode, from a list of actors
"""
from __future__ import annotations

import math
from operator import itemgetter

import pygame

from client.camera import Camera
from client.models import CROUCH_SQUASH, FIGHTER_MUZZLE, bot_parts, fighter_parts
from settings import LOG_COLOR, LOG_GLOW, NEON_CYAN, NEON_GREEN, NEON_ORANGE, NEON_PINK, NEON_RED, NEON_YELLOW

SKY_TOP = (3, 4, 12)
FOG = (30, 30, 62)                 # also the horizon colour of sky and ground
GROUND_NEAR = (22, 28, 44)
GRID = (52, 70, 118)
SHADOW = (8, 9, 18)
WHITE = (255, 255, 255)
PICKUP_COLORS = {"health": NEON_GREEN, "ammo": NEON_YELLOW, "shield": NEON_CYAN, "speed": NEON_ORANGE,
                 "triple_shot": NEON_PINK}
# (face colour, edge colour)
WALL = ((64, 70, 112), (110, 140, 230))
PLATFORM = ((52, 84, 112), (90, 170, 220))
RAMP = ((60, 90, 120), (90, 170, 220))
BORDER = ((36, 38, 66), (70, 80, 140))
LOG = (LOG_COLOR, LOG_GLOW)


def _unit(x, y, z):
    m = math.sqrt(x * x + y * y + z * z) or 1.0
    return (x / m, y / m, z / m)


KEY_LIGHT = _unit(0.45, 1.0, 0.3)
FILL_LIGHT = _unit(-0.5, 0.3, -0.8)


def _shade(nx: float, ny: float, nz: float) -> float:
    k = nx * KEY_LIGHT[0] + ny * KEY_LIGHT[1] + nz * KEY_LIGHT[2]
    f = nx * FILL_LIGHT[0] + ny * FILL_LIGHT[1] + nz * FILL_LIGHT[2]
    return 0.45 + 0.55 * max(0.0, k) + 0.15 * max(0.0, f)


AXIS_SHADE = {"top": _shade(0, 1, 0), "+x": _shade(1, 0, 0), "-x": _shade(-1, 0, 0),
              "+z": _shade(0, 0, 1), "-z": _shade(0, 0, -1)}


def _lerp(c, f, t):
    return (int(c[0] + (f[0] - c[0]) * t), int(c[1] + (f[1] - c[1]) * t), int(c[2] + (f[2] - c[2]) * t))


def _scale(c, k):
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))


class SoftScene:
    flags = 0

    def __init__(self, width: int, height: int, view_dist: float = 95.0, fog_start: float = 35.0):
        self.screen = pygame.display.get_surface()
        self.w, self.h = width, height
        self.cam = Camera(width, height)
        self.view_dist, self.fog_start = view_dist, fog_start
        self.t = 0.0
        self._arena = None
        self._boxes: list = []
        self._sky = self._gradient([(0.0, SKY_TOP), (0.55, (12, 12, 34)), (1.0, FOG)])
        self._ground = self._ground_gradient()
        for img, pos in self._side_shade():        # darker screen edges, baked in (no extra blits per frame)
            self._sky.blit(img, pos)
            self._ground.blit(img, pos)

    # ------------------------------------------------------------ backdrop
    def _gradient(self, stops) -> pygame.Surface:
        surf = pygame.Surface((self.w, self.h))
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t <= t1:
                    pygame.draw.line(surf, _lerp(c0, c1, (t - t0) / max(1e-6, t1 - t0)), (0, y), (self.w, y))
                    break
        return surf

    def _ground_gradient(self) -> pygame.Surface:
        """Rows below the horizon: far rows are fogged like the boxes at the same distance."""
        surf = pygame.Surface((self.w, self.h))
        k = 1.6 * self.cam.f * self.h / 2.0          # distance of the floor seen dy pixels below the horizon
        span = self.view_dist - self.fog_start
        for y in range(self.h):
            d = k / max(0.5, y)
            fog = min(1.0, max(0.0, (d - self.fog_start) / span))
            near = _lerp(GROUND_NEAR, (30, 38, 58), min(1.0, y / self.h))
            pygame.draw.line(surf, _lerp(near, FOG, fog * 0.95), (0, y), (self.w, y))
        return surf

    def _side_shade(self) -> list:
        w, h = self.w, self.h
        m = max(8, int(w * 0.09))
        left = pygame.Surface((m, h), pygame.SRCALPHA)
        for x in range(m):
            pygame.draw.line(left, (0, 0, 0, int(110 * (1 - x / m) ** 2)), (x, 0), (x, h))
        return [(left, (0, 0)), (pygame.transform.flip(left, True, False), (w - m, 0))]

    def _horizon_y(self) -> int:
        """Screen row of the horizon (can be above or below the screen)."""
        cam = self.cam
        ex, ey, ez = cam.eye
        fwd = cam.fwd
        hm = math.hypot(fwd[0], fwd[2]) or 1.0
        hv = cam.to_view(ex + fwd[0] / hm * 1000.0, ey, ez + fwd[2] / hm * 1000.0)
        if hv[2] > 1e-3:
            hy = cam.view_to_screen(hv[0], hv[1], hv[2])[1]
        else:
            hy = -4 * self.h if fwd[1] < 0 else 4 * self.h
        return int(max(-4 * self.h, min(4 * self.h, hy)))

    def _backdrop(self, s, hy: int) -> None:
        """Sky above the horizon row hy, ground below it (row 0 of each gradient is at the horizon
        for the ground and at the top of the screen for the sky)."""
        w, h = self.w, self.h
        if hy > 0:
            off = hy - h
            s.blit(self._sky, (0, off))
            if off > 0:                         # looking up: above the gradient is plain night sky
                s.fill(SKY_TOP, (0, 0, w, off))
            if hy >= h:
                return
        top = max(0, -hy)                       # first ground row that is on screen
        nearest = self._ground.get_at((0, h - 1))
        if top >= h:
            s.fill(nearest)
            return
        s.blit(self._ground, (0, max(0, hy)), (0, top, w, h - max(0, hy)))
        if top > 0:                             # looking far down: the rest is the nearest floor colour
            s.fill(nearest, (0, h - top, w, top))

    # ------------------------------------------------------------ geometry
    def _static_boxes(self, arena) -> list:
        if self._arena is arena:
            return self._boxes
        boxes = []
        for x, y, z, sx, sy, sz in arena.walls_3d:
            boxes.append((x, y, z, x + sx, y + sy, z + sz) + WALL)
        for x, y, z, sx, sy, sz in arena.platforms_3d:
            boxes.append((x, y, z, x + sx, y + sy, z + sz) + PLATFORM)
        for x, y, z, sx, sy, sz, _d in arena.ramps_3d:
            boxes.append((x, y, z, x + sx, y + sy * 0.5, z + sz) + RAMP)
        for x, y, z, sx, sy, sz in arena.border_walls_3d:
            boxes.append((x, y, z, x + sx, y + sy, z + sz) + BORDER)
        for x, y, z, sx, sy, sz in arena.logs_3d:
            boxes.append((x, y, z, x + sx, y + sy, z + sz) + LOG)
        self._arena, self._boxes = arena, boxes
        return boxes

    def _clip_project(self, pts_world):
        """World polygon -> screen points after near-plane clipping, and its mean depth."""
        cam = self.cam
        vs = [cam.to_view(*p) for p in pts_world]
        near = cam.near + 0.05
        out = []
        n = len(vs)
        for i in range(n):
            a, b = vs[i], vs[(i + 1) % n]
            ina, inb = a[2] > near, b[2] > near
            if ina:
                out.append(a)
            if ina != inb:
                t = (near - a[2]) / (b[2] - a[2])
                out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, near))
        if len(out) < 3:
            return None, 0.0
        scr = [cam.view_to_screen(x, y, d) for x, y, d in out]
        return scr, sum(v[2] for v in out) / len(out)

    def _box_faces(self, box, polys, ex, ey, ez) -> None:
        x0, y0, z0, x1, y1, z1, color, edge = box
        faces = []
        if ey > y1:
            faces.append(("top", ((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1))))
        if ex < x0:
            faces.append(("-x", ((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1))))
        elif ex > x1:
            faces.append(("+x", ((x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0))))
        if ez < z0:
            faces.append(("-z", ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0))))
        elif ez > z1:
            faces.append(("+z", ((x0, y0, z1), (x0, y1, z1), (x1, y1, z1), (x1, y0, z1))))
        for kind, pts in faces:
            scr, depth = self._clip_project(pts)
            if scr is not None:
                polys.append((depth, 0, _scale(color, AXIS_SHADE[kind]), scr, edge))

    def _part(self, polys, origin, rot, local, half, color, edge=None) -> None:
        """One box of a model. origin: model position; rot: (fx, fz, rx, rz) forward and right on
        the ground; local: box centre in (right, up, forward) metres; half: half sizes."""
        ox, oy, oz = origin
        fx, fz, rx, rz = rot
        lx, ly, lz = local
        hx, hy, hz = half
        cx, cy, cz = ox + rx * lx + fx * lz, oy + ly, oz + rz * lx + fz * lz
        ax, az = (rx * hx, rz * hx), (fx * hz, fz * hz)

        def p(sx, sy, sz):
            return (cx + ax[0] * sx + az[0] * sz, cy + hy * sy, cz + ax[1] * sx + az[1] * sz)

        ex, ey, ez = self.cam.eye
        faces = []
        if ey > cy + hy:
            faces.append(((0.0, 1.0, 0.0), (p(-1, 1, -1), p(1, 1, -1), p(1, 1, 1), p(-1, 1, 1))))
        d = (ex - cx) * rx + (ez - cz) * rz
        if d > hx:
            faces.append(((rx, 0.0, rz), (p(1, -1, -1), p(1, 1, -1), p(1, 1, 1), p(1, -1, 1))))
        elif d < -hx:
            faces.append(((-rx, 0.0, -rz), (p(-1, -1, -1), p(-1, 1, -1), p(-1, 1, 1), p(-1, -1, 1))))
        d = (ex - cx) * fx + (ez - cz) * fz
        if d > hz:
            faces.append(((fx, 0.0, fz), (p(-1, -1, 1), p(1, -1, 1), p(1, 1, 1), p(-1, 1, 1))))
        elif d < -hz:
            faces.append(((-fx, 0.0, -fz), (p(-1, -1, -1), p(1, -1, -1), p(1, 1, -1), p(-1, 1, -1))))
        for n, pts in faces:
            scr, depth = self._clip_project(pts)
            if scr is not None:
                polys.append((depth, 0, _scale(color, _shade(*n)), scr, edge))

    def _point(self, polys, pos, radius_m, color, core=None) -> None:
        pr = self.cam.project(*pos)
        if pr is None or pr[2] > self.view_dist:
            return
        r = max(2, int(radius_m * self.cam.f * self.h / 2 / pr[2]))
        polys.append((pr[2] - 0.3, 1, color, (pr[0], pr[1], r), core))

    # -------------------------------------------------------------- models
    def _fighter(self, polys, act) -> None:
        x, y, z = act["pos"]
        yr = math.radians(act["yaw"])
        fx, fz = math.sin(yr), -math.cos(yr)
        rot = (fx, fz, -fz, fx)                       # right = forward turned 90 degrees clockwise
        o = (x, y, z)
        crouch = act.get("crouch", False)
        for c, half, color, edge in fighter_parts(act["color"], act.get("flash", 0.0), act.get("walk", 0.0),
                                                  crouch, act.get("parry", 0.0)):
            self._part(polys, o, rot, c, half, color, edge)
        if act.get("muzzle", 0.0) > 0:
            mx, my, mz = FIGHTER_MUZZLE
            my *= CROUCH_SQUASH if crouch else 1.0
            tip = (x + fx * mz - fz * mx, y + my, z + fz * mz + fx * mx)
            self._point(polys, tip, 0.2, (255, 220, 110), WHITE)
        if act.get("shield", 0.0) > 0:
            pr = self.cam.project(x, y + 1.0, z)
            if pr is not None:
                r = max(6, int(1.05 * self.cam.f * self.h / 2 / pr[2]))
                polys.append((pr[2] - 0.6, 3, NEON_CYAN, (pr[0], pr[1], r, 2), None))

    def _bot(self, polys, act) -> None:
        fx, fz = act["face"]
        m = math.hypot(fx, fz) or 1.0
        fx, fz = fx / m, fz / m
        rot = (fx, fz, -fz, fx)
        for c, half, color, edge in bot_parts(act["color"], act.get("hp", 1.0)):
            self._part(polys, act["pos"], rot, c, half, color, edge)

    def _pickup(self, polys, x, z, kind) -> None:
        color = PICKUP_COLORS.get(kind, NEON_PINK)
        edge = _lerp(color, WHITE, 0.6)
        y = 0.95 + math.sin(self.t * 3.0 + x) * 0.15
        spin = self.t * 2.0
        r = 0.36
        ring = [(x + math.cos(spin + k * math.pi / 2) * r, y, z + math.sin(spin + k * math.pi / 2) * r) for k in range(4)]
        ex, ey, ez = self.cam.eye
        for apex in ((x, y + r * 1.35, z), (x, y - r * 1.35, z)):
            for k in range(4):
                a, b = ring[k], ring[(k + 1) % 4]
                ux, uy, uz = a[0] - apex[0], a[1] - apex[1], a[2] - apex[2]
                vx, vy, vz = b[0] - apex[0], b[1] - apex[1], b[2] - apex[2]
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                mx, my, mz = (apex[0] + a[0] + b[0]) / 3, (apex[1] + a[1] + b[1]) / 3, (apex[2] + a[2] + b[2]) / 3
                if nx * (mx - x) + ny * (my - y) + nz * (mz - z) < 0:
                    nx, ny, nz = -nx, -ny, -nz
                if nx * (ex - mx) + ny * (ey - my) + nz * (ez - mz) <= 0:
                    continue
                scr, depth = self._clip_project((apex, a, b))
                if scr is not None:
                    polys.append((depth, 0, _scale(color, 0.55 + 0.6 * max(0.0, _unit(nx, ny, nz)[1])), scr, edge))

    def _shadow(self, s, x, z, r) -> None:
        pts = [(x + math.cos(k * math.pi / 4) * r, 0.02, z + math.sin(k * math.pi / 4) * r) for k in range(8)]
        scr, depth = self._clip_project(pts)
        if scr is not None:
            f = min(1.0, max(0.0, (depth - self.fog_start) / (self.view_dist - self.fog_start)))
            pygame.draw.polygon(s, _lerp(SHADOW, FOG, f * 0.95), scr)

    # --------------------------------------------------------------- frame
    def draw(self, sim, view, overlay, camera_mode: str, fire_held: bool, dt: float) -> None:
        """Commander mode: GameSim with one player and a squad of bots."""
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
        bullets = [((bl.x + bl.vx * a, bl.y + bl.vy * a, bl.z + bl.vz * a),
                    NEON_CYAN if bl.owner == "player" else NEON_ORANGE, (bl.vx, bl.vy, bl.vz)) for bl in sim.bullets]
        cam = {"pos": view["player"], "yaw": view["yaw"], "pitch": view["pitch"]}
        self.draw_world(sim.arena, actors, bullets, cam, overlay, camera_mode,
                        gun=(p.fire_timer, fire_held) if camera_mode == "FPS" else None, dt=dt)

    def draw_world(self, arena, actors, bullets, cam, overlay, camera_mode: str, gun=None, dt: float = 0.016) -> None:
        """actors: dicts with kind (bot | fighter), pos, face (bots) or yaw (fighters), color and
        optional hp, flash, shield, muzzle, walk. bullets: (pos, color[, velocity])."""
        s, c = self.screen, self.cam
        self.t += dt
        c.look(cam["pos"], cam["yaw"], cam["pitch"], camera_mode)
        ex, ey, ez = c.eye
        self._backdrop(s, self._horizon_y())
        self._floor_grid(s, ex, ez)

        vd2 = self.view_dist * self.view_dist
        polys: list = []
        for box in self._static_boxes(arena):
            if self._near(box, ex, ez):
                self._box_faces(box, polys, ex, ey, ez)
        for act in actors:
            x, _y, z = act["pos"]
            if (x - ex) ** 2 + (z - ez) ** 2 > vd2:
                continue
            self._shadow(s, x, z, 0.5 if act["kind"] == "fighter" else 0.55)
            if act["kind"] == "bot":
                self._bot(polys, act)
            else:
                self._fighter(polys, act)
        for pk in arena.pickups_3d:
            if pk["alive"] and (pk["x"] - ex) ** 2 + (pk["z"] - ez) ** 2 < vd2:
                self._shadow(s, pk["x"], pk["z"], 0.32)
                self._pickup(polys, pk["x"], pk["z"], pk["type"])
        for b in bullets:
            self._bullet(polys, b)

        span = self.view_dist - self.fog_start
        fog_start = self.fog_start
        draw_poly, draw_lines, draw_circle, draw_line = (pygame.draw.polygon, pygame.draw.lines,
                                                         pygame.draw.circle, pygame.draw.line)
        for depth, kind, color, data, edge in sorted(polys, key=itemgetter(0), reverse=True):
            f = (depth - fog_start) / span
            f = 0.0 if f <= 0 else (0.92 if f >= 1 else f * 0.92)
            col = _lerp(color, FOG, f) if f else color
            if kind == 0:
                draw_poly(s, col, data)
                if edge is not None:
                    draw_lines(s, _lerp(edge, FOG, f) if f else edge, True, data, 1)
            elif kind == 1:
                draw_circle(s, col, data[:2], data[2])
                if edge is not None:
                    draw_circle(s, edge, data[:2], max(1, data[2] // 2))
            elif kind == 2:
                draw_line(s, col, data[0], data[1], data[2])
                if edge is not None:
                    draw_line(s, edge, data[0], data[1], 1)
            else:
                draw_circle(s, col, data[:2], data[2], data[3])
        if gun is not None:
            self._gun(s, gun[0], gun[1])
        s.blit(overlay, (0, 0))
        pygame.display.flip()

    def _bullet(self, polys, b) -> None:
        pos, color = b[0], b[1]
        vel = b[2] if len(b) > 2 else None
        cam = self.cam
        head = cam.project(*pos)
        if head is None or head[2] > self.view_dist or head[2] < 2.0:     # < 2 m: the shot leaving your gun
            return
        if vel is None:
            self._point(polys, pos, 0.15, color, WHITE)
            return
        tail = cam.project(pos[0] - vel[0] * 0.03, pos[1] - vel[1] * 0.03, pos[2] - vel[2] * 0.03)
        if tail is None:
            self._point(polys, pos, 0.15, color, WHITE)
            return
        w = max(2, int(0.12 * cam.f * self.h / 2 / head[2]))
        polys.append(((head[2] + tail[2]) / 2 - 0.2, 2, color, ((tail[0], tail[1]), (head[0], head[1]), w), WHITE))

    def _near(self, box, ex, ez) -> bool:
        x0, _y0, z0, x1, _y1, z1 = box[:6]
        dx = max(x0 - ex, 0.0, ex - x1)
        dz = max(z0 - ez, 0.0, ez - z1)
        if dx * dx + dz * dz > self.view_dist * self.view_dist:
            return False
        # rough view-cone test on the box centre (large boxes always pass)
        if max(x1 - x0, z1 - z0) > 30.0:
            return True
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        v = self.cam.to_view(cx, 1.0, cz)
        return v[2] > -6.0

    GRID_FADE = (10.0, 48.0)            # grid lines fade out sooner than boxes (no busy band at the horizon)

    def _grid_palette(self) -> list:
        """Grid line colour per metre of distance: blends into the floor colour at that distance."""
        fade0, span = self.GRID_FADE
        out = []
        for d in range(int(fade0 + span) + 2):
            fog = min(1.0, max(0.0, (d - self.fog_start) / (self.view_dist - self.fog_start)))
            floor = _lerp(GROUND_NEAR, FOG, fog * 0.95)
            out.append(_lerp(GRID, floor, min(1.0, max(0.0, (d - fade0) / span))))
        return out

    def _floor_grid(self, s, ex: float, ez: float, step: float = 8.0, radius: float = 56.0) -> None:
        """Grid lines on the floor in 16 m segments, each faded by its distance."""
        cam = self.cam
        if not hasattr(self, "_grid_cols"):
            self._grid_cols = self._grid_palette()
        cols = self._grid_cols
        far = len(cols) - 1
        near = cam.near + 0.05
        gx0 = math.floor((ex - radius) / step) * step
        gz0 = math.floor((ez - radius) / step) * step
        n = int(2 * radius / step) + 1
        (rx, ry, rz), (ux, uy, uz), (fx, fy, fz) = cam.right, cam.up, cam.fwd
        cx, cy, cz = cam.eye
        hy = -cy                                   # the floor is y = 0
        pts = []                                   # camera-space lattice points, pts[i][j] at (x_i, z_j)
        for i in range(n):
            vx = gx0 + i * step - cx
            row = []
            for j in range(n):
                vz = gz0 + j * step - cz
                row.append((vx * rx + hy * ry + vz * rz, vx * ux + hy * uy + vz * uz, vx * fx + hy * fy + vz * fz))
            pts.append(row)
        to_screen, line = cam.view_to_screen, pygame.draw.line
        for i in range(n):
            for j in range(0, n - 2, 2):
                for va, vb in ((pts[i][j], pts[i][j + 2]), (pts[j][i], pts[j + 2][i])):
                    da, db = va[2], vb[2]
                    if da <= near and db <= near:
                        continue
                    if da <= near or db <= near:
                        t = (near - da) / (db - da)
                        clip = (va[0] + (vb[0] - va[0]) * t, va[1] + (vb[1] - va[1]) * t, near)
                        va, vb = (clip, vb) if da <= near else (va, clip)
                    d = int((va[2] + vb[2]) * 0.5)
                    if d < far:
                        line(s, cols[d], to_screen(*va), to_screen(*vb), 1)

    # First-person rifle: the same parts as Renderer3D.draw_fps_gun, in camera space
    # (x right, y up, z = distance in front of the eye): (centre, half size, colour, edge).
    GUN_PARTS = (
        ((0.10, -0.20, 0.025), (0.08, 0.08, 0.175), (0, 150, 200), (120, 230, 255)),   # forearm
        ((0.0, 0.0, 0.275), (0.08, 0.06, 0.275), (38, 40, 58), NEON_CYAN),             # body
        ((0.0, 0.02, 0.75), (0.04, 0.04, 0.2), (24, 24, 34), (150, 150, 170)),          # barrel
        ((0.0, 0.02, 0.975), (0.045, 0.045, 0.025), NEON_CYAN, WHITE),                  # muzzle
        ((0.0, 0.085, 0.225), (0.03, 0.025, 0.125), NEON_PINK, (255, 170, 210)),         # sight
        ((0.0, -0.13, 0.25), (0.04, 0.07, 0.05), (230, 200, 40), (255, 240, 150)),      # magazine
        ((0.05, -0.12, 0.22), (0.07, 0.04, 0.06), (0, 200, 230), WHITE),                # hand
    )
    GUN_LIGHT = _unit(-0.3, 0.8, -0.5)

    def _gun(self, s, fire_timer: float, firing: bool) -> None:
        cam = self.cam
        recoil = min(1.0, max(0.0, fire_timer / 0.15))
        bx, by, bz = 0.38, -0.32, 0.65 - recoil * 0.08
        pa, ya = math.radians(recoil * 4.0), math.radians(4.0)
        cp, sp, cy_, sy_ = math.cos(pa), math.sin(pa), math.cos(ya), math.sin(ya)

        def place(x, y, z):
            y, z = y * cp + z * sp, -y * sp + z * cp          # muzzle kicks up with recoil
            x, z = x * cy_ - z * sy_, x * sy_ + z * cy_       # turned a little toward the crosshair
            return (bx + x, by + y, bz + z)

        def corner(c, hs, sx, sy, sz):
            return place(c[0] + hs[0] * sx, c[1] + hs[1] * sy, c[2] + hs[2] * sz)

        faces = []
        for c, hs, color, edge in self.GUN_PARTS:
            cx, cy, cz = place(*c)
            quads = []
            if cy + hs[1] < 0:      # eye above the part: top face
                quads.append(((0, 1, 0), [(-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1)]))
            if cx - hs[0] > 0:      # part to the right of the eye: its left face
                quads.append(((-1, 0, 0), [(-1, -1, -1), (-1, 1, -1), (-1, 1, 1), (-1, -1, 1)]))
            elif cx + hs[0] < 0:
                quads.append(((1, 0, 0), [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]))
            quads.append(((0, 0, -1), [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1)]))   # face toward the eye
            for n, cs in quads:
                pts = [corner(c, hs, *k) for k in cs]
                if min(p[2] for p in pts) <= cam.near:
                    continue
                k = 0.5 + 0.6 * max(0.0, n[0] * self.GUN_LIGHT[0] + n[1] * self.GUN_LIGHT[1] + n[2] * self.GUN_LIGHT[2])
                faces.append((sum(p[2] for p in pts) / 4, _scale(color, k), [cam.view_to_screen(*p) for p in pts], edge))
        for _d, color, pts, edge in sorted(faces, key=itemgetter(0), reverse=True):
            pygame.draw.polygon(s, color, pts)
            pygame.draw.lines(s, edge, True, pts, 1)
        if recoil > 0.6 or (firing and recoil > 0.25):
            tx, ty, tz = place(0.0, 0.02, 1.04)
            cx, cy = cam.view_to_screen(tx, ty, tz)
            u = self.h / 720.0
            rot = self.t * 37.0
            star = [(cx + math.cos(rot + i * math.pi / 5) * (30 if i % 2 == 0 else 11) * u,
                     cy + math.sin(rot + i * math.pi / 5) * (30 if i % 2 == 0 else 11) * u) for i in range(10)]
            pygame.draw.polygon(s, NEON_YELLOW, star)
            pygame.draw.circle(s, WHITE, (int(cx), int(cy)), max(3, int(8 * u)))
