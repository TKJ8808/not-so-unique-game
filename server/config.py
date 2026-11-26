# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7554dae10c80c4eeb355
"""Server configuration. Paths live under BRAIN_DATA_DIR (default: <repo>/data).

data/server_config.json (optional) overrides any field of Settings, e.g.
    {"allowed_origins": ["https://yourname.github.io"], "llm_enabled": true}
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Settings:
    data_dir: str = os.path.join(ROOT, "data")
    # Local test pages: pygbag's test page on 8666 must be opened as 127.0.0.1 (see docs/deployment.md)
    allowed_origins: list = field(default_factory=lambda: ["http://localhost:8000", "http://127.0.0.1:8000",
                                                            "http://localhost:8666", "http://127.0.0.1:8666"])
    max_message_bytes: int = 64 * 1024
    msg_rate_per_s: float = 20.0            # web clients (10 Hz state + events)
    msg_burst: float = 40.0
    sim_msg_rate_per_s: float = 5000.0      # headless mock clients run faster than real time
    consent_per_ip_per_hour: int = 10
    max_matches: int = 20
    hello_timeout_s: float = 5.0
    bot_prune_s: float = 5.0
    resume_grace_s: float = 30.0
    order_resend_s: float = 6.0
    order_move_threshold_m: float = 1.5
    window_s: float = 20.0
    # Players' own cloud keys (hello.llm): each player's bots are commanded by the model they chose,
    # billed to their key. The key lives in memory for the session only. See docs/llm_providers.md.
    llm_player_keys: bool = True
    # The server's own model for players without a key. No API keys here: only models that run
    # without one (see docs/llm_providers.md):
    #   "local"  - a GGUF file through llama.cpp (llm_model_path, default models/qwen2.5-1.5b...)
    #   a local server preset: ollama, lmstudio, llamacpp, vllm (or "openai" + llm_base_url on this machine)
    llm_enabled: bool = False
    llm_provider: str = "local"
    llm_preset: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_model_path: str | None = None
    llm_timeout_s: float = 6.0
    llm_temperature: float = 0.2
    llm_structured: str = "auto"            # auto | json_schema_strict | json_schema | json_object | none
    llm_workers: int = 0                    # 0 = 1 for a local model alone, 8 when players bring keys
    # Matches from consented web players never go to a third-party API through the server's model
    # unless this is set (and the consent text says so). A player's own key is their choice.
    llm_allow_third_party_for_web: bool = False
    llm_max_active: int = 4                 # matches sharing the server's model at once
    llm_cadence_s: float = 8.0
    llm_max_age_s: float = 8.0
    influence_cap_per_day: int = 240        # max policy updates per anonymous player per 24 h
    influence_max_share: float = 0.25       # once >200 updates/day overall
    bootstrap_policy: str = os.path.join(ROOT, "data", "policies", "policy_v001")
    keep_snapshots: int = 20
    consent_version: str = "2026-10-v1"

    @property
    def db_path(self) -> str:
        return os.path.join(self.data_dir, "brain.db")

    @property
    def policy_dir(self) -> str:
        return os.path.join(self.data_dir, "policies", "live")

    @property
    def log_dir(self) -> str:
        return os.path.join(self.data_dir, "logs")


def load_settings(data_dir: str | None = None, **overrides) -> Settings:
    s = Settings()
    if data_dir or os.environ.get("BRAIN_DATA_DIR"):
        s.data_dir = data_dir or os.environ["BRAIN_DATA_DIR"]
    cfg_path = os.path.join(s.data_dir, "server_config.json")
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        names = {f.name for f in fields(Settings)}
        for k, v in data.items():
            if k in names and k != "data_dir":
                setattr(s, k, v)
    for k, v in overrides.items():
        setattr(s, k, v)
    os.makedirs(s.data_dir, exist_ok=True)
    return s
