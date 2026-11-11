extends Control
## The main menu (the Godot version of client/launcher.py): pick a mode, the AI for every slot and
## the rules, then play. Any AI works: the built-in playbook, a GGUF model file on this PC, a local
## server (Ollama, LM Studio, llama.cpp, vLLM), or a cloud model with your own API key. Every AI
## can be tested before a match. The AI list, keys and tests come from the local AI service.

const UI := preload("res://scripts/ui_style.gd")

const MODES := {
	"duel": ["Duel 1 vs 1", "You against one AI fighter",
		"One AI fighter with exactly your body, speed and weapons: only the thinking differs."],
	"commander": ["Commander", "An AI commander directs a squad of aliens",
		"A commander reads how you play and sends its squad after you. Ten levels: take down every alien to unlock the next (more aliens, tougher, better aim); if they get you, you replay the level. The AI you pick writes the squad's orders and the callouts."],
	"ffa": ["Free-for-all", "You and up to five AI fighters", "Everyone for themselves. Mix models to see which one hunts best."],
	"teams": ["Teams", "2 vs 2 or 3 vs 3 with AI teammates", "You and AI teammates against an AI team. Teammates pick their own tactics."],
	"watch": ["AI vs AI", "Watch AIs fight each other", "Pick two to six AIs and watch. Free-for-all or two teams."],
}
const ORDER := ["duel", "commander", "ffa", "teams", "watch"]
const DIFFICULTY := [["Easy", 0.35], ["Normal", 0.6], ["Hard", 0.85]]
const KILLS := [3, 5, 10]
const TIMES := [[120.0, "2 min"], [180.0, "3 min"], [300.0, "5 min"]]
const CONTROLS := [["tactics", "Calls tactics"], ["keys", "Presses every key"]]

var ais: Array = []                   # profiles from the service
var cloud_presets: Array = []
var cloud_names: Dictionary = {}
var mode := "duel"
var n_ai := {"ffa": 3, "watch": 2}
var opts := {"difficulty": 1, "kills": 1, "time": 1, "control": 0, "camera": 0, "team_size": 0, "split": 0, "level": 0,
		"map": 0}
const MAPS := [["city", "City streets"], ["wilds", "Open hills"]]
var choices := {}                     # "mode:slot" -> profile id
var tests := {}                       # profile id -> result (or "running")
var pick_slot := -1
var picked := ""                      # profile id selected in the picker
var _root: Control
var _status: Label
var _status_dot: ColorRect
var _cloud := {}
const MODE_TAGS := {"duel": "01  ·  1 VS 1", "commander": "02  ·  AI SQUAD", "ffa": "03  ·  UP TO 6 FIGHTERS",
		"teams": "04  ·  2V2 / 3V3", "watch": "05  ·  SPECTATE"}


func _ready() -> void:
	theme = UI.theme()
	set_anchors_preset(Control.PRESET_FULL_RECT)
	UI.backdrop(self)
	Sfx.ambience("ambient_menu")
	var margin := MarginContainer.new()
	margin.set_anchors_preset(Control.PRESET_FULL_RECT)
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, {"left": 48, "right": 48, "top": 30, "bottom": 40}[side])
	add_child(margin)
	_root = VBoxContainer.new()
	_root.add_theme_constant_override("separation", 6)
	margin.add_child(_root)
	# the status line at the bottom: a light that shows whether the AI service is up, then the text
	var bar := HBoxContainer.new()
	bar.anchor_top = 1.0
	bar.anchor_bottom = 1.0
	bar.anchor_right = 1.0
	bar.offset_left = 48
	bar.offset_right = -48
	bar.offset_top = -30
	bar.offset_bottom = -8
	bar.add_theme_constant_override("separation", 10)
	bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bar)
	_status_dot = ColorRect.new()
	_status_dot.custom_minimum_size = Vector2(8, 8)
	_status_dot.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_status_dot.color = UI.WARN
	bar.add_child(_status_dot)
	_status = UI.mono("", 12, UI.MUTED)
	_status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_status.clip_text = true
	_status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	bar.add_child(_status)
	bar.add_child(UI.mono("F11  FULL SCREEN", 11, UI.DIM))
	_load_prefs()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_main()
	if Lan.role != "":
		_lan()                                       # back from a LAN match: the party screen
	await _connect()
	if _on_lan and Lan.role != "":
		_lan()
	var args := OS.get_cmdline_user_args()
	var at := args.find("--tour")
	if at >= 0 and at + 1 < args.size():
		await _tour(args[at + 1])
	if "--mp-host" in args and Lan.role == "":
		await _mp_test_host(args)
	elif "--mp-join" in args and Lan.role == "":
		await _mp_test_join()


func _mp_test_host(args: PackedStringArray) -> void:
	# Tests: host a fight, add the AIs given with --mp-ais, start when --mp-wait players are in.
	Lan.my_name = "HostTest"
	await Lan.host("HostTest")
	var wait := 2
	var wi := args.find("--mp-wait")
	if wi >= 0 and wi + 1 < args.size():
		wait = int(args[wi + 1])
	for _i in 600:
		await get_tree().create_timer(0.1).timeout
		if Lan.role == "host" and Lan.players.size() >= wait:
			break
	printerr("MP_TEST host lobby players=%d status=%s" % [Lan.players.size(), Lan.status])
	var ai := args.find("--mp-ais")
	if ai >= 0 and ai + 1 < args.size():
		for pid in args[ai + 1].split(",", false):
			Lan.add_ai({"id": pid, "kind": "none" if pid == "none" else "model", "label": pid,
					"short": "Playbook AI" if pid == "none" else pid.get_file()}, 1)
	var mi := args.find("--mp-mode")
	if mi >= 0 and mi + 1 < args.size():
		Lan.set_setting("mode", args[mi + 1])
	await get_tree().create_timer(0.5).timeout
	Lan.start_match()


func _mp_test_join() -> void:
	Lan.my_name = "JoinTest"
	for _i in 100:
		await Lan.find_at("127.0.0.1")
		if not Lan.games.is_empty():
			break
		await get_tree().create_timer(0.5).timeout
	printerr("MP_TEST join found=%d status=%s" % [Lan.games.size(), Lan.status])
	for key in Lan.games:
		Lan.join(str(Lan.games[key]["server"]), str(key), "JoinTest")
		break


func _tour(prefix: String) -> void:
	# Visit every screen and save a screenshot of each (checks the menus without clicking).
	for step in [["main", _main], ["setup_duel", _setup.bind("duel")], ["setup_teams", _setup.bind("teams")],
			["picker", _picker.bind(0)], ["catalog", _catalog.bind(-1)], ["cloud", _cloud_form], ["multiplayer", _lan]]:
		step[1].call()
		for _i in 8:
			await get_tree().process_frame
		if step[0] == "catalog":
			for _i in 40:                            # the catalog loads from the service
				if not _cat.is_empty():
					break
				await get_tree().create_timer(0.1).timeout
			for _i in 4:
				await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png("%s_%s.png" % [prefix, step[0]])
	print("TOUR_STATUS ", _status.text, " | ais ", ais.size(), " | key length ", Session.local_key.length(),
			" | started service ", Session._pid > 0)
	print("TOUR_DONE")
	get_tree().quit()


