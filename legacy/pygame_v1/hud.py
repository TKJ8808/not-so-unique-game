# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-75a0bcbbb7ca2308fdf5
import pygame
import math
from settings import *


class HUD:
    """
    Heads-Up Display — Health, Ammo, Score, Objective, Round,
    Vector DB Status, Adaptive Mastery rank, and Player Fingerprint block UI.
    """

    def __init__(self):
        self.font_large = pygame.font.SysFont("Consolas", 22, bold=True)
        self.font_med = pygame.font.SysFont("Consolas", 18)
        self.font_small = pygame.font.SysFont("Consolas", 14)
        self.font_mono = pygame.font.SysFont("Consolas", 13)
        self.show_debug = True
        self.panel_surf = pygame.Surface((320, 390), pygame.SRCALPHA)  # Toggle with TAB

    def draw(self, surface, player, telemetry, player_model, meta_ctrl,
             bots, objective_text, round_num, round_timer, score, kills,
             event_director, mastery_score, vector_db=None,
             resource_manager=None, llm_engine=None, arena=None):

        self._draw_bar(surface, 20, 16, 200, 18,
                       player.health / player.max_health,
                       HEALTH_GREEN if player.health > 40 else HEALTH_RED,
                       f"HP {int(player.health)}/{player.max_health}")
        armor_text = self.font_small.render(
            f"ARMOR {int(getattr(player, 'armor', 0))}/{getattr(player, 'max_armor', 75)}",
            True,
            NEON_CYAN,
        )
        surface.blit(armor_text, (230, 18))

        score_text = self.font_med.render(f"SCORE: {score}  KILLS: {kills}", True, WHITE)
        surface.blit(score_text, score_text.get_rect(topright=(WIDTH - 20, 15)))

        round_text = self.font_large.render(f"ROUND {round_num}", True, NEON_CYAN)
        surface.blit(round_text, round_text.get_rect(midtop=(WIDTH // 2, 8)))
        timer_text = self.font_small.render(f"{int(round_timer)}s", True, WHITE)
        surface.blit(timer_text, timer_text.get_rect(midtop=(WIDTH // 2, 32)))


        if resource_manager and hasattr(resource_manager, 'phase'):
            phase_text = self.font_small.render(f"PHASE: {resource_manager.phase.name}", True, NEON_YELLOW)
            surface.blit(phase_text, phase_text.get_rect(midtop=(WIDTH // 2, 70)))

        if llm_engine is not None:
            commander_state = "COMMAND LINK: ACTIVE"
            commander_color = NEON_GREEN
            if getattr(llm_engine, "commander_disrupted_timer", 0) > 0:
                commander_state = "COMMAND LINK: DISRUPTED"
                commander_color = NEON_RED
            commander_text = self.font_small.render(commander_state, True, commander_color)
            surface.blit(commander_text, commander_text.get_rect(midtop=(WIDTH // 2, 88)))

        obj_text = self.font_med.render(f"OBJECTIVE: {objective_text}", True, NEON_GREEN)
        surface.blit(obj_text, (20, HEIGHT - 35))

        mastery_text = self.font_med.render(f"MASTERY: {mastery_score:.1f}", True, NEON_PURPLE)
        surface.blit(mastery_text, mastery_text.get_rect(bottomleft=(20, HEIGHT - 60)))

        if hasattr(player, 'weapons') and player.weapons and player.active_weapon_idx < len(player.weapons):
            wep = player.weapons[player.active_weapon_idx]
            if hasattr(wep, 'current_ammo'):
                wep_text = self.font_med.render(f"{wep.name}  {wep.current_ammo}/{wep.total_ammo}", True, NEON_YELLOW)
            else:
                wep_text = self.font_med.render(f"{wep.name}", True, NEON_YELLOW)
            surface.blit(wep_text, wep_text.get_rect(bottomright=(WIDTH - 20, HEIGHT - 35)))
        else:
            ammo_text = self.font_med.render(f"AMMO  {player.ammo}/{player.max_ammo}", True, NEON_YELLOW)
            surface.blit(ammo_text, ammo_text.get_rect(bottomright=(WIDTH - 20, HEIGHT - 35)))

        if hasattr(player, 'equipment') and player.equipment:
            eq = player.equipment
            status = "READY" if eq.can_use() else f"CD: {int(eq.cooldown_timer)}s"
            eq_text = self.font_small.render(f"EQ: {eq.name} [{status}]", True, NEON_CYAN)
            surface.blit(eq_text, eq_text.get_rect(bottomright=(WIDTH - 20, HEIGHT - 60)))

        if arena:
            self._draw_minimap(surface, arena, player, bots)

        if self.show_debug:
            self._draw_fingerprint_panel(surface, telemetry, player_model, meta_ctrl, vector_db)

    def _draw_minimap(self, surface, arena, player, bots):
        map_w, map_h = 160, 160
        map_x, map_y = 20, 50
        
        pygame.draw.rect(surface, (10, 15, 10, 200), (map_x, map_y, map_w, map_h))
        pygame.draw.rect(surface, NEON_GREEN, (map_x, map_y, map_w, map_h), 1)
        
        scale_x = map_w / WORLD_WIDTH
        scale_y = map_h / WORLD_DEPTH
        
        for wx, wy, wz, sx, sy, sz in arena.get_3d_walls():
            rx = map_x + int(wx * scale_x)
            ry = map_y + int(wz * scale_y)
            rw = int(sx * scale_x)
            rh = int(sz * scale_y)
            if rw > 0 and rh > 0:
                pygame.draw.rect(surface, (50, 70, 50), (rx, ry, rw, rh))
                
        for p in arena.pickups_3d:
            if p.get("alive"):
                px = map_x + int(p["x"] * scale_x)
                py = map_y + int(p["z"] * scale_y)
                ptype = p["type"]
                color = NEON_PINK
                if ptype == "health": color = NEON_GREEN
                elif ptype == "ammo": color = NEON_YELLOW
                elif ptype == "shield": color = NEON_CYAN
                elif ptype == "speed": color = NEON_ORANGE
                pygame.draw.circle(surface, color, (px, py), 3)

        for bot in bots:
            if getattr(bot, "alive", True):
                bx = map_x + int(bot.x * scale_x)
                by = map_y + int(bot.z * scale_y)
                pygame.draw.circle(surface, NEON_RED, (bx, by), 3)
                
        px = map_x + int(player.x * scale_x)
        py = map_y + int(player.z * scale_y)
        pygame.draw.circle(surface, NEON_CYAN, (px, py), 4)
        
        yaw_rad = math.radians(getattr(player, 'yaw', 0) - 90)
        end_x = px + math.cos(yaw_rad) * 8
        end_y = py + math.sin(yaw_rad) * 8
        pygame.draw.line(surface, WHITE, (px, py), (end_x, end_y), 2)

    def _draw_bar(self, surface, x, y, w, h, ratio, color, label):
        ratio = max(0, min(1, ratio))
        pygame.draw.rect(surface, (20, 20, 30), (x, y, w, h))
        pygame.draw.rect(surface, color, (x, y, int(w * ratio), h))
        pygame.draw.rect(surface, WHITE, (x, y, w, h), 1)
        text = self.font_small.render(label, True, WHITE)
        surface.blit(text, (x + 5, y + 1))

    def _draw_fingerprint_panel(self, surface, telemetry, player_model, meta_ctrl, vector_db):
        """Renders the player fingerprint block UI + Vector DB metrics."""
        panel_w = 320
        panel_h = 390
        panel_x = WIDTH - panel_w - 10
        panel_y = 50

        self.panel_surf.fill((10, 10, 22, 210))
        surface.blit(self.panel_surf, (panel_x, panel_y))
        pygame.draw.rect(surface, NEON_CYAN, (panel_x, panel_y, panel_w, panel_h), 1)

        title = self.font_med.render("─ PLAYER FINGERPRINT (30D) ─", True, NEON_YELLOW)
        surface.blit(title, (panel_x + 12, panel_y + 8))

        emb = player_model.get_embedding()
        v30 = player_model.get_30d_vector()

        metrics = [
            ("Movement", emb.get("movement_speed_mean", v30[0])),
            ("Accuracy", emb.get("aim_accuracy", v30[4])),
            ("Aggression", emb.get("aggression", v30[24])),
            ("Exploration", emb.get("exploration_rate", v30[22])),
            ("Risk", emb.get("risk_taking", v30[23])),
            ("Dodge", emb.get("dodge_intensity", v30[19])),
            ("Pressure response", emb.get("pressure_proxy", v30[16])),
            ("Adaptability", 1.0 - emb.get("behavioral_change_rate", v30[29])),
        ]

        y = panel_y + 32
        for label, val in metrics:
            val_clamped = max(0.0, min(1.0, val))
            blocks_filled = int(val_clamped * 10)
            blocks_empty = 10 - blocks_filled
            bar_str = "█" * blocks_filled + "░" * blocks_empty

            lbl_txt = self.font_mono.render(f"{label:<17}", True, NEON_CYAN)
            bar_txt = self.font_mono.render(f"{bar_str}  {val_clamped:.2f}", True, NEON_GREEN if val_clamped > 0.6 else WHITE)

            surface.blit(lbl_txt, (panel_x + 12, y))
            surface.blit(bar_txt, (panel_x + 155, y))
            y += 18

        y += 6
        pygame.draw.line(surface, WALL_GLOW, (panel_x + 10, y), (panel_x + panel_w - 10, y), 1)
        y += 8

        v_header = self.font_small.render("─ TIERED VECTOR DB MEMORY ─", True, NEON_PINK)
        surface.blit(v_header, (panel_x + 12, y))
        y += 20

        ram_count = len(vector_db.ram_buffer) if vector_db else 0
        disk_count = vector_db.total_episodes_saved if vector_db else 0
        sim_score = vector_db.last_similarity_score if vector_db else 1.0

        backend_name = vector_db.backend if vector_db else "N/A"
        v_lines = [
            f"Vector Backend:     {backend_name}",
            f"RAM Primary Buffer:  {ram_count} obs (30-60s)",
            f"Disk Persistent DB: {disk_count} 30D episodes",
            f"Nearest Cosine KNN: {sim_score:.4f} sim",
            f"Current Strategy:   {meta_ctrl.current_strategy}",
        ]

        for line in v_lines:
            txt = self.font_mono.render(line, True, WHITE)
            surface.blit(txt, (panel_x + 12, y))
            y += 18
