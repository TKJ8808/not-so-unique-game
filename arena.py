# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-538494a9d3d15abde798
import random
import math
from settings import *
try:
    from OpenGL.GL import glGenLists, glNewList, GL_COMPILE, glEndList, glCallList, glDeleteLists
except ImportError:  # headless simulator (sim/) runs without PyOpenGL
    glGenLists = glNewList = glEndList = glCallList = glDeleteLists = None
    GL_COMPILE = None


class Arena:
    """
    3D Dynamic Arena.
    Generates 3D perimeter walls, procedural 3D obstacle blocks,
    and 3D wooden logs/low cover obstacles for jumping over.
    """

    def __init__(self):
        self.grid_cols = GRID_COLS
        self.grid_rows = GRID_ROWS
        self.tile_w = WORLD_WIDTH / self.grid_cols  # ~1.25 units
        self.tile_d = WORLD_DEPTH / self.grid_rows  # ~1.667 units

        self.grid = []            # 2D matrix (0 = open, 1 = wall, 2 = log, 3 = platform, 4 = ramp, 5 = contested)
        self.walls_3d = []        # list of (x, y, z, size_x, size_y, size_z)
        self.logs_3d = []         # list of (x, y, z, size_x, size_y, size_z)
        self.platforms_3d = []    # list of (x, y, z, size_x, size_y, size_z)
        self.ramps_3d = []        # list of (x, y, z, size_x, size_y, size_z, direction)
        self.contested_zones = [] # list of (c, r)
        self.border_walls_3d = [] # list of (x, y, z, size_x, size_y, size_z)
        self.display_list = None

        self._build_3d_borders()
        self.generate_procedural_layout()

        self.pickups_3d = []      # list of dicts {"type": ..., "x": ..., "y": ..., "z": ..., "alive": True}
        self.exit_gate_3d = None   # tuple (x, y, z)

    def _build_3d_borders(self):
        """Build 3D perimeter walls around the world boundaries."""
        t = 1.0
        h = WALL_HEIGHT
        w = WORLD_WIDTH
        d = WORLD_DEPTH

        self.border_walls_3d = [
            (-t, 0, -t, w + 2 * t, h, t),       # North (z = -t)
            (-t, 0, d, w + 2 * t, h, t),        # South (z = d)
            (-t, 0, -t, t, h, d + 2 * t),       # West  (x = -t)
            (w, 0, -t, t, h, d + 2 * t),        # East  (x = w)
        ]

    def generate_procedural_layout(self, player_embedding=None):
        """
        Generates 3D walls, logs, platforms, and ramps.
        """
        self.walls_3d = []
        self.logs_3d = []
        self.platforms_3d = []
        self.ramps_3d = []
        self.contested_zones = []
        self.grass_3d = []
        grid = [[0 for _ in range(self.grid_cols)] for _ in range(self.grid_rows)]
        self.grid = grid

        cz_w, cz_h = 4, 4
        cx1, cy1 = self.grid_cols // 4, self.grid_rows // 2
        cx2, cy2 = 3 * self.grid_cols // 4, self.grid_rows // 2
        for r in range(cy1 - cz_h//2, cy1 + cz_h//2):
            for c in range(cx1 - cz_w//2, cx1 + cz_w//2):
                if 0 <= r < self.grid_rows and 0 <= c < self.grid_cols:
                    grid[r][c] = 5
                    self.contested_zones.append((c, r))
        for r in range(cy2 - cz_h//2, cy2 + cz_h//2):
            for c in range(cx2 - cz_w//2, cx2 + cz_w//2):
                if 0 <= r < self.grid_rows and 0 <= c < self.grid_cols:
                    grid[r][c] = 5
                    self.contested_zones.append((c, r))

        num_clusters = random.randint(15, 25)
        for _ in range(num_clusters):
            cx = random.randint(3, self.grid_cols - 4)
            cy = random.randint(3, self.grid_rows - 4)
            if grid[cy][cx] == 5: continue # don't overwrite contested

            pattern = random.choice(["L_CORNER", "PILLAR", "LOG_ROW", "PLATFORM_RAMP"])
            if pattern == "L_CORNER":
                grid[cy][cx] = 1
                grid[cy+1][cx] = 1
                grid[cy+1][cx+1] = 1
            elif pattern == "PILLAR":
                grid[cy][cx] = 1
                grid[cy+1][cx] = 1
                grid[cy][cx+1] = 1
                grid[cy+1][cx+1] = 1
            elif pattern == "LOG_ROW":
                grid[cy][cx] = 2
                if cx + 1 < self.grid_cols - 2 and grid[cy][cx+1] != 5: grid[cy][cx+1] = 2
                if cx + 2 < self.grid_cols - 2 and grid[cy][cx+2] != 5: grid[cy][cx+2] = 2
            elif pattern == "PLATFORM_RAMP":
                if cx + 2 < self.grid_cols - 2 and grid[cy][cx+1] != 5 and grid[cy][cx+2] != 5:
                    grid[cy][cx] = 3
                    grid[cy][cx+1] = 3
                    grid[cy][cx+2] = 4 # East ramp

        for r in range(1, 5):
            for c in range(1, 5):
                grid[r][c] = 0
                grid[self.grid_rows - 1 - r][c] = 0
                grid[r][self.grid_cols - 1 - c] = 0
                grid[self.grid_rows - 1 - r][self.grid_cols - 1 - c] = 0

        for r in range(self.grid_rows):
            for c in range(self.grid_cols):
                cell_type = grid[r][c]
                x = c * self.tile_w
                z = r * self.tile_d
                if cell_type == 1:
                    self.walls_3d.append((x, 0.0, z, self.tile_w, WALL_HEIGHT, self.tile_d))
                elif cell_type == 2:
                    self.logs_3d.append((x, 0.0, z, self.tile_w, LOG_HEIGHT, self.tile_d))
                elif cell_type == 3:
                    self.platforms_3d.append((x, 0.0, z, self.tile_w, 2.0, self.tile_d))
                elif cell_type == 4:
                    self.ramps_3d.append((x, 0.0, z, self.tile_w, 2.0, self.tile_d, "E"))
                elif cell_type == 0 or cell_type == 5:
                    if random.random() > 0.4:
                        for _ in range(random.randint(1, 3)):
                            gx = x + random.uniform(0.1, self.tile_w - 0.1)
                            gz = z + random.uniform(0.1, self.tile_d - 0.1)
                            self.grass_3d.append((gx, 0.0, gz))

    def adapt_layout(self, player_embedding=None):
        if getattr(self, "display_list", None) and glDeleteLists is not None:
            glDeleteLists(self.display_list, 1)
            self.display_list = None
        self.generate_procedural_layout(player_embedding)

    def get_3d_walls(self):
        """Return all 3D wall cuboid bounds."""
        return self.walls_3d + self.border_walls_3d + self.platforms_3d

    def get_3d_logs(self):
        """Return all 3D log/obstacle cuboid bounds."""
        return self.logs_3d

    def has_line_of_sight(self, start, end, step=2.0):
        """Return false when a wall blocks the segment between two 3D points."""
        distance = math.dist(start, end)
        samples = max(1, int(distance / step))
        for index in range(1, samples):
            ratio = index / samples
            x = start[0] + (end[0] - start[0]) * ratio
            y = start[1] + (end[1] - start[1]) * ratio
            z = start[2] + (end[2] - start[2]) * ratio
            for wx, wy, wz, sx, sy, sz in self.get_3d_walls():
                if wx <= x <= wx + sx and wy <= y <= wy + sy and wz <= z <= wz + sz:
                    return False
        return True

    def resolve_motion(self, current, proposed, radius):
        """Slide a moving entity against walls while preserving world bounds."""
        current_x, current_z = current
        next_x = max(radius, min(WORLD_WIDTH - radius, proposed[0]))
        next_z = max(radius, min(WORLD_DEPTH - radius, proposed[1]))
        for wx, wy, wz, sx, sy, sz in self.get_3d_walls():
            if wx - radius <= next_x <= wx + sx + radius and wz - radius <= next_z <= wz + sz + radius:
                next_x = current_x
                next_z = current_z
        return next_x, next_z

    def find_open_3d_position(self, radius=0.6, ref_pos=None, min_dist=0.0):
        """Find an open 3D ground position (x, y=0, z) clear of walls and logs."""
        best_pos = (WORLD_WIDTH / 2.0, 0.0, WORLD_DEPTH / 2.0)
        for _ in range(250):
            x = random.uniform(3.0, WORLD_WIDTH - 3.0)
            z = random.uniform(3.0, WORLD_DEPTH - 3.0)

            collides = False
            for wx, wy, wz, sx, sy, sz in self.get_3d_walls() + self.get_3d_logs():
                if (wx - radius <= x <= wx + sx + radius and
                    wz - radius <= z <= wz + sz + radius):
                    collides = True
                    break

            if collides:
                continue

            if ref_pos:
                dist = math.hypot(x - ref_pos[0], z - ref_pos[2])
                if dist < min_dist:
                    continue

            return (x, 0.0, z)

        return best_pos

    def spawn_rotating_powerup(self, player_pos=None):
        """Spawn ONE active rotating 3D powerup floating above ground."""
        self.pickups_3d = []
        types = ["health", "ammo", "shield", "speed", "triple_shot"]
        weights = [0.30, 0.30, 0.15, 0.15, 0.10]
        ptype = random.choices(types, weights=weights)[0]

        pos = self.find_open_3d_position(radius=0.5, ref_pos=player_pos, min_dist=6.0)
        self.pickups_3d = [{"type": ptype, "x": pos[0], "y": 0.5, "z": pos[2], "alive": True, "timer": 10.0}]

    def spawn_exit_gate(self, player_pos=None):
        """Spawn 3D Level Exit Gate portal after clearing level."""
        pos = self.find_open_3d_position(radius=1.2, ref_pos=player_pos, min_dist=12.0)
        self.exit_gate_3d = pos

    def find_bfs_path_3d(self, start_pos, goal_pos):
        """
        3D Grid BFS Pathfinding.
        Returns a list of 3D world waypoints `[(x1, y1, z1), (x2, y2, z2), ...]`.
        """
        start_c = max(0, min(self.grid_cols - 1, int(start_pos[0] / self.tile_w)))
        start_r = max(0, min(self.grid_rows - 1, int(start_pos[2] / self.tile_d)))
        goal_c  = max(0, min(self.grid_cols - 1, int(goal_pos[0] / self.tile_w)))
        goal_r  = max(0, min(self.grid_rows - 1, int(goal_pos[2] / self.tile_d)))

        import collections
        queue = collections.deque([(start_c, start_r)])
        came_from = {(start_c, start_r): None}
        neighbors = [(0, 1), (1, 0), (0, -1), (-1, 0)]

        def get_elevation(c, r):
            if self.grid[r][c] in (0, 2, 5): return 0
            if self.grid[r][c] == 4: return 1
            if self.grid[r][c] == 3: return 2
            return 999 # wall

        while queue:
            curr = queue.popleft()
            if curr == (goal_c, goal_r):
                break

            curr_elev = get_elevation(curr[0], curr[1])

            for dc, dr in neighbors:
                nc, nr = curr[0] + dc, curr[1] + dr
                if 0 <= nc < self.grid_cols and 0 <= nr < self.grid_rows:
                    if self.grid[nr][nc] != 1 and (nc, nr) not in came_from:
                        next_elev = get_elevation(nc, nr)
                        if abs(next_elev - curr_elev) <= 1: # Can only step up/down by 1 (ground <-> ramp <-> platform)
                            queue.append((nc, nr))
                            came_from[(nc, nr)] = curr

        if (goal_c, goal_r) not in came_from:
            return []

        curr = (goal_c, goal_r)
        path = []
        while curr and curr != (start_c, start_r):
            px = (curr[0] + 0.5) * self.tile_w
            pz = (curr[1] + 0.5) * self.tile_d
            elev = get_elevation(curr[0], curr[1])
            py = 0.0
            if elev == 2: py = 2.0
            elif elev == 1: py = 1.0 # center of ramp
            
            path.append((px, py, pz))
            curr = came_from[curr]

        path.reverse()
        return path

    def draw_3d(self, renderer, rotation_deg=0.0):
        """Render 3D Grid floor, 3D walls, 3D logs, 3D powerups, and 3D exit portal."""
        if not getattr(self, "display_list", None):
            self.display_list = glGenLists(1)
            glNewList(self.display_list, GL_COMPILE)
            
            renderer.draw_grid_floor(contested_zones=self.contested_zones, tile_w=self.tile_w, tile_d=self.tile_d)

            if hasattr(renderer, 'draw_grass'):
                renderer.draw_grass(self.grass_3d)

            for wx, wy, wz, sx, sy, sz in self.walls_3d:
                renderer.draw_cuboid(wx, wy, wz, sx, sy, sz, WALL_COLOR, WALL_GLOW)
                renderer.draw_shadow(wx, wz, sx, sz)

            for px, py, pz, sx, sy, sz in self.platforms_3d:
                renderer.draw_cuboid(px, py, pz, sx, sy, sz, (40, 60, 80), (60, 90, 120))
                renderer.draw_shadow(px, pz, sx, sz)

            for rx, ry, rz, sx, sy, sz, d in self.ramps_3d:
                renderer.draw_ramp(rx, ry, rz, sx, sy, sz, d, (50, 70, 90))

            for wx, wy, wz, sx, sy, sz in self.border_walls_3d:
                renderer.draw_cuboid(wx, wy, wz, sx, sy, sz, (20, 20, 35), WALL_GLOW)

            for lx, ly, lz, sx, sy, sz in self.logs_3d:
                renderer.draw_log(lx, ly, lz, sx, sy, sz)
                
            glEndList()

        glCallList(self.display_list)

        for p in self.pickups_3d:
            if p["alive"]:
                renderer.draw_pickup((p["x"], p["y"], p["z"]), p["type"], rotation_deg)

        if self.exit_gate_3d:
            renderer.draw_exit_gate(self.exit_gate_3d, rotation_deg)
