# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-4627279fbad9cd653a80
"""Protocol v1 message models (pydantic). See docs/protocol_v1.md.

All positions on the wire are in the client's own frame (declared in hello).
Times are seconds since match start (client clock); the server only uses them
relative to each other within a match.
"""
from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

PROTOCOL_VERSION = 1
MAX_ROSTER = 16
MAX_EVENTS_PER_BATCH = 400
MAX_COVER_POINTS = 4000

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]
KeyCat = Literal["MOVE_F", "MOVE_B", "MOVE_L", "MOVE_R", "JUMP", "DASH", "FIRE", "WEAPON", "USE",
                 "RELOAD", "OTHER"]


class _Msg(BaseModel):
    model_config = ConfigDict(extra="ignore", str_max_length=200)


class World(_Msg):
    units_per_meter: float = Field(1.0, ge=1e-3, le=1e5)
    up_axis: Literal["y", "z"] = "y"


class LLMChoice(_Msg):
    """The player's own cloud model for their bots' commander. The key is used only for this
    session's LLM calls, kept in memory, and never stored or logged by the server."""
    preset: str = Field(..., min_length=1, max_length=40)       # a cloud preset, e.g. "openai"
    model: str = Field(..., min_length=1, max_length=200)
    api_key: str = Field(..., min_length=1, max_length=400)

    def __repr__(self) -> str:                                  # never print the key
        return f"LLMChoice(preset={self.preset!r}, model={self.model!r})"

    __str__ = __repr__


class Hello(_Msg):
    type: Literal["hello"]
    protocol: int = PROTOCOL_VERSION
    # web: browser build (consent token). desktop / sim: the server's client key
    # (data/client_api_key). "desktop" is the Pygame desktop client (client/), a human player;
    # "sim" is a scripted simulated player.
    role: Literal["web", "desktop", "sim"]
    token: Optional[str] = Field(None, max_length=200)
    api_key: Optional[str] = Field(None, max_length=200)
    client_version: str = Field("unknown", max_length=40)
    world: World = World()
    resume_session: Optional[str] = Field(None, max_length=64)
    llm: Optional[LLMChoice] = None
    local_profile_id: Optional[str] = Field(None, max_length=400)
    local_profile_key: Optional[str] = Field(None, max_length=200)


class RosterEntry(_Msg):
    bot_id: str = Field(..., min_length=1, max_length=40)
    type: str = Field("BOT", max_length=20)
    max_hp: float = Field(100.0, gt=0, le=10_000)

    @field_validator("bot_id", mode="before")
    @classmethod
    def _str_id(cls, v):
        return str(v)


class MatchStart(_Msg):
    type: Literal["match_start"]
    match_id: str = Field(..., min_length=1, max_length=64)
    level: int = Field(1, ge=1, le=10)
    map_seed: Optional[int] = None
    round_duration: float = Field(180.0, gt=0, le=3600)
    player_max_hp: float = Field(100.0, gt=0, le=10_000)
    roster: list[RosterEntry] = Field(..., min_length=1, max_length=MAX_ROSTER)
    cover_points: list[Vec3] = Field(default_factory=list, max_length=MAX_COVER_POINTS)
    contested: list[Vec3] = Field(default_factory=list, max_length=64)
    # Playable area as two opposite corners in client units. Pygame default: (0,0,0)-(800,0,600).
    # Clients with another frame should send their bounds; without them targets are only loosely clamped.
    world_bounds: Optional[tuple[Vec3, Vec3]] = None


class EventItem(_Msg):
    t: float
    kind: Literal["key", "shot", "hit", "damage_dealt", "damage_taken", "pickup", "kill", "death"]
    cat: Optional[KeyCat] = None
    amount: Optional[float] = Field(None, ge=0, le=10_000)
    source: Optional[str] = Field(None, max_length=40)   # bot id for damage_taken
    target: Optional[str] = Field(None, max_length=40)   # bot id for hit / damage_dealt / kill
    ptype: Optional[str] = Field(None, max_length=20)

    @field_validator("source", "target", mode="before")
    @classmethod
    def _str_id(cls, v):
        return None if v is None else str(v)


class Events(_Msg):
    type: Literal["events"]
    seq: int = Field(..., ge=0)
    items: list[EventItem] = Field(..., max_length=MAX_EVENTS_PER_BATCH)


class PlayerState(_Msg):
    pos: Vec3
    vel: Vec3 = (0.0, 0.0, 0.0)
    yaw: float = 0.0
    pitch: float = 0.0
    hp: float = Field(..., ge=0, le=10_000)
    ammo: Optional[float] = None
    near_cover: bool = False


class BotState(_Msg):
    id: str = Field(..., max_length=40)
    pos: Vec3
    hp: float = Field(..., ge=0, le=10_000)
    ammo: Optional[float] = None
    state: str = Field("UNKNOWN", max_length=20)
    alive: bool = True

    @field_validator("id", mode="before")
    @classmethod
    def _str_id(cls, v):
        return str(v)


class Pickup(_Msg):
    ptype: str = Field(..., max_length=20)
    pos: Vec3


class State(_Msg):
    type: Literal["state"]
    t: float
    player: PlayerState
    bots: list[BotState] = Field(default_factory=list, max_length=MAX_ROSTER)
    pickups: Optional[list[Pickup]] = Field(None, max_length=32)   # omit when unchanged


class BotSpawned(_Msg):
    type: Literal["bot_spawned"]
    bot: RosterEntry


class BotRemoved(_Msg):
    type: Literal["bot_removed"]
    bot_id: str = Field(..., max_length=40)

    @field_validator("bot_id", mode="before")
    @classmethod
    def _str_id(cls, v):
        return str(v)


class OrderResult(_Msg):
    type: Literal["order_result"]
    order_id: int
    bot_id: str = Field(..., max_length=40)
    status: Literal["SUCCESS", "FAILED", "ALREADY_AT_GOAL", "BLOCKED"]

    @field_validator("bot_id", mode="before")
    @classmethod
    def _str_id(cls, v):
        return str(v)


class MatchEnd(_Msg):
    type: Literal["match_end"]
    outcome: Literal["win", "loss", "timeout", "abort"]
    t: Optional[float] = None


ClientMessage = Union[MatchStart, Events, State, BotSpawned, BotRemoved, OrderResult, MatchEnd]
_BY_TYPE = {"match_start": MatchStart, "events": Events, "state": State, "bot_spawned": BotSpawned,
            "bot_removed": BotRemoved, "order_result": OrderResult, "match_end": MatchEnd, "hello": Hello}


def parse_client_message(data: dict):
    """Validate a decoded JSON object into its message model (raises ValueError)."""
    if not isinstance(data, dict):
        raise ValueError("message must be a JSON object")
    t = data.get("type")
    model = _BY_TYPE.get(t)
    if model is None:
        raise ValueError(f"unknown message type: {str(t)[:40]}")
    return model.model_validate(data)