func _connect() -> void:
	_status.text = "STARTING THE AI SERVICE..."
	if await Session.ensure_service():
		await _refresh()
	else:
		_status.text = "AI service not available: %s. Only the built-in playbook works." % Session.service_note
		_status_dot.color = UI.BAD
		ais = [{"id": "none", "label": "No language model (built-in playbook only)", "kind": "none", "note": "instant, no setup",
				"short": "Playbook AI"}]
	if is_inside_tree() and _screen == "main":
		_main()                                      # the AI count on the main screen


func _refresh() -> void:
	var r: Dictionary = await Session.request(HTTPClient.METHOD_GET, "/local/ais")
	if r.has("_error"):
		if int(r.get("_status", 0)) == 404:
			_status.text = "An older brain server is running on port 8000: close it (or restart the PC) and open the game again."
		else:
			_status.text = "AI service: %s" % r["_error"]
		_status_dot.color = UI.BAD
		return
	ais = r.get("ais", [])
	cloud_presets = r.get("cloud_presets", [])
	cloud_names = r.get("cloud_names", {})
	_status.text = "AI SERVICE ONLINE  ·  %d AIs FOUND  ·  127.0.0.1:%d" % [ais.size(), Session.PORT]
	_status_dot.color = UI.GOOD


func _clear() -> void:
	for c in _root.get_children():
		c.queue_free()


func _title(text: String, sub: String, crumb := "") -> void:
	# A screen header: "ELDER MIND // SECTION", the title in Orbitron, a short neon line, the explanation.
	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 14)
	_root.add_child(head)
	var left := VBoxContainer.new()
	left.add_theme_constant_override("separation", 2)
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	head.add_child(left)
	left.add_child(UI.caption("ELDER MIND  //  %s" % (crumb if crumb != "" else _screen.replace("_", " ")), UI.ACCENT, 12))
	var t := UI.heading(text, 30, UI.TEXT)
	t.clip_text = true
	t.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	left.add_child(t)
	var line := HBoxContainer.new()
	line.add_theme_constant_override("separation", 0)
	for spec in [[UI.ACCENT, 90.0], [UI.PINK, 26.0]]:
		var c := ColorRect.new()
		c.color = spec[0]
		c.custom_minimum_size = Vector2(spec[1], 2)
		line.add_child(c)
	left.add_child(line)
	var s := UI.label(sub, 15, UI.MUTED)
	_root.add_child(s)
	var gap := Control.new()
	gap.custom_minimum_size.y = 10
	_root.add_child(gap)


# ---------------------------------------------------------------- main
var _screen := "main"


func _main() -> void:
	_screen = "main"
	_clear()
	var head := HBoxContainer.new()
	_root.add_child(head)
	var brand := VBoxContainer.new()
	brand.add_theme_constant_override("separation", 0)
	brand.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	head.add_child(brand)
	brand.add_child(UI.logo(58))
	brand.add_child(UI.caption("THE  MACHINES  LEARN  HOW  YOU  FIGHT", UI.MUTED, 13))
	var models := 0
	for p in ais:
		if p.get("kind", "") != "none":
			models += 1
	var chips := VBoxContainer.new()
	chips.alignment = BoxContainer.ALIGNMENT_CENTER
	chips.add_theme_constant_override("separation", 6)
	head.add_child(chips)
	chips.add_child(UI.chip("%d AI model%s ready" % [models, "" if models == 1 else "s"], UI.GOOD if models > 0 else UI.WARN, 12))
	chips.add_child(UI.chip("AI vs AI  ·  AI vs you", UI.PINK, 12))
	var gap := Control.new()
	gap.custom_minimum_size.y = 18
	_root.add_child(gap)
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 28)
	_root.add_child(row)
	var left := VBoxContainer.new()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left.add_theme_constant_override("separation", 12)
	row.add_child(left)
	left.add_child(UI.section("Choose your fight"))
	var grid := GridContainer.new()
	grid.columns = 2
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	grid.add_theme_constant_override("h_separation", 14)
	grid.add_theme_constant_override("v_separation", 14)
	left.add_child(grid)
	for m in ORDER:
		grid.add_child(_mode_card(m))
	var side := VBoxContainer.new()
	side.custom_minimum_size.x = 300
	side.add_theme_constant_override("separation", 10)
	row.add_child(side)
	side.add_child(UI.section("Systems", UI.PINK))
	side.add_child(UI.nav_button("Model catalog", _catalog.bind(-1)))
	side.add_child(UI.nav_button("AI models", _picker.bind(-1)))
	side.add_child(UI.nav_button("Multiplayer fight", _lan))
	side.add_child(UI.nav_button("Quit", func(): get_tree().quit()))
	if not Session.last_result.is_empty():
		var last := UI.panel()
		var lv := VBoxContainer.new()
		lv.add_theme_constant_override("separation", 4)
		last.add_child(lv)
		lv.add_child(UI.caption("LAST MATCH", UI.ACCENT, 11))
		lv.add_child(UI.label(_result_text(Session.last_result), 13, UI.MUTED))
		side.add_child(last)


func _mode_card(m: String) -> Button:
	# A mode on the main screen: number and tag, the name in Orbitron, one line about it.
	var card := Button.new()
	card.custom_minimum_size = Vector2(360, 112)
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var accent: Color = UI.PINK if m in ["watch", "commander"] else UI.ACCENT
	var n := UI.box(Color(0.02, 0.035, 0.06, 0.82), Color(accent.r, accent.g, accent.b, 0.28), 16, 1, 18)
	n.border_width_left = 3
	n.border_color = Color(accent.r, accent.g, accent.b, 0.5)
	card.add_theme_stylebox_override("normal", n)
	var h := UI.glow(UI.box(Color(accent.r * 0.18, accent.g * 0.18, accent.b * 0.2, 0.92), accent, 16, 1, 18),
			Color(accent.r, accent.g, accent.b, 0.28), 12)
	h.border_width_left = 4
	card.add_theme_stylebox_override("hover", h)
	card.add_theme_stylebox_override("pressed", h)
	card.pressed.connect(_setup.bind(m))
	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.offset_left = 20
	v.offset_right = -16
	v.offset_top = 12
	v.offset_bottom = -10
	v.add_theme_constant_override("separation", 3)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(v)
	for l in [UI.caption(MODE_TAGS.get(m, ""), accent, 11), UI.heading(MODES[m][0], 19, UI.TEXT),
			UI.label(MODES[m][1], 14, UI.MUTED, false, true)]:
		l.mouse_filter = Control.MOUSE_FILTER_IGNORE
		v.add_child(l)
	return card


# ----------------------------------------------------------------- LAN
var _on_lan := false
var _lan_addr := ""


