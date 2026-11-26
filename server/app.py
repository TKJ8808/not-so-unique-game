# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-76d97b2c36870b711f20
"""Adaptive Arena brain server v2 (FastAPI).

    uvicorn server.app:app --host 127.0.0.1 --port 8000

Public (safe to expose through a tunnel; route only /v1/*):
    POST /v1/consent        anon_id + consent_version -> HMAC session token
    POST /v1/data/delete    token -> delete this player's stored data
    GET  /v1/health
    WS   /v1/ws             protocol v1 (docs/protocol_v1.md); hello.llm carries the player's own model key
Local only (direct loopback, no proxy headers):
    GET  /admin             dashboard (asks for the admin key)
    GET  /admin/status, /admin/logs; POST /admin/policy/{freeze,unfreeze,rollback}   (X-Admin-Key)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from brain.coords import WorldFrame
from brain.protocol import Hello, parse_client_message
from server.config import load_settings
from server.policy_store import PolicyStore
from server.security import Secrets, TokenBucket, WindowLimiter, client_ip, is_direct_local, valid_anon_id
from server.session import Hub, MatchSession
from server.storage import Storage

log = logging.getLogger("brain.server")


class ConsentIn(BaseModel):
    anon_id: str = Field(..., max_length=64)
    consent_version: str = Field(..., max_length=40)


class TokenIn(BaseModel):
    token: str = Field(..., max_length=200)


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"t": round(record.created, 3), "level": record.levelname, "logger": record.name,
                           "msg": record.getMessage()})


def _setup_logging(log_dir: str) -> str:
    """One rotating JSON-lines file per data directory (10 MB x 5). Re-pointed when another app
    instance uses a different data dir (tests), so test logs never land in the real log."""
    os.makedirs(log_dir, exist_ok=True)
    path = os.path.join(log_dir, "server.jsonl")
    root = logging.getLogger("brain")
    for h in [h for h in root.handlers if isinstance(h, RotatingFileHandler)]:
        if os.path.abspath(h.baseFilename) != os.path.abspath(path):
            root.removeHandler(h)
            h.close()
    if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        h = RotatingFileHandler(path, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
        h.setFormatter(JsonFormatter())
        root.addHandler(h)
    if not any(type(h) is logging.StreamHandler for h in root.handlers):
        c = logging.StreamHandler()
        c.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        root.addHandler(c)
    root.setLevel(logging.INFO)
    return path


def build_hub(settings, engine=None) -> Hub:
    storage = Storage(settings.db_path)
    secrets = Secrets(settings.data_dir)
    store = PolicyStore(settings.policy_dir, settings.bootstrap_policy, keep=settings.keep_snapshots,
                        cap_per_day=settings.influence_cap_per_day, max_share=settings.influence_max_share)
    rules = []
    try:
        from rag_system.tactical_db import TacticalDB
        rules = TacticalDB(os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                        "rag_system", "tactical_playbook.json")).rules
    except Exception:
        log.exception("could not load the tactical playbook")
    hub = Hub(settings, storage, secrets, store, None, rules)
    if engine is None and settings.llm_enabled:
        try:
            from brain.llm.providers import make_engine
            # no api_key: the server's own model must run without one (players bring cloud keys)
            engine = make_engine(settings.llm_provider, preset=settings.llm_preset, base_url=settings.llm_base_url,
                                 model=settings.llm_model, model_path=settings.llm_model_path,
                                 timeout_s=settings.llm_timeout_s, temperature=settings.llm_temperature,
                                 structured=settings.llm_structured)
        except Exception as exc:
            log.error("server LLM disabled: %s", exc)
            engine = None
    if engine is not None or settings.llm_player_keys:
        from brain.llm.scheduler import LLMScheduler
        info = getattr(engine, "info", lambda: {})() if engine is not None else {}
        local_only = engine is not None and info.get("provider") in ("local", "stub", None)
        workers = settings.llm_workers or (8 if settings.llm_player_keys else (1 if local_only else 4))
        hub.scheduler = LLMScheduler(engine, hub.deliver_llm, max_active=settings.llm_max_active,
                                     max_age_s=settings.llm_max_age_s, workers=workers)
        log.info("LLM commander: server model %s; players' own keys %s", info or "none",
                 "accepted" if settings.llm_player_keys else "off")
        if info.get("third_party"):
            log.warning("LLM provider %s is a third-party service: game state of LLM-enabled matches is sent "
                        "to it. Web (consented) players are excluded unless llm_allow_third_party_for_web is "
                        "set and the consent text says so.", info.get("host"))
    return hub


def create_app(settings=None, engine=None) -> FastAPI:
    settings = settings or load_settings()
    log_path = _setup_logging(settings.log_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        hub = build_hub(settings, engine)
        hub.loop = asyncio.get_running_loop()
        app.state.hub = hub
        app.state.log_path = log_path
        app.state.consent_limiter = WindowLimiter(settings.consent_per_ip_per_hour, 3600.0)
        log.info("brain server started; policy %s", hub.policy_store.info())
        yield
        for s in list(hub.sessions.values()):
            s.close("abort")
        if hub.scheduler:
            hub.scheduler.close()
        try:
            from brain.llm.engine import close_managed_engines
            close_managed_engines()
        except Exception:  # noqa: BLE001
            pass
        hub.storage.close()

    app = FastAPI(title="Adaptive Arena Brain", version="2.0", lifespan=lifespan, docs_url=None, redoc_url=None)
    from server.local_api import router as local_router
    from server.local_fighters import fighter_ws
    from server.story_routes import router as story_router
    app.include_router(local_router)             # /local/*: the Godot game on this PC (loopback + key only)
    app.include_router(story_router)             # /story/*: Elder Mind Architect campaign endpoints
    app.add_api_websocket_route("/local/fighter", fighter_ws)

    # CORS for the browser build: only the public HTTP endpoints, only for allowed origins, no
    # credentials. WebSockets are not covered by CORS; /v1/ws checks the Origin itself.
    cors_paths = {"/v1/consent", "/v1/data/delete", "/v1/health"}

    @app.middleware("http")
    async def cors(request: Request, call_next):
        origin = request.headers.get("origin")
        allowed = origin is not None and origin in settings.allowed_origins and request.url.path in cors_paths
        if request.method == "OPTIONS" and request.url.path in cors_paths:
            if not allowed:
                return JSONResponse({"detail": "origin not allowed"}, status_code=403)
            return Response(status_code=204, headers={
                "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600", "Vary": "Origin"})
        response = await call_next(request)
        if allowed:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        return response

    # ------------------------------------------------------------ public HTTP
    @app.get("/v1/health")
    async def health():
        from brain.provenance import AUTHOR, FINGERPRINT
        return {"ok": True, "protocol": 1, "author": AUTHOR, "fingerprint": FINGERPRINT}

    @app.post("/v1/consent")
    async def consent(body: ConsentIn, request: Request):
        hub: Hub = request.app.state.hub
        ip = client_ip(request.client, request.headers)
        if not request.app.state.consent_limiter.allow(ip):
            raise HTTPException(429, "too many sessions from this address")
        if not valid_anon_id(body.anon_id):
            raise HTTPException(400, "anon_id must be a random UUID4")
        if body.consent_version != settings.consent_version:
            raise HTTPException(409, f"consent version must be {settings.consent_version}")
        hub.storage.add_player(body.anon_id, body.consent_version)
        token = hub.secrets.issue_token(body.anon_id)
        hub.storage.add_session(hub.secrets.hash_token(token), body.anon_id, hub.secrets.hash_ip(ip))
        return {"token": token, "expires_in_s": 30 * 24 * 3600}

    @app.post("/v1/data/delete")
    async def delete_data(body: TokenIn, request: Request):
        hub: Hub = request.app.state.hub
        anon = hub.secrets.verify_token(body.token)
        if anon is None:
            raise HTTPException(401, "invalid token")
        hub.session_states.pop(anon, None)
        counts = hub.storage.delete_player(anon)
        log.info("deleted data for one player: %s", counts)
        return {"deleted": counts, "note": "policy updates already applied cannot be separated from the model"}

    # ------------------------------------------------------------ websocket v1
    async def _run_ws(ws: WebSocket, session: MatchSession):
        hub: Hub = ws.app.state.hub
        outbox: asyncio.Queue = asyncio.Queue(maxsize=1000)
        loop = asyncio.get_running_loop()

        def push(msgs):
            for m in msgs:
                loop.call_soon_threadsafe(_safe_put, outbox, m)
        session.push = push

        async def sender():
            while True:
                m = await outbox.get()
                if m is None:
                    return
                await ws.send_text(json.dumps(m))

        send_task = asyncio.create_task(sender())
        rate = {"web": settings.msg_rate_per_s, "desktop": settings.msg_rate_per_s,
                "sim": settings.sim_msg_rate_per_s}.get(session.role, settings.msg_rate_per_s)
        bucket = TokenBucket(rate, max(settings.msg_burst, rate * 2))
        invalid = 0
        try:
            while True:
                text = await ws.receive_text()
                if len(text) > settings.max_message_bytes:
                    hub.counters["rejected_size"] += 1
                    await outbox.put({"type": "error", "code": "too_large", "message": "message exceeds 64 KB"})
                    invalid += 1
                elif not bucket.allow():
                    hub.counters["rejected_rate"] += 1
                    await outbox.put({"type": "error", "code": "rate_limited", "message": "slow down"})
                    invalid += 1
                else:
                    try:
                        out = session.handle(parse_client_message(json.loads(text)))
                        for m in out:
                            await outbox.put(m)
                    except (ValueError, TypeError) as exc:
                        hub.counters["invalid_messages"] += 1
                        invalid += 1
                        await outbox.put({"type": "error", "code": "invalid", "message": str(exc)[:200]})
                if invalid > 50:
                    await ws.close(code=1008)
                    break
        except WebSocketDisconnect:
            pass
        finally:
            session.push = None
            await outbox.put(None)
            try:
                await asyncio.wait_for(send_task, timeout=2.0)
            except (asyncio.TimeoutError, Exception):
                send_task.cancel()
            if session.brain is not None:
                hub.suspended[session.session_id] = (session, time.monotonic())
            else:
                session.close("abort")
            _reap_suspended(hub)

    @app.websocket("/v1/ws")
    async def ws_v1(ws: WebSocket):
        hub: Hub = ws.app.state.hub
        await ws.accept()
        hub.counters["connections"] += 1
        try:
            text = await asyncio.wait_for(ws.receive_text(), timeout=settings.hello_timeout_s)
            if len(text) > settings.max_message_bytes:
                raise ValueError("too large")
            hello = Hello.model_validate(json.loads(text))
        except (asyncio.TimeoutError, ValueError, TypeError, WebSocketDisconnect):
            hub.counters["rejected_auth"] += 1
            await _reject(ws, "hello_required", "first message must be a valid hello")
            return
        anon = None
        if hello.role == "web":
            origin = ws.headers.get("origin")
            if origin is not None and origin not in settings.allowed_origins:
                hub.counters["rejected_auth"] += 1
                await _reject(ws, "origin", "origin not allowed")
                return
            anon = hub.secrets.verify_token(hello.token)
            if anon is None or not hub.storage.player_exists(anon):
                hub.counters["rejected_auth"] += 1
                await _reject(ws, "auth", "valid consent token required")
                return
        elif not hub.secrets.check_api_key(hello.api_key):
            hub.counters["rejected_auth"] += 1
            await _reject(ws, "auth", "valid api_key required")
            return
        if hello.local_profile_id:
            if hello.role != "desktop" or not is_direct_local(ws.client, ws.headers) \
                    or not hub.secrets.check_admin_key(hello.local_profile_key):
                hub.counters["rejected_auth"] += 1
                await _reject(ws, "auth", "local AI profiles require a direct local connection and local key")
                return
            player_engine, llm_error = _local_profile_engine(hello.local_profile_id)
        else:
            player_engine, llm_error = _player_engine(hello, settings)
        session = None
        if hello.resume_session and hello.resume_session in hub.suspended:
            cand, _t = hub.suspended[hello.resume_session]
            if cand.anon_id == anon and cand.role == hello.role:
                session = hub.suspended.pop(hello.resume_session)[0]
                if player_engine is not None:
                    session.drop_engine()
                    session.engine = player_engine
        if session is None:
            try:
                frame = WorldFrame(hello.world.units_per_meter, hello.world.up_axis)
            except ValueError as exc:
                if player_engine is not None:
                    getattr(player_engine, "_client", None) and player_engine._client.close()
                await _reject(ws, "world", str(exc))
                return
            session = MatchSession(hub, hello.role, frame, anon, hello.client_version, engine=player_engine)
        sch = hub.scheduler
        welcome = {"type": "welcome", "session_id": session.session_id, "protocol": 1,
                   "policy_version": hub.policy_store.policy.version, "resumed": session.brain is not None,
                   "llm": bool(sch and (session.engine is not None or sch.engine is not None)),
                   "llm_source": ("local_profile" if hello.local_profile_id and session.engine is not None
                                  else "player_key" if session.engine is not None
                                  else "server" if sch and sch.engine is not None else None)}
        if llm_error:
            welcome["llm_error"] = llm_error
        await ws.send_text(json.dumps(welcome))
        await _run_ws(ws, session)

    # ------------------------------------------------------------ admin
    def admin_guard(request: Request):
        if not is_direct_local(request.client, request.headers):
            raise HTTPException(404)
        if not request.app.state.hub.secrets.check_admin_key(request.headers.get("x-admin-key")):
            raise HTTPException(401, "X-Admin-Key required (see data/admin.key)")

    @app.get("/admin/status", dependencies=[Depends(admin_guard)])
    async def admin_status(request: Request):
        hub: Hub = request.app.state.hub
        return JSONResponse({
            "uptime_s": round(time.time() - hub.started),
            "policy": hub.policy_store.info(),
            "active_matches": hub.active_matches(),
            "suspended_sessions": len(hub.suspended),
            "counters": hub.counters,
            "storage": hub.storage.stats(),
            "llm": hub.scheduler.metrics() if hub.scheduler else None,
        })

    @app.post("/admin/policy/{action}", dependencies=[Depends(admin_guard)])
    async def admin_policy(action: str, request: Request):
        store: PolicyStore = request.app.state.hub.policy_store
        if action == "freeze":
            store.set_frozen(True)
        elif action == "unfreeze":
            store.set_frozen(False)
        elif action == "rollback":
            try:
                store.rollback()
            except ValueError as exc:
                raise HTTPException(409, str(exc))
        else:
            raise HTTPException(404)
        log.info("admin policy action: %s", action)
        return store.info()

    @app.get("/admin/logs", dependencies=[Depends(admin_guard)])
    async def admin_logs(request: Request, n: int = 200):
        path = request.app.state.log_path
        if not os.path.exists(path):
            return {"lines": []}
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()[-max(1, min(n, 2000)):]
        return {"lines": [ln.rstrip("\n") for ln in lines]}

    @app.get("/admin", response_class=HTMLResponse)
    async def admin_page(request: Request):
        if not is_direct_local(request.client, request.headers):
            raise HTTPException(404)
        return HTMLResponse(DASHBOARD_HTML)

    return app


def _player_engine(hello: Hello, settings):
    """(engine, error) for the player's own model in hello.llm. Only fixed cloud presets are
    accepted, so the server never connects to an address a player chose. The key stays in the
    engine's request headers in memory; it is never stored or logged."""
    choice = hello.llm
    if choice is None:
        return None, None
    if not settings.llm_player_keys:
        return None, "this server does not accept players' API keys"
    from brain.llm.providers import CLOUD_PRESETS, make_engine
    if choice.preset not in CLOUD_PRESETS:
        return None, f"unknown provider; use one of: {', '.join(sorted(CLOUD_PRESETS))}"
    try:
        return make_engine(choice.preset, preset=choice.preset, model=choice.model, api_key=choice.api_key,
                           timeout_s=settings.llm_timeout_s, temperature=settings.llm_temperature,
                           structured=settings.llm_structured), None
    except Exception as exc:  # noqa: BLE001 - messages from make_engine never contain the key
        return None, str(exc)[:200]


