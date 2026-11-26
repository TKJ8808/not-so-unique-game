# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-864a32d8625f1d8a8d4f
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
	"story": ["Architect Story", "Dynamic AI-directed campaign with VEX-09",
		"Lead Subject Zero and companion VEX-09 through evolving 3D sectors. An AI Director reads how you fight, reshapes worlds and lighting, adapts enemy tactics, and confronts your choices."],
}
const ORDER := ["duel", "commander", "ffa", "teams", "watch"]
const DIFFICULTY := [["Easy", 0.35], ["Normal", 0.6], ["Hard", 0.85]]
const KILLS := [0, 3, 5, 10, 25]
const TIMES := [[60.0, "1m"], [180.0, "3m"], [300.0, "5m"], [600.0, "10m"]]
const CONTROLS := [["tactics", "Tactical + Reflexes"], ["keys", "Keys (Benchmark)"], ["hybrid", "Hybrid KNN (Benchmark)"]]

var ais: Array = []                   # profiles from the service
var cloud_presets: Array = []
var cloud_names: Dictionary = {}
var mode := "duel"
var n_ai := {"ffa": 3, "watch": 2}
var opts := {"difficulty": 1, "kills": 2, "time": 1, "kills_target": 5, "time_s": 180,
		"control": 0, "camera": 0, "team_size": 0, "split": 0, "level": 0, "map": 0,
		"story_tier": 2, "story_death": 0, "story_seed": 10472}
const STORY_TIERS := [["Offline Fallback", "OFFLINE_FALLBACK"], ["Tiny CPU (0.5B)", "TINY_CPU"], ["Full Architect", "FULL_ARCHITECT"]]
const STORY_DEATHS := [["Retry w/ Memory", "RETRY_WITH_MEMORY"], ["Fail Forward", "FAIL_FORWARD"]]
const MAPS := [["city", "City streets"], ["wilds", "Open hills"]]
var choices := {}                     # "mode:slot" -> profile id
var tests := {}                       # profile id -> result (or "running")
var pick_slot := -1
var picked := ""                      # profile id selected in the picker
var _root: Control
var _veil: ColorRect
var _status: Label
var _status_dot: ColorRect
var _cloud := {}
var _story_manual_none := {}
var _story_adv_open := false
var _cmp_a_id := ""
var _cmp_b_id := ""
var _cmp_back := "setup"
const MODE_TAGS := {"duel": "01  ·  1 VS 1", "commander": "02  ·  AI SQUAD", "ffa": "03  ·  UP TO 6 FIGHTERS",
		"teams": "04  ·  2V2 / 3V3", "watch": "05  ·  SPECTATE", "story": "FEATURED CAMPAIGN  ·  AI STORY"}


