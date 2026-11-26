# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-9f0532b82c8e3ff695a7
extends Node
## Connection to the Python brain server, protocol v1 (docs/protocol_v1.md), over a WebSocket.
##
##   hello -> welcome, match_start -> match_ack, then 10 Hz `state`, batched `events`,
##   `order_result`, and `match_end` -> match_summary. The server sends `plan`, `orders`,
##   `broadcast`, `error`.
##
## The world is in meters with Y up, the brain's own frame, so positions are sent as they are.
## Role "desktop" uses the server's client key (data/client_api_key in the repo, or --api-key-file);
## the player's own model can be passed with --llm-preset/--llm-model/--llm-key (hello.llm).
## If the connection drops, it reconnects and asks the server to resume the session.

signal plan_received(plan)
signal orders_received(orders)
signal broadcast_received(text)
signal summary_received(summary)
signal coach_received(note)
signal status_changed(text)

var url := "ws://127.0.0.1:8000/v1/ws"
var api_key := ""
var llm := {}                         # {"preset", "model", "api_key"} or empty
var local_profile_id := ""
var local_key := ""
var ws := WebSocketPeer.new()
var state := "idle"                   # idle | connecting | waiting_welcome | ready | closed
var session_id := ""
var welcomed := false
var llm_on := false
var policy_version = null
var match_id := ""
var match_live := false               # match_start was sent on this connection
var _pending_start := {}              # match_start to send once welcomed
var _events: Array = []
var _seq := 0
var _retry_at := 0.0
var _backoff := 1.0
var _clock := Callable()
var counts := {"plan": 0, "orders": 0, "broadcast": 0, "error": 0, "match_summary": 0}
var last_error := ""


func configure(p_url: String, key: String, p_llm: Dictionary, clock: Callable,
		p_local_profile_id := "", p_local_key := "") -> void:
	url = p_url
	api_key = key
	llm = p_llm
	_clock = clock
	local_profile_id = p_local_profile_id
	local_key = p_local_key


func _uses_local_profile() -> bool:
	return local_profile_id != "" and local_profile_id != "none" and local_key != "" \
			and url.begins_with("ws://127.0.0.1:")


func connected() -> bool:
	return state == "ready"


func start() -> void:
	_open()


func _now() -> float:
	return Time.get_ticks_msec() / 1000.0


func _open() -> void:
	ws = WebSocketPeer.new()
	var err := ws.connect_to_url(url)
	state = "connecting" if err == OK else "closed"
	welcomed = false
	match_live = false
	status_changed.emit("connecting to %s" % url)
	if err != OK:
		_retry_at = _now() + _backoff


func _hello() -> Dictionary:
	var h := {"type": "hello", "protocol": 1, "role": "desktop", "client_version": "godot-1",
			"world": {"units_per_meter": 1.0, "up_axis": "y"}}
	if api_key != "":
		h["api_key"] = api_key
	if not llm.is_empty():
		h["llm"] = llm
	if _uses_local_profile():
		h["local_profile_id"] = local_profile_id
		h["local_profile_key"] = local_key
	if session_id != "":
		h["resume_session"] = session_id
	return h


func poll() -> void:
	if state == "closed" or state == "idle":
		if state == "closed" and _now() >= _retry_at:
			_open()
		return
	ws.poll()
	var st := ws.get_ready_state()
	if st == WebSocketPeer.STATE_OPEN:
		if state == "connecting":
			_send(_hello())
			state = "waiting_welcome"
		while ws.get_available_packet_count() > 0:
			_on_message(ws.get_packet().get_string_from_utf8())
	elif st == WebSocketPeer.STATE_CLOSED:
		var was_ready := state == "ready"
		state = "closed"
		welcomed = false
		match_live = false
		_retry_at = _now() + _backoff
		_backoff = min(10.0, _backoff * 2.0)
		status_changed.emit("disconnected (%d); bots play on their own" % ws.get_close_code())
		if was_ready:
			last_error = "connection lost"


func _send(msg: Dictionary) -> bool:
	if ws.get_ready_state() != WebSocketPeer.STATE_OPEN:
		return false
	return ws.send_text(JSON.stringify(msg)) == OK


