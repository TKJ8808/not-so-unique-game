"""
Neural Warfare AI Brain — FastAPI Server
=========================================
Receives telemetry from the Unreal Engine 5 client, runs the Qwen LLM
commander pipeline every 5 seconds, and sends tactical bot orders back.

Fixed issues:
  1. QwenEngine.submit_request() is now actually called (was missing entirely)
  2. OrderParser result is correctly used as a dataclass, not a dict
  3. Bot orders compute tactical positions (flank/retreat) instead of all-chase
  4. Structured logging to console + logs/server_commander.log
"""

import os
import sys
import json
import math
import time
import asyncio
import logging
import datetime
from collections import deque
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, HTMLResponse
from typing import Dict, Any, Optional, List

# ---------------------------------------------------------------------------
# Path setup — add parent directory so we can import game modules
# ---------------------------------------------------------------------------
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from llm_commander.qwen_engine import QwenEngine
from llm_commander.battlefield_report import BattlefieldReporter
from llm_commander.order_parser import OrderParser, CommanderOrders
from vector_db import AsyncVectorDB
from rag_system.tactical_db import TacticalDB
from rag_system.rag_retriever import RAGRetriever
from rag_system.context_builder import ContextBuilder

# ---------------------------------------------------------------------------
# Logging Setup
# ---------------------------------------------------------------------------
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

logger = logging.getLogger("neural_warfare.server")
logger.setLevel(logging.DEBUG)

# Console handler — colored-ish output with emojis for quick scanning
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_fmt = logging.Formatter("[%(asctime)s] %(message)s", datefmt="%H:%M:%S")
console_handler.setFormatter(console_fmt)