func _ready() -> void:
	theme = UI.theme()
	set_anchors_preset(Control.PRESET_FULL_RECT)
	UI.backdrop(self, true, true, true)
	_veil = ColorRect.new()
	_veil.color = Color(0.014, 0.016, 0.022, 0.0)
	_veil.set_anchors_preset(Control.PRESET_FULL_RECT)
	_veil.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_veil)
	Sfx.ambience("ambient_menu")
	var margin := MarginContainer.new()
	margin.set_anchors_preset(Control.PRESET_FULL_RECT)
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, {"left": 48, "right": 48, "top": 24, "bottom": 42}[side])
	add_child(margin)
	_root = VBoxContainer.new()
	_root.add_theme_constant_override("separation", 8)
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
	bar.add_child(UI.mono("BY TARUN KUMAR JAIN   ·   [Q / E] TABS   ·   F11 FULL SCREEN", 11, UI.DIM))   # owner (AUTHORS.md)
	_load_prefs()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_main()
	if Lan.role != "":
		_lan()                                       # back from a LAN match: the party screen
	await _connect()
	if _on_lan and Lan.role != "":
		_lan()
	elif bool(Session.story_session.get("open_comparator", false)):
		var prefer_cid := str(Session.story_session.get("last_campaign_id", ""))
		Session.story_session.erase("open_comparator")
		_cmp_back = "main"
		_chronicle_comparator(prefer_cid)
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
	for step in [["main", _main], ["settings", _settings], ["setup_duel", _setup.bind("duel")], ["setup_teams", _setup.bind("teams")],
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
	var ov: Node = UI.show_loading(self, "FORGING BATTLEGROUND", "Waking AI fighters: Qwen2.5 1.5B, Gemini...", 0.68)
	for _i in 8:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("%s_loading.png" % prefix)
	ov.queue_free()
	await get_tree().process_frame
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
	_auto_select_story_ais()
	_status.text = "AI SERVICE ONLINE  ·  %d AIs FOUND  ·  127.0.0.1:%d" % [ais.size(), Session.PORT]
	_status_dot.color = UI.GOOD
	var hwr: Dictionary = await Session.request(HTTPClient.METHOD_GET, "/local/hardware")
	if not hwr.has("_error"):
		_hw = hwr


func _hw_prof(d: Dictionary) -> Dictionary:
	var sub = d.get("profile", d)
	return sub if sub is Dictionary else d


func _clear() -> void:
	for c in _root.get_children():
		c.queue_free()
	if _veil != null:
		_veil.color.a = 0.0 if _screen == "main" else 0.78


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		var focus := get_viewport().gui_get_focus_owner()
		if focus is LineEdit or focus is TextEdit:
			return
		var top_tabs := ["main", "ai models", "model catalog", "multiplayer", "settings"]
		var idx := top_tabs.find(_screen)
		if idx >= 0 and (event.physical_keycode == KEY_Q or event.physical_keycode == KEY_E):
			var next_idx := (idx + (1 if event.physical_keycode == KEY_E else -1) + top_tabs.size()) % top_tabs.size()
			Sfx.ui("click", -8.0)
			match top_tabs[next_idx]:
				"main": _main()
				"ai models": _picker(-1)
				"model catalog": _catalog(-1)
				"multiplayer": _lan()
				"settings": _settings()
			get_viewport().set_input_as_handled()


func _top_nav(active: String) -> void:
	var nav := HBoxContainer.new()
	nav.add_theme_constant_override("separation", 8)
	_root.add_child(nav)
	nav.add_child(UI.logo(24))
	var sp1 := Control.new()
	sp1.custom_minimum_size.x = 10
	nav.add_child(sp1)
	for item in [["main", "Play", _main], ["ai models", "AI Models", _picker.bind(-1)],
			["model catalog", "Catalog", _catalog.bind(-1)], ["multiplayer", "Multiplayer", _lan],
			["settings", "Settings", _settings]]:
		var cb: Callable = item[2]
		nav.add_child(UI.tab_button(item[1], active == item[0], func():
			Sfx.ui("click", -8.0)
			cb.call()))
	var sp2 := Control.new()
	sp2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	nav.add_child(sp2)
	var models := 0
	for p in ais:
		if p.get("kind", "") != "none":
			models += 1
	nav.add_child(UI.chip("%d AI%s READY" % [models, "" if models == 1 else "S"], UI.GOOD if models > 0 else UI.WARN, 10))
	nav.add_child(UI.button("Quit", func(): get_tree().quit(), 64, 32))
	var rule := HSeparator.new()
	_root.add_child(rule)


func _settings() -> void:
	_screen = "settings"
	_clear()
	_top_nav("settings")
	_title("System & Visual Settings", "Tune rendering quality, display output, audio channels, and camera controls. Apply presets cleanly for smooth GPU + local AI performance.")
	UI.build_settings_view(_root, _hw)
	UI.reveal(_root, 8.0, 0.14)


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
	s.custom_minimum_size.x = 320
	s.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_root.add_child(s)
	var gap := Control.new()
	gap.custom_minimum_size.y = 10
	_root.add_child(gap)


# ---------------------------------------------------------------- main
var _screen := "main"
var _hover_mode := "story"
var _dossier_tag: Label
var _dossier_title: Label
var _dossier_desc: Label


func _main() -> void:
	_screen = "main"
	_clear()
	_top_nav("main")
	var sub_cap := UI.caption("REALM OF ADAPTIVE COMBAT  //  STORY & ARENA", UI.GOLD, 12)
	_root.add_child(sub_cap)
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 24)
	_root.add_child(row)
	var left := VBoxContainer.new()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left.size_flags_stretch_ratio = 1.12
	left.add_theme_constant_override("separation", 8)
	row.add_child(left)
	left.add_child(_story_hero_card())
	left.add_child(UI.section("Classic Arena Modes", UI.ACCENT))
	var grid := GridContainer.new()
	grid.columns = 2
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	grid.add_theme_constant_override("h_separation", 10)
	grid.add_theme_constant_override("v_separation", 8)
	left.add_child(grid)
	for m in ORDER:
		grid.add_child(_mode_card(m))
	var bottom_row := HBoxContainer.new()
	bottom_row.add_theme_constant_override("separation", 14)
	left.add_child(bottom_row)
	var dossier := UI.panel()
	dossier.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bottom_row.add_child(dossier)
	var dv := VBoxContainer.new()
	dv.add_theme_constant_override("separation", 4)
	dossier.add_child(dv)
	_dossier_tag = UI.caption("", UI.GOLD, 11)
	_dossier_title = UI.heading("", 17, UI.TEXT)
	_dossier_desc = UI.label("", 13, UI.MUTED)
	dv.add_child(_dossier_tag)
	dv.add_child(_dossier_title)
	dv.add_child(_dossier_desc)
	_show_dossier(_hover_mode)
	if not Session.last_result.is_empty():
		var last := UI.panel()
		last.custom_minimum_size.x = 240
		var lv := VBoxContainer.new()
		lv.add_theme_constant_override("separation", 4)
		last.add_child(lv)
		lv.add_child(UI.caption("LAST MATCH", UI.ACCENT, 11))
		lv.add_child(UI.label(_result_text(Session.last_result), 13, UI.MUTED))
		bottom_row.add_child(last)
	var hero_gap := Control.new()
	hero_gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hero_gap.size_flags_stretch_ratio = 0.88
	hero_gap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(hero_gap)
	UI.reveal(_root, 10.0, 0.16)


func _story_hero_card() -> Button:
	var card := Button.new()
	card.custom_minimum_size = Vector2(360, 102)
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var n := UI.glow(UI.box(Color(0.08, 0.065, 0.035, 0.92), Color(UI.GOLD.r, UI.GOLD.g, UI.GOLD.b, 0.55), 10, 1, 16),
			Color(UI.GOLD.r, UI.GOLD.g, UI.GOLD.b, 0.16), 10)
	n.border_width_left = 4
	card.add_theme_stylebox_override("normal", n)
	var h := UI.glow(UI.box(Color(0.14, 0.11, 0.05, 0.96), UI.GOLD, 10, 1, 16),
			Color(UI.GOLD.r, UI.GOLD.g, UI.GOLD.b, 0.36), 14)
	h.border_width_left = 5
	card.add_theme_stylebox_override("hover", h)
	card.add_theme_stylebox_override("pressed", h)
	card.mouse_entered.connect(func():
		_show_dossier("story")
		Sfx.ui("click", -18.0))
	card.focus_entered.connect(func(): _show_dossier("story"))
	card.pressed.connect(func():
		Sfx.ui("confirm", -6.0)
		_setup("story"))
	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.offset_left = 20
	v.offset_right = -18
	v.offset_top = 12
	v.offset_bottom = -10
	v.add_theme_constant_override("separation", 3)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(v)
	var top := HBoxContainer.new()
	top.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var cap := UI.caption(MODE_TAGS["story"], UI.GOLD, 11)
	cap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top.add_child(cap)
	var badge := UI.chip("CAMPAIGN", UI.GOLD, 10)
	badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top.add_child(badge)
	v.add_child(top)
	var title_l := UI.heading(MODES["story"][0], 21, UI.TEXT)
	title_l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var desc_l := UI.label(MODES["story"][1], 14, UI.MUTED, false, true)
	desc_l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(title_l)
	v.add_child(desc_l)
	return card