func _lan() -> void:
	# Find, host or join a party; once in one, the party lobby.
	_on_lan = true
	if not Lan.changed.is_connected(_lan_changed):
		Lan.changed.connect(_lan_changed)
	if Lan.role != "":
		_lan_lobby()
		return
	Lan.start_finding()
	_screen = "multiplayer"
	_clear()
	_title("Multiplayer fight", "Fight friends and AIs together. One player hosts (their PC runs the match and the AIs); the others join. Powered by Colyseus.")
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 20)
	_root.add_child(row)
	var left := UI.panel()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(left)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 10)
	left.add_child(lv)
	lv.add_child(UI.section("Host"))
	lv.add_child(UI.caption("Your name", UI.MUTED))
	var name_e := LineEdit.new()
	name_e.text = Lan.my_name
	name_e.max_length = 16
	name_e.text_changed.connect(_lan_name)
	lv.add_child(name_e)
	lv.add_child(UI.primary(UI.button("Host a fight", _lan_host, 0, 52)))
	lv.add_child(UI.mono("Others reach this PC at %s (port %d)" % [Lan.local_address(), Lan.COLYSEUS_PORT], 13, UI.MUTED))
	var gap := Control.new()
	gap.custom_minimum_size.y = 8
	lv.add_child(gap)
	lv.add_child(UI.section("Join", UI.PINK))
	lv.add_child(UI.caption("Find fights on a server", UI.MUTED))
	var jr := HBoxContainer.new()
	var addr := LineEdit.new()
	addr.placeholder_text = "a PC's address (192.168.1.20) or a server URL"
	addr.text = _lan_addr
	addr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	addr.text_changed.connect(_lan_set_addr)
	jr.add_child(addr)
	jr.add_child(UI.button("Look", _lan_join_typed, 110, 40))
	lv.add_child(jr)
	if Lan.status != "":
		lv.add_child(UI.label(Lan.status, 14, UI.WARN))
	var right := UI.panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(right)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 8)
	right.add_child(rv)
	rv.add_child(UI.section("Open fights"))
	if Lan.games.is_empty():
		rv.add_child(UI.label("Looking on this network... (if a firewall blocks it, type the host PC's address on the left)", 14, UI.MUTED))
	for key in Lan.games:
		var g: Dictionary = Lan.games[key]
		var gr := HBoxContainer.new()
		gr.add_theme_constant_override("separation", 10)
		var gl := UI.label("%s's fight  ·  %d player%s  ·  %s%s" % [g["name"], g["players"], "" if g["players"] == 1 else "s",
				g["mode"], "  ·  playing" if g["playing"] else ""], 15, UI.TEXT, false, false)
		gl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		gr.add_child(gl)
		var jb := UI.button("Join", _lan_join.bind(str(g["server"]), str(key)), 110, 38)
		jb.disabled = g["playing"]
		gr.add_child(jb)
		rv.add_child(gr)
	var bottom := HBoxContainer.new()
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back", _lan_back, 160, 50))


func _lan_changed() -> void:
	if _on_lan and is_inside_tree() and not Lan.in_match:
		_lan()


func _lan_name(t: String) -> void:
	Lan.my_name = t
	Session.prefs["lan_name"] = t
	Session.save_prefs()


func _lan_set_addr(t: String) -> void:
	_lan_addr = t


func _lan_host() -> void:
	Lan.host(Lan.my_name)
	_lan()


func _lan_join(server: String, room_id: String) -> void:
	Lan.join(server, room_id, Lan.my_name)
	_lan()


func _lan_join_typed() -> void:
	Lan.find_at(_lan_addr)


func _lan_back() -> void:
	_on_lan = false
	Lan.stop_finding()
	_main()


func _lan_leave() -> void:
	Lan.leave("")
	Lan.status = ""
	_lan()


const LAN_MODES := [["ffa", "Free-for-all"], ["teams", "Two teams"]]


func _lan_lobby() -> void:
	Lan.stop_finding()
	_screen = "fight lobby"
	_clear()
	var host_name: String = str(Lan.players.get(Lan.host_id, {}).get("name", "the host"))
	_title("Multiplayer fight · %s" % ("you host" if Lan.is_host() else host_name + " hosts"),
			Lan.status if Lan.status != "" else "Waiting for players.")
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 20)
	_root.add_child(row)
	var left := UI.panel()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(left)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 8)
	left.add_child(lv)
	var teams: bool = Lan.settings.get("mode", "ffa") == "teams"
	lv.add_child(UI.section("Players"))
	var ids: Array = Lan.players.keys()
	ids.sort()
	for pid in ids:
		var p: Dictionary = Lan.players[pid]
		var tag := "  (host)" if str(pid) == Lan.host_id else ""
		var me := "  · you" if str(pid) == Lan.my_id() else ""
		var team_txt: String = ("   " + ["Blue", "Red"][int(p["team"]) % 2]) if teams else ""
		lv.add_child(UI.label("%s%s%s%s" % [p["name"], tag, me, team_txt], 16,
				[UI.ACCENT, UI.PINK][int(p["team"]) % 2] if teams else UI.TEXT, false, false))
	if teams:
		var tr := HBoxContainer.new()
		tr.add_child(UI.label("Your team:", 14, UI.MUTED, false, false))
		tr.add_child(UI.button("Blue", Lan.set_my_team.bind(0), 100, 38))
		tr.add_child(UI.button("Red", Lan.set_my_team.bind(1), 100, 38))
		lv.add_child(tr)
	lv.add_child(UI.label("AI fighters (they run on the host's PC, with the host's AI models)", 14, UI.MUTED))
	var ais: Array = Lan.settings.get("ais", [])
	if ais.is_empty():
		lv.add_child(UI.label("none", 14, UI.MUTED))
	for i in ais.size():
		var a: Dictionary = ais[i]
		var ar := HBoxContainer.new()
		var al := UI.label("%s%s" % [a["ai"].get("label", "AI"), ("   " + ["Blue", "Red"][int(a["team"]) % 2]) if teams else ""],

				15, UI.TEXT, false, false)
		al.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		al.clip_text = true
		ar.add_child(al)
		if Lan.is_host():
			if teams:
				ar.add_child(UI.button("Team", _lan_ai_team.bind(i), 80, 34))
			ar.add_child(UI.button("Remove", Lan.remove_ai.bind(i), 100, 34))
		lv.add_child(ar)
	if Lan.is_host():
		lv.add_child(UI.button("+ Add an AI fighter", _picker.bind(-2), 0, 42))
	var right := UI.panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(right)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 8)
	right.add_child(rv)
	rv.add_child(UI.section("Rules" + ("" if Lan.is_host() else " (the host chooses)"), UI.PINK))
	var s: Dictionary = Lan.settings
	var specs := [["Mode", "mode", LAN_MODES.map(func(m): return m[1]), LAN_MODES.map(func(m): return m[0])],
			["First to", "kills", KILLS.map(func(k): return "%d kills" % k), KILLS],
			["Time limit", "round_s", TIMES.map(func(t): return t[1]), TIMES.map(func(t): return t[0])],
			["Map", "map", MAPS.map(func(mp): return mp[1]), MAPS.map(func(mp): return mp[0])],
			["How AIs with a model play", "control", CONTROLS.map(func(c): return c[1]), CONTROLS.map(func(c): return c[0])]]
	for spec in specs:
		rv.add_child(UI.caption(spec[0], UI.MUTED))
		var values: Array = spec[3]
		var idx := maxi(0, values.find(s.get(spec[1])))
		var ch := UI.choice(spec[2], idx, _lan_rule.bind(spec[1], values))
		if not Lan.is_host():
			for b in ch.get_children():
				b.disabled = true
		rv.add_child(ch)
	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 12)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Leave", _lan_leave, 160, 50))
	var hint := UI.label("" if Lan.is_host() else "The host starts the match.", 14, UI.MUTED)
	hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bottom.add_child(hint)
	if Lan.is_host():
		var start := UI.primary(UI.button("Start the match", _lan_start, 260, 50))
		start.disabled = Lan.players.size() + ais.size() < 2
		bottom.add_child(start)


