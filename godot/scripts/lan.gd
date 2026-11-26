# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-1cbed117c2e06964aa3d
extends Node
## Autoload "Lan": multiplayer fights over Colyseus (server/colyseus/index.js, the official
## Colyseus Godot SDK in addons/colyseus).
##
## The player who hosts creates a "fight" room on a Colyseus server (by default one this PC starts
## itself, on port 2567). Their PC runs the match and every AI fighter (with its AI models) and
## decides hits, kills, respawns and pickups. Every other player moves their own fighter on their
## own PC (so moving feels instant), sends its position, aim and shots through the room ~30 times a
## second, and draws everything else from the host's snapshots (20 a second) and events.
##
## Finding fights: on the same network, a joining PC sends a UDP probe to the broadcast addresses
## and every hosting PC answers with its server and party. Or type a server address (a PC on the
## network, or a Colyseus server on the internet): its open fights are listed from GET /fights.

signal changed                        # the lobby changed (players, settings, fights found)
signal left(reason: String)

const COLYSEUS_PORT := 2567
const DISCOVERY_PORT := 47811
const MAX_PLAYERS := 8
const MAGIC := "elder-mind-fight-1"

var role := ""                        # "" | "host" | "client"
var my_name := "Player"
var server_url := ""                  # ws://host:2567 of the room's server
var players := {}                     # session id -> {"name", "team"}
var host_id := ""
var settings := {"mode": "ffa", "kills": 5, "round_s": 180.0, "map": "city", "skill": 0.6, "control": "tactics", "ais": []}
var in_match := false
var games := {}                       # room id -> {"name", "players", "mode", "playing", "server", "seen"}
var status := ""
var arena = null                      # the arena scene while a match runs (it handles match messages)

var _client = null                    # Colyseus.Client
var _room = null                      # Colyseus.Room
var _server_pid := -1                 # the Colyseus server, if this game started it
var _responder: PacketPeerUDP = null
var _finder: PacketPeerUDP = null
var _next_probe := 0.0
var _clock := 0.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	my_name = str(Session.prefs.get("lan_name", "Player"))


func _exit_tree() -> void:
	if _room != null:
		_room.leave()
	if _server_pid > 0:
		OS.kill(_server_pid)


func my_id() -> String:
	return _room.get_session_id() if _room != null else ""


func is_host() -> bool:
	return role == "host"


func available() -> bool:
	return ClassDB.class_exists(&"_ColyseusClient")


# ---------------------------------------------------------------- hosting
func host(name: String) -> void:
	# Start (or reuse) the Colyseus server on this PC and create a fight room on it.
	leave("")
	my_name = _clean(name, "Host")
	if not available():
		_fail("The Colyseus SDK did not load (addons/colyseus).")
		return
	status = "Starting the multiplayer server..."
	changed.emit()
	if not await _ensure_local_server():
		return
	_open("ws://127.0.0.1:%d" % COLYSEUS_PORT, "", "host")


func _ensure_local_server() -> bool:
	if await _http_ok("http://127.0.0.1:%d/health" % COLYSEUS_PORT):
		return true
	var script := Session.repo.path_join("server/colyseus/index.js")
	if not FileAccess.file_exists(script):
		_fail("server/colyseus/index.js not found")
		return false
	if not DirAccess.dir_exists_absolute(Session.repo.path_join("server/colyseus/node_modules")):
		_fail("The multiplayer server is not installed: run \"npm install\" in server/colyseus once.")
		return false
	_server_pid = OS.create_process("node", [script])
	if _server_pid <= 0:
		_fail("Could not start Node.js (is it installed and on PATH?)")
		return false
	for _i in 30:
		await get_tree().create_timer(0.3).timeout
		if await _http_ok("http://127.0.0.1:%d/health" % COLYSEUS_PORT):
			return true
	_fail("The multiplayer server did not start.")
	return false


func set_setting(key: String, value) -> void:
	if is_host() and _room != null:
		settings[key] = value
		_room.send_message("settings", {key: value})
		changed.emit()


func add_ai(profile: Dictionary, team := 1) -> void:
	if is_host() and settings["ais"].size() < MAX_PLAYERS - 1:
		var ais: Array = settings["ais"].duplicate(true)
		ais.append({"ai": profile, "team": team})
		set_setting("ais", ais)


func remove_ai(i: int) -> void:
	if is_host() and i >= 0 and i < settings["ais"].size():
		var ais: Array = settings["ais"].duplicate(true)
		ais.remove_at(i)
		set_setting("ais", ais)