func _show_dossier(m: String) -> void:
	if _dossier_tag == null or not MODES.has(m):
		return
	_hover_mode = m
	_dossier_tag.text = "MODE DOSSIER  //  " + MODE_TAGS.get(m, "")
	_dossier_title.text = MODES[m][0].to_upper()
	_dossier_desc.text = MODES[m][2]


func _mode_card(m: String) -> Button:
	var card := Button.new()
	card.custom_minimum_size = Vector2(280, 82)
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var accent: Color = UI.GOLD if m in ["watch", "commander", "story"] else UI.ACCENT
	var n := UI.box(Color(0.036, 0.042, 0.058, 0.84), Color(accent.r, accent.g, accent.b, 0.28), 10, 1, 16)
	n.border_width_left = 3
	n.border_color = Color(accent.r, accent.g, accent.b, 0.55)
	card.add_theme_stylebox_override("normal", n)
	var h := UI.glow(UI.box(Color(0.10, 0.09, 0.06, 0.94), accent, 10, 1, 16),
			Color(accent.r, accent.g, accent.b, 0.28), 12)
	h.border_width_left = 4
	card.add_theme_stylebox_override("hover", h)
	card.add_theme_stylebox_override("pressed", h)
	card.mouse_entered.connect(func():
		_show_dossier(m)
		Sfx.ui("click", -18.0))
	card.focus_entered.connect(func(): _show_dossier(m))
	card.pressed.connect(func():
		Sfx.ui("confirm", -6.0)
		_setup(m))
	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.offset_left = 18
	v.offset_right = -14
	v.offset_top = 12
	v.offset_bottom = -10
	v.add_theme_constant_override("separation", 3)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(v)
	for l in [UI.caption(MODE_TAGS.get(m, ""), accent, 11), UI.heading(MODES[m][0], 18, UI.TEXT),
			UI.label(MODES[m][1], 13, UI.MUTED, false, true)]:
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
	_top_nav("multiplayer")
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
	_add_rule_caption(rv, "Kill target  (0 = no limit, most kills wins)")
	rv.add_child(_custom_kills_row(int(s.get("kills", 5)), Lan.is_host(), func(v: int): Lan.set_setting("kills", v)))
	_add_rule_caption(rv, "Time limit  (MM:SS, 90s, or minutes)")
	rv.add_child(_custom_time_row(int(round(float(s.get("round_s", 180.0)))), Lan.is_host(),
			func(v: int): Lan.set_setting("round_s", float(v))))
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
		"story":
			return ["Rival Fighters (AI Combat)", "Elder Mind (Story Director)"]
	return []


func _best_ready_llm() -> String:
	for pref_kind in ["gguf", "server", "cloud"]:
		var fallback_match := ""
		for p in ais:
			if str(p.get("kind", "none")) == pref_kind:
				var pid := str(p.get("id", ""))
				if pid == "" or pid == "none":
					continue
				if fallback_match == "":
					fallback_match = pid
				if not pid.to_lower().contains("0.5b"):
					return pid
		if fallback_match != "":
			return fallback_match
	return ""