func _lan_rule(idx: int, key: String, values: Array) -> void:
	Lan.set_setting(key, values[idx])


func _lan_ai_team(i: int) -> void:
	var a: Dictionary = Lan.settings["ais"][i]
	a["team"] = 1 - int(a["team"])
	Lan.set_setting("ais", Lan.settings["ais"])


func _lan_start() -> void:
	Lan.start_match()


func _result_text(r: Dictionary) -> String:
	var lines := ["Last match: %s" % r.get("title", "")]
	for f in r.get("fighters", []):
		lines.append("%s  %d kills  %d deaths" % [f.get("name", "?"), int(f.get("kills", 0)), int(f.get("deaths", 0))])
	return "\n".join(lines)


# --------------------------------------------------------------- setup
func _slot_labels() -> Array:
	match mode:
		"duel":
			return ["Opponent"]
		"commander":
			return ["Commander"]
		"ffa", "watch":
			var out := []
			for i in n_ai[mode]:
				out.append("AI %d" % (i + 1))
			return out
		"teams":
			var n: int = 2 + int(opts["team_size"])
			var out := []
			for i in n - 1:
				out.append("Teammate" if n == 2 else "Teammate %d" % (i + 1))
			for i in n:
				out.append("Opponent %d" % (i + 1))
			return out
	return []


func _choice_id(i: int) -> String:
	var key := "%s:%d" % [mode, i]
	if choices.has(key):
		return choices[key]
	return "none"


func _profile(pid: String) -> Dictionary:
	for p in ais:
		if p["id"] == pid:
			return p
	return {}


func _setup(m: String) -> void:
	mode = m
	_screen = "match setup"
	_clear()
	_title(MODES[m][0], MODES[m][2])
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 20)
	_root.add_child(row)
	var left := UI.panel()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left.size_flags_stretch_ratio = 1.3
	row.add_child(left)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 8)
	left.add_child(lv)
	lv.add_child(UI.section("Who commands the aliens" if m == "commander" else "Fighters"))
	if m in ["duel", "ffa", "teams"]:
		lv.add_child(UI.mono("YOU  ·  the soldier, keyboard and mouse", 13, UI.MUTED))
	var problems := []
	var labels := _slot_labels()
	for i in labels.size():
		var p := _profile(_choice_id(i))
		var slot := PanelContainer.new()
		var red := p.is_empty()
		var sb := UI.box(Color(0.01, 0.02, 0.035, 0.75), Color(1.0, 0.28, 0.4, 0.45) if red else Color(0.0, 0.85, 1.0, 0.16), 8, 1, 12)
		sb.border_width_left = 2
		slot.add_theme_stylebox_override("panel", sb)
		var r := HBoxContainer.new()
		r.add_theme_constant_override("separation", 12)
		slot.add_child(r)
		var tag := UI.caption(labels[i], UI.PINK if labels[i].begins_with("Opponent") else UI.ACCENT, 12)
		tag.custom_minimum_size.x = 110
		r.add_child(tag)
		var name_l := UI.label(p.get("label", "not available right now: pick another"), 15,
				UI.TEXT if not red else UI.BAD, true, false)
		name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		name_l.clip_text = true
		name_l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		r.add_child(name_l)
		if red:
			problems.append(labels[i])
		else:
			var k: Array = UI.KIND.get(p["kind"], ["", UI.MUTED])
			r.add_child(UI.chip(k[0], k[1]))
		r.add_child(UI.button("Change", _picker.bind(i), 100, 32))
		lv.add_child(slot)
	if m in ["ffa", "watch"]:
		var rr := HBoxContainer.new()
		var lo := 1 if m == "ffa" else 2
		var hi := 5 if m == "ffa" else 6
		rr.add_child(UI.button("+ Add an AI", _change_count.bind(m, 1, lo, hi), 150, 38))
		rr.add_child(UI.button("- Remove one", _change_count.bind(m, -1, lo, hi), 150, 38))
		lv.add_child(rr)
	var right := UI.panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(right)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 4)
	right.add_child(rv)
	rv.add_child(UI.section("Rules", UI.PINK))
	var rows := []
	if m == "commander":
		var best := _commander_best()
		opts["level"] = mini(int(opts["level"]), 1)   # older prefs had three level choices
		rows.append(["Start at", "level", ["Level 1", "Continue  ·  level %d of 10" % best if best > 1 else "Continue  ·  level 1 (nothing cleared yet)"]])
	else:
		rows.append(["AI aim and reflexes", "difficulty", DIFFICULTY.map(func(d): return d[0])])
		rows.append(["First to", "kills", KILLS.map(func(k): return "%d kills" % k)])
		rows.append(["How AIs with a model play", "control", CONTROLS.map(func(c): return c[1])])
	rows.append(["Time limit", "time", TIMES.map(func(t): return t[1])])
	rows.append(["Map", "map", MAPS.map(func(mp): return mp[1])])
	if m == "teams":
		rows.append(["Team size", "team_size", ["2 vs 2", "3 vs 3"]])
	if m == "watch":
		rows.append(["Format", "split", ["Everyone for themselves", "Two teams"]])
	if m != "watch":
		rows.append(["Camera", "camera", ["Third person", "First person"]])
	for spec in rows:
		var cap := UI.caption(spec[0], UI.MUTED, 11)
		cap.custom_minimum_size.y = 20
		cap.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
		rv.add_child(cap)
		var key: String = spec[1]
		rv.add_child(UI.choice(spec[2], int(opts[key]), _set_opt.bind(key)))
	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 12)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back", _main, 160, 50))
	var hint := UI.label("", 14, UI.BAD if not problems.is_empty() else UI.WARN)
	hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hint.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	var cloud := []
	for i in labels.size():
		var p := _profile(_choice_id(i))
		if p.get("kind", "") == "cloud":
			cloud.append(p.get("label", ""))
	if not problems.is_empty():
		hint.text = "Choose another AI for: " + ", ".join(problems)
	elif not cloud.is_empty():
		hint.text = "While you play, short text summaries of the match are sent to the cloud AIs you picked."
	bottom.add_child(hint)
	var start := UI.primary(UI.button("Start match", _start, 240, 50))
	start.disabled = not problems.is_empty()
	bottom.add_child(start)