def _local_profile_engine(profile_id: str):
    """Resolve a saved AI profile on the local server; credentials never cross the WebSocket."""
    try:
        from client import ai_profiles as aip

        profile = next((p for p in aip.discover() if p.id == profile_id), None)
        if profile is None or profile.kind == "none":
            return None, "selected local AI profile is unavailable"
        return aip.engine_for(profile), None
    except Exception as exc:  # noqa: BLE001 - surfaced in the welcome status without exposing secrets
        log.warning("Local Commander profile %s unavailable (%s)", profile_id, type(exc).__name__)
        return None, f"selected local AI profile unavailable ({type(exc).__name__})"


def _safe_put(q: asyncio.Queue, m) -> None:
    try:
        q.put_nowait(m)
    except asyncio.QueueFull:
        pass


async def _reject(ws: WebSocket, code: str, message: str) -> None:
    try:
        await ws.send_text(json.dumps({"type": "error", "code": code, "message": message}))
        await ws.close(code=1008)
    except Exception:
        pass


def _reap_suspended(hub: Hub) -> None:
    now = time.monotonic()
    for sid, (sess, t) in list(hub.suspended.items()):
        if now - t > hub.settings.resume_grace_s:
            hub.suspended.pop(sid, None)
            sess.close("abort")


DASHBOARD_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Brain dashboard</title>
<style>body{font-family:Consolas,monospace;background:#0b0b18;color:#cfe;margin:20px}h1{color:#0ff}
table{border-collapse:collapse}td,th{border:1px solid #335;padding:3px 8px}button{margin-right:6px}
pre{background:#11112a;padding:8px;max-height:300px;overflow:auto}</style></head><body>
<h1>Adaptive Arena brain</h1>
<p>Admin key (from data/admin.key): <input id="k" type="password" size="50"> <button onclick="save()">Use</button></p>
<p><button onclick="act('freeze')">Freeze learning</button><button onclick="act('unfreeze')">Unfreeze</button>
<button onclick="act('rollback')">Roll back one version</button></p>
<div id="out">Enter the key.</div><h3>Recent log</h3><pre id="logs"></pre>
<script>
let key=sessionStorage.getItem('k')||'';document.getElementById('k').value=key;
function save(){key=document.getElementById('k').value;sessionStorage.setItem('k',key);refresh();}
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
async function act(a){await fetch('/admin/policy/'+a,{method:'POST',headers:{'X-Admin-Key':key}});refresh();}
async function refresh(){if(!key)return;const r=await fetch('/admin/status',{headers:{'X-Admin-Key':key}});
if(!r.ok){document.getElementById('out').textContent='Unauthorized';return;}const s=await r.json();
const st=s.storage,p=s.policy,l=s.llm||{};let h='<table>';
const rows=[['policy version',p.version],['frozen',p.frozen],['updates',p.n_updates],['active matches',s.active_matches],
['players',st.players],['matches (24h)',st.matches_last_24h],['windows',st.windows],['used for update',st.windows_used_for_update],
['implausible windows',st.windows_implausible],['recent mean reward',st.recent_mean_reward],['recent band attainment',st.recent_band_attainment],
['recent LLM share',st.recent_llm_share],['LLM p50 / p95 (s)',l.p50_s+' / '+l.p95_s],['LLM valid / fallback',l.valid_rate+' / '+l.fallback_rate]];
for(const [k,v] of rows)h+='<tr><td>'+esc(k)+'</td><td>'+esc(v)+'</td></tr>';h+='</table><h3>Plans by archetype</h3><table>';
for(const r of st.plans_by_archetype)h+='<tr><td>'+esc(r.archetype)+'</td><td>'+esc(r.plan)+'</td><td>'+r.n+'</td></tr>';
h+='</table><h3>Matches per day</h3><table>';for(const r of st.matches_per_day)h+='<tr><td>'+esc(r.day)+'</td><td>'+r.n+'</td></tr>';
document.getElementById('out').innerHTML=h+'</table>';
const lg=await fetch('/admin/logs?n=40',{headers:{'X-Admin-Key':key}});if(lg.ok){const j=await lg.json();
document.getElementById('logs').textContent=j.lines.join('\\n');}}
setInterval(refresh,5000);refresh();
</script></body></html>"""


app = create_app()