func start_match() -> void:
	# Host: everyone goes into the match with the same configuration and world seed.
	if not is_host() or in_match or _room == null:
		return
	var config := {"mode": settings["mode"], "slots": [], "lan": {"seed": randi() % 100000, "players": [], "host": host_id},
			"rules": {"skill": settings["skill"], "kills": settings["kills"], "round_s": settings["round_s"],
					"control": settings["control"], "camera": "TPS", "map": settings["map"],
					"split": settings["mode"] == "teams"}}
	var ids := players.keys()
	ids.sort()
	ids.erase(host_id)
	ids.push_front(host_id)                       # the host is fighter 0
	for sid in ids:
		config["lan"]["players"].append({"peer": sid, "name": players[sid]["name"], "team": int(players[sid]["team"])})
	for a in settings["ais"]:
		config["slots"].append({"label": "AI", "ai": a["ai"], "team": int(a["team"])})
	_room.send_message("start", config)


func _begin(config: Dictionary) -> void:
	in_match = true
	Session.config = config
	get_tree().paused = false
	get_tree().change_scene_to_file("res://scenes/arena.tscn")


func end_match() -> void:
	# Host, after the results: the party is open again.
	if is_host() and _room != null:
		_room.send_message("end", null)


func back_to_lobby() -> void:
	in_match = false
	arena = null
	get_tree().paused = false
	get_tree().change_scene_to_file("res://scenes/menu.tscn")


# ----------------------------------------------------------------- joining
func join(server: String, room_id: String, name: String) -> void:
	leave("")
	my_name = _clean(name, "Player")
	if not available():
		_fail("The Colyseus SDK did not load (addons/colyseus).")
		return
	_open(server, room_id, "client")


func find_at(address: String) -> void:
	# Ask a server you typed (a PC's address, or ws:// / http:// URL) which fights are open.
	var base := _http_base(address)
	if base == "":
		status = "Type a server address."
		changed.emit()
		return
	status = "Asking %s..." % base
	changed.emit()
	var req := HTTPRequest.new()
	req.timeout = 6.0
	add_child(req)
	req.request(base + "/fights")
	var res: Array = await req.request_completed
	req.queue_free()
	if res[0] != HTTPRequest.RESULT_SUCCESS or res[1] != 200:
		status = "No multiplayer server answered at %s." % base
		changed.emit()
		return
	var data = JSON.parse_string((res[3] as PackedByteArray).get_string_from_utf8())
	var n := 0
	if typeof(data) == TYPE_DICTIONARY:
		for f in data.get("fights", []):
			_found(str(f.get("roomId", "")), f, _ws_from_http(base))
			n += 1
	status = "%d fight%s open at %s." % [n, "" if n == 1 else "s", base]
	changed.emit()


func set_my_team(team: int) -> void:
	if _room != null:
		_room.send_message("team", team)


func leave(reason := "you left") -> void:
	if _room != null:
		var r = _room
		_room = null
		r.leave()
	_client = null
	_responder = null
	role = ""
	players = {}
	host_id = ""
	in_match = false
	if reason != "":
		status = reason
		left.emit(reason)
	changed.emit()


func _fail(why: String) -> void:
	role = ""
	status = why
	changed.emit()


func _open(server: String, room_id: String, as_role: String) -> void:
	server_url = server
	_client = Colyseus.Client.new(server)
	_room = _client.create("fight", {"name": my_name}) if as_role == "host" \
			else _client.join_by_id(room_id, {"name": my_name})
	if _room == null:
		_fail("Could not reach the multiplayer server at %s." % server)
		return
	role = as_role
	status = "Connecting to %s..." % server
	_room.joined.connect(_on_joined)
	_room.message_received.connect(_on_message)
	_room.error.connect(_on_error)
	_room.left.connect(_on_left)
	changed.emit()


func _on_joined() -> void:
	status = "Hosting a fight." if is_host() else "Joined. Waiting for the host to start."
	if is_host():
		_responder = PacketPeerUDP.new()
		if _responder.bind(DISCOVERY_PORT) != OK:
			_responder = null
			status = "Hosting. (Players on other PCs join by this PC's address: %s.)" % local_address()
		_room.send_message("settings", settings)
	changed.emit()


func _on_error(code: int, message: String) -> void:
	leave("Multiplayer server: %s (%d)" % [message, code])


func _on_left(_code: int, _reason: String) -> void:
	if _room != null:
		leave("Disconnected from the multiplayer server.")
		if arena != null:
			arena.lan_host_gone()


func _on_message(type, data) -> void:
	match str(type):
		"lobby":
			players = data.get("players", {})
			host_id = str(data.get("host", ""))
			var s: Dictionary = data.get("settings", {})
			if not is_host():
				settings = s
			var playing := bool(data.get("playing", false))
			if not playing and in_match and arena == null:
				in_match = false
			changed.emit()
		"begin":
			_begin(data)
		"host_gone":
			leave("The host left the fight.")
			if arena != null:
				arena.lan_host_gone()
		"left":
			if arena != null:
				arena.lan_peer_left(str(data.get("sid", "")))
		"s":
			if arena != null:
				arena.lan_remote_state(str(data.get("sid", "")), data.get("d", []))
		"f":
			if arena != null:
				arena.lan_remote_fire(str(data.get("sid", "")), data.get("d", []))
		"snap":
			if arena != null:
				arena.lan_snapshot(data)
		"ev":
			if arena != null:
				arena.lan_event(data)