func _change_count(m: String, step: int, lo: int, hi: int) -> void:
	n_ai[m] = clampi(int(n_ai[m]) + step, lo, hi)
	_save_prefs()
	_setup(m)


func _set_opt(idx: int, key: String) -> void:
	opts[key] = idx
	_save_prefs()
	if key == "team_size":
		_setup(mode)


func _back_from_picker() -> void:
	if pick_slot == -2:
		_lan()
	elif pick_slot >= 0:
		_setup(mode)
	else:
		_main()


func _refresh_picker() -> void:
	await _refresh()
	_picker(pick_slot)


func _pick(idx: int) -> void:
	picked = ais[idx]["id"]
	_picker(pick_slot)


# -------------------------------------------------------------- picker
func _picker(slot: int) -> void:
	pick_slot = slot
	_screen = "ai models"
	_clear()
	if slot >= 0:
		_title("Choose the AI for: %s" % _slot_labels()[slot], "Model files and local servers run on this PC. Cloud AIs use your API key.")
	elif slot == -2:
		_title("Add an AI fighter", "It runs on this PC (the host), with this PC's AI models.")
	else:
		_title("AI models", "Everything found on this PC, and the cloud AIs you added. Test any of them.")
	if picked == "" or _profile(picked).is_empty():
		picked = _choice_id(slot) if slot >= 0 else "none"
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 20)
	_root.add_child(row)
	var scroll := ScrollContainer.new()
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.size_flags_stretch_ratio = 1.4
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	row.add_child(scroll)
	var list := VBoxContainer.new()
	list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	list.add_theme_constant_override("separation", 6)
	scroll.add_child(list)
	var group := ButtonGroup.new()
	for i in ais.size():
		list.add_child(_ai_row(ais[i], i, group))
	var detail := UI.panel()
	detail.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(detail)
	var dv := VBoxContainer.new()
	dv.add_theme_constant_override("separation", 8)
	detail.add_child(dv)
	var p := _profile(picked)
	if not p.is_empty():
		var k: Array = UI.KIND.get(p["kind"], ["", UI.MUTED])
		dv.add_child(UI.caption("SELECTED", UI.MUTED, 11))
		dv.add_child(UI.label(p["label"], 20, UI.TEXT, true))
		dv.add_child(UI.chip(k[0], k[1], 12))
		var about := {"none": "Built-in playbook: no language model, instant, works offline.",
				"gguf": "Model file: runs inside the AI service with llama.cpp (on the GPU when there is one).",
				"server": "A model server running on this PC.",
				"cloud": "A hosted model, called with your API key (kept in Windows Credential Manager)."}
		dv.add_child(UI.label(about.get(p["kind"], ""), 14, UI.MUTED))
		if p["kind"] == "cloud":
			dv.add_child(UI.label("While you play, a short text summary of the match is sent to this provider every few seconds.", 13, UI.WARN))
		dv.add_child(_test_view(p["id"]))
		var spacer := Control.new()
		spacer.size_flags_vertical = Control.SIZE_EXPAND_FILL
		dv.add_child(spacer)
		var btns := HBoxContainer.new()
		btns.add_theme_constant_override("separation", 10)
		var test := UI.button("Test it", _test.bind(p["id"]), 150, 44)
		test.disabled = tests.get(p["id"]) is String
		btns.add_child(test)
		if p["kind"] == "cloud":
			btns.add_child(UI.danger(UI.button("Remove", _remove.bind(p["id"]), 130, 44)))
		dv.add_child(btns)
		if pick_slot >= 0 or pick_slot == -2:
			dv.add_child(UI.primary(UI.button("Add to the party" if pick_slot == -2 else "Use this AI", _use.bind(p["id"]), 0, 48)))
	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 12)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back", _back_from_picker, 160, 50))
	bottom.add_child(UI.button("+ Download a model", _catalog.bind(pick_slot), 240, 50))
	bottom.add_child(UI.button("+ Add a cloud AI", _cloud_form, 220, 50))
	bottom.add_child(UI.button("Refresh", _refresh_picker, 140, 50))


func _ai_row(p: Dictionary, idx: int, group: ButtonGroup) -> Button:
	# One AI in the picker: a toggle button holding its name, kind, measured speed and note.
	var b := Button.new()
	b.toggle_mode = true
	b.button_group = group
	b.button_pressed = p["id"] == picked
	b.custom_minimum_size = Vector2(0, 62)
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.pressed.connect(_pick.bind(idx))
	var k: Array = UI.KIND.get(p["kind"], ["", UI.MUTED])
	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.offset_left = 14
	v.offset_right = -12
	v.offset_top = 7
	v.offset_bottom = -6
	v.add_theme_constant_override("separation", 2)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(v)
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 10)
	top.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(top)
	var name_l := UI.label(str(p["label"]), 15, UI.TEXT, true, false)
	name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	name_l.clip_text = true
	name_l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	var speed := _speed_text(str(p["id"]))
	var parts := [name_l]
	if speed != "":
		parts.append(UI.mono(speed, 12, UI.ACCENT))
	parts.append(UI.chip(k[0], k[1]))
	for c in parts:
		c.mouse_filter = Control.MOUSE_FILTER_IGNORE
		top.add_child(c)
	var note := UI.label(str(p.get("note", "")), 12, UI.MUTED, false, false)
	note.clip_text = true
	note.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	note.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(note)
	return b


func _test_view(pid: String) -> Control:
	var v := VBoxContainer.new()
	var r = tests.get(pid)
	v.add_theme_constant_override("separation", 4)
	if r == null:
		v.add_child(UI.label("Not tested yet. \"Test it\" asks the AI about real game situations.", 14, UI.MUTED))
		return v
	if r is String:
		v.add_child(UI.label("Testing... (a slow model can take a minute, the first load longer)", 15, UI.ACCENT))
		return v
	v.add_child(UI.caption("TEST RESULTS", UI.MUTED, 11))
	if r.has("_error") or r.has("error"):
		v.add_child(UI.label("Test failed: %s" % r.get("_error", r.get("error", "")), 14, UI.BAD))
		return v
	if r.has("note") and not r.has("pilot"):
		v.add_child(UI.label(str(r["note"]), 14, UI.GOOD))
		return v
	for item in [["As a fighter", r.get("pilot", {})], ["As a commander", r.get("commander", {})], ["Pressing keys", r.get("keys", {})]]:
		var d: Dictionary = item[1]
		if d.is_empty():
			continue
		var ok := int(d.get("valid", 0))
		var n := int(d.get("states", 0))
		var line := "%s: %d of %d answers usable" % [item[0], ok, n]
		if d.get("p50_s") != null:
			line += ", %.1f s each" % float(d["p50_s"])
		if d.get("first_key_p50_s") != null:
			line += ", first key %.0f ms" % (float(d["first_key_p50_s"]) * 1000.0)
		v.add_child(UI.label(line, 15, UI.GOOD if ok == n else (UI.WARN if ok > 0 else UI.BAD), true))
		var err := str(d.get("first_error", ""))
		if err != "":
			v.add_child(UI.label(err, 13, UI.MUTED))
		if d.get("note", "") != "":
			v.add_child(UI.label(str(d["note"]), 13, UI.WARN))
	var say := str(r.get("pilot", {}).get("sample_say", ""))
	if say != "":
		v.add_child(UI.label("It said: \u201c%s\u201d" % say, 14, UI.VIOLET.lightened(0.3)))
	return v


