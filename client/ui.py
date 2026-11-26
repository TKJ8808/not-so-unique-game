# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-9f07c549e70207308d68
"""Shared UI pieces: bundled fonts, readable labels, and small widgets for menus and HUDs.

Fonts are DejaVu Sans / Sans Mono (client/assets/fonts, licence in LICENSE_DEJAVU), loaded from
files so text looks the same on every PC and in the browser build (system fonts differ, and
pygbag's fallback font renders with poor spacing).
"""
from __future__ import annotations

import os

import pygame

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")
FONT_FILES = {("sans", False): "DejaVuSans.ttf", ("sans", True): "DejaVuSans-Bold.ttf",
              ("mono", False): "DejaVuSansMono.ttf", ("mono", True): "DejaVuSansMono.ttf"}

# palette
BG = (10, 12, 24)
PANEL = (14, 18, 36, 215)
PANEL_EDGE = (60, 80, 140)
TEXT = (232, 236, 245)
MUTED = (150, 158, 182)
ACCENT = (0, 220, 255)
GOOD = (60, 220, 120)
WARN = (255, 200, 60)
BAD = (255, 80, 80)
PINK = (255, 70, 160)
TEAM_COLORS = [(0, 220, 255), (255, 80, 80), (120, 230, 90), (255, 190, 50), (190, 110, 255), (255, 140, 60)]

_fonts: dict = {}


def font(size: int, bold: bool = False, mono: bool = False) -> pygame.font.Font:
    key = (size, bold, mono)
    f = _fonts.get(key)
    if f is None:
        pygame.font.init()
        path = os.path.join(ASSETS, FONT_FILES[("mono" if mono else "sans", bold)])
        try:
            f = pygame.font.Font(path, size)
        except (OSError, FileNotFoundError):
            f = pygame.font.Font(None, int(size * 1.3))
        _fonts[key] = f
    return f


# ------------------------------------------------------------ readable labels
PLAN_LABELS = {
    "AMBUSH_CHOKE": "Ambush at a choke point", "PINCER_PUSH": "Pincer from both sides",
    "SUPPRESS_ADVANCE": "Suppress and advance", "COLLAPSE_RUSH": "Everyone rushes in",
    "BAIT_AND_PUNISH": "Bait and punish", "ZONE_DENIAL": "Hold the key zones",
    "SPREAD_HUNT": "Spread out and hunt", "PRESSURE_RELIEF": "Back off and regroup",
}
ARCHETYPE_LABELS = {"RUSHER": "Rusher", "CAMPER": "Camper", "FLANKER": "Flanker", "LONG_RANGE": "Sniper",
                    "PANICKER": "Panicker", "METHODICAL": "Methodical"}
ROLE_LABELS = {"HOLDER": "holder", "BAIT": "bait", "FLANKER": "flanker", "SUPPRESSOR": "suppressor",
               "ADVANCER": "advancer", "ASSAULT": "assault", "PUNISHER": "punisher", "DEFENDER": "defender",
               "HUNTER": "hunter", "REGROUP": "regroup"}
ACTION_LABELS = {"HOLD_COVER": "holding cover", "ATTACK": "attacking", "RETREAT": "falling back", "BAIT": "baiting",
                 "FLANK": "flanking", "SUPPRESS": "suppressing", "ADVANCE": "advancing", "DEFEND": "defending",
                 "SEARCH": "searching"}
