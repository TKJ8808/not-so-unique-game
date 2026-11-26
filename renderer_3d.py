# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-358180da33f72cf987a3
import pygame
from OpenGL.GL import *
from OpenGL.GLU import *
import math
from settings import *


class Renderer3D:
    """
    Hardware-Accelerated PyOpenGL 3D Engine.
    Handles 3D perspective projection, camera transformations, 3D mesh rendering
    (walls, logs, players, bots, bullets, particles, powerups, exit portal),
    and 2D Pygame surface HUD overlay texture rendering.
    """

    def __init__(self, width=WIDTH, height=HEIGHT):
        self.width = width
        self.height = height
        self.hud_texture_id = None
        self.init_gl()

    def init_gl(self):
        """Initialize OpenGL state parameters."""
        glViewport(0, 0, self.width, self.height)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(FOV, self.width / float(self.height), NEAR_PLANE, FAR_PLANE)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()

        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)

        glLightfv(GL_LIGHT0, GL_POSITION, (20.0, 30.0, 15.0, 1.0))
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.35, 0.35, 0.45, 1.0))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.85, 0.85, 0.95, 1.0))

        glEnable(GL_FOG)
        glFogi(GL_FOG_MODE, GL_LINEAR)
        glFogfv(GL_FOG_COLOR, FOG_COLOR)
        glFogf(GL_FOG_DENSITY, FOG_DENSITY)
        glHint(GL_FOG_HINT, GL_DONT_CARE)
        glFogf(GL_FOG_START, FOG_START)
        glFogf(GL_FOG_END, FOG_END)

        glClearColor(FOG_COLOR[0], FOG_COLOR[1], FOG_COLOR[2], FOG_COLOR[3])
        self.hud_texture_id = glGenTextures(1)

    def begin_frame(self):
        """Clear color and depth buffers for a new frame."""
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()

    def set_camera(self, player_pos, yaw, pitch, camera_mode="TPS"):
        """
        Set up 3D camera matrices.
        player_pos: (x, y, z) where Y is vertical height!
        """
        px, py, pz = player_pos
        rad_yaw = math.radians(yaw)
        rad_pitch = math.radians(pitch)

        if camera_mode == "FPS":
            cam_x = px
            cam_y = py + 1.4  # Eye level height
            cam_z = pz

            dir_x = math.cos(rad_pitch) * math.sin(rad_yaw)
            dir_y = math.sin(rad_pitch)
            dir_z = -math.cos(rad_pitch) * math.cos(rad_yaw)

            gluLookAt(cam_x, cam_y, cam_z,
                      cam_x + dir_x, cam_y + dir_y, cam_z + dir_z,
                      0.0, 1.0, 0.0)
        else:
            dist = CAMERA_OFFSET_DIST
            h_offset = CAMERA_OFFSET_HEIGHT

            cam_x = px - math.sin(rad_yaw) * math.cos(rad_pitch) * dist
            cam_y = py + h_offset + math.sin(rad_pitch) * dist
            cam_z = pz + math.cos(rad_yaw) * math.cos(rad_pitch) * dist

            target_x = px
            target_y = py + 1.2
            target_z = pz

            gluLookAt(cam_x, cam_y, cam_z,
                      target_x, target_y, target_z,
                      0.0, 1.0, 0.0)


    def draw_grid_floor(self, width=WORLD_WIDTH, depth=WORLD_DEPTH, contested_zones=None, tile_w=1.25, tile_d=1.667):
        """Draw 3D ground plane with earthy colors."""
        glDisable(GL_LIGHTING)
        glLineWidth(1.0)

        glColor4f(0.12, 0.18, 0.10, 1.0)
        glBegin(GL_QUADS)
        glVertex3f(0, 0, 0)
        glVertex3f(width, 0, 0)
        glVertex3f(width, 0, depth)
        glVertex3f(0, 0, depth)
        glEnd()

        if contested_zones:
            glEnable(GL_BLEND)
            glColor4f(0.8, 0.2, 0.1, 0.25)
            glBegin(GL_QUADS)
            for (c, r) in contested_zones:
                x = c * tile_w
                z = r * tile_d
                glVertex3f(x, 0.005, z)
                glVertex3f(x + tile_w, 0.005, z)
                glVertex3f(x + tile_w, 0.005, z + tile_d)
                glVertex3f(x, 0.005, z + tile_d)
            glEnd()

        glColor4f(0.20, 0.25, 0.15, 0.6)
        glBegin(GL_LINES)
        step = 1.0
        x = 0.0
        while x <= width:
            glVertex3f(x, 0.01, 0)
            glVertex3f(x, 0.01, depth)
            x += step
        z = 0.0
        while z <= depth:
            glVertex3f(0, 0.01, z)
            glVertex3f(width, 0.01, z)
            z += step
        glEnd()
        glEnable(GL_LIGHTING)

    def draw_grass(self, grass_patches):
        """Render simple 3D low-poly grass blades (triangles)."""
        glDisable(GL_CULL_FACE)  # Make grass double-sided
        glBegin(GL_TRIANGLES)
        for gx, gy, gz in grass_patches:
            h = 0.4 + (math.sin(gx * 10) * 0.15)
            glColor4f(0.15, 0.5 + (math.cos(gz)*0.1), 0.15, 1.0)
            
            glVertex3f(gx - 0.1, gy, gz)
            glVertex3f(gx + 0.1, gy, gz)
            glColor4f(0.25, 0.7, 0.2, 1.0) # Tip color lighter
            glVertex3f(gx, gy + h, gz + 0.05)
            
            glColor4f(0.12, 0.45 + (math.sin(gx)*0.1), 0.12, 1.0)
            glVertex3f(gx, gy, gz - 0.1)
            glVertex3f(gx, gy, gz + 0.1)
            glColor4f(0.25, 0.7, 0.2, 1.0)
            glVertex3f(gx + 0.05, gy + h, gz)
            
        glEnd()
        glEnable(GL_CULL_FACE)

    def draw_cuboid(self, x, y, z, size_x, size_y, size_z, color, outline_color=None):
        """
        Draw a solid 3D cuboid mesh at position (x, y, z) with dimensions (size_x, size_y, size_z).
        x, y, z is min corner.
        """
        r, g, b = [c / 255.0 for c in color[:3]]
        glColor4f(r, g, b, 1.0)

        x2, y2, z2 = x + size_x, y + size_y, z + size_z

        glBegin(GL_QUADS)
        glNormal3f(0, 0, 1)
        glVertex3f(x, y, z2); glVertex3f(x2, y, z2); glVertex3f(x2, y2, z2); glVertex3f(x, y2, z2)
        glNormal3f(0, 0, -1)
        glVertex3f(x, y, z); glVertex3f(x, y2, z); glVertex3f(x2, y2, z); glVertex3f(x2, y, z)
        glNormal3f(0, 1, 0)
        glVertex3f(x, y2, z); glVertex3f(x, y2, z2); glVertex3f(x2, y2, z2); glVertex3f(x2, y2, z)
        glNormal3f(0, -1, 0)
        glVertex3f(x, y, z); glVertex3f(x2, y, z); glVertex3f(x2, y, z2); glVertex3f(x, y, z2)
        glNormal3f(-1, 0, 0)
        glVertex3f(x, y, z); glVertex3f(x, y, z2); glVertex3f(x, y2, z2); glVertex3f(x, y2, z)
        glNormal3f(1, 0, 0)
        glVertex3f(x2, y, z); glVertex3f(x2, y2, z); glVertex3f(x2, y2, z2); glVertex3f(x2, y, z2)
        glEnd()

        if outline_color:
            glDisable(GL_LIGHTING)
            or_, og, ob = [c / 255.0 for c in outline_color[:3]]
            glColor4f(or_, og, ob, 0.9)
            glLineWidth(2.0)
            glBegin(GL_LINES)
            glVertex3f(x, y, z); glVertex3f(x2, y, z)
            glVertex3f(x2, y, z); glVertex3f(x2, y2, z)
            glVertex3f(x2, y2, z); glVertex3f(x, y2, z)
            glVertex3f(x, y2, z); glVertex3f(x, y, z)

            glVertex3f(x, y, z2); glVertex3f(x2, y, z2)
            glVertex3f(x2, y, z2); glVertex3f(x2, y2, z2)
            glVertex3f(x2, y2, z2); glVertex3f(x, y2, z2)
            glVertex3f(x, y2, z2); glVertex3f(x, y, z2)

            glVertex3f(x, y, z); glVertex3f(x, y, z2)
            glVertex3f(x2, y, z); glVertex3f(x2, y, z2)
            glVertex3f(x2, y2, z); glVertex3f(x2, y2, z2)
            glVertex3f(x, y2, z); glVertex3f(x, y2, z2)
            glEnd()
            glEnable(GL_LIGHTING)

    def draw_shadow(self, x, z, size_x, size_z):
        glDisable(GL_LIGHTING)
        glDisable(GL_DEPTH_TEST)
        glColor4f(0.01, 0.01, 0.01, 0.7)
        glBegin(GL_QUADS)
        glVertex3f(x - 0.2, 0.001, z - 0.2)
        glVertex3f(x + size_x + 0.2, 0.001, z - 0.2)
        glVertex3f(x + size_x + 0.2, 0.001, z + size_z + 0.2)
        glVertex3f(x - 0.2, 0.001, z + size_z + 0.2)
        glEnd()
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)

    def draw_ramp(self, x, y, z, size_x, size_y, size_z, direction, color):
        r, g, b = [c / 255.0 for c in color[:3]]
        glColor4f(r, g, b, 1.0)
        x2, y2, z2 = x + size_x, y + size_y, z + size_z

        glBegin(GL_TRIANGLES)
        glNormal3f(0, 1, 0)
        glVertex3f(x, y, z)
        glVertex3f(x2, y2, z)
        glVertex3f(x2, y2, z2)

        glVertex3f(x, y, z)
        glVertex3f(x2, y2, z2)
        glVertex3f(x, y, z2)
        glEnd()

        glBegin(GL_QUADS)
        glNormal3f(0, 0, -1)
        glVertex3f(x, y, z)
        glVertex3f(x2, y, z)
        glVertex3f(x2, y2, z)
        glVertex3f(x, y, z) # degenerate quad for now

        glNormal3f(0, 0, 1)
        glVertex3f(x, y, z2)
        glVertex3f(x2, y2, z2)
        glVertex3f(x2, y, z2)
        glVertex3f(x, y, z2)

        glNormal3f(1, 0, 0)
        glVertex3f(x2, y, z)
        glVertex3f(x2, y2, z)
        glVertex3f(x2, y2, z2)
        glVertex3f(x2, y, z2)
        
        glNormal3f(0, -1, 0)
        glVertex3f(x, y, z)
        glVertex3f(x, y, z2)
        glVertex3f(x2, y, z2)
        glVertex3f(x2, y, z)
        glEnd()

    def draw_log(self, x, y, z, size_x, size_y, size_z):
        """Draw 3D wooden log / low cover obstacle for jumping over."""
        self.draw_cuboid(x, y, z, size_x, size_y, size_z, LOG_COLOR, LOG_GLOW)

    def draw_player(self, pos, yaw, color=NEON_CYAN, hit_flash=0.0, shield_timer=0.0):
        """Draw 3D player model capsule/mesh with directional indicator and shield aura."""
        px, py, pz = pos
        glPushMatrix()
        glTranslatef(px, py, pz)
        glRotatef(yaw, 0, 1, 0)

        c = (255, 255, 255) if hit_flash > 0 else color
        self.draw_cuboid(-0.4, 0.0, -0.4, 0.8, 1.6, 0.8, c, WHITE)

        self.draw_cuboid(-0.25, 1.1, -0.6, 0.5, 0.3, 0.3, NEON_PINK, WHITE)

        if shield_timer > 0:
            glDisable(GL_LIGHTING)
            glColor4f(0.0, 1.0, 1.0, 0.35)
            quad = gluNewQuadric()
            glTranslatef(0, 0.8, 0)
            gluSphere(quad, 1.5, 16, 16)
            gluDeleteQuadric(quad)
            glEnable(GL_LIGHTING)

        glPopMatrix()

    def draw_bot(self, pos, yaw, color=NEON_RED, health=80, max_health=80, bot_type="default"):
        """Draw 3D bot model chassis based on type."""
        bx, by, bz = pos
        glPushMatrix()
        glTranslatef(bx, by, bz)
        glRotatef(yaw, 0, 1, 0)

        if bot_type == "Scout":
            self.draw_cuboid(-0.25, 0.0, -0.25, 0.5, 1.8, 0.5, NEON_GREEN, NEON_YELLOW)
            self.draw_cuboid(-0.15, 1.4, -0.3, 0.3, 0.2, 0.2, NEON_YELLOW, WHITE)
        elif bot_type == "Tank":
            self.draw_cuboid(-0.6, 0.0, -0.6, 1.2, 1.4, 1.2, NEON_RED, NEON_ORANGE)
            self.draw_cuboid(-0.3, 1.0, -0.7, 0.6, 0.3, 0.2, NEON_ORANGE, WHITE)
        else:
            self.draw_cuboid(-0.4, 0.0, -0.4, 0.8, 1.5, 0.8, color, NEON_ORANGE)
            self.draw_cuboid(-0.2, 1.0, -0.5, 0.4, 0.25, 0.2, NEON_YELLOW, WHITE)

        glPopMatrix()

    def draw_bullet(self, pos, color=NEON_CYAN, radius=0.15):
        """Draw 3D glowing bullet sphere."""
        bx, by, bz = pos
        glPushMatrix()
        glTranslatef(bx, by, bz)
        glDisable(GL_LIGHTING)

        r, g, b = [c / 255.0 for c in color[:3]]
        glColor4f(r, g, b, 1.0)
        quad = gluNewQuadric()
        gluSphere(quad, radius, 8, 8)
        gluDeleteQuadric(quad)

        glEnable(GL_LIGHTING)
        glPopMatrix()

    def draw_particle(self, pos, color=NEON_CYAN, size=0.1):
        """Draw 3D glowing particle."""
        px, py, pz = pos
        self.draw_cuboid(px - size/2, py - size/2, pz - size/2, size, size, size, color, None)

    def draw_pickup(self, pos, ptype, rotation_deg=0.0):
        """Draw floating 3D rotating powerup item."""
        px, py, pz = pos
        glPushMatrix()
        glTranslatef(px, py + 0.6 + math.sin(math.radians(rotation_deg * 3)) * 0.2, pz)
        glRotatef(rotation_deg, 0, 1, 0)

        if ptype == "health":
            color = NEON_GREEN
        elif ptype == "ammo":
            color = NEON_YELLOW
        elif ptype == "shield":
            color = NEON_CYAN
        elif ptype == "speed":
            color = NEON_ORANGE
        else:
            color = NEON_PINK

        self.draw_cuboid(-0.3, -0.3, -0.3, 0.6, 0.6, 0.6, color, WHITE)
        glPopMatrix()

    def draw_exit_gate(self, pos, rotation_deg=0.0):
        """Draw glowing 3D exit portal ring."""
        gx, gy, gz = pos
        glPushMatrix()
        glTranslatef(gx, gy + 1.2, gz)
        glRotatef(rotation_deg, 0, 1, 0)

        glDisable(GL_LIGHTING)
        glColor4f(0.0, 1.0, 1.0, 0.8)

        for i in range(8):
            ang = i * (360.0 / 8)
            rx = math.cos(math.radians(ang)) * 1.5
            ry = math.sin(math.radians(ang)) * 1.5
            self.draw_cuboid(rx - 0.15, ry - 0.15, -0.1, 0.3, 0.3, 0.2, NEON_CYAN, NEON_PINK)

        glEnable(GL_LIGHTING)
        glPopMatrix()

    def draw_fps_gun(self, recoil_timer=0.0, is_firing=False):
        """
        Renders a 3D First-Person Sci-Fi Assault Rifle & Cybernetic Arm viewmodel
        directly in front of the camera with recoil animation.
        """
        glMatrixMode(GL_MODELVIEW)
        glPushMatrix()
        glLoadIdentity()  # Viewmodel space in front of camera!

        recoil = min(recoil_timer / 0.15, 1.0) if recoil_timer > 0 else 0.0
        r_offset = recoil * 0.08
        pitch_recoil = recoil * 4.0

        glTranslatef(0.38, -0.32, -0.65 + r_offset)
        glRotatef(-pitch_recoil, 1, 0, 0)
        glRotatef(-4, 0, 1, 0)

        self.draw_cuboid(-0.08, -0.06, -0.55, 0.16, 0.12, 0.55, (35, 35, 50), NEON_CYAN)

        self.draw_cuboid(-0.04, -0.02, -0.95, 0.08, 0.08, 0.4, (20, 20, 30), WHITE)

        self.draw_cuboid(-0.045, -0.025, -1.0, 0.09, 0.09, 0.05, NEON_CYAN, WHITE)

        self.draw_cuboid(-0.03, 0.06, -0.35, 0.06, 0.05, 0.25, NEON_PINK, WHITE)

        self.draw_cuboid(-0.04, -0.20, -0.30, 0.08, 0.14, 0.1, NEON_YELLOW, WHITE)

        self.draw_cuboid(0.02, -0.28, -0.20, 0.16, 0.16, 0.35, (0, 160, 210), WHITE)
        self.draw_cuboid(-0.02, -0.16, -0.28, 0.14, 0.08, 0.12, NEON_CYAN, WHITE)

        if is_firing or recoil > 0.4:
            glDisable(GL_LIGHTING)
            glPushMatrix()
            glTranslatef(0.0, 0.015, -1.05)
            self.draw_cuboid(-0.12, -0.12, -0.05, 0.24, 0.24, 0.05, NEON_YELLOW, WHITE)
            self.draw_cuboid(-0.06, -0.06, -0.10, 0.12, 0.12, 0.05, WHITE, NEON_ORANGE)
            glPopMatrix()
            glEnable(GL_LIGHTING)

        glPopMatrix()


    def render_2d_overlay(self, surface):
        """
        Render a 2D Pygame surface (HUD, Crosshair, Profile UI, Dialogue)
        as a full-screen ortho texture overlay on top of the 3D scene.
        """
        raw_data = pygame.image.tostring(surface, "RGBA", True)

        glDisable(GL_DEPTH_TEST)
        glDisable(GL_LIGHTING)
        glEnable(GL_TEXTURE_2D)

        glBindTexture(GL_TEXTURE_2D, self.hud_texture_id)
        if not getattr(self, "_texture_allocated", False):
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, self.width, self.height, 0, GL_RGBA, GL_UNSIGNED_BYTE, raw_data)
            self._texture_allocated = True
        else:
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, self.width, self.height, GL_RGBA, GL_UNSIGNED_BYTE, raw_data)

        glMatrixMode(GL_PROJECTION)
        glPushMatrix()
        glLoadIdentity()
        glOrtho(0, self.width, 0, self.height, -1, 1)

        glMatrixMode(GL_MODELVIEW)
        glPushMatrix()
        glLoadIdentity()

        glColor4f(1.0, 1.0, 1.0, 1.0)
        glBegin(GL_QUADS)
        glTexCoord2f(0, 0); glVertex2f(0, 0)
        glTexCoord2f(1, 0); glVertex2f(self.width, 0)
        glTexCoord2f(1, 1); glVertex2f(self.width, self.height)
        glTexCoord2f(0, 1); glVertex2f(0, self.height)
        glEnd()

        glMatrixMode(GL_MODELVIEW)
        glPopMatrix()
        glMatrixMode(GL_PROJECTION)
        glPopMatrix()

        glDisable(GL_TEXTURE_2D)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