func _test(pid: String) -> void:
	tests[pid] = "running"
	_picker(pick_slot)
	var control: String = CONTROLS[int(opts["control"])][0]
	var r: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/local/ais/test", {"id": pid, "control": control}, 600.0)
	tests[pid] = r
	_remember_speed(pid, r)
	Sfx.ui("confirm" if bool(r.get("ok", false)) else "error", -4.0)
	if is_inside_tree():
		_picker(pick_slot)


func _remember_speed(pid: String, r: Dictionary) -> void:
	# Keep each model's last measured speed (from "Test it") for the AI list.
	var s := {}
	var pilot: Dictionary = r.get("pilot", {}) if r.get("pilot") is Dictionary else {}
	var keys: Dictionary = r.get("keys", {}) if r.get("keys") is Dictionary else {}
	if pilot.get("p50_s") != null:
		s["answer"] = float(pilot["p50_s"])
	if keys.get("first_key_p50_s") != null:
		s["first_key"] = float(keys["first_key_p50_s"])
	if s.is_empty():
		return
	var all: Dictionary = Session.prefs.get("speeds", {})
	all[pid] = s
	Session.prefs["speeds"] = all
	Session.save_prefs()


func _speed_text(pid: String) -> String:
	var s = Session.prefs.get("speeds", {}).get(pid)
	if not (s is Dictionary) or s.is_empty():
		return ""
	var parts := []
	if s.has("answer"):
		parts.append("answer %s" % _secs(float(s["answer"])))
	if s.has("first_key"):
		parts.append("first key %s" % _secs(float(s["first_key"])))
	return "speed: " + " · ".join(parts)


static func _secs(x: float) -> String:
	return ("%d ms" % int(round(x * 1000.0))) if x < 1.0 else ("%.1f s" % x)


func _remove(pid: String) -> void:
	await Session.request(HTTPClient.METHOD_POST, "/local/ais/remove", {"id": pid})
	picked = "none"
	await _refresh()
	_picker(pick_slot)


func _use(pid: String) -> void:
	if pick_slot == -2:                               # an AI fighter for the LAN party
		Lan.add_ai(_profile(pid), 1)
		_lan()
		return
	choices["%s:%d" % [mode, pick_slot]] = pid
	_save_prefs()
	_setup(mode)


# ---------------------------------------------------------- cloud form
func _cloud_form() -> void:
	_screen = "cloud ai"
	_clear()
	_title("Add a cloud AI", "Your key is saved in this PC's credential store (not in a file) and sent only to the provider you choose.")
	if _cloud.is_empty():
		_cloud = {"preset": "openai", "key": "", "url": "", "model": "", "models": [], "status": "", "status_col": UI.MUTED}
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 20)
	_root.add_child(row)
	var form := UI.panel()
	form.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(form)
	var fv := VBoxContainer.new()
	fv.add_theme_constant_override("separation", 8)
	form.add_child(fv)
	fv.add_child(UI.caption("Provider", UI.MUTED))
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 6)
	var group := ButtonGroup.new()
	for preset in (cloud_presets if not cloud_presets.is_empty() else ["openai"]):
		var b := Button.new()
		b.text = cloud_names.get(preset, preset)
		b.toggle_mode = true
		b.button_group = group
		b.button_pressed = preset == _cloud["preset"]
		b.custom_minimum_size = Vector2(150, 38)
		b.pressed.connect(_set_preset.bind(preset))
		grid.add_child(b)
	fv.add_child(grid)
	fv.add_child(UI.caption("API key" + (" (if the server needs one)" if _cloud["preset"] == "custom" else ""), UI.MUTED))
	var key := LineEdit.new()
	key.secret = true
	key.placeholder_text = "paste your key (leave empty to keep the saved one)"
	key.text = _cloud["key"]
	key.text_changed.connect(func(t): _cloud["key"] = t)
	fv.add_child(key)
	if _cloud["preset"] == "custom":
		fv.add_child(UI.caption("Server URL", UI.MUTED))
		var url := LineEdit.new()
		url.placeholder_text = "http://192.168.1.20:8000/v1"
		url.text = _cloud["url"]
		url.text_changed.connect(func(t): _cloud["url"] = t)
		fv.add_child(url)
	fv.add_child(UI.caption("Model", UI.MUTED))
	var mrow := HBoxContainer.new()
	mrow.add_theme_constant_override("separation", 8)
	var model := LineEdit.new()
	model.placeholder_text = "model name, e.g. from \"List models\""
	model.text = _cloud["model"]
	model.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	model.text_changed.connect(func(t): _cloud["model"] = t)
	mrow.add_child(model)
	mrow.add_child(UI.button("List models", _list_models, 150, 40))
	fv.add_child(mrow)
	fv.add_child(UI.label("While you play, a short text summary of the match (positions, health, score) is sent every few seconds. Nothing about you personally is sent.", 13, UI.WARN))
	fv.add_child(UI.label(_cloud["status"], 14, _cloud["status_col"]))
	var mlist := ItemList.new()
	mlist.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mlist.custom_minimum_size = Vector2(380, 0)
	var filt: String = str(_cloud["model"]).to_lower()
	var shown := []
	for mname in _cloud["models"]:
		if filt == "" or filt in str(mname).to_lower():
			shown.append(mname)
			mlist.add_item(str(mname))
	mlist.item_selected.connect(_choose_model.bind(shown))
	row.add_child(mlist)
	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 12)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back", func(): _picker(pick_slot), 160, 50))
	var save := UI.primary(UI.button("Save and test", _save_cloud, 240, 50))
	bottom.add_child(save)


func _set_preset(preset: String) -> void:
	_cloud["preset"] = preset
	_cloud["models"] = []
	_cloud_form()


func _choose_model(idx: int, shown: Array) -> void:
	_cloud["model"] = shown[idx]
	_cloud_form()


func _list_models() -> void:
	_cloud["status"] = "Asking the provider which models your key can use..."
	_cloud["status_col"] = UI.ACCENT
	_cloud_form()
	var r: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/local/models", {"preset": _cloud["preset"],
			"base_url": _cloud["url"] if _cloud["url"] != "" else null, "api_key": _cloud["key"] if _cloud["key"] != "" else null}, 30.0)
	if r.has("_error"):
		_cloud["status"] = str(r["_error"])
		_cloud["status_col"] = UI.BAD
		_cloud["models"] = []
	else:
		_cloud["models"] = r.get("models", [])
		_cloud["status"] = "%d models available. Click one to choose it." % _cloud["models"].size()
		_cloud["status_col"] = UI.GOOD
	_cloud_form()