FEATURE_PHRASES = {
    "move_fraction": ("moves a lot", "rarely moves"), "speed_norm": ("moves fast", "moves slowly"),
    "heading_change_rate": ("turns often", "keeps a steady heading"), "strafe_ratio": ("strafes a lot", "rarely strafes"),
    "jump_rate": ("jumps a lot", "rarely jumps"), "dash_rate": ("dashes a lot", "rarely dashes"),
    "accuracy": ("aims well", "misses a lot"), "fire_rate": ("fires constantly", "fires rarely"),
    "reaction_time": ("reacts slowly", "reacts fast"), "apm": ("presses many keys", "presses few keys"),
    "iki_mean": ("slow key rhythm", "fast key rhythm"), "iki_cv": ("uneven key rhythm", "steady key rhythm"),
    "burstiness": ("bursts of key presses", "calm key presses"), "input_entropy": ("very varied inputs", "repetitive inputs"),
    "off_task_rate": ("presses stray keys", "no stray keys"), "engagement_distance": ("fights from far away", "fights up close"),
    "approach_rate": ("closes in fast", "keeps distance"), "retreat_after_damage": ("backs off when hit", "stands firm when hit"),
    "cover_proximity": ("stays near cover", "fights in the open"), "stationary_streak": ("stands still for long", "never stops moving"),
    "pickup_rate": ("grabs pickups", "ignores pickups"), "hp_mean": ("stays healthy", "often low on health"),
}


def plan_label(plan: str | None) -> str:
    return PLAN_LABELS.get(plan or "", (plan or "deciding...").replace("_", " ").capitalize())


def archetype_label(a: str | None) -> str:
    return ARCHETYPE_LABELS.get(a or "", a or "reading you...")


def signal_phrase(signal: str) -> str:
    """'jump_rate high (+1.8)' -> 'jumps a lot'."""
    parts = signal.split()
    if len(parts) >= 2 and parts[0] in FEATURE_PHRASES:
        hi, lo = FEATURE_PHRASES[parts[0]]
        return hi if parts[1] == "high" else lo
    return signal


def order_label(role: str | None, action: str | None) -> str:
    r = ROLE_LABELS.get(role or "", (role or "").lower())
    a = ACTION_LABELS.get(action or "", (action or "").lower().replace("_", " "))
    return f"{r}: {a}" if r and a else (r or a)


def ellipsize(s: str, fnt: pygame.font.Font, max_px: int) -> str:
    """Cut a string to fit max_px, ending in an ellipsis when it was cut."""
    if fnt.size(s)[0] <= max_px:
        return s
    while s and fnt.size(s + "…")[0] > max_px:
        s = s[:-1]
    return s.rstrip() + "…"