# ------------------------------------------------------------ the match
func send_state(state: Array) -> void:
	if role == "client" and _room != null:
		_room.send_message("s", state)


func send_fire(shot: Array) -> void:
	if role == "client" and _room != null:
		_room.send_message("f", shot)


func send_snapshot(snap: Dictionary) -> void:
	if is_host() and _room != null and players.size() > 1:
		_room.send_message("snap", snap)


func send_event(ev: Dictionary) -> void:
	if is_host() and _room != null and players.size() > 1:
		_room.send_message("ev", ev)


# --------------------------------------------------------------- discovery
func _process(delta: float) -> void:
	_clock += delta
	if _responder != null and _room != null:
		while _responder.get_available_packet_count() > 0:
			var pkt := _responder.get_packet().get_string_from_utf8()
			var ip := _responder.get_packet_ip()
			var port := _responder.get_packet_port()
			if pkt == MAGIC + " probe":
				var info := {"m": MAGIC, "roomId": _room.get_id(), "name": my_name, "players": players.size(),
						"mode": settings["mode"], "playing": in_match, "port": COLYSEUS_PORT}
				_responder.set_dest_address(ip, port)
				_responder.put_packet(JSON.stringify(info).to_utf8_buffer())
	if _finder != null:
		if _clock >= _next_probe:
			_next_probe = _clock + 1.0
			for addr in _broadcast_addresses():
				_finder.set_dest_address(addr, DISCOVERY_PORT)
				_finder.put_packet((MAGIC + " probe").to_utf8_buffer())
		var dirty := false
		while _finder.get_available_packet_count() > 0:
			var data = JSON.parse_string(_finder.get_packet().get_string_from_utf8())
			var ip := _finder.get_packet_ip()
			if typeof(data) == TYPE_DICTIONARY and data.get("m", "") == MAGIC:
				dirty = _found(str(data.get("roomId", "")), data, "ws://%s:%d" % [ip, int(data.get("port", COLYSEUS_PORT))]) or dirty
		for key in games.keys():
			if _clock - float(games[key]["seen"]) > 3.5:
				games.erase(key)
				dirty = true
		if dirty:
			changed.emit()


func _found(room_id: String, info: Dictionary, server: String) -> bool:
	if room_id == "":
		return false
	var fresh := not games.has(room_id)
	games[room_id] = {"name": str(info.get("name", "?")), "players": int(info.get("players", 0)),
			"mode": str(info.get("mode", "")), "playing": bool(info.get("playing", false)), "server": server,
			"seen": _clock}
	return fresh


func start_finding() -> void:
	if _finder != null:
		return
	_finder = PacketPeerUDP.new()
	_finder.set_broadcast_enabled(true)
	_finder.bind(0)
	_next_probe = 0.0


func stop_finding() -> void:
	_finder = null


func _broadcast_addresses() -> Array:
	# The all-networks broadcast plus each local /24 network's (Windows sends 255.255.255.255 out
	# of one network card only), and this PC itself (a fight hosted here).
	var out := ["255.255.255.255", "127.0.0.1"]
	for a in IP.get_local_addresses():
		var parts: PackedStringArray = a.split(".")
		if parts.size() == 4 and not a.begins_with("127.") and not a.begins_with("169.254."):
			var b := "%s.%s.%s.255" % [parts[0], parts[1], parts[2]]
			if not out.has(b):
				out.append(b)
	return out


func local_address() -> String:
	for a in IP.get_local_addresses():
		if a.split(".").size() == 4 and not a.begins_with("127.") and not a.begins_with("169.254."):
			return a
	return "127.0.0.1"


# ------------------------------------------------------------------- helpers
func _http_ok(url: String) -> bool:
	var req := HTTPRequest.new()
	req.timeout = 2.0
	add_child(req)
	if req.request(url) != OK:
		req.queue_free()
		return false
	var res: Array = await req.request_completed
	req.queue_free()
	return res[0] == HTTPRequest.RESULT_SUCCESS and res[1] == 200


static func _http_base(address: String) -> String:
	var a := address.strip_edges()
	if a == "":
		return ""
	a = a.replace("ws://", "http://").replace("wss://", "https://")
	if not a.begins_with("http"):
		a = "http://" + a
	var rest := a.split("://", true, 1)[1]
	if not rest.contains(":") and not rest.contains("/"):
		a += ":%d" % COLYSEUS_PORT
	return a.trim_suffix("/")


static func _ws_from_http(base: String) -> String:
	return base.replace("https://", "wss://").replace("http://", "ws://")


static func _clean(name: String, fallback: String) -> String:
	var n := ""
	for ch in name.strip_edges():
		if ch.unicode_at(0) >= 32 and ch != "[" and ch != "]":
			n += ch
	n = n.substr(0, 16).strip_edges()
	return n if n != "" else fallback
