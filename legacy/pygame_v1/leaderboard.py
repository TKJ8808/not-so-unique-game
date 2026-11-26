# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-fe04b04080e4f978d1c8
import json
import os
import time
import pygame
from settings import *

LEADERBOARD_FILE = os.path.join(os.path.dirname(__file__), "leaderboard.json")


class Leaderboard:
    """Manages persistent player gameplay records, scores, full session history, and AI Push Ratings."""

    def __init__(self):
        self.history = []
        self.entries = []
        self.font_title = pygame.font.SysFont("Consolas", 32, bold=True)
        self.font_head = pygame.font.SysFont("Consolas", 18, bold=True)
        self.font_mono = pygame.font.SysFont("Consolas", 14)
        self.load_data()

    def load_data(self):
        if os.path.exists(LEADERBOARD_FILE):
            try:
                with open(LEADERBOARD_FILE, "r") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        self.history = data.get("history", [])
                        self.entries = data.get("entries", [])
                    elif isinstance(data, list):
                        self.history = list(data)
                        self.entries = list(data)
            except Exception as e:
                print(f"Error loading leaderboard: {e}")
                self.history = []
                self.entries = []

    def save_data(self):
        try:
            with open(LEADERBOARD_FILE, "w") as f:
                json.dump({
                    "history": self.history,
                    "entries": self.entries
                }, f, indent=2)
        except Exception as e:
            print(f"Error saving leaderboard: {e}")

    def calculate_score(self, name, kills, levels_completed, accuracy, apm, embedding, contribution=None):
        """
        Calculates total score and AI Push Index rating, and records previous player data permanently.
        """
        base_score = (kills * 250) + (levels_completed * 1000) + int(accuracy * 500) + int(apm * 5)

        aggression = embedding.get("aggression", 0.5)
        pressure = embedding.get("pressure_proxy", 0.5)

        push_index = min(100, int((aggression * 45) + (pressure * 40) + (accuracy * 15)))

        if push_index >= 85:
            tier = "GOD TIER (AI OVERDRIVE)"
        elif push_index >= 70:
            tier = "MASTER (ADAPTIVE BEAST)"
        elif push_index >= 55:
            tier = "EXPERT (HIGH PRESSURE)"
        elif push_index >= 40:
            tier = "ADVANCED (CHALLENGER)"
        else:
            tier = "TACTICIAN (INITIATE)"

        contribution = contribution or {}
        contribution_score = int(contribution.get("contribution_score", 0))
        total_score = int(base_score * (1.0 + push_index / 100.0)) + contribution_score

        entry = {
            "id": len(self.history) + 1,
            "name": name if name else "PLAYER_1",
            "score": total_score,
            "levels": levels_completed,
            "kills": kills,
            "accuracy": round(accuracy * 100, 1),
            "apm": int(apm),
            "push_index": push_index,
            "tier": tier,
            "contribution": contribution,
            "date": time.strftime("%Y-%m-%d %H:%M:%S")
        }

        self.history.append(entry)
        self.entries.append(entry)
        self.entries = sorted(self.entries, key=lambda x: x["score"], reverse=True)[:100]
        self.save_data()
        return entry

    def get_top_entries(self, limit=15):
        return sorted(self.entries, key=lambda x: x["score"], reverse=True)[:limit]

    def draw(self, surface):
        """Render the Leaderboard screen overlay."""
        panel_rect = pygame.Rect(WIDTH // 2 - 420, 50, 840, HEIGHT - 100)
        panel_surf = pygame.Surface((panel_rect.w, panel_rect.h), pygame.SRCALPHA)
        panel_surf.fill((10, 10, 25, 230))
        surface.blit(panel_surf, panel_rect.topleft)
        pygame.draw.rect(surface, NEON_CYAN, panel_rect, 2)

        title = self.font_title.render("═ GLOBAL LEADERBOARD & AI RATING ═", True, NEON_YELLOW)
        surface.blit(title, title.get_rect(midtop=(WIDTH // 2, 70)))

        headers = f"{'RANK':<6} {'PLAYER':<12} {'SCORE':<8} {'LEVELS':<8} {'KILLS':<7} {'ACC':<7} {'PUSH%':<7} {'TIER RATING'}"
        h_txt = self.font_head.render(headers, True, NEON_GREEN)
        surface.blit(h_txt, (WIDTH // 2 - 390, 130))

        pygame.draw.line(surface, WALL_GLOW, (WIDTH // 2 - 390, 155), (WIDTH // 2 + 390, 155), 2)

        top_list = self.get_top_entries(limit=12)
        y = 170
        for rank, entry in enumerate(top_list, 1):
            row_str = f"#{rank:<4} {entry['name']:<12} {entry['score']:<8} {entry['levels']:<8} {entry['kills']:<7} {entry['accuracy']:.0f}%   {entry['push_index']}%     {entry['tier']}"
            col = NEON_CYAN if rank == 1 else (NEON_PINK if rank <= 3 else WHITE)
            r_txt = self.font_mono.render(row_str, True, col)
            surface.blit(r_txt, (WIDTH // 2 - 390, y))
            y += 32

        footer = self.font_head.render("[ PRESS ENTER TO RETURN TO MAIN MENU ]", True, NEON_GREEN)
        surface.blit(footer, footer.get_rect(midbottom=(WIDTH // 2, HEIGHT - 70)))