func _auto_select_story_ais() -> void:
	var best := _best_ready_llm()
	if best == "":
		return
	var changed := false
	for slot in [1, 0]:
		var key := "story:%d" % slot
		if bool(_story_manual_none.get(key, false)):
			continue
		var cur := str(choices.get(key, "none"))
		if cur == "none" or _profile(cur).is_empty():
			choices[key] = best
			changed = true
	if changed:
		_save_prefs()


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
	if m == "story":
		_auto_select_story_ais()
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
	lv.add_child(UI.section("Who commands the aliens" if m == "commander" else ("AI Roles" if m == "story" else "Fighters")))
	if m == "story":
		var arch_id := _choice_id(1)
		var tier_idx := clampi(int(opts.get("story_tier", 2)), 0, STORY_TIERS.size() - 1)
		if arch_id == "none" or STORY_TIERS[tier_idx][1] == "OFFLINE_FALLBACK":
			var warn_pan := PanelContainer.new()
			warn_pan.add_theme_stylebox_override("panel", UI.box(Color(0.24, 0.06, 0.04, 0.92), UI.WARN, 8, 2, 10))
			warn_pan.add_child(UI.label("SCRIPTED MODE: No LLM loaded — select an AI model in Story Setup for live generation", 13, UI.WARN, true, true))
			lv.add_child(warn_pan)
	elif m in ["duel", "ffa", "teams"]:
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
		var tag := UI.caption(labels[i], UI.PINK if labels[i].begins_with("Opponent") or labels[i].begins_with("Elder") else UI.ACCENT, 12)
		tag.custom_minimum_size.x = 185 if m == "story" else 110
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
	if m == "story":
		var help := UI.panel()
		var hv := VBoxContainer.new()
		hv.add_theme_constant_override("separation", 4)
		help.add_child(hv)
		hv.add_child(UI.caption("HOW STORY AI WORKS", UI.GOLD, 11))
		hv.add_child(UI.label("· Elder Mind (Story Director): Generates each chapter's world, shaders, enemies, dialogue, and ending from how you play.", 13, UI.MUTED, false, true))
		hv.add_child(UI.label("· Rival Fighters (AI Combat): Controls enemy combat behavior in the arena (Playbook AI is instant; an LLM drives live tactics/keys).", 13, UI.MUTED, false, true))
		lv.add_child(help)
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
	rv.add_theme_constant_override("separation", 6)
	right.add_child(rv)
	rv.add_child(UI.section("Campaign Settings" if m == "story" else "Rules", UI.PINK))
	var rows := []
	if m == "commander":
		var best := _commander_best()
		opts["level"] = mini(int(opts["level"]), 1)   # older prefs had three level choices
		rows.append(["Start at", "level", ["Level 1", "Continue  ·  level %d of 10" % best if best > 1 else "Continue  ·  level 1 (nothing cleared yet)"]])
	elif m == "story":
		rows.append(["AI aim and reflexes", "difficulty", DIFFICULTY.map(func(d): return d[0])])
	else:
		rows.append(["AI aim and reflexes", "difficulty", DIFFICULTY.map(func(d): return d[0])])
		rows.append(["How AIs with a model play", "control", CONTROLS.map(func(c): return c[1])])
	if m != "story":
		rows.append(["Map", "map", MAPS.map(func(mp): return mp[1])])
	if m == "teams":
		rows.append(["Team size", "team_size", ["2 vs 2", "3 vs 3"]])
	if m == "watch":
		rows.append(["Format", "split", ["Everyone for themselves", "Two teams"]])
	if m != "watch":
		rows.append(["Camera", "camera", ["Third person", "First person"]])
	if m != "commander" and m != "story":
		_add_rule_caption(rv, "Kill target  (0 = most kills wins on time)")
		rv.add_child(_custom_kills_row(int(opts["kills_target"]), true, func(v: int):
			opts["kills_target"] = v
			_save_prefs()))
	if m != "story":
		_add_rule_caption(rv, "Time limit  (MM:SS, 90s, or minutes)")
		rv.add_child(_custom_time_row(int(opts["time_s"]), true, func(v: int):
			opts["time_s"] = v
			_save_prefs()))
	for spec in rows:
		_add_rule_caption(rv, spec[0])
		var key: String = spec[1]
		rv.add_child(UI.choice(spec[2], int(opts[key]), _set_opt.bind(key)))
	if m == "story":
		var cmp_btn := UI.button("Compare LLMs (Chronicle Comparator)", func():
			_cmp_back = "setup"
			_chronicle_comparator(), 0, 38)
		rv.add_child(cmp_btn)
		var adv_btn := UI.button("Advanced & Benchmark Options  " + ("▾" if _story_adv_open else "▸"), func():
			_story_adv_open = not _story_adv_open
			_setup("story"), 0, 34)
		rv.add_child(adv_btn)
		if _story_adv_open:
			var adv_pan := UI.panel()
			var av := VBoxContainer.new()
			av.add_theme_constant_override("separation", 4)
			adv_pan.add_child(av)
			_add_rule_caption(av, "Capability Tier")
			av.add_child(UI.choice(STORY_TIERS.map(func(t): return t[0]), clampi(int(opts.get("story_tier", 2)), 0, STORY_TIERS.size() - 1), _set_opt.bind("story_tier")))
			_add_rule_caption(av, "Death Policy")
			av.add_child(UI.choice(STORY_DEATHS.map(func(d): return d[0]), clampi(int(opts.get("story_death", 0)), 0, STORY_DEATHS.size() - 1), _set_opt.bind("story_death")))
			_add_rule_caption(av, "Seed Lock (identical seed = fair LLM comparison)")
			var s_edit := LineEdit.new()
			s_edit.text = str(int(opts.get("story_seed", 10472)))
			s_edit.custom_minimum_size = Vector2(140, 32)
			var commit_seed := func(txt: String):
				if txt.strip_edges().is_valid_int():
					opts["story_seed"] = clampi(int(txt.strip_edges()), 1, 999999)
					_save_prefs()
				s_edit.text = str(int(opts["story_seed"]))
			s_edit.text_submitted.connect(commit_seed)
			s_edit.focus_exited.connect(func(): commit_seed.call(s_edit.text))
			av.add_child(s_edit)
			rv.add_child(adv_pan)
	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 12)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back", _main, 160, 50))
	var hint := UI.label("", 14, UI.BAD if not problems.is_empty() else UI.WARN)
	hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hint.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	var cloud := []
	var local_n := 0
	var max_local := int(_hw_prof(_hw).get("max_local_fighters", 0))
	for i in labels.size():
		var p := _profile(_choice_id(i))
		if p.get("kind", "") == "cloud":
			cloud.append(p.get("label", ""))
		elif p.get("kind", "") == "gguf":
			local_n += 1
	if not problems.is_empty():
		hint.text = "Choose another AI for: " + ", ".join(problems)
	elif max_local > 0 and local_n > max_local:
		hint.text = "Tip: %d local models selected (this PC recommends up to %d — more may slow frames)." % [local_n, max_local]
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


func _add_rule_caption(parent: VBoxContainer, text: String) -> void:
	var cap := UI.caption(text, UI.MUTED, 11)
	cap.custom_minimum_size.y = 20
	cap.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	parent.add_child(cap)


static func _fmt_kills(k: int) -> String:
	return "No limit" if k <= 0 else str(k)


static func _parse_kills(raw: String, fallback: int) -> int:
	var t := raw.strip_edges().to_lower()
	if t in ["", "0", "none", "no limit", "nolimit", "unlimited", "off", "inf", "∞"]:
		return 0
	if t.is_valid_int():
		return clampi(int(t), 0, 999)
	return fallback


static func _fmt_time(sec: int) -> String:
	return "%d:%02d" % [sec / 60, sec % 60]


static func _parse_time_s(raw: String, fallback: int) -> int:
	var t := raw.strip_edges().to_lower().rstrip(" ")
	if ":" in t:
		var parts := t.split(":")
		if parts.size() == 2 and parts[0].is_valid_int() and parts[1].is_valid_int():
			return clampi(int(parts[0]) * 60 + int(parts[1]), 10, 3600)
	elif t.ends_with("s") and t.trim_suffix("s").strip_edges().is_valid_float():
		return clampi(int(round(float(t.trim_suffix("s")))), 10, 3600)
	elif t.trim_suffix("m").strip_edges().is_valid_float():
		return clampi(int(round(float(t.trim_suffix("m")) * 60.0)), 10, 3600)
	return fallback