def wrap(text: str, fnt: pygame.font.Font, width_px: int) -> list[str]:
    words, lines, cur = (text or "").split(), [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if fnt.size(test)[0] > width_px and cur:
            lines.append(cur)
            cur = w
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ drawing
_cache: dict = {}


def text(surf, s: str, pos, size: int = 16, color=TEXT, bold: bool = False, anchor: str = "topleft",
         shadow: bool = True, mono: bool = False) -> pygame.Rect:
    key = (s, size, bold, mono, color)
    img = _cache.get(key)
    if img is None:
        if len(_cache) > 1500:
            _cache.clear()
        img = font(size, bold, mono).render(s, True, color)
        _cache[key] = img
    r = img.get_rect(**{anchor: pos})
    if shadow:
        sh = _cache.get(key + ("sh",))
        if sh is None:
            sh = font(size, bold, mono).render(s, True, (0, 0, 0))
            sh.set_alpha(160)
            _cache[key + ("sh",)] = sh
        surf.blit(sh, r.move(1, 1))
    surf.blit(img, r)
    return r


def panel(surf, rect, color=PANEL, edge=PANEL_EDGE, radius: int = 10) -> None:
    box = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
    pygame.draw.rect(box, color, (0, 0, rect[2], rect[3]), border_radius=radius)
    if edge:
        pygame.draw.rect(box, edge + (230,), (0, 0, rect[2], rect[3]), 1, border_radius=radius)
    surf.blit(box, rect[:2])


def bar(surf, x, y, w, h, frac, color, back=(30, 34, 52)) -> None:
    pygame.draw.rect(surf, back, (x, y, w, h), border_radius=h // 2)
    fw = int(w * max(0.0, min(1.0, frac)))
    if fw > 0:
        pygame.draw.rect(surf, color, (x, y, fw, h), border_radius=h // 2)


class Button:
    def __init__(self, rect, label: str, sub: str = "", key=None, enabled: bool = True):
        self.rect = pygame.Rect(rect)
        self.label, self.sub, self.key, self.enabled = label, sub, key, enabled

    def draw(self, surf, hover: bool, selected: bool = False) -> None:
        edge = ACCENT if (hover or selected) and self.enabled else PANEL_EDGE
        fill = (24, 34, 64, 235) if (hover or selected) and self.enabled else (16, 20, 40, 220)
        panel(surf, self.rect, fill, edge)
        col = TEXT if self.enabled else MUTED
        if self.sub:
            y = self.rect.y + max(4, (self.rect.h - 44) // 2)        # label and sub line centred together
            text(surf, self.label, (self.rect.x + 16, y), 19, col, bold=True)
            text(surf, self.sub, (self.rect.x + 16, y + 25), 14, MUTED)
        else:
            text(surf, self.label, self.rect.center, 18, col, bold=True, anchor="center")

    def hit(self, pos) -> bool:
        return self.enabled and self.rect.collidepoint(pos)


class TextInput:
    def __init__(self, rect, value: str = "", secret: bool = False, placeholder: str = ""):
        self.rect = pygame.Rect(rect)
        self.value, self.secret, self.placeholder = value, secret, placeholder
        self.focus = False

    def handle(self, ev) -> bool:
        """Returns True when Enter is pressed."""
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.focus = self.rect.collidepoint(ev.pos)
        elif ev.type == pygame.KEYDOWN and self.focus:
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return True
            if ev.key == pygame.K_BACKSPACE:
                self.value = self.value[:-1]
            elif ev.key == pygame.K_v and (ev.mod & pygame.KMOD_CTRL):
                self.value += _clipboard()
            elif ev.unicode and ev.unicode.isprintable():
                self.value += ev.unicode
        return False

    def draw(self, surf) -> None:
        panel(surf, self.rect, (8, 10, 22, 240), ACCENT if self.focus else PANEL_EDGE, radius=6)
        if self.value:
            shown = ("•" * min(len(self.value), 24) + (f"  ({len(self.value)} characters)" if self.secret else "")) \
                if self.secret else self.value
        else:
            shown = self.placeholder
        fnt = font(16)
        while fnt.size(shown)[0] > self.rect.w - 20 and len(shown) > 4:
            shown = "…" + shown[2:]
        text(surf, shown, (self.rect.x + 10, self.rect.centery), 16, TEXT if self.value else MUTED,
             anchor="midleft", shadow=False)


class Segmented:
    """A row of options where exactly one is selected (difficulty, time limit, ...)."""

    def __init__(self, rect, options: list[str], index: int = 0):
        self.rect = pygame.Rect(rect)
        self.options, self.index = list(options), index

    def rects(self) -> list[pygame.Rect]:
        n = len(self.options)
        w = self.rect.w / n
        return [pygame.Rect(int(self.rect.x + i * w), self.rect.y, int(w) - 6, self.rect.h) for i in range(n)]

    def handle(self, ev) -> bool:
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for i, r in enumerate(self.rects()):
                if r.collidepoint(ev.pos):
                    self.index = i
                    return True
        return False

    def draw(self, surf, mouse) -> None:
        for i, r in enumerate(self.rects()):
            sel = i == self.index
            edge = ACCENT if sel else (MUTED if r.collidepoint(mouse) else PANEL_EDGE)
            panel(surf, r, (24, 40, 72, 240) if sel else (16, 20, 40, 220), edge, radius=6)
            text(surf, self.options[i], r.center, 15, TEXT if sel else MUTED, bold=sel, anchor="center", shadow=False)


def _clipboard() -> str:
    try:
        if not pygame.scrap.get_init():
            pygame.scrap.init()
        raw = pygame.scrap.get(pygame.SCRAP_TEXT)
        if raw:
            return raw.decode("utf-8", "ignore").replace("\x00", "").strip()
    except Exception:  # noqa: BLE001 - clipboard support varies by platform
        pass
    return ""