func _save_cloud() -> void:
	if str(_cloud["model"]).strip_edges() == "":
		_cloud["status"] = "Choose a model first."
		_cloud["status_col"] = UI.WARN
		_cloud_form()
		return
	var r: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/local/ais/cloud", {"preset": _cloud["preset"],
			"model": _cloud["model"], "base_url": _cloud["url"] if _cloud["url"] != "" else null,
			"api_key": _cloud["key"] if _cloud["key"] != "" else null}, 30.0)
	if r.has("_error"):
		_cloud["status"] = str(r["_error"])
		_cloud["status_col"] = UI.BAD
		_cloud_form()
		return
	var pid: String = r["profile"]["id"]
	_cloud = {}
	await _refresh()
	picked = pid
	_test(pid)


# ------------------------------------------------------- model catalog
# Models to download from Hugging Face and run on this PC (server/local_api.py /local/catalog,
# client/model_catalog.py). The screen polls the service while a download runs, updating the progress
# bar in place, and rebuilds itself only when a model's state changes.
var _cat := {}                        # the last /local/catalog answer
var _cat_slot := -1                   # where "Use this model" goes: a picker slot (-1: the AI models list)
var _cat_refs := {}                   # model id -> {"bar": ProgressBar, "info": Label}
var _cat_sig := ""
var _cat_confirm := ""                # a model waiting for the second click on Delete
var _cat_msg := ""
var _cat_polling := false


func _catalog(back_slot: int) -> void:
	_cat_slot = back_slot
	_cat_confirm = ""
	_cat_msg = ""
	_screen = "model catalog"
	_cat_draw()
	await _cat_fetch()
	if _screen == "model catalog" and is_inside_tree():
		_cat_draw()
	_cat_poll()


func _cat_fetch() -> void:
	var r: Dictionary = await Session.request(HTTPClient.METHOD_GET, "/local/catalog")
	if r.has("_error"):
		_cat_msg = "Could not read the catalog: %s" % r["_error"]
		return
	_cat = r


func _cat_busy() -> bool:
	for m in _cat.get("models", []):
		var j = m.get("job")
		if j is Dictionary and str(j.get("state", "")) in ["starting", "downloading", "verifying"]:
			return true
	return false


func _cat_signature() -> String:
	var parts := [_cat_confirm, _cat_msg]
	for m in _cat.get("models", []):
		var j = m.get("job")
		parts.append("%s:%s:%s:%s" % [m["id"], str(j.get("state", "")) if j is Dictionary else "", m["installed"],
				int(m.get("partial", 0)) > 0])
	return "|".join(parts)


func _cat_poll() -> void:
	if _cat_polling:
		return
	_cat_polling = true
	while _screen == "model catalog" and is_inside_tree():
		await get_tree().create_timer(0.5).timeout
		if _screen != "model catalog" or not _cat_busy():
			break                                    # actions that start a download call this again
		await _cat_fetch()
		if _screen != "model catalog":
			break
		if not _cat_busy():
			await _refresh()                         # the new model joins the AI list
			Sfx.ui("confirm", -4.0)
		if _cat_signature() != _cat_sig:
			_cat_draw()
		else:
			_cat_update()
	_cat_polling = false


func _cat_draw() -> void:
	_clear()
	_cat_refs.clear()
	_cat_sig = _cat_signature()
	_title("Model catalog", "Download a language model and run it on this PC: no API key, and no internet once it is downloaded. Every model here was checked to load in this game; \"Test it\" shows how well it plays.")
	var sysinfo: Dictionary = _cat.get("system", {})
	var pc := HBoxContainer.new()
	pc.add_theme_constant_override("separation", 18)
	_root.add_child(pc)
	pc.add_child(UI.caption("THIS PC", UI.PINK, 12))
	if _cat.is_empty():
		pc.add_child(UI.mono("reading the catalog...", 13, UI.MUTED))
	else:
		var gpu := str(sysinfo.get("gpu", ""))
		pc.add_child(UI.mono("GPU  %s" % (("%s  ·  %.0f GB" % [gpu, float(sysinfo.get("vram_gb", 0))]) if gpu != "" else "no NVIDIA GPU found"), 13, UI.TEXT))
		pc.add_child(UI.mono("RAM  %.0f GB" % float(sysinfo.get("ram_gb", 0)), 13, UI.TEXT))
		pc.add_child(UI.mono("DISK  %.0f GB free" % (float(_cat.get("disk_free", 0)) / 1e9), 13, UI.TEXT))
	if _cat_msg != "":
		_root.add_child(UI.label(_cat_msg, 14, UI.BAD))
	var gap := Control.new()
	gap.custom_minimum_size.y = 6
	_root.add_child(gap)
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_root.add_child(scroll)
	var grid := GridContainer.new()
	grid.columns = 2
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	grid.add_theme_constant_override("h_separation", 14)
	grid.add_theme_constant_override("v_separation", 14)
	scroll.add_child(grid)
	var busy := _cat_busy()
	for m in _cat.get("models", []):
		grid.add_child(_cat_card(m, busy))
	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 12)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back", _cat_back, 160, 50))
	bottom.add_child(UI.button("Open the models folder", _cat_open_folder, 260, 50))
	var hint := UI.label("* estimated from the size; \"Test it\" measures it. Downloads come from Hugging Face and are checked (SHA-256). You can leave this screen while a download runs.", 13, UI.MUTED)
	hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bottom.add_child(hint)


