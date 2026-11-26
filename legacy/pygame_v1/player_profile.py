# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ccdd55555291bd3eb0c7
import pygame
import math
from settings import *


class PlayerProfile:
    def __init__(self):
        self.round_data = []
        self.total_kills = self.total_deaths = self.total_shots_fired = self.total_shots_hit = self.total_time_played = 0
        self.strategies_faced, self.state_history = [], []
        self.traits, self.archetype, self.summary_lines, self.neural_tree = {}, "", [], {}
        self.showing = False

    def record_round(self, round_num, kills, deaths, shots_fired, shots_hit, round_time, objective_type, objective_won, player_embedding, telemetry_features, strategy_faced, mastery_score):
        self.round_data.append({
            "round": round_num, "kills": kills, "deaths": deaths, "shots_fired": shots_fired, "shots_hit": shots_hit,
            "time": round_time, "objective": objective_type, "won": objective_won, "embedding": dict(player_embedding),
            "telemetry": dict(telemetry_features), "strategy_faced": strategy_faced, "mastery": mastery_score,
        })
        self.total_kills += kills
        self.total_deaths += deaths
        self.total_shots_fired += shots_fired
        self.total_shots_hit += shots_hit
        self.strategies_faced.append(strategy_faced)

    def should_show_profile(self):
        return len(self.round_data) > 0 and len(self.round_data) % 10 == 0

    def generate_profile(self):
        if not self.round_data: return
        n = len(self.round_data)
        keys = self.round_data[0]["embedding"].keys()
        avg_emb = {k: sum(rd["embedding"].get(k, 0.5) for rd in self.round_data) / n for k in keys}

        half = max(n // 2, 1)
        first_half, second_half = self.round_data[:half], self.round_data[half:]
        def avg_key(data, k): return sum(rd["embedding"].get(k, 0.5) for rd in data) / len(data) if data else 0.5

        trends = {}
        for k in keys:
            diff = avg_key(second_half, k) - avg_key(first_half, k)
            trends[k] = "INCREASING" if diff > 0.08 else ("DECREASING" if diff < -0.08 else "STABLE")

        panics = sum(1 for rd in self.round_data if rd["telemetry"].get("state") == "PANIC")
        flows = sum(1 for rd in self.round_data if rd["telemetry"].get("state") == "FLOW")
        wins = sum(1 for rd in self.round_data if rd["won"])

        self.traits = {
            "aggression": avg_emb.get("aggression", 0.5), "precision": avg_emb.get("precision", 0.5),
            "dodge_intensity": avg_emb.get("dodge_intensity", 0.5), "retreat_bias": avg_emb.get("retreat_bias", 0.5),
            "risk_taking": avg_emb.get("risk_taking", 0.5), "lethality": avg_emb.get("lethality", 0.5),
            "pressure_resilience": avg_emb.get("pressure_resilience", 0.5), "movement_variability": avg_emb.get("movement_variability", 0.5),
            "composure": max(0, 1.0 - (panics / n)), "flow_frequency": flows / n, "win_rate": wins / n,
            "kd_ratio": self.total_kills / max(1, self.total_deaths), "mastery": self.round_data[-1]["mastery"],
            "adaptability": sum(1 for v in trends.values() if v != "STABLE") / max(1, len(trends)),
            "engagement": avg_emb.get("engagement_proxy", 0.5),
        }

        self.archetype = self._determine_archetype()
        self.summary_lines = self._generate_summary(trends)
        self.neural_tree = self._build_neural_tree(trends)
        self.showing = True

    def _determine_archetype(self):
        t = self.traits
        if t["aggression"] > 0.7 and t["precision"] > 0.6: return "THE BERSERKER PRECISE"
        elif t["dodge_intensity"] > 0.7 and t["movement_variability"] > 0.6: return "THE SHADOW PHANTOM"
        elif t["composure"] > 0.7 and t["precision"] > 0.7: return "THE TACTICAL SNIPER"
        elif t["risk_taking"] > 0.7: return "THE DAREDEVIL"
        elif t["lethality"] > 0.7: return "THE PREDATOR"
        elif t["pressure_resilience"] > 0.7: return "THE STOIC"
        else: return "THE SURVIVOR"

    def _generate_summary(self, trends):
        t = self.traits
        lines = [f"═══ PLAYER PSYCHOLOGICAL PROFILE ═══", f"Rounds Analyzed: {len(self.round_data)}", f"Archetype: {self.archetype}", "", "── COMBAT BEHAVIOR ──"]
        lines.append("You are highly aggressive — you push forward and engage at close range." if t["aggression"] > 0.7 else ("You balance aggression with caution." if t["aggression"] > 0.4 else "You prefer a defensive posture."))
        lines.append(f"Your accuracy ({t['precision']:.0%}) shows disciplined trigger control." if t["precision"] > 0.6 else f"Your accuracy ({t['precision']:.0%}) suggests spray-and-pray.")
        lines.extend(["", "── MOVEMENT PATTERNS ──"])
        if t["dodge_intensity"] > 0.6: lines.append("Your evasion is exceptional — constant lateral movement.")
        if t["retreat_bias"] > 0.5: lines.append("You disengage when health drops, showing self-preservation.")
        if t["risk_taking"] > 0.6: lines.append("You take significant risks, fighting at low health.")
        lines.extend(["", "── PSYCHOLOGICAL INDICATORS ──"])
        lines.append("You rarely enter panic states — inputs remain organized." if t["composure"] > 0.7 else "Under pressure, your inputs become chaotic.")
        if t["flow_frequency"] > 0.5: lines.append(f"Entered FLOW state in {t['flow_frequency']:.0%} of rounds.")
        lines.extend(["", "── ADAPTATION & GROWTH ──"])
        lines.append("Your behavior changed significantly across rounds." if t["adaptability"] > 0.5 else "Your strategy remained consistent throughout.")

        itrends = [(k, v) for k, v in trends.items() if v != "STABLE" and k in ("aggression", "precision", "pressure_proxy", "dodge_intensity", "retreat_bias")]
        if itrends:
            lines.extend(["", "── BEHAVIORAL TRENDS ──"])
            for key, dir in itrends:
                lines.append(f"  {'▲' if dir == 'INCREASING' else '▼'} {key.replace('_', ' ').title()}: {dir}")

        lines.extend(["", f"Win Rate: {t['win_rate']:.0%}", f"K/D Ratio: {t['kd_ratio']:.1f}", f"Adaptive Mastery: {t['mastery']:.1f}"])
        return lines

    def _build_neural_tree(self, trends):
        t = self.traits
        return {
            "label": self.archetype, "value": t.get("mastery", 1.0),
            "children": [
                {"label": "COMBAT", "color": NEON_RED, "children": [
                    {"label": "Aggression", "value": t["aggression"], "trend": trends.get("aggression", "STABLE")},
                    {"label": "Precision", "value": t["precision"], "trend": "STABLE"},
                    {"label": "Lethality", "value": t["lethality"], "trend": "STABLE"},
                ]},
                {"label": "MOVEMENT", "color": NEON_CYAN, "children": [
                    {"label": "Dodge", "value": t["dodge_intensity"], "trend": trends.get("dodge_intensity", "STABLE")},
                    {"label": "Retreat", "value": t["retreat_bias"], "trend": trends.get("retreat_bias", "STABLE")},
                    {"label": "Risk", "value": t["risk_taking"], "trend": trends.get("risk", "STABLE")},
                    {"label": "Variability", "value": t["movement_variability"], "trend": trends.get("movement_variability", "STABLE")},
                ]},
                {"label": "PSYCHOLOGY", "color": NEON_PINK, "children": [
                    {"label": "Composure", "value": t["composure"], "trend": "STABLE"},
                    {"label": "Resilience", "value": t["pressure_resilience"], "trend": trends.get("pressure_proxy", "STABLE")},
                    {"label": "Flow Rate", "value": t["flow_frequency"], "trend": "STABLE"},
                    {"label": "Engagement", "value": t["engagement"], "trend": trends.get("engagement_proxy", "STABLE")},
                ]},
                {"label": "ADAPTATION", "color": NEON_GREEN, "children": [
                    {"label": "Adaptability", "value": t["adaptability"], "trend": "STABLE"},
                    {"label": "Win Rate", "value": t["win_rate"], "trend": "STABLE"},
                    {"label": "Mastery", "value": min(t["mastery"] / 10, 1.0), "trend": "STABLE"},
                ]},
            ]
        }

    def draw(self, surface):
        if not self.showing: return
        surface.fill((5, 5, 12))
        for x in range(0, WIDTH, TILE_SIZE): pygame.draw.line(surface, (12, 12, 22), (x, 0), (x, HEIGHT))
        for y in range(0, HEIGHT, TILE_SIZE): pygame.draw.line(surface, (12, 12, 22), (0, y), (WIDTH, y))

        font_title = pygame.font.SysFont("Consolas", 32, bold=True)
        font_heading = pygame.font.SysFont("Consolas", 18, bold=True)
        font_body = pygame.font.SysFont("Consolas", 15)
        font_small = pygame.font.SysFont("Consolas", 13)

        title = font_title.render("PLAYER PSYCHOLOGICAL PROFILE", True, NEON_CYAN)
        surface.blit(title, title.get_rect(midtop=(WIDTH // 2, 15)))

        arch = font_heading.render(f"Archetype: {self.archetype}", True, NEON_PINK)
        surface.blit(arch, arch.get_rect(midtop=(WIDTH // 2, 52)))

        tree = self.neural_tree
        if tree and "children" in tree:
            center_x, center_y = WIDTH // 4 + 20, 200
            pygame.draw.circle(surface, NEON_PURPLE, (center_x, center_y - 80), 20, 3)
            root_lbl = font_body.render("PLAYER", True, NEON_PURPLE)
            surface.blit(root_lbl, root_lbl.get_rect(center=(center_x, center_y - 80)))

            n_branches = len(tree["children"])
            start_x = center_x - (n_branches - 1) * 130 // 2

            for i, branch in enumerate(tree["children"]):
                bx, by = start_x + i * 130, center_y + 30
                bcolor = branch.get("color", WHITE)
                pygame.draw.line(surface, (40, 40, 60), (center_x, center_y - 60), (bx, by - 15), 2)
                pygame.draw.circle(surface, bcolor, (bx, by), 14, 2)
                lbl = font_small.render(branch["label"], True, bcolor)
                surface.blit(lbl, lbl.get_rect(center=(bx, by)))

                if "children" in branch:
                    for j, leaf in enumerate(branch["children"]):
                        ly, lx = by + 45 + j * 38, bx
                        pygame.draw.line(surface, (30, 30, 50), (bx, by + 14), (lx, ly - 5), 1)
                        val, trend = leaf.get("value", 0), leaf.get("trend", "STABLE")
                        tsym, tcol = (" ▲", NEON_GREEN) if trend == "INCREASING" else ((" ▼", NEON_RED) if trend == "DECREASING" else ("", WHITE))

                        nlbl = font_small.render(leaf["label"], True, (180, 180, 200))
                        surface.blit(nlbl, (lx - 45, ly - 8))

                        bar_x, bar_w, bar_h = lx + 40, 55, 10
                        pygame.draw.rect(surface, (25, 25, 40), (bar_x, ly - 4, bar_w, bar_h))
                        bfill = NEON_RED if val < 0.3 else (NEON_ORANGE if val < 0.5 else (NEON_YELLOW if val < 0.7 else NEON_GREEN))
                        pygame.draw.rect(surface, bfill, (bar_x, ly - 4, int(bar_w * min(val, 1.0)), bar_h))
                        pygame.draw.rect(surface, (60, 60, 80), (bar_x, ly - 4, bar_w, bar_h), 1)

                        vtxt = font_small.render(f"{val:.0%}{tsym}", True, tcol)
                        surface.blit(vtxt, (bar_x + bar_w + 5, ly - 8))

        summary_x, summary_y = WIDTH // 2 + 60, 90
        panel_rect = pygame.Rect(summary_x - 15, summary_y - 5, WIDTH - summary_x - 10, HEIGHT - summary_y - 50)
        panel_surf = pygame.Surface((panel_rect.w, panel_rect.h), pygame.SRCALPHA)
        panel_surf.fill((10, 10, 20, 160))
        surface.blit(panel_surf, panel_rect.topleft)
        pygame.draw.rect(surface, (40, 40, 60), panel_rect, 1)

        for i, line in enumerate(self.summary_lines):
            y = summary_y + i * 20
            if y > HEIGHT - 60: break
            col = NEON_CYAN if line.startswith("═") else (NEON_PINK if line.startswith("──") else (NEON_GREEN if line.startswith("  ▲") else (NEON_RED if line.startswith("  ▼") else (NEON_YELLOW if any(k in line for k in ["Win Rate:", "K/D", "Mastery"]) else (200, 200, 220)))))
            font = font_heading if line.startswith(("═", "──")) else font_body
            txt = font.render(line, True, col)
            surface.blit(txt, (summary_x, y))

        footer = font_body.render("[ PRESS ENTER TO CONTINUE ]", True, NEON_GREEN)
        rect = footer.get_rect(midbottom=(WIDTH // 2, HEIGHT - 15))
        pulse = abs(math.sin(pygame.time.get_ticks() / 500))
        footer.set_alpha(int(120 + 135 * pulse))
        surface.blit(footer, rect)
