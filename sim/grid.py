# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a1090696d6f132f0e4b5
"""Grid index over an Arena for fast collision, line of sight and pathfinding.

The arena's walls, logs and platforms are all aligned to `arena.grid`, so
cell lookups are geometrically equivalent to the game's per-wall loops but
much cheaper. Cell codes follow arena.py:
0 open, 1 wall, 2 log, 3 platform, 4 ramp, 5 contested.
"""
from __future__ import annotations

import heapq
import math
from collections import deque

from settings import WORLD_WIDTH, WORLD_DEPTH, WALL_HEIGHT, LOG_HEIGHT

OPEN, WALL, LOG, PLATFORM, RAMP, CONTESTED = 0, 1, 2, 3, 4, 5
# Elevation levels used by Arena.find_bfs_path_3d: ground 0, ramp 1, platform 2, anything else 999.
_BFS_ELEV = {OPEN: 0, LOG: 0, CONTESTED: 0, RAMP: 1, PLATFORM: 2}
# Cells that block walking (bots jump logs; players stand on/jump over logs).
BLOCK_MOVE = (WALL, PLATFORM)
# Cells that block line of sight at eye height (~1.0 above ground).
BLOCK_SIGHT = (WALL, PLATFORM)
CELL_HEIGHT = {WALL: WALL_HEIGHT, PLATFORM: 2.0, LOG: LOG_HEIGHT}


