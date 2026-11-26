# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-9c4621d3a5845a92cf19
import os
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
os.environ['DRI_PRIME'] = '1'
os.environ['__NV_PRIME_RENDER_OFFLOAD'] = '1'
os.environ['__GLX_VENDOR_LIBRARY_NAME'] = 'nvidia'

import pygame
import sys
import math
import random
import threading

# This game moved to legacy/pygame_v1/; the modules it shares with the simulator (settings, arena,
# player, bullet, weapons, renderer_3d) still live at the repo root.
sys.path.insert(1, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from settings import *
from particles import ParticleSystem
from player import Player
from bot import Bot
from telemetry import TelemetryEngine
from player_model import PlayerModel
from meta_controller import MetaController
from arena import Arena
from event_director import EventDirector
from ai_persona import AIPersona
from hud import HUD
from player_profile import PlayerProfile
from leaderboard import Leaderboard
from contribution import ContributionTracker
from vector_db import AsyncVectorDB
from renderer_3d import Renderer3D
from commander_trace import CommanderTrace

try:
    from networking.game_server import GameServer
    from networking.game_client import GameClient
    from networking.discovery import LANDiscovery
except ImportError:
    GameServer = None
    GameClient = None
    LANDiscovery = None

try:
    from weapons.weapon_registry import WeaponRegistry
    from weapons.equipment import EquipmentLoadout
    from weapons.resource_manager import ResourceManager
except ImportError:
    WeaponRegistry = None
    EquipmentLoadout = None
    ResourceManager = None

try:
    from bot_ai.bot_types import BotType
    from bot_ai.predefined_ai import PredefinedAI
except ImportError:
    BotType = None
    PredefinedAI = None

try:
    from llm_commander.qwen_engine import QwenEngine
    from llm_commander.battlefield_report import BattlefieldReporter
    from llm_commander.order_parser import OrderParser
except ImportError:
    QwenEngine = None
    BattlefieldReporter = None
    OrderParser = None

try:
    from rag_system.tactical_db import TacticalDB
    from rag_system.rag_retriever import RAGRetriever
    from rag_system.context_builder import ContextBuilder
    from bot_ai.formation_manager import FormationManager
except ImportError:
    TacticalDB = None
    RAGRetriever = None
    ContextBuilder = None
    FormationManager = None


class Game:
    def __init__(self):
        pygame.init()

        self.screen = pygame.display.set_mode(
            (WIDTH, HEIGHT),
            pygame.OPENGL | pygame.DOUBLEBUF
        )
        pygame.display.set_caption("Adaptive Arena 3D — 30D Vector DB Action Shooter")
        self.clock = pygame.time.Clock()
        self.running = True
        self.game_state = "MENU"

        self.renderer = Renderer3D(WIDTH, HEIGHT)
        self.hud_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.rotation_deg = 0.0
        self.camera_mode = CAMERA_MODE

        self.player_name = "PLAYER_1"
        self.font_title = pygame.font.SysFont("Consolas", 44, bold=True)
        self.font_large = pygame.font.SysFont("Consolas", 26, bold=True)
        self.font_med = pygame.font.SysFont("Consolas", 18)
        self.font_small = pygame.font.SysFont("Consolas", 14)

        self.particles = ParticleSystem()
        self.arena = Arena()
        self.telemetry = TelemetryEngine()
        self.player_model = PlayerModel()
        self.vector_db = AsyncVectorDB()
        self.meta_controller = MetaController()
        self.event_director = EventDirector()
        self.ai_persona = AIPersona()
        self.hud = HUD()
        self.profile = PlayerProfile()
        self.leaderboard = Leaderboard()
        self.commander_trace = CommanderTrace()
        self.contribution = ContributionTracker()
        
        self.resource_manager = ResourceManager() if ResourceManager else None
        self.llm_engine = QwenEngine() if QwenEngine else None
        self.battlefield_reporter = BattlefieldReporter() if BattlefieldReporter else None
        self.order_parser = OrderParser() if OrderParser else None
        self.rag_retriever = RAGRetriever(self.vector_db, TacticalDB()) if (RAGRetriever and TacticalDB) else None
        self.context_builder = ContextBuilder() if ContextBuilder else None
        self.formation_manager = FormationManager() if FormationManager else None

        if self.llm_engine:
            self.llm_engine.start_background_loop()
            
        self.llm_order_timer = 0
        self.llm_order_interval = 5

        self.player = None
        self.bots, self.bullets = [], []
        self.level_num = 0
        self.round_timer = 0
        self.round_duration = 180
        self.score, self.kills, self.total_kills, self.deaths = 0, 0, 0, 0
        self.objective_type, self.objective_text = "ELIMINATE", ""
        self.round_end_timer = 0
        self.mastery_score = 1.0
        self.gate_spawned = False
        self.tutorial_slide = 0

        self._strategy_update_timer = 0
        self._strategy_update_interval = 5
        self._event_check_timer = 0
        self._event_check_interval = 3
        self._pickup_spawn_timer = 0
        self._pickup_spawn_interval = 10
        self.commander_disrupted_timer = 0.0
        self.data_corruption_timer = 0.0
        self._last_equipment_activation = 0

        self.network_mode = "SOLO"
        self.game_server = None
        self.game_client = None
        self.discovery = None
        self.discovered_games = []
        self.lan_scan_timer = 0

        pygame.event.set_grab(True)
        pygame.mouse.set_visible(False)

    def start_round(self):
        self.level_num += 1
        self.round_timer = self.round_duration
        self.kills = 0
        self.contribution.reset()
        self.bullets = []
        self.arena.exit_gate_3d = None
        self.gate_spawned = False

        emb = self.player_model.get_embedding()
        self.objective_type = "ELIMINATE" if self.level_num == 1 else ("SURVIVE" if emb.get("aggression", 0.5) > 0.7 else "ELIMINATE")
        self.arena.adapt_layout(emb)

        p_spawn = self.arena.find_open_3d_position(radius=0.6, ref_pos=(WORLD_WIDTH / 2, 0.0, WORLD_DEPTH / 2), min_dist=0.0)
        self.player = Player(p_spawn)
        self.resource_manager.spawn_resources((WORLD_WIDTH, WORLD_DEPTH))

        num_bots = min(5, max(4, 3 + self.level_num))
        self.bots = []
        for i in range(num_bots):
            b_spawn = self.arena.find_open_3d_position(radius=0.6, ref_pos=(self.player.x, 0.0, self.player.z), min_dist=BOT_MIN_SPAWN_DIST)
            bot = Bot(b_spawn, bot_id=i)
            bot.health = bot.max_health = BOT_HEALTH + (self.level_num - 1) * 15
            self.bots.append(bot)

        strategy = self.meta_controller.select_strategy(emb)
        vec = self.meta_controller.get_strategy_vector()
        for bot in self.bots:
            bot.strategy_name = strategy
            bot.strategy = vec

        self.objective_text = f"Eliminate hostiles ({num_bots}) to open Exit Gate" if self.objective_type == "ELIMINATE" else f"Survive {int(self.round_duration)}s to open Exit Gate"
        self.arena.spawn_rotating_powerup(player_pos=(self.player.x, 0.0, self.player.z))
        self.ai_persona._say(f"LEVEL {self.level_num} [3D]. {self.objective_text}.", NEON_CYAN)

        pygame.event.set_grab(True)
        pygame.mouse.set_visible(False)
        self.game_state = "PLAYING"

    def end_round(self, won):
        self.round_end_timer = 3
        emb = self.player_model.get_embedding()
        reward = self.meta_controller.compute_engagement_reward(emb)
        self.meta_controller.report_reward(self.meta_controller.current_strategy, reward, emb)

        if won:
            self.mastery_score += 0.5 + emb.get("precision", 0) * 0.3
            self.score += 1000 + self.total_kills * 150
        else:
            self.mastery_score = max(1, self.mastery_score - 0.2)
            self.score += self.total_kills * 50

        self.profile.record_round(
            self.level_num, self.kills, 1 if not won else 0,
            self.player.shots_fired if self.player else 0,
            self.player.shots_hit if self.player else 0,
            self.round_duration - self.round_timer,
            self.objective_type, won, emb, self.telemetry.get_features(),
            self.meta_controller.current_strategy, self.mastery_score
        )

        self.latest_entry = self.leaderboard.calculate_score(
            self.player_name, self.total_kills, self.level_num,
            self.telemetry.accuracy, self.telemetry.current_apm, emb,
            contribution=self.contribution.as_dict()
        )
        self.game_state = "LEADERBOARD" if (not won or self.level_num >= 3) else "ROUND_END"

        if self.profile.should_show_profile():
            self.profile.generate_profile()
            self.game_state = "PROFILE"

        pygame.event.set_grab(False)
        pygame.mouse.set_visible(True)

    def _scan_lan(self):
        if LANDiscovery:
            self.discovered_games = LANDiscovery.discover_games(timeout=1.0)

    def events(self):
        mouse_click = False
        rel_x, rel_y = 0, 0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self.telemetry.log_keydown(event.key)
                if event.key == pygame.K_ESCAPE:
                    grab = not pygame.event.get_grab()
                    pygame.event.set_grab(grab)
                    pygame.mouse.set_visible(not grab)
                elif event.key == pygame.K_TAB:
                    self.hud.show_debug = not self.hud.show_debug
                elif event.key == pygame.K_v:
                    self.camera_mode = "TPS" if self.camera_mode == "FPS" else "FPS"
                elif event.key == pygame.K_f and self.game_state == "PLAYING" and self.player:
                    if self.player.data_corruptors > 0 and self.data_corruption_timer <= 0:
                        self.player.data_corruptors -= 1
                        self.data_corruption_timer = 10.0
                        self.contribution.data_corruption_triggered += 1
                        self.ai_persona._say("DATA CORRUPTION ACTIVE. THE COMMANDER IS READING LIES.", NEON_PINK)

                if self.game_state == "MENU":
                    if event.key == pygame.K_RETURN:
                        self.network_mode = "SOLO"
                        self.start_round()
                    elif event.key == pygame.K_h:
                        self.network_mode = "HOST"
                        if GameServer:
                            self.game_server = GameServer(max_players=5)
                            self.game_server.start()
                            import random
                            self.discovery = LANDiscovery(host_name=f"Host_{random.randint(10,99)}", max_players=5)
                            self.discovery.start_broadcasting()
                            self.game_client = GameClient()
                            if self.game_client.connect("127.0.0.1", 5555):
                                self.game_client.start()
                        self.game_state = "LOBBY"
                    elif event.key == pygame.K_j:
                        self.network_mode = "CLIENT"
                        self.game_state = "LOBBY_JOIN"
                        self.lan_scan_timer = 2.0  # Force immediate scan
                    elif event.key == pygame.K_t:
                        self.game_state = "TUTORIAL"
                elif self.game_state == "LOBBY":
                    if event.key == pygame.K_RETURN and self.network_mode == "HOST":
                        if self.discovery: self.discovery.stop_broadcasting()
                        self.start_round()
                    elif event.key == pygame.K_ESCAPE:
                        if self.discovery: self.discovery.stop_broadcasting()
                        if self.game_server: self.game_server.stop()
                        if self.game_client: self.game_client.disconnect()
                        self.game_state = "MENU"
                elif self.game_state == "LOBBY_JOIN":
                    if event.key == pygame.K_ESCAPE:
                        self.game_state = "MENU"
                    elif pygame.K_1 <= event.key <= pygame.K_9:
                        idx = event.key - pygame.K_1
                        if idx < len(self.discovered_games):
                            if GameClient:
                                self.game_client = GameClient()
                                if self.game_client.connect(self.discovered_games[idx].host_ip, 5555):
                                    self.game_client.start()
                                    self.game_state = "LOBBY"
                elif self.game_state == "TUTORIAL":
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        self.tutorial_slide += 1
                        if self.tutorial_slide >= 4:
                            self.tutorial_slide = 0
                            self.start_round()
                elif self.game_state == "ROUND_END":
                    if event.key == pygame.K_RETURN:
                        self.start_round()
                elif self.game_state == "LEADERBOARD":
                    if event.key == pygame.K_RETURN:
                        self.game_state = "MENU"
                elif self.game_state == "PROFILE":
                    if event.key == pygame.K_RETURN:
                        self.profile.showing = False
                        self.game_state = "MENU"

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    mouse_click = True
                    self.telemetry.log_mouse_click(1, event.pos)
            elif event.type == pygame.MOUSEMOTION:
                if pygame.event.get_grab():
                    rel_x, rel_y = event.rel

        return mouse_click, rel_x, rel_y

    def update(self, dt, mouse_click, rel_x, rel_y):
        self.rotation_deg = (self.rotation_deg + 40.0 * dt) % 360.0

        if self.game_state == "LOBBY_JOIN":
            self.lan_scan_timer += dt
            if self.lan_scan_timer > 2.0:
                self.lan_scan_timer = 0
                if LANDiscovery:
                    threading.Thread(target=self._scan_lan, daemon=True).start()

        if self.game_state != "PLAYING":
            return

        self.round_timer -= dt
        keys = pygame.key.get_pressed()
        self.commander_disrupted_timer = max(0.0, self.commander_disrupted_timer - dt)
        self.data_corruption_timer = max(0.0, self.data_corruption_timer - dt)
        if self.llm_engine:
            self.llm_engine.commander_disrupted_timer = self.commander_disrupted_timer

        if self.resource_manager:
            all_ammo_depleted = self.player.ammo <= 0 and all(bot.ammo <= 0 for bot in self.bots)
            self.resource_manager.update(dt, global_ammo_depleted=all_ammo_depleted)

        equipment = getattr(self.player, "equipment", None)
        active_equipment = getattr(equipment, "active_equipment", None)
        activation_count = getattr(active_equipment, "activation_count", 0)
        if active_equipment and activation_count != self._last_equipment_activation:
            self._last_equipment_activation = activation_count
            if active_equipment.name == "EMP Grenade":
                self.commander_disrupted_timer = 5.0
                self.contribution.emp_bots_disrupted += sum(1 for bot in self.bots if bot.alive)
                for bot in self.bots:
                    bot.emp_timer = 5.0
                self.ai_persona._say("COMMAND LINK LOST. BOTS ARE NOW IMPROVISING.", NEON_ORANGE)

        if self.commander_disrupted_timer <= 0 and self.llm_engine and self.battlefield_reporter and self.context_builder and self.order_parser and self.rag_retriever:
            self.llm_order_timer += dt
            if self.llm_order_timer >= self.llm_order_interval:
                self.llm_order_timer = 0
                
                score_dict = {"player": self.score, "ai": 0}
                active_res = self.resource_manager.get_available_resources() if self.resource_manager else []
                report = self.battlefield_reporter.generate_report(
                    bots=self.bots, players=[self.player], arena=self.arena,
                    resources=active_res,
                    score=score_dict,
                    phase=self.resource_manager.phase.name if self.resource_manager else "COMBAT",
                    time_remaining=self.round_timer
                )
                if self.data_corruption_timer > 0:
                    self._corrupt_battlefield_report(report)
                
                bot_statuses = [{"id": b.id, "hp": b.health, "ammo": b.ammo, "state": getattr(b, "state", "IDLE")} for b in self.bots]
                
                emb = self.player_model.get_embedding() if hasattr(self.player_model, 'get_embedding') else {}
                bot_healths = [b.health for b in self.bots if b.alive]
                
                def is_near_cover(player, arena):
                    px, py, pz = player.get_3d_pos()
                    for lx, ly, lz, sx, sy, sz in arena.get_3d_logs():
                        if abs(px - lx) < 2.0 or abs(pz - lz) < 2.0: return True
                    return False
                
                game_state = {
                    "player_health": self.player.health,
                    "player_near_cover": is_near_cover(self.player, self.arena),
                    "player_has_sniper": getattr(self.player, "weapon_type", "") == "sniper",
                    "player_reloading": getattr(self.player, "is_reloading", False),
                    "player_stationary": not self.player.moving,
                    "player_charging": getattr(self.player, "speed", 0) > 2 and self.player.moving,
                    "player_using_explosives": getattr(self.player, "emp_grenades", 0) > 0,
                    "player_cornered": False,
                    "player_unseen_time": min([getattr(b, 'last_seen_age', 999) for b in self.bots if b.alive], default=999),
                    "bot_health": min(bot_healths, default=100),
                    "bot_health_avg": sum(bot_healths) / max(1, len(bot_healths)),
                    "ammo_low": any(getattr(b, 'ammo', 30) < 5 for b in self.bots if b.alive),
                    "outnumbered": len(bot_healths) < 2,
                    "squad_wiped": len(bot_healths) == 0,
                    "health_pack_nearby": False,
                    "flank_exposed": False,
                    "player_aggressive": emb.get("aggression_score", 0) > 0.6,
                    "player_camping": emb.get("movement_speed_mean", 0) < 0.01,
                    "player_dodging": emb.get("dodge_frequency", 0) > 0.7,
                }

                player_vec = self.player_model.get_vector() if hasattr(self.player_model, 'get_vector') else None
                self.commander_trace.record("human_vector", {"vector": player_vec, "features": self.player_model.get_embedding()})
                report["human_behavior_vector"] = player_vec
                self.last_rag_results = self.rag_retriever.retrieve(game_state, player_vec)
                self.commander_trace.record("rag_interpretation", {"game_state": game_state, "results": self.last_rag_results})
                
                prompt = self.context_builder.build_prompt(report, self.last_rag_results, bot_statuses)
                self.commander_trace.record("qwen_prompt", {"prompt": prompt})
                
                
                def interpret_player_behavior(embedding: dict) -> str:
                    lines = []
                    aggr = embedding.get("aggression_score", 0.5)
                    if aggr > 0.7: lines.append("Player is HIGHLY AGGRESSIVE (rushing, high fire rate)")
                    elif aggr > 0.4: lines.append("Player is MODERATELY aggressive")
                    else: lines.append("Player is PASSIVE/DEFENSIVE (low aggression)")
                    
                    dodge = embedding.get("dodge_frequency", 0.5)
                    if dodge > 0.7: lines.append("Player DODGES frequently (hard to hit, erratic movement)")
                    elif dodge < 0.2: lines.append("Player moves predictably (easy to intercept)")
                    
                    speed = embedding.get("movement_speed_mean", 0.5)
                    if speed < 0.01: lines.append("Player is STATIONARY/CAMPING")
                    elif speed > 0.035: lines.append("Player is highly mobile (constantly moving)")
                    
                    return "\n".join(lines) if lines else "Player behavior is neutral/unknown"

                report["player_behavior_analysis"] = interpret_player_behavior(emb)

                COMMANDER_SYSTEM_PROMPT = """You are the AI Commander controlling bot units in a tactical arena shooter.

RESPONSE FORMAT: You MUST respond with ONLY a JSON object. No explanation. No narration.

{
  "bot_orders": [
    {"bot_id": 0, "action": "ATTACK", "target": "player"},
    {"bot_id": 1, "action": "MOVE", "target": [40, 0, 30]},
    {"bot_id": 2, "action": "RETREAT", "target": "nearest_cover"}
  ],
  "formation": "PINCER",
  "commander_broadcast": "Converging on player position"
}

VALID ACTIONS: ATTACK, DEFEND, FLANK, RETREAT, COLLECT, MOVE, HIDE, HEAL, RELOAD
VALID FORMATIONS: PINCER, TRIANGLE, LINE, CIRCLE, V_SHAPE, L_SHAPE, DISPERSED, CONVERGE, RETREATING_LINE, DEFENSIVE_CLUSTER, INTERCEPT, ESCORT, NONE
VALID TARGETS: "player", "nearest_cover", "nearest_health", resource ID, or [x, y, z] coordinates

RULES:
- Issue one order per living bot using their bot_id
- Use the TACTICAL DOCTRINE section to select appropriate tactics
- Read the PLAYER BEHAVIOR ANALYSIS to predict player movement
- Coordinate formations: don't send all bots to the same spot
- If a bot has low HP, order it to RETREAT or HEAL
- If a bot has low ammo, order it to COLLECT nearest ammo_cache
"""
                self.llm_engine.submit_request(system_prompt=COMMANDER_SYSTEM_PROMPT, user_message=prompt, max_tokens=512)


            resp = self.llm_engine.get_latest_response()
            if resp:
                self.commander_trace.record("qwen_response", {"response": resp})
                orders = self.order_parser.parse(resp)
                if hasattr(orders, "bot_orders"):
                    for bot_order in orders.bot_orders:
                        for bot in self.bots:
                            if bot.id == bot_order.get("bot_id"):
                                bot.llm_order = bot_order.get("action")
                if hasattr(orders, "commander_broadcast") and orders.commander_broadcast:
                    self.objective_text = f"CMD: {orders.commander_broadcast}"

                active_formation = getattr(orders, "formation", None)
                if not active_formation and hasattr(self, 'last_rag_results'):
                    for res in self.last_rag_results:
                        if res.get('source') == 'db':
                            active_formation = res.get('rule', {}).get('formation')
                            if active_formation: break
                
                if active_formation and active_formation != "NONE" and self.formation_manager:
                    player_pos = self.player.get_3d_pos()
                    alive_bots = [b for b in self.bots if b.alive]
                    formation_targets = self.formation_manager.compute_slots(
                        formation=active_formation,
                        target=player_pos,
                        bots=alive_bots,
                        arena=self.arena
                    )
                    for bot_id, (fx, fz) in formation_targets.items():
                        for b in alive_bots:
                            if b.id == bot_id:
                                b.formation_target = (fx, 0.0, fz)


        if pygame.event.get_grab():
            self.player.handle_mouse_look(rel_x, rel_y)

        p_bullets = self.player.input(keys, mouse_click, dt, self.arena)
        if self.player.melee_attack_requested:
            px, py, pz = self.player.get_3d_pos()
            for bot in self.bots:
                if bot.alive and math.hypot(bot.x - px, bot.z - pz) <= 1.8:
                    self.contribution.record_damage(self.player.melee_attack_damage)
                    bot.take_damage(self.player.melee_attack_damage)
                    self.particles.emit_hit_sparks((bot.x, bot.y + 0.8, bot.z), NEON_ORANGE, 12)
                    if not bot.alive:
                        self.kills += 1
                        self.total_kills += 1
                        self.contribution.kills += 1
                        self.score += 250
        if p_bullets:
            for b in p_bullets:
                self.particles.emit_muzzle_flash((b.x, b.y, b.z), (b.vx, b.vy, b.vz))
            self.bullets.extend(p_bullets)

        self.player.update(dt)
        if self.resource_manager:
            self.player.check_resource_pickups(self.resource_manager)
            
        self.telemetry.log_movement_direction(self.player.x, self.player.z)

        for b in self.bullets:
            b.update(dt, self.arena)
        self.bullets = [b for b in self.bullets if b.alive]

        for b in self.bullets:
            if b.owner == "player" and b.alive:
                for bot in self.bots:
                    if bot.alive:
                        bx, by, bz = bot.get_3d_pos()
                        dist = math.sqrt((b.x - bx)**2 + (b.y - (by + 0.8))**2 + (b.z - bz)**2)
                        if dist < bot.radius + b.radius:
                            b.alive = False
                            bot.take_damage(b.damage)
                            self.contribution.record_damage(b.damage)
                            self.player.shots_hit += 1
                            self.particles.emit_hit_sparks((b.x, b.y, b.z), WHITE, 8)
                            if not bot.alive:
                                self.kills += 1
                                self.total_kills += 1
                                self.contribution.kills += 1
                                self.score += 200
                                self.particles.emit_death((bx, by + 0.8, bz), NEON_RED, 30)
                                self.ai_persona.on_kill(bot.strategy_name)

        for b in self.bullets:
            if b.owner == "bot" and b.alive:
                px, py, pz = self.player.get_3d_pos()
                dist = math.sqrt((b.x - px)**2 + (b.y - (py + 0.8))**2 + (b.z - pz)**2)
                if dist < self.player.radius + b.radius:
                    b.alive = False
                    self.player.take_damage(b.damage)
                    self.telemetry.log_damage_taken()
                    self.particles.emit_hit_sparks((b.x, b.y, b.z), NEON_CYAN, 8)
                    if not self.player.alive:
                        self.deaths += 1
                        self.particles.emit_death((px, py + 0.8, pz), NEON_CYAN, 40)
                        self.ai_persona.on_death()
                        self.end_round(won=False)
                        return

        emb = self.player_model.get_embedding()
        noise_sigma = emb.get("pressure_proxy", 0.5) * 0.15
        for bot in self.bots:
            b_bullets = bot.update(dt, self.player, self.arena, noise_sigma=noise_sigma, tracer=self.commander_trace)
            if b_bullets:
                self.bullets.extend(b_bullets)

        self.particles.update(dt)

        px, py, pz = self.player.get_3d_pos()
        for p in self.arena.pickups_3d:
            if p["alive"]:
                dist = math.hypot(px - p["x"], pz - p["z"])
                if dist < 1.2:
                    p["alive"] = False
                    ptype = p["type"]
                    if ptype == "health":
                        self.player.health = min(self.player.max_health, self.player.health + 40)
                    elif ptype == "ammo":
                        self.player.ammo = min(self.player.max_ammo, self.player.ammo + 30)
                    elif ptype == "shield":
                        self.player.shield_timer = 5.0
                    elif ptype == "speed":
                        self.player.speed_timer = 6.0
                    elif ptype == "triple_shot":
                        self.player.triple_shot_timer = 6.0
                    self.contribution.resources_secured += 1
                    self.particles.emit_explosion((p["x"], p["y"], p["z"]), NEON_GREEN, 15)

        alive_bots = sum(1 for b in self.bots if b.alive)
        if alive_bots == 0 and not self.gate_spawned:
            self.arena.spawn_exit_gate(player_pos=(px, py, pz))
            self.gate_spawned = True
            self.ai_persona._say("ALL HOSTILES ELIMINATED! EXIT GATE UNLOCKED.", NEON_GREEN)

        if self.arena.exit_gate_3d:
            gx, gy, gz = self.arena.exit_gate_3d
            if math.hypot(px - gx, pz - gz) < 1.5:
                self.end_round(won=True)
                return

        if self.round_timer <= 0:
            won = (alive_bots == 0 or self.objective_type == "SURVIVE")
            self.end_round(won=won)

        self.telemetry.update(self.player.shots_fired, self.player.shots_hit)
        telemetry_feat = self.telemetry.get_features()

        self.player_model.update(
            telemetry_feat, self.player.health, self.player.max_health,
            distance_to_nearest_bot=min([math.hypot(px - b.x, pz - b.z) for b in self.bots if b.alive], default=99),
            player_moving=self.player.moving,
            player_shooting=mouse_click,
            player_speed=self.player.speed if self.player.moving else 0,
            mouse_delta=(rel_x, rel_y),
            kills=self.kills, deaths=self.deaths
        )

        v30 = self.player_model.get_30d_vector()
        self.vector_db.evaluate_change_and_commit(v30, player_name=self.player_name, level=self.level_num)

        self._pickup_spawn_timer += dt
        if self._pickup_spawn_timer >= self._pickup_spawn_interval:
            self._pickup_spawn_timer = 0
            self.arena.spawn_rotating_powerup(player_pos=(px, py, pz))

        self._strategy_update_timer += dt
        if self._strategy_update_timer >= self._strategy_update_interval:
            self._strategy_update_timer = 0
            new_strat = self.meta_controller.select_strategy(emb)
            new_vec = self.meta_controller.get_strategy_vector()
            for bot in self.bots:
                bot.strategy_name = new_strat
                bot.strategy = new_vec

        self.ai_persona.update(dt, telemetry_feat.get("state", "CALM"), self.meta_controller.current_strategy, player_moving=self.player.moving)

    def _corrupt_battlefield_report(self, report):
        """Apply bounded false telemetry while the player's corruptor is active."""
        report["corrupted_feed"] = True
        for bot in report.get("bots", []):
            bot["hp"] = max(1, 100 - int(bot.get("hp", 0)))
            bot["position"] = [
                bot["position"][0] + random.uniform(-8.0, 8.0),
                bot["position"][1],
                bot["position"][2] + random.uniform(-8.0, 8.0),
            ]
        report["ghost_players"] = [{"id": "GHOST_PLAYER", "last_pos": [999, 0, -999], "threat": "CRITICAL"}]

    def render(self):
        self.renderer.begin_frame()

        if self.game_state == "PLAYING" and self.player:
            self.renderer.set_camera(self.player.get_3d_pos(), self.player.yaw, self.player.pitch, camera_mode=self.camera_mode)

            self.arena.draw_3d(self.renderer, self.rotation_deg)

            if self.camera_mode == "TPS":
                self.player.draw_3d(self.renderer)

            for bot in self.bots:
                bot.draw_3d(self.renderer)

            for bullet in self.bullets:
                bullet.draw_3d(self.renderer)

            self.particles.draw_3d(self.renderer)

            if self.camera_mode == "FPS":
                is_firing = pygame.mouse.get_pressed()[0]
                self.renderer.draw_fps_gun(self.player.fire_timer, is_firing=is_firing)
        else:
            self.renderer.set_camera((20.0, 1.5, 15.0), self.rotation_deg, 10.0, camera_mode="TPS")
            self.arena.draw_3d(self.renderer, self.rotation_deg)

        self.hud_surface.fill((0, 0, 0, 0))  # Clear transparent 2D canvas

        if self.game_state == "MENU":
            self._draw_menu(self.hud_surface)
        elif self.game_state in ("LOBBY", "LOBBY_JOIN"):
            self._draw_lobby(self.hud_surface)
        elif self.game_state == "TUTORIAL":
            self._draw_tutorial(self.hud_surface)
        elif self.game_state == "PLAYING":
            if self.player:
                self.hud.draw(
                    self.hud_surface, self.player, self.telemetry, self.player_model,
                    self.meta_controller, self.bots, self.objective_text,
                    self.level_num, self.round_timer, self.score, self.kills,
                    self.event_director, self.mastery_score, self.vector_db,
                    resource_manager=self.resource_manager, llm_engine=self.llm_engine,
                    arena=self.arena
                )
                self.ai_persona.draw(self.hud_surface)
                self._draw_3d_crosshair(self.hud_surface)
        elif self.game_state == "ROUND_END":
            self._draw_round_end(self.hud_surface)
        elif self.game_state == "LEADERBOARD":
            self.leaderboard.draw(self.hud_surface)
        elif self.game_state == "PROFILE":
            self.profile.draw(self.hud_surface)

        self.renderer.render_2d_overlay(self.hud_surface)

        pygame.display.flip()

    def _draw_3d_crosshair(self, surface):
        """Render 3D center HUD reticle."""
        cx, cy = WIDTH // 2, HEIGHT // 2
        pygame.draw.circle(surface, WHITE, (cx, cy), 2)
        pygame.draw.circle(surface, NEON_CYAN, (cx, cy), 10, 1)
        pygame.draw.line(surface, NEON_CYAN, (cx - 14, cy), (cx - 6, cy), 2)
        pygame.draw.line(surface, NEON_CYAN, (cx + 6, cy), (cx + 14, cy), 2)
        pygame.draw.line(surface, NEON_CYAN, (cx, cy - 14), (cx, cy - 6), 2)
        pygame.draw.line(surface, NEON_CYAN, (cx, cy + 6), (cx, cy + 14), 2)

    def _draw_menu(self, surface):
        title = self.font_title.render("ADAPTIVE ARENA 3D", True, NEON_CYAN)
        surface.blit(title, title.get_rect(center=(WIDTH // 2, 120)))

        sub = self.font_large.render("30D Vector DB & Psychological Profiling Action Shooter", True, NEON_PINK)
        surface.blit(sub, sub.get_rect(center=(WIDTH // 2, 180)))

        prompt1 = self.font_med.render("[ PRESS ENTER TO START SOLO ]", True, NEON_GREEN)
        surface.blit(prompt1, prompt1.get_rect(center=(WIDTH // 2, 330)))

        prompt2 = self.font_med.render("[ PRESS H TO HOST WIFI GAME (UP TO 5 PLAYERS) ]", True, NEON_CYAN)
        surface.blit(prompt2, prompt2.get_rect(center=(WIDTH // 2, 380)))
        
        prompt3 = self.font_med.render("[ PRESS J TO JOIN WIFI GAME ]", True, NEON_YELLOW)
        surface.blit(prompt3, prompt3.get_rect(center=(WIDTH // 2, 430)))

        prompt4 = self.font_med.render("[ PRESS 'T' FOR 3D TUTORIAL ]", True, WHITE)
        surface.blit(prompt4, prompt4.get_rect(center=(WIDTH // 2, 480)))

    def _draw_lobby(self, surface):
        title_txt = "MULTIPLAYER LOBBY" if self.network_mode == "HOST" else "JOIN GAME LOBBY"
        title = self.font_title.render(title_txt, True, NEON_CYAN)
        surface.blit(title, title.get_rect(center=(WIDTH // 2, 120)))

        y = 200
        if self.game_state == "LOBBY_JOIN":
            sub = self.font_large.render("Scanning LAN for games... (Press ESC to cancel)", True, WHITE)
            surface.blit(sub, sub.get_rect(center=(WIDTH // 2, y)))
            y += 60
            if not self.discovered_games:
                txt = self.font_med.render("No games found yet.", True, (150, 150, 150))
                surface.blit(txt, txt.get_rect(center=(WIDTH // 2, y)))
            else:
                for i, game in enumerate(self.discovered_games):
                    txt = self.font_med.render(f"[{i+1}] {game.host_name} ({game.current_players}/{game.max_players}) @ {game.host_ip}", True, NEON_GREEN)
                    surface.blit(txt, txt.get_rect(center=(WIDTH // 2, y)))
                    y += 40
                y += 20
                prompt = self.font_med.render("Press 1-9 to join a game", True, NEON_YELLOW)
                surface.blit(prompt, prompt.get_rect(center=(WIDTH // 2, y)))
        elif self.game_state == "LOBBY":
            if self.network_mode == "HOST":
                client_count = len(self.game_server.connected_clients) if self.game_server else 0
                max_p = self.game_server.max_players if self.game_server else 5
                sub = self.font_large.render(f"Hosting on {self.game_server.host if self.game_server else '...'} : {self.game_server.port if self.game_server else ''}", True, NEON_YELLOW)
                surface.blit(sub, sub.get_rect(center=(WIDTH // 2, y)))
                y += 60
                txt = self.font_med.render(f"Players connected: {client_count} / {max_p}", True, NEON_GREEN)
                surface.blit(txt, txt.get_rect(center=(WIDTH // 2, y)))
                y += 80
                prompt1 = self.font_med.render("[ PRESS ENTER TO START GAME ]", True, NEON_CYAN)
                surface.blit(prompt1, prompt1.get_rect(center=(WIDTH // 2, y)))
            else:
                txt = self.font_large.render("Connected! Waiting for host to start...", True, NEON_GREEN)
                surface.blit(txt, txt.get_rect(center=(WIDTH // 2, y)))
                
        y += 80
        prompt2 = self.font_med.render("[ PRESS ESC TO LEAVE ]", True, (200, 100, 100))
        surface.blit(prompt2, prompt2.get_rect(center=(WIDTH // 2, HEIGHT - 100)))

    def _draw_tutorial(self, surface):
        panel = pygame.Rect(WIDTH // 2 - 320, HEIGHT // 2 - 200, 640, 400)
        pygame.draw.rect(surface, (10, 10, 25), panel)
        pygame.draw.rect(surface, NEON_CYAN, panel, 2)

        title = self.font_title.render("3D CONTROLS & MECHANICS", True, NEON_YELLOW)
        surface.blit(title, title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 160)))

        slides = [
            ["3D MOVEMENT & JUMPING", "W, A, S, D — Move in 3D relative to Camera", "SPACEBAR — Jump (Z-axis Gravity Physics)", "L-SHIFT — Tactical Dash Evasion", "JUMP OVER LOGS & COVER OBSTACLES!"],
            ["AIMING & 3D COMBAT", "MOUSE LOOK — Pan Yaw & Pitch Camera", "LEFT CLICK — Fire 3D Laser Bullets", "TAB — Toggle 30D Vector DB Fingerprint UI", "ESC — Toggle Mouse Lock / Pause"],
            ["AI COUNTER-STRATEGY BOTS", "Bots track 3D player movement & jump over logs", "FAISS Vector DB stores 30D behavioral snapshots", "Meta-Controller UCB1 adapts bot strategy dynamically"],
            ["OBJECTIVES & PROGRESSION", "Eliminate all bots or survive round timer", "Enter glowing 3D Exit Portal Gate to advance", "Every 10 rounds generates Psychological Profile report"]
        ]

        lines = slides[self.tutorial_slide]
        y = HEIGHT // 2 - 80
        for line in lines:
            t = self.font_med.render(line, True, NEON_CYAN if line == lines[0] else WHITE)
            surface.blit(t, t.get_rect(center=(WIDTH // 2, y)))
            y += 35

        nxt = self.font_small.render("[ PRESS ENTER / SPACE FOR NEXT SLIDE ]", True, NEON_GREEN)
        surface.blit(nxt, nxt.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 160)))

    def _draw_round_end(self, surface):
        t = self.font_title.render("LEVEL CLEARED!", True, NEON_GREEN)
        surface.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 60)))

        nxt = self.font_large.render("[ PRESS ENTER FOR NEXT LEVEL ]", True, WHITE)
        surface.blit(nxt, nxt.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 20)))

    def run(self):
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)  # Cap delta time to prevent physics tunneling
            mouse_click, rel_x, rel_y = self.events()
            self.update(dt, mouse_click, rel_x, rel_y)
            self.render()

        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Neural Warfare")
    parser.add_argument("--host", action="store_true", help="Host a game server")
    parser.add_argument("--join", type=str, help="IP to join")
    args = parser.parse_args()

    game = Game()
    if args.host and GameServer is not None:
        game.server = GameServer()
        game.server.start()
        game.is_host = True
    elif args.join and GameClient is not None:
        game.client = GameClient(args.join)
        game.client.connect()
        game.is_client = True
        
    game.run()