func _custom_kills_row(initial: int, enabled: bool, on_change: Callable) -> HBoxContainer:
	var presets := KILLS.map(func(k): return [k, "No limit" if k == 0 else str(k)])
	return _custom_value_row(presets, clampi(initial, 0, 999), 1, 0, 999, enabled,
			_fmt_kills, _parse_kills, "Kills or 0", on_change)


func _custom_time_row(initial: int, enabled: bool, on_change: Callable) -> HBoxContainer:
	var presets := TIMES.map(func(t): return [int(t[0]), t[1]])
	return _custom_value_row(presets, clampi(initial, 10, 3600), 30, 10, 3600, enabled,
			_fmt_time, _parse_time_s, "MM:SS", on_change)


func _custom_value_row(presets: Array, initial: int, step: int, min_val: int, max_val: int, enabled: bool,
		fmt: Callable, parse: Callable, placeholder: String, on_change: Callable) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 5)
	var state := [initial]
	var btns := []
	var edit := LineEdit.new()
	var sync := func(val: int) -> void:
		state[0] = val
		edit.text = str(fmt.call(val))
		for entry in btns:
			(entry[0] as Button).set_pressed_no_signal(int(entry[1]) == val)
	var commit := func(val: int) -> void:
		val = clampi(val, min_val, max_val)
		if val == int(state[0]):
			sync.call(val)
			return
		sync.call(val)
		on_change.call(val)
	for p in presets:
		var v: int = int(p[0])
		var b := Button.new()
		b.text = str(p[1])
		b.toggle_mode = true
		b.button_pressed = v == initial
		b.disabled = not enabled
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.custom_minimum_size.y = 32
		b.add_theme_font_size_override("font_size", 14)
		b.pressed.connect(func(): commit.call(v))
		btns.append([b, v])
		row.add_child(b)
	var minus := UI.button("-", func(): commit.call(int(state[0]) - step), 32, 32)
	minus.disabled = not enabled
	row.add_child(minus)
	edit.text = str(fmt.call(initial))
	edit.placeholder_text = placeholder
	edit.alignment = HORIZONTAL_ALIGNMENT_CENTER
	edit.custom_minimum_size = Vector2(74, 32)
	edit.editable = enabled
	edit.add_theme_font_size_override("font_size", 14)
	edit.text_submitted.connect(func(txt: String): commit.call(int(parse.call(txt, int(state[0])))))
	edit.focus_exited.connect(func(): commit.call(int(parse.call(edit.text, int(state[0])))))
	row.add_child(edit)
	var plus := UI.button("+", func(): commit.call(int(state[0]) + step), 32, 32)
	plus.disabled = not enabled
	row.add_child(plus)
	return row


func _set_opt(idx: int, key: String) -> void:
	opts[key] = idx
	_save_prefs()
	if key == "team_size" or (mode == "story" and key == "story_tier"):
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
	if slot < 0:
		_top_nav("ai models")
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
	var key := "%s:%d" % [mode, pick_slot]
	choices[key] = pid
	if mode == "story":
		if pid == "none":
			_story_manual_none[key] = true
		else:
			_story_manual_none.erase(key)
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
var _hw := {}                         # cached /local/hardware response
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
	if r.get("hardware") is Dictionary:
		_hw = {"system": r.get("system", {}), "profile": r["hardware"]}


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
	if _cat_slot < 0:
		_top_nav("model catalog")
	_cat_refs.clear()
	_cat_sig = _cat_signature()
	_title("Model catalog", "Download a language model and run it on this PC: no API key, and no internet once it is downloaded. Every model here was checked to load in this game; \"Test it\" shows how well it plays.")
	var sysinfo: Dictionary = _cat.get("system", {})
	var prof: Dictionary = _hw_prof(_cat.get("hardware", _hw) if _cat.get("hardware") is Dictionary else _hw)
	var gpu := str(sysinfo.get("gpu", ""))
	var backend := str(sysinfo.get("backend", prof.get("backend", "cpu"))).to_upper()
	var pc := HBoxContainer.new()
	pc.add_theme_constant_override("separation", 18)
	_root.add_child(pc)
	pc.add_child(UI.caption("THIS PC", UI.PINK, 12))
	if _cat.is_empty():
		pc.add_child(UI.mono("reading the catalog...", 13, UI.MUTED))
	else:
		var gpu_txt := ("%s  ·  %.0f GB  [%s]" % [gpu, float(sysinfo.get("vram_gb", 0)), backend]) if gpu != "" else ("CPU only  [%s]" % backend)
		pc.add_child(UI.mono("GPU  %s" % gpu_txt, 13, UI.TEXT))
		var cores := int(sysinfo.get("cores", 0))
		var n_thr := int(prof.get("n_threads", 0))
		pc.add_child(UI.mono(("CPU  %d cores · %d thr" % [cores, n_thr]) if cores > 0 else ("CPU  %d thr" % n_thr), 13, UI.TEXT))
		pc.add_child(UI.mono("RAM  %.0f GB" % float(sysinfo.get("ram_gb", 0)), 13, UI.TEXT))
		pc.add_child(UI.mono("DISK  %.0f GB free" % (float(_cat.get("disk_free", 0)) / 1e9), 13, UI.TEXT))
		var tune := HBoxContainer.new()
		tune.add_theme_constant_override("separation", 14)
		_root.add_child(tune)
		tune.add_child(UI.caption("AUTO-TUNE", UI.GOOD if not prof.get("bench_results", {}).is_empty() else UI.GOLD, 12))
		var ngl := int(prof.get("n_gpu_layers", 0))
		var offload := "ALL GPU" if ngl < 0 else ("CPU ONLY" if ngl == 0 else "%d GPU LAYERS" % ngl)
		tune.add_child(UI.mono("%s  ·  REC %s  ·  MAX %d LOCAL FIGHTERS" % [
				offload, str(prof.get("recommended_model", prof.get("rec_model", "?"))), int(prof.get("max_local_fighters", 1))], 12, UI.MUTED))
	if _cat_msg != "":
		var ok_msg := _cat_msg.begins_with("Hardware") or _cat_msg.begins_with("GPU runner installed")
		_root.add_child(UI.label(_cat_msg, 14, UI.GOOD if ok_msg else UI.BAD))
	var gap := Control.new()
	gap.custom_minimum_size.y = 6
	_root.add_child(gap)
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_root.add_child(scroll)
	var grid := GridContainer.new()
	grid.columns = 2
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	grid.add_theme_constant_override("h_separation", 12)
	grid.add_theme_constant_override("v_separation", 12)
	scroll.add_child(grid)
	var busy := _cat_busy()
	var card_w := clampf((size.x - 130.0) * 0.48, 320.0, 560.0)
	for m in _cat.get("models", []):
		var c := _cat_card(m, busy)
		c.custom_minimum_size.x = card_w
		grid.add_child(c)
	scroll.resized.connect(func():
		var cw := clampf((scroll.size.x - 24.0) * 0.48, 300.0, 560.0)
		for child in grid.get_children():
			(child as Control).custom_minimum_size.x = cw)
	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 10)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back", _cat_back, 120, 46))
	bottom.add_child(UI.button("Models folder", _cat_open_folder, 175, 46))
	if not _cat.is_empty():
		bottom.add_child(UI.button("Run Auto-Tune", _cat_autotune, 155, 46))
		if gpu != "" and backend == "CPU" and not bool(sysinfo.get("llama_server", "") != ""):
			bottom.add_child(UI.button("Install GPU Runner", _cat_install_runner, 180, 46))
	var hint := UI.label("* estimated from size; \"Test it\" measures it. SHA-256 verified.", 12, UI.MUTED)
	hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bottom.add_child(hint)