class GridIndex:
    def __init__(self, arena):
        self.cols = arena.grid_cols
        self.rows = arena.grid_rows
        self.tw = arena.tile_w
        self.td = arena.tile_d
        g = arena.grid
        self.cells = g
        self.block = [[g[r][c] in BLOCK_MOVE for c in range(self.cols)] for r in range(self.rows)]
        self.sight = [[g[r][c] in BLOCK_SIGHT for c in range(self.cols)] for r in range(self.rows)]
        self.height = [[CELL_HEIGHT.get(g[r][c], 0.0) for c in range(self.cols)] for r in range(self.rows)]
        self.cover_points = self._compute_cover_points()
        # Flat arrays for bfs_path (same elevation rule as Arena.find_bfs_path_3d).
        self._bfs_elev = [_BFS_ELEV.get(g[r][c], 999) for r in range(self.rows) for c in range(self.cols)]
        self._bfs_walk = [g[r][c] != 1 for r in range(self.rows) for c in range(self.cols)]

    # ------------------------------------------------------------- game BFS
    def bfs_path(self, start_pos, goal_pos) -> list:
        """Exact, faster equivalent of Arena.find_bfs_path_3d (same output for the same grid).

        Same 4-neighbour order (0,1), (1,0), (0,-1), (-1,0), same first-discovery parent rule,
        same elevation step limit and same waypoint coordinates; only the data layout differs
        (flat lists instead of tuple-keyed dicts). tests/test_sim.py checks equality.
        """
        cols, rows = self.cols, self.rows
        tw, td = self.tw, self.td
        sc = max(0, min(cols - 1, int(start_pos[0] / tw)))
        sr = max(0, min(rows - 1, int(start_pos[2] / td)))
        gc = max(0, min(cols - 1, int(goal_pos[0] / tw)))
        gr = max(0, min(rows - 1, int(goal_pos[2] / td)))
        start, goal = sr * cols + sc, gr * cols + gc
        elev, walk = self._bfs_elev, self._bfs_walk
        came = [-2] * (rows * cols)
        came[start] = -1
        q = deque([start])
        popleft, append = q.popleft, q.append
        while q:
            cur = popleft()
            if cur == goal:
                break
            ce = elev[cur]
            r, c = divmod(cur, cols)
            if r + 1 < rows:
                n = cur + cols
                if walk[n] and came[n] == -2 and -1 <= elev[n] - ce <= 1:
                    append(n)
                    came[n] = cur
            if c + 1 < cols:
                n = cur + 1
                if walk[n] and came[n] == -2 and -1 <= elev[n] - ce <= 1:
                    append(n)
                    came[n] = cur
            if r > 0:
                n = cur - cols
                if walk[n] and came[n] == -2 and -1 <= elev[n] - ce <= 1:
                    append(n)
                    came[n] = cur
            if c > 0:
                n = cur - 1
                if walk[n] and came[n] == -2 and -1 <= elev[n] - ce <= 1:
                    append(n)
                    came[n] = cur
        if came[goal] == -2:
            return []
        path = []
        cur = goal
        while cur != start:
            r, c = divmod(cur, cols)
            e = elev[cur]
            py = 2.0 if e == 2 else (1.0 if e == 1 else 0.0)
            path.append(((c + 0.5) * tw, py, (r + 0.5) * td))
            cur = came[cur]
        path.reverse()
        return path

    # ------------------------------------------------------------------ cells
    def cell_of(self, x: float, z: float) -> tuple[int, int]:
        c = min(self.cols - 1, max(0, int(x / self.tw)))
        r = min(self.rows - 1, max(0, int(z / self.td)))
        return c, r

    def center_of(self, c: int, r: int) -> tuple[float, float]:
        return (c + 0.5) * self.tw, (r + 0.5) * self.td

    def in_world(self, x: float, z: float) -> bool:
        return 0.0 <= x <= WORLD_WIDTH and 0.0 <= z <= WORLD_DEPTH

    def height_at(self, x: float, z: float) -> float:
        if not self.in_world(x, z):
            return WALL_HEIGHT * 10
        c, r = self.cell_of(x, z)
        return self.height[r][c]

    # -------------------------------------------------------------- collision
    def blocked_circle(self, x: float, z: float, radius: float) -> bool:
        """True if a circle at (x, z) overlaps a walk-blocking cell or the world edge."""
        if x < radius or z < radius or x > WORLD_WIDTH - radius or z > WORLD_DEPTH - radius:
            return True
        c0 = int((x - radius) / self.tw)
        c1 = int((x + radius) / self.tw)
        r0 = int((z - radius) / self.td)
        r1 = int((z + radius) / self.td)
        r2 = radius * radius
        for r in range(max(0, r0), min(self.rows - 1, r1) + 1):
            row = self.block[r]
            for c in range(max(0, c0), min(self.cols - 1, c1) + 1):
                if row[c]:
                    nx = min(max(x, c * self.tw), (c + 1) * self.tw)
                    nz = min(max(z, r * self.td), (r + 1) * self.td)
                    if (x - nx) ** 2 + (z - nz) ** 2 < r2:
                        return True
        return False

    def near_cover(self, x: float, z: float, dist: float = 1.5) -> bool:
        """True if within `dist` of a wall or log cell (the client-side cover flag)."""
        c, r = self.cell_of(x, z)
        d2 = dist * dist
        for rr in range(max(0, r - 1), min(self.rows, r + 2)):
            for cc in range(max(0, c - 1), min(self.cols, c + 2)):
                code = self.cells[rr][cc]
                if code == WALL or code == LOG:
                    nx = min(max(x, cc * self.tw), (cc + 1) * self.tw)
                    nz = min(max(z, rr * self.td), (rr + 1) * self.td)
                    if (x - nx) ** 2 + (z - nz) ** 2 <= d2:
                        return True
        return False

    # ----------------------------------------------------------- line of sight
    def _traverse(self, x0: float, z0: float, x1: float, z1: float):
        """Amanatides-Woo traversal of the cells crossed by a segment."""
        gx0, gz0 = x0 / self.tw, z0 / self.td
        gx1, gz1 = x1 / self.tw, z1 / self.td
        c, r = int(gx0), int(gz0)
        c_end, r_end = int(gx1), int(gz1)
        dx, dz = gx1 - gx0, gz1 - gz0
        step_c = 1 if dx > 0 else -1
        step_r = 1 if dz > 0 else -1
        t_dc = abs(1.0 / dx) if dx != 0 else math.inf
        t_dr = abs(1.0 / dz) if dz != 0 else math.inf
        t_mc = ((c + 1 - gx0) if dx > 0 else (gx0 - c)) * t_dc if dx != 0 else math.inf
        t_mr = ((r + 1 - gz0) if dz > 0 else (gz0 - r)) * t_dr if dz != 0 else math.inf
        yield c, r
        n = abs(c_end - c) + abs(r_end - r)
        for _ in range(n):
            if t_mc < t_mr:
                t_mc += t_dc
                c += step_c
            else:
                t_mr += t_dr
                r += step_r
            yield c, r

    def los(self, x0: float, z0: float, x1: float, z1: float) -> bool:
        """Line of sight at eye height: blocked by walls and platforms, not logs."""
        for c, r in self._traverse(x0, z0, x1, z1):
            if c < 0 or r < 0 or c >= self.cols or r >= self.rows:
                return False
            if self.sight[r][c]:
                return False
        return True

    def walkable_segment(self, x0: float, z0: float, x1: float, z1: float, radius: float = 0.5) -> bool:
        """True if a circle of `radius` can travel the straight segment without hitting walls."""
        dx, dz = x1 - x0, z1 - z0
        length = math.hypot(dx, dz)
        if length < 1e-6:
            return not self.blocked_circle(x0, z0, radius)
        px, pz = -dz / length * radius * 1.05, dx / length * radius * 1.05
        for ox, oz in ((0.0, 0.0), (px, pz), (-px, -pz)):
            for c, r in self._traverse(x0 + ox, z0 + oz, x1 + ox, z1 + oz):
                if c < 0 or r < 0 or c >= self.cols or r >= self.rows:
                    return False
                if self.block[r][c]:
                    return False
        return True

    # ------------------------------------------------------------- pathfinding
    def nearest_open_cell(self, c: int, r: int, max_ring: int = 6) -> tuple[int, int] | None:
        if 0 <= c < self.cols and 0 <= r < self.rows and not self.block[r][c]:
            return c, r
        for ring in range(1, max_ring + 1):
            for dr in range(-ring, ring + 1):
                for dc in range(-ring, ring + 1):
                    if max(abs(dr), abs(dc)) != ring:
                        continue
                    cc, rr = c + dc, r + dr
                    if 0 <= cc < self.cols and 0 <= rr < self.rows and not self.block[rr][cc]:
                        return cc, rr
        return None

    def astar(self, start: tuple[float, float], goal: tuple[float, float], max_expand: int = 8000):
        """8-directional A* without corner cutting. Returns world waypoints or None."""
        s = self.nearest_open_cell(*self.cell_of(*start))
        g = self.nearest_open_cell(*self.cell_of(*goal))
        if s is None or g is None:
            return None
        if s == g:
            return [goal]
        tw, td = self.tw, self.td
        diag = math.hypot(tw, td)
        gx, gz = self.center_of(*g)
        open_heap = [(0.0, 0.0, s)]
        came = {s: None}
        cost = {s: 0.0}
        block = self.block
        cols, rows = self.cols, self.rows
        expanded = 0
        while open_heap:
            _, gc, cur = heapq.heappop(open_heap)
            if cur == g:
                break
            if gc > cost.get(cur, math.inf):
                continue
            expanded += 1
            if expanded > max_expand:
                return None
            c, r = cur
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                nc, nr = c + dc, r + dr
                if nc < 0 or nr < 0 or nc >= cols or nr >= rows or block[nr][nc]:
                    continue
                if dc and dr and (block[r][nc] or block[nr][c]):
                    continue  # no corner cutting
                step = diag if (dc and dr) else (tw if dc else td)
                nxt = (nc, nr)
                new_cost = gc + step
                if new_cost < cost.get(nxt, math.inf):
                    cost[nxt] = new_cost
                    came[nxt] = cur
                    cx, cz = (nc + 0.5) * tw, (nr + 0.5) * td
                    heapq.heappush(open_heap, (new_cost + math.hypot(gx - cx, gz - cz), new_cost, nxt))
        if g not in came:
            return None
        cells = []
        cur = g
        while cur is not None and cur != s:
            cells.append(cur)
            cur = came[cur]
        cells.reverse()
        pts = [self.center_of(c, r) for c, r in cells]
        if pts and not self.block[self.cell_of(*goal)[1]][self.cell_of(*goal)[0]]:
            pts[-1] = goal
        return pts

    def string_pull(self, start: tuple[float, float], pts: list, radius: float = 0.5) -> list:
        """Remove waypoints that can be skipped with a clear straight segment."""
        if not pts:
            return pts
        out = []
        cur = start
        i = 0
        n = len(pts)
        while i < n:
            j = n - 1
            while j > i and not self.walkable_segment(cur[0], cur[1], pts[j][0], pts[j][1], radius):
                j -= 1
            out.append(pts[j])
            cur = pts[j]
            i = j + 1
        return out

    # ------------------------------------------------------------ cover points
    def _compute_cover_points(self) -> list[tuple[float, float]]:
        """Points 1 unit from a wall or log edge inside an adjacent open cell."""
        pts = []
        g = self.cells
        for r in range(self.rows):
            for c in range(self.cols):
                if g[r][c] in BLOCK_MOVE or g[r][c] == LOG:
                    continue
                cx, cz = self.center_of(c, r)
                for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nc, nr = c + dc, r + dr
                    if 0 <= nc < self.cols and 0 <= nr < self.rows and g[nr][nc] in (WALL, LOG):
                        if dc:
                            x = (c + 1) * self.tw - 1.0 if dc > 0 else c * self.tw + 1.0
                            pts.append((x, cz))
                        else:
                            z = (r + 1) * self.td - 1.0 if dr > 0 else r * self.td + 1.0
                            pts.append((cx, z))
                        break
        return pts

    def cover_near(self, x: float, z: float, max_dist: float = 30.0, min_dist: float = 0.0,
                   exclude: list | None = None, spacing: float = 4.0) -> tuple[float, float] | None:
        best, best_d = None, math.inf
        for px, pz in self.cover_points:
            d = math.hypot(px - x, pz - z)
            if d < min_dist or d > max_dist:
                continue
            if exclude and any(math.hypot(px - ex, pz - ez) < spacing for ex, ez in exclude):
                continue
            if d < best_d:
                best, best_d = (px, pz), d
        return best