func _cat_card(m: Dictionary, busy: bool) -> Control:
	var fit := str(m.get("fit", ""))
	var fit_col: Color = {"gpu": UI.GOOD, "cpu": UI.WARN, "no": UI.BAD}.get(fit, UI.MUTED)
	var card := PanelContainer.new()
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var sb := UI.glow(UI.box(Color(0.02, 0.03, 0.055, 0.86), Color(0.0, 0.85, 1.0, 0.45) if m["installed"] else UI.EDGE, 14, 1, 16),
			Color(0, 0, 0, 0.4), 10)
	sb.border_width_left = 3
	sb.border_color = Color(0.0, 0.94, 1.0, 0.7) if m["installed"] else Color(fit_col.r, fit_col.g, fit_col.b, 0.35)
	card.add_theme_stylebox_override("panel", sb)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 5)
	card.add_child(v)
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 8)
	v.add_child(top)
	var name_l := UI.label(str(m["name"]), 17, UI.TEXT, true, false)
	name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	name_l.clip_text = true
	top.add_child(name_l)
	if str(m.get("tag", "")) != "":
		top.add_child(UI.chip(str(m["tag"]), UI.PINK))
	if m["installed"]:
		top.add_child(UI.chip("installed", UI.ACCENT))
	v.add_child(UI.mono("%s  ·  %s  ·  %s  ·  %.1f GB  ·  %s" % [str(m["maker"]).to_upper(), m["params"], m["quant"],
			float(m["size"]) / 1e9, str(m["license"]).to_upper()], 12, UI.MUTED))
	var about := UI.label(str(m["about"]), 14, UI.TEXT)
	about.custom_minimum_size.x = 380
	v.add_child(about)
	var fr := HBoxContainer.new()
	fr.add_theme_constant_override("separation", 8)
	var dot := ColorRect.new()
	dot.color = fit_col
	dot.custom_minimum_size = Vector2(7, 7)
	dot.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	fr.add_child(dot)
	var fl := UI.label(str(m.get("fit_text", "")), 13, fit_col, false, true)
	fl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	fr.add_child(fl)
	fr.add_child(UI.mono("SPEED  %s*" % str(m.get("speed", "?")).to_upper(), 12, UI.MUTED))
	v.add_child(fr)
	var act := HBoxContainer.new()
	act.add_theme_constant_override("separation", 10)
	v.add_child(act)
	var j = m.get("job")
	var state: String = str(j.get("state", "")) if j is Dictionary else ""
	var gb := float(m["size"]) / 1e9
	if state in ["starting", "downloading", "verifying"]:
		var bar := ProgressBar.new()
		bar.min_value = 0.0
		bar.max_value = 1.0
		bar.step = 0.001
		bar.custom_minimum_size = Vector2(0, 22)
		bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		act.add_child(bar)
		var info := UI.mono("", 12, UI.ACCENT)
		info.custom_minimum_size.x = 170
		act.add_child(info)
		act.add_child(UI.button("Cancel", _cat_cancel.bind(m["id"]), 100, 38))
		_cat_refs[m["id"]] = {"bar": bar, "info": info}
		_cat_fill(m)
	elif m["installed"]:
		var use := UI.button("Use this model", _cat_use.bind(m), 0, 40)
		use.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		act.add_child(use)
		var del := UI.danger(UI.button("Click again to delete" if _cat_confirm == m["id"] else "Delete",
				_cat_delete.bind(m["id"]), 200 if _cat_confirm == m["id"] else 110, 40))
		act.add_child(del)
	else:
		var part := int(m.get("partial", 0))
		var text := ("Resume  ·  %.1f of %.1f GB" % [part / 1e9, gb]) if part > 0 else ("Download  ·  %.1f GB" % gb)
		if state == "error":
			v.add_child(UI.label(str(j.get("error", "")), 13, UI.BAD))
		var dl := UI.button(text, _cat_download.bind(m["id"]), 0, 40)
		dl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		dl.disabled = busy
		if busy:
			dl.tooltip_text = "One download at a time"
		act.add_child(dl)
	return card


func _cat_fill(m: Dictionary) -> void:
	var refs: Dictionary = _cat_refs.get(m["id"], {})
	var j = m.get("job")
	if refs.is_empty() or not (j is Dictionary):
		return
	var total := maxf(1.0, float(j.get("total", 1)))
	refs["bar"].value = float(j.get("done", 0)) / total
	match str(j.get("state", "")):
		"verifying":
			refs["info"].text = "CHECKING THE FILE..."
		"starting":
			refs["info"].text = "CONNECTING..."
		_:
			var speed := float(j.get("speed", 0)) / 1e6
			var eta = j.get("eta_s")
			refs["info"].text = "%.1f MB/s%s" % [speed, ("  ·  %d:%02d left" % [int(eta) / 60, int(eta) % 60]) if eta != null else ""]


func _cat_update() -> void:
	for m in _cat.get("models", []):
		_cat_fill(m)


func _cat_download(model_id: String) -> void:
	_cat_msg = ""
	var r: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/local/catalog/download", {"id": model_id}, 30.0)
	if r.has("_error"):
		_cat_msg = str(r["_error"])
	await _cat_fetch()
	if _screen == "model catalog":
		_cat_draw()
		_cat_poll()


func _cat_cancel(model_id: String) -> void:
	await Session.request(HTTPClient.METHOD_POST, "/local/catalog/cancel", {"id": model_id})
	await get_tree().create_timer(0.3).timeout
	await _cat_fetch()
	if _screen == "model catalog":
		_cat_draw()


func _cat_delete(model_id: String) -> void:
	if _cat_confirm != model_id:                     # the first click only asks
		_cat_confirm = model_id
		_cat_draw()
		return
	_cat_confirm = ""
	var r: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/local/catalog/delete", {"id": model_id}, 30.0)
	_cat_msg = str(r["_error"]) if r.has("_error") else ""
	await _cat_fetch()
	await _refresh()
	if _screen == "model catalog":
		_cat_draw()


func _cat_use(m: Dictionary) -> void:
	await _refresh()
	picked = str(m["profile"])
	_picker(_cat_slot if (_cat_slot >= 0 or _cat_slot == -2) else -1)


func _cat_back() -> void:
	if _cat_slot >= 0 or _cat_slot == -2:
		_picker(_cat_slot)
	else:
		_main()


func _cat_open_folder() -> void:
	var dir := ProjectSettings.globalize_path("res://").path_join("../models").simplify_path()
	DirAccess.make_dir_recursive_absolute(dir)
	OS.shell_open(dir)


# --------------------------------------------------------------- start
func _start() -> void:
	var labels := _slot_labels()
	var slots := []
	for i in labels.size():
		slots.append({"label": labels[i], "ai": _profile(_choice_id(i))})
	Session.config = {"mode": mode, "slots": slots, "rules": {
			"skill": DIFFICULTY[int(opts["difficulty"])][1], "kills": KILLS[int(opts["kills"])],
			"round_s": TIMES[int(opts["time"])][0], "control": CONTROLS[int(opts["control"])][0],
			"camera": "TPS" if int(opts["camera"]) == 0 else "FPS", "team_size": 2 + int(opts["team_size"]),
			"split": int(opts["split"]) == 1, "level": _commander_best() if int(opts["level"]) == 1 else 1,
			"map": MAPS[int(opts["map"]) % MAPS.size()][0]}}
	if mode == "commander":
		get_tree().change_scene_to_file("res://scenes/main.tscn")
	else:
		get_tree().change_scene_to_file("res://scenes/arena.tscn")


# --------------------------------------------------------------- prefs
func _commander_best() -> int:
	# the highest commander level unlocked (main.gd saves it after each cleared level)
	var c = Session.prefs.get("commander", {})
	return clampi(int(c.get("best", 1)), 1, 10) if typeof(c) == TYPE_DICTIONARY else 1


func _load_prefs() -> void:
	var p: Dictionary = Session.prefs
	if p.has("opts"):
		for k in p["opts"]:
			opts[k] = int(p["opts"][k])
	if p.has("choices"):
		choices = p["choices"]
	if p.has("n_ai"):
		for k in p["n_ai"]:
			n_ai[k] = int(p["n_ai"][k])


func _save_prefs() -> void:
	Session.prefs["opts"] = opts                  # merged: Session keeps other choices (full screen) there
	Session.prefs["choices"] = choices
	Session.prefs["n_ai"] = n_ai
	Session.save_prefs()