func _cat_card(m: Dictionary, busy: bool) -> Control:
	var fit := str(m.get("fit", ""))
	var fit_col: Color = {"gpu": UI.GOOD, "cpu": UI.WARN, "no": UI.BAD}.get(fit, UI.MUTED)
	var card := PanelContainer.new()
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var sb := UI.glow(UI.box(Color(0.036, 0.040, 0.056, 0.88), UI.GOLD if m["installed"] else UI.EDGE, 10, 1, 14),
			Color(0, 0, 0, 0.45), 10)
	sb.border_width_left = 3
	sb.border_color = UI.ACCENT if m["installed"] else Color(fit_col.r, fit_col.g, fit_col.b, 0.45)
	card.add_theme_stylebox_override("panel", sb)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 5)
	card.add_child(v)
	var top := HBoxContainer.new()
	top.add_theme_constant_override("separation", 8)
	v.add_child(top)
	var name_l := UI.label(str(m["name"]), 16, UI.TEXT, true, false)
	name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	name_l.clip_text = true
	top.add_child(name_l)
	if str(m.get("tag", "")) != "":
		top.add_child(UI.chip(str(m["tag"]), UI.GOLD))
	if m["installed"]:
		top.add_child(UI.chip("installed", UI.ACCENT))
	var meta := UI.mono("%s  ·  %s  ·  %s  ·  %.1f GB  ·  %s" % [str(m["maker"]).to_upper(), m["params"], m["quant"],
			float(m["size"]) / 1e9, str(m["license"]).to_upper()], 11, UI.MUTED)
	meta.custom_minimum_size.x = 120
	meta.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	meta.clip_text = true
	meta.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	v.add_child(meta)
	var about := UI.label(str(m["about"]), 13, UI.TEXT)
	about.custom_minimum_size.x = 180
	about.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	v.add_child(about)
	var fr := HBoxContainer.new()
	fr.add_theme_constant_override("separation", 8)
	var dot := ColorRect.new()
	dot.color = fit_col
	dot.custom_minimum_size = Vector2(7, 7)
	dot.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	fr.add_child(dot)
	var fl := UI.label(str(m.get("fit_text", "")), 13, fit_col, false, true)
	fl.custom_minimum_size.x = 180
	fl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	fr.add_child(fl)
	fr.add_child(UI.mono("SPEED %s*" % str(m.get("speed", "?")).to_upper(), 11, UI.MUTED))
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


func _cat_autotune() -> void:
	_cat_msg = "Running hardware benchmark & auto-tune..."
	_cat_draw()
	var r: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/local/hardware/tune", {}, 120.0)
	_cat_msg = str(r["_error"]) if r.has("_error") else "Hardware profile calibrated."
	await _cat_fetch()
	await _refresh()
	if _screen == "model catalog":
		_cat_draw()


func _cat_install_runner() -> void:
	_cat_msg = "Installing Vulkan GPU runner (llama-server)..."
	_cat_draw()
	var r: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/local/catalog/install-runner", {}, 120.0)
	_cat_msg = str(r["_error"]) if r.has("_error") else "GPU runner installed."
	await _cat_fetch()
	await _refresh()
	if _screen == "model catalog":
		_cat_draw()


func _cat_back() -> void:
	if _cat_slot >= 0 or _cat_slot == -2:
		_picker(_cat_slot)
	else:
		_main()


func _cat_open_folder() -> void:
	var dir := ProjectSettings.globalize_path("res://").path_join("../models").simplify_path()
	DirAccess.make_dir_recursive_absolute(dir)
	OS.shell_open(dir)


func _profile_label(pid: String) -> String:
	if pid == "" or pid == "none":
		return "Playbook AI (Scripted)"
	var p := _profile(pid)
	if not p.is_empty():
		return str(p.get("short", p.get("label", pid)))
	return pid.get_file()


