// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-1247744a8947e0514fc8
// Elder Mind multiplayer server (Colyseus 0.18).
//
// One "fight" room per party. The player who creates the room hosts the match: their PC runs the
// fight itself and every AI fighter (with that PC's AI models) and decides hits, kills, respawns
// and pickups. The room keeps the lobby (players, teams, rules) and relays the match traffic:
//
//   players -> host   "s"  their fighter's state (position, aim, ...), ~30 a second
//                     "f"  a shot they fired
//   host -> players   "snap" the match as the host sees it, 20 a second
//                     "ev"   events: shots, kills, lines said, pickups, the end
//
// GET /fights lists the open parties (for the game's "Join" list).
// Run:  node index.js   (port 2567, or the PORT environment variable)
"use strict";

const { Server, Room, matchMaker } = require("colyseus");
const { WebSocketTransport } = require("@colyseus/ws-transport");
const http = require("http");

const MAX_PLAYERS = 8;
const NAME_MAX = 16;

function cleanName(name, fallback) {
  const n = String(name || "").replace(/[\u0000-\u001f[\]<>]/g, "").trim().slice(0, NAME_MAX).trim();
  return n || fallback;
}

class FightRoom extends Room {
  onCreate(options) {
    this.maxClients = MAX_PLAYERS;
    this.autoDispose = true;
    this.hostId = null;
    this.players = {};           // sessionId -> {name, team}
    this.settings = { mode: "ffa", kills: 5, round_s: 180, map: "city", skill: 0.6, control: "tactics", ais: [] };
    this.playing = false;
    this.partyName = cleanName(options && options.name, "Host");
    this._meta();

    // ---- lobby
    this.onMessage("settings", (client, msg) => {
      if (client.sessionId !== this.hostId || this.playing || typeof msg !== "object" || msg === null) return;
      for (const k of ["mode", "kills", "round_s", "map", "skill", "control", "ais"]) {
        if (k in msg) this.settings[k] = msg[k];
      }
      this._lobby();
    });
    this.onMessage("team", (client, team) => {
      const p = this.players[client.sessionId];
      if (!p || this.playing) return;
      p.team = Number(team) === 1 ? 1 : 0;
      this._lobby();
    });
    this.onMessage("start", (client, config) => {
      if (client.sessionId !== this.hostId || this.playing || typeof config !== "object") return;
      this.playing = true;
      this.lock();
      this._meta();
      this.broadcast("begin", config);
    });
    this.onMessage("end", (client) => {
      if (client.sessionId !== this.hostId) return;
      this.playing = false;
      this.unlock();
      this._meta();
      this._lobby();
    });

    // ---- the match: players -> host
    this.onMessage("s", (client, data) => this._toHost(client, "s", data));
    this.onMessage("f", (client, data) => this._toHost(client, "f", data));
    // ---- the match: host -> players
    this.onMessage("snap", (client, data) => this._fromHost(client, "snap", data));
    this.onMessage("ev", (client, data) => this._fromHost(client, "ev", data));
  }

  onJoin(client, options) {
    if (this.hostId === null) this.hostId = client.sessionId;
    const used = new Set(Object.values(this.players).map((p) => p.name));
    const base = cleanName(options && options.name, "Player");
    let name = base;
    for (let k = 2; used.has(name); k++) name = `${base} ${k}`;
    const counts = [0, 0];
    for (const p of Object.values(this.players)) counts[p.team]++;
    this.players[client.sessionId] = { name, team: counts[0] <= counts[1] ? 0 : 1 };
    this._meta();
    this._lobby();
  }

  onLeave(client) {
    const wasHost = client.sessionId === this.hostId;
    delete this.players[client.sessionId];
    if (wasHost) {
      this.broadcast("host_gone", {});
      this.disconnect();
      return;
    }
    const host = this._host();
    if (host && this.playing) host.send("left", { sid: client.sessionId });
    this._meta();
    this._lobby();
  }

  _host() {
    return this.clients.find((c) => c.sessionId === this.hostId);
  }

  _toHost(client, type, data) {
    if (!this.playing || client.sessionId === this.hostId) return;
    const host = this._host();
    if (host) host.send(type, { sid: client.sessionId, d: data });
  }

  _fromHost(client, type, data) {
    if (client.sessionId !== this.hostId) return;
    this.broadcast(type, data, { except: client });
  }

  _lobby() {
    this.broadcast("lobby", { players: this.players, settings: this.settings, host: this.hostId, playing: this.playing });
  }

  _meta() {
    this.setMetadata({ name: this.partyName, players: Object.keys(this.players).length, mode: this.settings.mode,
      playing: this.playing });
  }
}

const port = Number(process.env.PORT || 2567);
const httpServer = http.createServer();
const gameServer = new Server({
  transport: new WebSocketTransport({ server: httpServer }),
  greet: false,
  express: (app) => {
    app.get("/fights", async (req, res) => {
      try {
        const rooms = await matchMaker.query({ name: "fight" });
        res.json({ fights: rooms.map((r) => ({ roomId: r.roomId, clients: r.clients, locked: r.locked, ...(r.metadata || {}) })) });
      } catch (err) {
        res.status(500).json({ error: String(err) });
      }
    });
    app.get("/health", (req, res) => res.json({ ok: true, game: "elder-mind" }));
  },
});
gameServer.define("fight", FightRoom);
gameServer.listen(port).then(() => {
  console.log(`Elder Mind multiplayer server on port ${port}`);
});