# File handler — verbose, machine-readable
file_handler = logging.FileHandler(
    os.path.join(LOG_DIR, "server_commander.log"),
    mode="a",
    encoding="utf-8",
)
file_handler.setLevel(logging.DEBUG)
file_fmt = logging.Formatter(
    "%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
file_handler.setFormatter(file_fmt)

logger.addHandler(console_handler)
logger.addHandler(file_handler)

# Ring buffer for recent log entries (served via /api/logs)
_recent_logs: deque = deque(maxlen=200)


class _BufferHandler(logging.Handler):
    """Captures log records into a deque for the /api/logs endpoint."""

    def emit(self, record: logging.LogRecord) -> None:
        _recent_logs.append(
            {
                "ts": self.format(record),
                "level": record.levelname,
                "msg": record.getMessage(),
            }
        )


_buf_handler = _BufferHandler()
_buf_handler.setLevel(logging.DEBUG)
_buf_handler.setFormatter(logging.Formatter("%(asctime)s", datefmt="%H:%M:%S"))
logger.addHandler(_buf_handler)

# ---------------------------------------------------------------------------
# Commander System Prompt  (identical to main.py L448-L473)
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# LLM Order Interval
# ---------------------------------------------------------------------------
LLM_ORDER_INTERVAL = 5.0  # seconds — matches main.py

# ---------------------------------------------------------------------------
# Game State
# ---------------------------------------------------------------------------

class GameState:
    """Central state container for all game telemetry and AI subsystems."""

    def __init__(self) -> None:
        # Player telemetry (updated from Unreal Engine)
        self.player_pos = (0.0, 0.0, 0.0)
        self.player_health = 100.0
        self.player_ammo = 100.0
        self.player_is_shooting = False

        # Bot telemetry (keyed by bot_id string)
        self.bots: Dict[str, Dict[str, Any]] = {}

        # Match state
        self.match_phase = "COMBAT"
        self.match_time_remaining = 300.0
        self.score = {"player": 0, "ai": 0}

        # ---------- AI subsystems ----------
        self.llm_engine: Optional[QwenEngine] = None
        self.battlefield_reporter: Optional[BattlefieldReporter] = None
        self.order_parser: Optional[OrderParser] = None
        self.context_builder: Optional[ContextBuilder] = None
        self.rag_retriever: Optional[RAGRetriever] = None

        # Last pipeline outputs (for /api/status)
        self.last_prompt: Optional[str] = None
        self.last_llm_response: Optional[str] = None
        self.last_orders: Optional[CommanderOrders] = None
        self.last_order_time: float = 0.0
        self.orders_sent_count: int = 0

        # Active WebSocket (we only support one UE client for now)
        self.active_ws: Optional[WebSocket] = None

        self._init_ai_subsystems()

    # ---- AI Init ----
    def _init_ai_subsystems(self) -> None:
        # LLM Engine
        try:
            self.llm_engine = QwenEngine()
            self.llm_engine.start_background_loop()
            logger.info("🧠 QwenEngine initialized — background worker started")
            if self.llm_engine.use_fallback:
                logger.warning(
                    "⚠️  QwenEngine is running in FALLBACK mode "
                    "(llama_cpp missing or model not found)"
                )
        except Exception as e:
            logger.error(f"❌ Failed to init QwenEngine: {e}")
            self.llm_engine = None

        # Battlefield Reporter
        try:
            self.battlefield_reporter = BattlefieldReporter()
            logger.info("📡 BattlefieldReporter ready")
        except Exception as e:
            logger.error(f"❌ BattlefieldReporter init failed: {e}")

        # Order Parser
        try:
            self.order_parser = OrderParser()
            logger.info("📋 OrderParser ready")
        except Exception as e:
            logger.error(f"❌ OrderParser init failed: {e}")

        # RAG system
        try:
            vector_db = AsyncVectorDB(storage_path="vector_store.json")
            tactical_db = TacticalDB()
            self.rag_retriever = RAGRetriever(vector_db, tactical_db)
            logger.info(
                f"📚 RAG system ready — TacticalDB loaded "
                f"{len(tactical_db.rules)} rules"
            )
        except Exception as e:
            logger.error(f"❌ RAG init failed: {e}")

        # Context Builder
        try:
            self.context_builder = ContextBuilder()
            logger.info("🏗️  ContextBuilder ready")
        except Exception as e:
            logger.error(f"❌ ContextBuilder init failed: {e}")


game_state = GameState()

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(title="Neural Warfare AI Brain")


# ---------------------------------------------------------------------------
# Helper: compute tactical target position based on action
# ---------------------------------------------------------------------------
def compute_target_position(
    action: str,
    bot_pos: tuple,
    player_pos: tuple,
    bot_id_hash: int = 0,
) -> Dict[str, float]:
    """
    Computes a smart target position based on the action type.
    Since UE5 only reads target_position, we encode the tactical intent
    into the position itself (e.g., flanking offset, retreat vector).
    """
    px, py, pz = player_pos
    bx, by, bz = bot_pos

    action_upper = action.upper() if action else "ATTACK"

    if action_upper in ("ATTACK", "CHASE"):
        # Move toward player
        return {"x": px, "y": py, "z": pz}

    elif action_upper == "FLANK":
        # Compute perpendicular offset to player direction
        dx = px - bx
        dz = pz - bz
        dist = math.hypot(dx, dz) or 1.0
        # Perpendicular direction, alternating side based on bot_id
        sign = 1.0 if (bot_id_hash % 2 == 0) else -1.0
        perp_x = -dz / dist * sign * 15.0  # 15 unit flanking offset
        perp_z = dx / dist * sign * 15.0
        return {"x": px + perp_x, "y": py, "z": pz + perp_z}

    elif action_upper in ("RETREAT", "FLEE", "HIDE"):
        # Move away from player
        dx = bx - px
        dz = bz - pz
        dist = math.hypot(dx, dz) or 1.0
        retreat_dist = 25.0
        return {
            "x": bx + (dx / dist) * retreat_dist,
            "y": by,
            "z": bz + (dz / dist) * retreat_dist,
        }

    elif action_upper == "DEFEND":
        # Hold current position
        return {"x": bx, "y": by, "z": bz}

    elif action_upper in ("HEAL", "COLLECT"):
        # Move slightly away from player to safety
        dx = bx - px
        dz = bz - pz
        dist = math.hypot(dx, dz) or 1.0
        safe_dist = 20.0
        return {
            "x": bx + (dx / dist) * safe_dist,
            "y": by,
            "z": bz + (dz / dist) * safe_dist,
        }

    elif action_upper == "MOVE":
        # If the order has explicit coordinates, those will be used upstream;
        # fallback: move to player
        return {"x": px, "y": py, "z": pz}

    else:
        # Default: approach player
        return {"x": px, "y": py, "z": pz}


# ---------------------------------------------------------------------------
# Helper: build proxy objects for BattlefieldReporter
# ---------------------------------------------------------------------------
class _ProxyBot:
    """Lightweight proxy so BattlefieldReporter.generate_report can use getattr."""

    def __init__(self, data: Dict[str, Any]):
        self.id = data.get("id", "unknown")
        self.health = data.get("health", 100)
        self.hp = self.health
        self.ammo = data.get("ammo", 100)
        self.x = data.get("x", 0)
        self.y = data.get("y", 0)
        self.z = data.get("z", 0)
        self.state = data.get("state", "IDLE")
        self.alive = self.health > 0

    def get_3d_pos(self):
        return [self.x, self.y, self.z]


class _ProxyPlayer:
    def __init__(self, pos: tuple, health: float, ammo: float):
        self.id = 0
        self.health = health
        self.ammo = ammo
        self.threat_level = "unknown"
        self.x, self.y, self.z = pos

    def get_3d_pos(self):
        return [self.x, self.y, self.z]


# ---------------------------------------------------------------------------
# Core LLM pipeline — runs every LLM_ORDER_INTERVAL seconds
# ---------------------------------------------------------------------------
async def run_llm_pipeline() -> None:
    """
    The MISSING piece — this replicates the logic from main.py L400-L508.
    Builds a battlefield report, queries RAG, constructs a prompt,
    submits it to QwenEngine, and dispatches parsed orders to UE5.
    """
    gs = game_state

    if not gs.llm_engine:
        logger.warning("⚠️  LLM pipeline skipped — QwenEngine not available")
        return

    if not gs.bots:
        logger.debug("⏳ LLM pipeline skipped — no bots registered yet")
        return

    # --- Step 1: Build battlefield report ---
    bot_proxies = [_ProxyBot(b) for b in gs.bots.values()]
    player_proxy = _ProxyPlayer(gs.player_pos, gs.player_health, gs.player_ammo)

    report = {}
    if gs.battlefield_reporter:
        try:
            report = gs.battlefield_reporter.generate_report(
                bots=bot_proxies,
                players=[player_proxy],
                arena=None,
                resources=[],
                score=gs.score,
                phase=gs.match_phase,
                time_remaining=gs.match_time_remaining,
            )
            logger.debug(
                f"📡 Battlefield report: {len(bot_proxies)} bots, "
                f"player HP={gs.player_health:.0f} ammo={gs.player_ammo:.0f}"
            )
        except Exception as e:
            logger.error(f"❌ BattlefieldReporter.generate_report failed: {e}")
            report = {"phase": gs.match_phase, "bots": [], "players": []}

    # --- Step 2: RAG retrieval ---
    rag_results: List[Dict[str, Any]] = []
    if gs.rag_retriever:
        try:
            import numpy as np
            # Use a zero vector as placeholder since we don't have PlayerModel
            # on the server. This still triggers TacticalDB rule matching.
            dummy_vector = np.zeros(30, dtype=np.float32)
            game_context = {
                "phase": gs.match_phase,
                "player_health": gs.player_health,
                "player_ammo": gs.player_ammo,
                "bot_count": len(gs.bots),
                "bot_health_avg": (
                    sum(b.get("health", 0) for b in gs.bots.values())
                    / max(len(gs.bots), 1)
                ),
            }
            rag_results = gs.rag_retriever.retrieve(game_context, dummy_vector)
            logger.debug(f"📚 RAG retrieved {len(rag_results)} results")
        except Exception as e:
            logger.error(f"❌ RAG retrieval failed: {e}")

    # --- Step 3: Build prompt ---
    bot_statuses = []
    for b in gs.bots.values():
        bot_statuses.append(
            {
                "bot_id": b.get("id", "?"),
                "hp": b.get("health", 0),
                "ammo": b.get("ammo", 100),
                "position": [b.get("x", 0), b.get("y", 0), b.get("z", 0)],
                "state": b.get("state", "IDLE"),
            }
        )

    prompt = ""
    if gs.context_builder:
        try:
            prompt = gs.context_builder.build_prompt(report, rag_results, bot_statuses)
        except Exception as e:
            logger.error(f"❌ ContextBuilder.build_prompt failed: {e}")
            prompt = json.dumps(report, indent=2)
    else:
        prompt = json.dumps(report, indent=2)

    gs.last_prompt = prompt
    logger.info(
        f"🧠 LLM prompt submitted ({len(prompt)} chars) — "
        f"{len(gs.bots)} bots, phase: {gs.match_phase}"
    )
    logger.debug(f"PROMPT>>>\n{prompt[:500]}{'...' if len(prompt) > 500 else ''}")

    # --- Step 4: Submit to QwenEngine ---
    try:
        gs.llm_engine.submit_request(
            system_prompt=COMMANDER_SYSTEM_PROMPT,
            user_message=prompt,
            max_tokens=512,
            temperature=0.3,
        )
    except Exception as e:
        logger.error(f"❌ QwenEngine.submit_request failed: {e}")


async def poll_and_dispatch_orders() -> None:
    """
    Non-blocking poll for QwenEngine responses and dispatch to UE5.
    Called frequently (on every telemetry tick).
    """
    gs = game_state

    if not gs.llm_engine:
        return

    resp = gs.llm_engine.get_latest_response()
    if not resp:
        return

    gs.last_llm_response = resp
    logger.info(f"🤖 Qwen response received ({len(resp)} chars)")
    logger.debug(f"RESPONSE>>>\n{resp[:500]}{'...' if len(resp) > 500 else ''}")

    # --- Parse orders ---
    if not gs.order_parser:
        logger.error("❌ OrderParser not available — cannot parse response")
        return

    try:
        orders: CommanderOrders = gs.order_parser.parse(resp)
    except Exception as e:
        logger.error(f"❌ OrderParser.parse() failed: {e}")
        return

    gs.last_orders = orders
    gs.last_order_time = time.time()

    # Log parsed orders summary
    order_summary_parts = []
    for bo in orders.bot_orders:
        bid = bo.get("bot_id", "?")
        act = bo.get("action", "?")
        order_summary_parts.append(f"Bot{bid}→{act}")
    order_summary = " | ".join(order_summary_parts) if order_summary_parts else "(none)"
    logger.info(f"📋 Parsed orders: {order_summary}")

    if orders.commander_broadcast:
        logger.info(f"📢 CMD: \"{orders.commander_broadcast}\"")

    # --- Dispatch to UE5 client ---
    ws = gs.active_ws
    if not ws:
        logger.warning("⚠️  No active WebSocket — cannot send orders to UE5")
        return

    try:
        # Send commander broadcast as ai_persona message
        if orders.commander_broadcast:
            await ws.send_text(
                json.dumps(
                    {
                        "type": "ai_persona",
                        "text": f"> COMMANDER: {orders.commander_broadcast}",
                        "color": [255, 100, 50],
                    }
                )
            )
            logger.debug(f"📤 Sent ai_persona broadcast")

        # Send individual bot orders
        for bot_order in orders.bot_orders:
            bot_id = bot_order.get("bot_id")
            action = bot_order.get("action", "ATTACK")
            target = bot_order.get("target")

            # Determine bot_id as string key matching our bots dict
            bot_id_str = str(bot_id)

            # Get bot's current position for tactical offset calculations
            bot_data = gs.bots.get(bot_id_str, {})
            bot_pos = (
                bot_data.get("x", 0),
                bot_data.get("y", 0),
                bot_data.get("z", 0),
            )

            # Check if target is explicit coordinates
            if isinstance(target, list) and len(target) >= 3:
                target_pos = {"x": target[0], "y": target[1], "z": target[2]}
            else:
                # Compute tactical position based on action type
                target_pos = compute_target_position(
                    action=action,
                    bot_pos=bot_pos,
                    player_pos=gs.player_pos,
                    bot_id_hash=hash(bot_id_str),
                )

            order_msg = {
                "type": "bot_order",
                "bot_id": bot_id_str,
                "action": action,  # Extra field — UE5 can optionally use this
                "target": str(target) if target else "player",
                "target_position": target_pos,
            }
            await ws.send_text(json.dumps(order_msg))
            gs.orders_sent_count += 1

            logger.info(
                f"📤 Bot {bot_id_str}: {action} → "
                f"({target_pos['x']:.1f}, {target_pos['y']:.1f}, {target_pos['z']:.1f})"
            )

    except Exception as e:
        logger.error(f"❌ Error dispatching orders to UE5: {e}")


# ---------------------------------------------------------------------------
# Background LLM inference loop
# ---------------------------------------------------------------------------
async def llm_inference_loop() -> None:
    """
    Runs forever in the background — submits an LLM request every
    LLM_ORDER_INTERVAL seconds when a client is connected and bots exist.
    """
    logger.info(
        f"⏱️  LLM inference loop started — "
        f"submitting every {LLM_ORDER_INTERVAL}s"
    )
    while True:
        try:
            await asyncio.sleep(LLM_ORDER_INTERVAL)

            if game_state.active_ws and game_state.bots:
                await run_llm_pipeline()
            else:
                if not game_state.active_ws:
                    logger.debug("⏳ LLM loop idle — no UE5 client connected")
                elif not game_state.bots:
                    logger.debug("⏳ LLM loop idle — no bots registered")

        except asyncio.CancelledError:
            logger.info("⏱️  LLM inference loop stopped")
            break
        except Exception as e:
            logger.error(f"❌ LLM inference loop error: {e}")
            import traceback
            traceback.print_exc()


@app.on_event("startup")
async def startup_event() -> None:
    """Start the background LLM inference loop when the server boots."""
    asyncio.create_task(llm_inference_loop())
    logger.info("=" * 60)
    logger.info("🚀 Neural Warfare AI Brain — Server Started")
    logger.info(f"📁 Logs: {os.path.join(LOG_DIR, 'server_commander.log')}")
    logger.info("=" * 60)


# ---------------------------------------------------------------------------
# WebSocket endpoint — communication with Unreal Engine 5
# ---------------------------------------------------------------------------
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    game_state.active_ws = websocket

    logger.info("🟢 Unreal Engine Client Connected!")
    logger.info(
        f"   AI subsystems: LLM={'✅' if game_state.llm_engine else '❌'} "
        f"RAG={'✅' if game_state.rag_retriever else '❌'} "
        f"Reporter={'✅' if game_state.battlefield_reporter else '❌'} "
        f"Parser={'✅' if game_state.order_parser else '❌'}"
    )

    try:
        while True:
            data = await websocket.receive_text()
            try:
                payload = json.loads(data)
            except json.JSONDecodeError as e:
                logger.warning(f"⚠️  Invalid JSON from client: {e}")
                continue

            msg_type = payload.get("type")

            # ---- Player Telemetry ----
            if msg_type == "telemetry":
                p_data = payload.get("player", {})
                game_state.player_pos = (
                    p_data.get("x", 0.0),
                    p_data.get("y", 0.0),
                    p_data.get("z", 0.0),
                )
                game_state.player_health = p_data.get("health", 100.0)
                game_state.player_ammo = p_data.get("ammo", 100.0)
                game_state.player_is_shooting = p_data.get("is_shooting", False)

                logger.debug(
                    f"📡 Telemetry: Player("
                    f"{game_state.player_pos[0]:.1f}, "
                    f"{game_state.player_pos[1]:.1f}, "
                    f"{game_state.player_pos[2]:.1f}) "
                    f"HP:{game_state.player_health:.0f} "
                    f"Ammo:{game_state.player_ammo:.0f} "
                    f"Shooting:{game_state.player_is_shooting} | "
                    f"{len(game_state.bots)} bots tracked"
                )

                # Poll for LLM responses on each telemetry tick
                await poll_and_dispatch_orders()

            # ---- Bot State Updates ----
            elif msg_type == "bot_state":
                b_data = payload.get("bot", {})
                b_id = b_data.get("id")
                if b_id:
                    game_state.bots[str(b_id)] = b_data
                    logger.debug(
                        f"🤖 Bot {b_id}: "
                        f"({b_data.get('x', 0):.1f}, "
                        f"{b_data.get('y', 0):.1f}, "
                        f"{b_data.get('z', 0):.1f}) "
                        f"HP:{b_data.get('health', '?')} "
                        f"State:{b_data.get('state', '?')}"
                    )

            # ---- Match Control ----
            elif msg_type == "match_state":
                game_state.match_phase = payload.get("phase", "COMBAT")
                game_state.match_time_remaining = payload.get(
                    "time_remaining", 300.0
                )
                game_state.score = payload.get(
                    "score", {"player": 0, "ai": 0}
                )
                logger.info(
                    f"🎮 Match state: phase={game_state.match_phase} "
                    f"time={game_state.match_time_remaining:.0f}s "
                    f"score={game_state.score}"
                )

            else:
                logger.debug(f"❓ Unknown message type: {msg_type}")

    except WebSocketDisconnect:
        game_state.active_ws = None
        logger.info("🔴 Unreal Engine Client Disconnected.")
    except Exception as e:
        game_state.active_ws = None
        logger.error(f"❌ WebSocket error: {e}")
        import traceback
        traceback.print_exc()


# ---------------------------------------------------------------------------
# REST API — Debug & Monitoring Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/match/start")
async def start_match() -> JSONResponse:
    """Initialize a new match — reset state."""
    game_state.bots.clear()
    game_state.last_prompt = None
    game_state.last_llm_response = None
    game_state.last_orders = None
    game_state.orders_sent_count = 0
    game_state.match_phase = "COMBAT"
    game_state.match_time_remaining = 300.0
    game_state.score = {"player": 0, "ai": 0}
    logger.info("🏁 New match started — state reset")
    return JSONResponse({"status": "started"})


@app.get("/api/status")
async def get_status() -> JSONResponse:
    """Returns current game state and last LLM pipeline outputs for debugging."""
    last_orders_dict = None
    if game_state.last_orders:
        last_orders_dict = {
            "bot_orders": game_state.last_orders.bot_orders,
            "commander_broadcast": game_state.last_orders.commander_broadcast,
        }

    return JSONResponse(
        {
            "server_time": datetime.datetime.now().isoformat(),
            "ue5_client_connected": game_state.active_ws is not None,
            "ai_subsystems": {
                "llm_engine": game_state.llm_engine is not None,
                "llm_fallback_mode": (
                    game_state.llm_engine.use_fallback
                    if game_state.llm_engine
                    else None
                ),
                "battlefield_reporter": game_state.battlefield_reporter is not None,
                "order_parser": game_state.order_parser is not None,
                "rag_retriever": game_state.rag_retriever is not None,
                "context_builder": game_state.context_builder is not None,
            },
            "game_state": {
                "player_pos": list(game_state.player_pos),
                "player_health": game_state.player_health,
                "player_ammo": game_state.player_ammo,
                "bots_tracked": len(game_state.bots),
                "bot_ids": list(game_state.bots.keys()),
                "match_phase": game_state.match_phase,
                "score": game_state.score,
            },
            "llm_pipeline": {
                "last_prompt_length": (
                    len(game_state.last_prompt) if game_state.last_prompt else 0
                ),
                "last_response_preview": (
                    game_state.last_llm_response[:200]
                    if game_state.last_llm_response
                    else None
                ),
                "last_orders": last_orders_dict,
                "last_order_time": (
                    datetime.datetime.fromtimestamp(
                        game_state.last_order_time
                    ).isoformat()
                    if game_state.last_order_time
                    else None
                ),
                "total_orders_sent": game_state.orders_sent_count,
            },
        }
    )


@app.get("/api/logs")
async def get_logs() -> JSONResponse:
    """Returns recent log entries for browser-based monitoring."""
    return JSONResponse({"logs": list(_recent_logs)})


@app.get("/")
async def dashboard() -> HTMLResponse:
    """Simple monitoring dashboard."""
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Neural Warfare AI Brain</title>
        <style>
            body { background: #1a1a2e; color: #e0e0e0; font-family: 'Consolas', monospace; padding: 20px; }
            h1 { color: #ff6b35; }
            .section { background: #16213e; border: 1px solid #0f3460; border-radius: 8px; padding: 15px; margin: 10px 0; }
            .status { color: #00ff88; }
            .error { color: #ff4444; }
            .warn { color: #ffaa00; }
            pre { background: #0a0a1a; padding: 10px; border-radius: 4px; overflow-x: auto; max-height: 400px; overflow-y: auto; }
            button { background: #ff6b35; border: none; color: white; padding: 8px 16px; border-radius: 4px; cursor: pointer; margin: 5px; }
            button:hover { background: #ff8555; }
            #logs { white-space: pre-wrap; font-size: 12px; }
        </style>
    </head>
    <body>
        <h1>🧠 Neural Warfare AI Brain</h1>
        <div class="section">
            <h3>Server Status</h3>
            <pre id="status">Loading...</pre>
            <button onclick="refreshStatus()">Refresh Status</button>
            <button onclick="refreshLogs()">Refresh Logs</button>
        </div>
        <div class="section">
            <h3>Recent Logs</h3>
            <pre id="logs">Loading...</pre>
        </div>
        <script>
            async function refreshStatus() {
                const resp = await fetch('/api/status');
                const data = await resp.json();
                document.getElementById('status').textContent = JSON.stringify(data, null, 2);
            }
            async function refreshLogs() {
                const resp = await fetch('/api/logs');
                const data = await resp.json();
                const logText = data.logs.map(l => `[${l.ts}] ${l.level}: ${l.msg}`).join('\\n');
                document.getElementById('logs').textContent = logText;
            }
            refreshStatus();
            refreshLogs();
            setInterval(refreshStatus, 5000);
            setInterval(refreshLogs, 3000);
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html)