func _soul_summary(soul: Dictionary) -> String:
	var axes := [
		["mercy", "Merciful", "Ruthless"],
		["composure", "Composed", "Shaken"],
		["curiosity", "Inquisitive", "Direct"],
		["defiance", "Defiant", "Compliant"],
		["revenge", "Vengeful", "Forgiving"],
		["anger", "Wrathful", "Calm"],
	]
	var parts := []
	for spec in axes:
		var v := float(soul.get(spec[0], 0.0))
		if absf(v) >= 0.08:
			parts.append("%s (%+.2f)" % [spec[1] if v >= 0.0 else spec[2], v])
	return ", ".join(parts) if not parts.is_empty() else "Balanced / Neutral"


func _cmp_bar_row(title: String, pct: float, detail: String, color: Color) -> Control:
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 2)
	var top := HBoxContainer.new()
	var tl := UI.label(title, 13, UI.TEXT, true, false)
	tl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var dl := UI.mono(detail, 11, UI.MUTED)
	top.add_child(tl)
	top.add_child(dl)
	box.add_child(top)
	var bar := ProgressBar.new()
	bar.min_value = 0.0
	bar.max_value = 100.0
	bar.value = clampf(pct, 0.0, 100.0)
	bar.show_percentage = false
	bar.custom_minimum_size.y = 10
	bar.add_theme_stylebox_override("fill", UI.glow(UI.box(color, color.lightened(0.25), 3, 0, 0), Color(color.r, color.g, color.b, 0.35), 4))
	box.add_child(bar)
	return box


func _render_cmp_column(col: VBoxContainer, tag: String, data: Dictionary, accent: Color) -> void:
	for c in col.get_children():
		c.queue_free()
	var cid := str(data.get("campaign_id", "?"))
	var end_raw := str(data.get("ending_id", ""))
	var ending_txt := end_raw.replace("_", " ").capitalize() if end_raw != "" else "In Progress (%d ch)" % int(data.get("chapters_logged", 0))
	col.add_child(UI.section("%s · %s" % [tag, cid], accent))
	col.add_child(UI.label("Seed: %s   ·   Chapters: %d   ·   Ending: %s" % [
		str(data.get("seed", "?")), int(data.get("chapters_logged", 0)), ending_txt
	], 13, UI.TEXT, true, true))
	col.add_child(UI.label("Director: %s" % _profile_label(str(data.get("architect_profile", "none"))), 13, UI.ACCENT, false, true))
	col.add_child(UI.label("Combat AI: %s" % _profile_label(str(data.get("combat_profile", "none"))), 13, UI.MUTED, false, true))
	col.add_child(UI.label("Soul: %s" % _soul_summary(data.get("soul", {})), 12, UI.GOLD, false, true))
	var ax: Dictionary = data.get("axes", {})
	var m_iq: Dictionary = ax.get("motor_iq", {})
	var a_iq: Dictionary = ax.get("adaptive_memory", {})
	var s_iq: Dictionary = ax.get("strategic_iq", {})
	var g_iq: Dictionary = ax.get("gamemaster_iq", {})
	var hit_pct := float(m_iq.get("bot_hit_rate", 0.0)) * 100.0
	col.add_child(_cmp_bar_row("Motor Reflex", hit_pct,
			"%.0f%% hit · %sms" % [hit_pct, str(m_iq.get("first_key_p50_ms", "-"))], UI.ACCENT))
	var cache_pct := float(a_iq.get("final_cache_rate", 0.0)) * 100.0
	col.add_child(_cmp_bar_row("Adaptive Memory", cache_pct,
			"%.0f%% recall (%+.0f%%)" % [cache_pct, float(a_iq.get("cache_growth", 0.0)) * 100.0], UI.GOOD))
	var bouts := int(s_iq.get("commander_encounters", 0))
	var cmd_pct := (float(s_iq.get("commander_win_rate", 0.0)) if bouts > 0 else float(s_iq.get("player_win_rate", 0.0))) * 100.0
	col.add_child(_cmp_bar_row("Tactical Command", cmd_pct,
			"%.0f%% (%d bouts)" % [cmd_pct, bouts] if bouts > 0 else "%.0f%% player win" % cmd_pct, UI.PINK))
	var craft_pct := clampf((float(g_iq.get("structural_entropy", 0.0)) + float(g_iq.get("telemetry_grounding", 0.0))) * 50.0, 0.0, 100.0)
	col.add_child(_cmp_bar_row("World Crafting", craft_pct,
			"%.0f%% variety · mood: %s" % [float(g_iq.get("structural_entropy", 0.0)) * 100.0, str(g_iq.get("final_mood", "curious")).capitalize()], UI.GOLD))