func _on_message(text: String) -> void:
	var m = JSON.parse_string(text)
	if typeof(m) != TYPE_DICTIONARY:
		return
	var t: String = m.get("type", "")
	if counts.has(t):
		counts[t] += 1
	match t:
		"welcome":
			state = "ready"
			welcomed = true
			_backoff = 1.0
			llm_on = bool(m.get("llm", false))
			policy_version = m.get("policy_version")
			var resumed := bool(m.get("resumed", false)) and session_id == str(m.get("session_id", ""))
			session_id = str(m.get("session_id", ""))
			var note := "" if not m.has("llm_error") else "; your model was not used: %s" % m["llm_error"]
			status_changed.emit("connected · policy v%s · LLM %s%s" % [str(policy_version), "on" if llm_on else "off", note])
			if resumed and match_id != "":
				match_live = true
			elif not _pending_start.is_empty():
				_send_start()
		"match_ack":
			llm_on = bool(m.get("llm", llm_on))
		"plan":
			plan_received.emit(m)
		"orders":
			orders_received.emit(m.get("orders", []))
		"broadcast":
			broadcast_received.emit(str(m.get("text", "")))
		"match_summary":
			summary_received.emit(m)
		"coach_note":
			coach_received.emit(m)
		"error":
			last_error = "%s: %s" % [m.get("code", ""), m.get("message", "")]
			if m.get("code", "") in ["auth", "hello_required", "world", "origin"]:
				status_changed.emit("rejected by the server: " + last_error)


# ------------------------------------------------------------- the match
func start_match(id: String, level: int, round_s: float, player_hp: float, roster: Array, cover: Array,
		contested: Array, bounds: Array) -> void:
	match_id = id
	_events.clear()
	_seq = 0
	_pending_start = {"type": "match_start", "match_id": id, "level": level, "round_duration": round_s,
			"player_max_hp": player_hp, "roster": roster, "cover_points": _vecs(cover.slice(0, 4000)),
			"contested": _vecs(contested.slice(0, 64)), "world_bounds": bounds}
	if welcomed:
		_send_start()


func _send_start() -> void:
	if _send(_pending_start):
		match_live = true


func _vecs(points: Array) -> Array:
	var out := []
	for p in points:
		out.append([snappedf(p.x, 0.01), snappedf(p.y, 0.01), snappedf(p.z, 0.01)])
	return out


func send_state(t: float, player, bots: Array, pickups: Array, send_pickups: bool) -> void:
	if not match_live:
		return
	var p: Vector3 = player.global_position
	var v: Vector3 = player.velocity
	var msg := {"type": "state", "t": snappedf(t, 0.001),
			"player": {"pos": [p.x, p.y, p.z], "vel": [v.x, v.y, v.z], "yaw": snappedf(player.brain_yaw(), 0.1),
				"pitch": 0.0, "hp": max(0.0, player.hp), "ammo": player.ammo, "near_cover": player.near_cover},
			"bots": []}
	for b in bots:
		var q: Vector3 = b.global_position
		msg["bots"].append({"id": b.bot_id, "pos": [q.x, q.y, q.z], "hp": max(0.0, b.hp), "alive": b.alive})
	if send_pickups:
		var pk := []
		for item in pickups:
			var w: Vector3 = item["pos"]
			pk.append({"ptype": item["ptype"], "pos": [w.x, w.y, w.z]})
		msg["pickups"] = pk
	_send(msg)


func event(ev: Dictionary) -> void:
	# Called by the player for every telemetry event; sent in batches by flush_events().
	ev["t"] = snappedf(_clock.call() if _clock.is_valid() else 0.0, 0.001)
	_events.append(ev)
	if _events.size() > 400:
		_events = _events.slice(_events.size() - 400)


func flush_events() -> void:
	if not match_live or _events.is_empty():
		return
	_seq += 1
	if _send({"type": "events", "seq": _seq, "items": _events.slice(0, 400)}):
		_events.clear()


func order_result(order_id: int, bot_id: String, status: String) -> void:
	if match_live:
		_send({"type": "order_result", "order_id": order_id, "bot_id": bot_id, "status": status})


func end_match(outcome: String, t: float) -> void:
	flush_events()
	if match_live:
		_send({"type": "match_end", "outcome": outcome, "t": snappedf(t, 0.001)})
	match_live = false
	_pending_start = {}


func close() -> void:
	if ws.get_ready_state() == WebSocketPeer.STATE_OPEN:
		ws.close(1000, "bye")
	state = "idle"
