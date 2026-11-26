# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-456945d8a0fe73d9e333
extends Node
## The AI fighters' line to their models: a WebSocket to the local AI service (WS /local/fighter,
## server/local_fighters.py). The game sends situation reports; the service asks each fighter's
## model (the same prompts as the Pygame game) and sends back tactics or streamed key presses.
## Only this PC can use it: the service checks the loopback address and the local key.

signal fighters_ready(fighters: Array)      # [{"id", "ok", "error", "engine"}]
signal message(msg: Dictionary)             # tactic / fail / key / keys_done / briefed
signal link_lost(reason: String)

var state := "idle"                         # idle | connecting | waiting | ready | closed
var last_error := ""
var _ws := WebSocketPeer.new()
var _hello := {}


func open(url: String, key: String, fighters: Array, meta := {}) -> void:
	_hello = {"type": "hello", "key": key, "fighters": fighters, "meta": meta}
	_ws.inbound_buffer_size = 1 << 20
	var err := _ws.connect_to_url(url)
	if err != OK:
		state = "closed"
		last_error = "could not open %s (%d)" % [url, err]
		link_lost.emit(last_error)
		return
	state = "connecting"


func send(msg: Dictionary) -> void:
	if state == "ready":
		_ws.send_text(JSON.stringify(msg))


func close() -> void:
	if state in ["connecting", "waiting", "ready"]:
		_ws.close(1000, "match over")
	state = "closed"


func _process(_delta: float) -> void:
	if state in ["idle", "closed"]:
		return
	_ws.poll()
	var s := _ws.get_ready_state()
	if s == WebSocketPeer.STATE_OPEN:
		if state == "connecting":
			_ws.send_text(JSON.stringify(_hello))
			state = "waiting"
		while _ws.get_available_packet_count() > 0:
			var parsed = JSON.parse_string(_ws.get_packet().get_string_from_utf8())
			if typeof(parsed) != TYPE_DICTIONARY:
				continue
			var m: Dictionary = parsed
			var kind := str(m.get("type", ""))
			if kind == "ready":
				state = "ready"
				fighters_ready.emit(m.get("fighters", []))
			elif kind == "error":
				last_error = str(m.get("error", "refused"))
			else:
				message.emit(m)
	elif s == WebSocketPeer.STATE_CLOSED:
		var was := state
		state = "closed"
		if last_error == "":
			last_error = "the AI service closed the link (%d)" % _ws.get_close_code()
		if was != "closed":
			link_lost.emit(last_error)