func _chronicle_comparator(prefer_a_id := "") -> void:
	_screen = "chronicle comparator"
	_clear()
	_title("Chronicle Comparator", "Pick any two Story campaigns to compare AI models, endings, Soul tendencies, and 4 performance dimensions.")
	var sel_row := HBoxContainer.new()
	sel_row.add_theme_constant_override("separation", 12)
	_root.add_child(sel_row)
	var opt_a := OptionButton.new()
	opt_a.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	opt_a.custom_minimum_size.y = 36
	var opt_b := OptionButton.new()
	opt_b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	opt_b.custom_minimum_size.y = 36
	sel_row.add_child(UI.caption("CAMPAIGN A", UI.ACCENT, 11))
	sel_row.add_child(opt_a)
	sel_row.add_child(UI.caption("CAMPAIGN B", UI.GOLD, 11))
	sel_row.add_child(opt_b)

	var info_l := UI.label("Loading saved campaigns...", 14, UI.MUTED)
	_root.add_child(info_l)

	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_root.add_child(scroll)
	var cols := HBoxContainer.new()
	cols.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cols.add_theme_constant_override("separation", 16)
	scroll.add_child(cols)
	var pan_a := UI.panel()
	pan_a.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var col_a := VBoxContainer.new()
	col_a.add_theme_constant_override("separation", 6)
	pan_a.add_child(col_a)
	cols.add_child(pan_a)
	var pan_b := UI.panel()
	pan_b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var col_b := VBoxContainer.new()
	col_b.add_theme_constant_override("separation", 6)
	pan_b.add_child(col_b)
	cols.add_child(pan_b)

	var bottom := HBoxContainer.new()
	bottom.add_child(UI.button("Back", func():
		if _cmp_back == "main":
			_main()
		else:
			_setup("story"), 160, 46))
	_root.add_child(bottom)

	var r: Dictionary = await Session.request(HTTPClient.METHOD_GET, "/story/campaigns", null, 10.0)
	if not is_inside_tree() or _screen != "chronicle comparator":
		return
	var list: Array = r.get("campaigns", []) if not r.has("_error") else []
	if list.size() < 2:
		info_l.text = "Play at least 2 Architect Story campaigns to compare scorecards (%d found)." % list.size()
		return
	for item in list:
		var cid := str(item.get("campaign_id", ""))
		var lbl := "%s · %s (Seed %s, Ch %d)" % [
			_profile_label(str(item.get("architect_profile", "none"))), cid,
			str(item.get("seed", "?")), int(item.get("chapter_index", 1))
		]
		opt_a.add_item(lbl)
		opt_b.add_item(lbl)
	var idx_a := 0
	var idx_b := 1
	if prefer_a_id != "":
		_cmp_a_id = prefer_a_id
	for i in list.size():
		if str(list[i].get("campaign_id", "")) == _cmp_a_id:
			idx_a = i
		if str(list[i].get("campaign_id", "")) == _cmp_b_id:
			idx_b = i
	if idx_b == idx_a:
		idx_b = 1 if idx_a == 0 else 0
	opt_a.select(idx_a)
	opt_b.select(idx_b)

	var run_compare := func() -> void:
		var a_id := str(list[opt_a.selected].get("campaign_id", ""))
		var b_id := str(list[opt_b.selected].get("campaign_id", ""))
		_cmp_a_id = a_id
		_cmp_b_id = b_id
		info_l.text = "Comparing %s vs %s..." % [a_id, b_id]
		var cmp: Dictionary = await Session.request(HTTPClient.METHOD_GET, "/story/compare?a=%s&b=%s" % [a_id, b_id], null, 10.0)
		if not is_inside_tree() or _screen != "chronicle comparator":
			return
		if cmp.has("_error"):
			info_l.text = "Comparator error: " + str(cmp["_error"])
			return
		var locked := bool(cmp.get("seed_locked", false))
		info_l.text = "Seed Comparison: %s" % ("IDENTICAL SEED (Fair LLM Comparison)" if locked else "DIFFERENT SEEDS")
		info_l.add_theme_color_override("font_color", UI.GOOD if locked else UI.WARN)
		_render_cmp_column(col_a, "CAMPAIGN A", cmp.get("a", {}), UI.ACCENT)
		_render_cmp_column(col_b, "CAMPAIGN B", cmp.get("b", {}), UI.GOLD)

	opt_a.item_selected.connect(func(_idx: int): run_compare.call())
	opt_b.item_selected.connect(func(_idx: int): run_compare.call())
	await run_compare.call()


# --------------------------------------------------------------- start
func _start() -> void:
	if mode == "story":
		Session.last_story_result = {}
		Session.story_session = {
			"seed": clampi(int(opts.get("story_seed", 10472)), 1, 999999),
			"tier": STORY_TIERS[clampi(int(opts.get("story_tier", 2)), 0, STORY_TIERS.size() - 1)][1],
			"death_policy": STORY_DEATHS[clampi(int(opts.get("story_death", 0)), 0, STORY_DEATHS.size() - 1)][1],
			"combat_ai": _profile(_choice_id(0)),
			"architect_ai": _profile(_choice_id(1)),
			"skill": DIFFICULTY[int(opts["difficulty"])][1],
			"camera": "TPS" if int(opts["camera"]) == 0 else "FPS",
		}
		get_tree().change_scene_to_file("res://scenes/story.tscn")
		return
	var labels := _slot_labels()
	var slots := []
	for i in labels.size():
		slots.append({"label": labels[i], "ai": _profile(_choice_id(i))})
	Session.config = {"mode": mode, "slots": slots, "rules": {
			"skill": DIFFICULTY[int(opts["difficulty"])][1], "kills": clampi(int(opts["kills_target"]), 0, 999),
			"round_s": float(clampi(int(opts["time_s"]), 10, 3600)), "control": CONTROLS[int(opts["control"])][0],
			"camera": "TPS" if int(opts["camera"]) == 0 else "FPS", "team_size": 2 + int(opts["team_size"]),
			"split": int(opts["split"]) == 1, "level": _commander_best() if int(opts["level"]) == 1 else 1,
			"map": MAPS[int(opts["map"]) % MAPS.size()][0]}}
	var map_name: String = MAPS[int(opts["map"]) % MAPS.size()][1]
	UI.show_loading(self, "DEPLOYING TO " + map_name.to_upper(), "Initializing match environment & AI briefing...", 0.14)
	if DisplayServer.get_name() != "headless":
		await get_tree().process_frame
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
		# Upgrade older index-only preferences without losing saved choices.
		if not p["opts"].has("kills_target"):
			var old_k := [3, 5, 10]
			opts["kills_target"] = old_k[clampi(int(opts["kills"]), 0, old_k.size() - 1)]
		if not p["opts"].has("time_s"):
			var old_t := [120, 180, 300]
			opts["time_s"] = old_t[clampi(int(opts["time"]), 0, old_t.size() - 1)]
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
