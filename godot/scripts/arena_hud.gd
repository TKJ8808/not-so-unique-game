# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-db74a4f5a6e9d83e31c0
extends CanvasLayer
## The fighter match's screen: time and score, kill feed, a card for every AI fighter (its model,
## tactic, reason, and whether the model or the playbook chose it), what the AIs say, your health
## and ammo, the pause menu (Esc) and the results table. Commander mode's hud.gd extends it, so every
## mode and map has the same screen.

const UI := preload("res://scripts/ui_style.gd")
const FighterAI := preload("res://scripts/fighter_ai.gd")
const LatencyGraph := preload("res://scripts/latency_graph.gd")
const Crosshair := preload("res://scripts/crosshair.gd")
const FIRE_KICK_S := 0.12         # fire_timer starts at 0.15 s: above this, the shot was this frame or the last
const LABELS := {"RUSH": "Rushing in", "FLANK": "Flanking", "HOLD_COVER": "Holding cover", "SNIPE": "Sniping",
		"ADVANCE": "Advancing carefully", "RETREAT": "Falling back", "GRAB_PICKUP": "Going for a pickup"}

var _root: Control
var _top: Label
var _feed: VBoxContainer
var _cards: VBoxContainer
var _card_refs := {}              # fighter id -> {"panel", "title", "model", "tactic", "status"}
var _chat: VBoxContainer
var _hp: Label
var _hp_bar: ProgressBar
var _vitals: Control
var _ammo: Label
var _reserve: Label
var _ammo_box: Control
var _info: Label
var _cross: Control
var _center: Label
var _hint: Label
var _pause: PanelContainer
var _end: PanelContainer
var _loader = null
var _feed_items: Array = []       # [Label, expires]
var _chat_items: Array = []
var _clock := 0.0
var _next_cards := 0.0
var _hit_fx: ColorRect
var _hurt_a := 0.0
var _prev_hp := -1.0
var _arena_ref = null
var _telemetry_lab := false


func _ready() -> void:
	layer = 5
	process_mode = Node.PROCESS_MODE_ALWAYS
	_root = Control.new()
	_root.theme = UI.theme()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	if not Session.settings_changed.is_connected(_apply_hud_prefs):
		Session.settings_changed.connect(_apply_hud_prefs)
	UI.vignette(_root, 0.5)
	_hit_fx = ColorRect.new()
	_hit_fx.set_anchors_preset(Control.PRESET_FULL_RECT)
	_hit_fx.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hit_fx.color = Color(0.95, 0.12, 0.22, 0.0)
	_root.add_child(_hit_fx)
	_top = _shadow_label(20)
	_place(_top, Control.PRESET_CENTER_TOP, Vector2(-330, 10), Vector2(660, 0))
	_top.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_top.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_top.add_theme_font_override("font", UI.font("semibold"))
	var tp := UI.plate(0.66, Color(0.0, 0.85, 1.0, 0.3), 18)
	tp.border_width_top = 0
	tp.border_width_left = 0
	tp.border_width_right = 0
	tp.border_width_bottom = 2
	_top.add_theme_stylebox_override("normal", tp)
	_feed = VBoxContainer.new()
	_place(_feed, Control.PRESET_TOP_RIGHT, Vector2(-430, 84), Vector2(410, 200))
	_feed.alignment = BoxContainer.ALIGNMENT_BEGIN
	_feed.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_feed)
	_cards = VBoxContainer.new()
	_cards.position = Vector2(16, 84)                # below the score line
	_cards.custom_minimum_size = Vector2(320, 0)
	_cards.add_theme_constant_override("separation", 8)
	_cards.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_cards)
	_chat = VBoxContainer.new()
	_place(_chat, Control.PRESET_CENTER_BOTTOM, Vector2(-310, -250), Vector2(620, 150))   # clear of the cards
	_chat.alignment = BoxContainer.ALIGNMENT_END
	_chat.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_chat)
	# bottom left: health as a bar and a number, with the status line (parry, power-ups) under it
	var vit := VBoxContainer.new()
	vit.add_theme_constant_override("separation", 3)
	vit.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(vit, Control.PRESET_BOTTOM_LEFT, Vector2(24, -120), Vector2(700, 80))
	_root.add_child(vit)
	_vitals = vit
	var vrow := HBoxContainer.new()
	vrow.add_theme_constant_override("separation", 10)
	vrow.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vrow.custom_minimum_size.x = 340
	vrow.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	vit.add_child(vrow)
	var vcap := UI.caption("VITALS", UI.ACCENT, 11)
	vcap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vrow.add_child(vcap)
	_hp = UI.mono("", 26, UI.TEXT)
	_hp.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_shadow(_hp)
	vrow.add_child(_hp)
	_hp_bar = ProgressBar.new()
	_hp_bar.show_percentage = false
	_hp_bar.custom_minimum_size = Vector2(340, 10)
	_hp_bar.max_value = 100.0
	_hp_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hp_bar.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	vit.add_child(_hp_bar)
	_info = UI.label("", 13, UI.MUTED, true, false)
	_shadow(_info)
	vit.add_child(_info)
	# bottom right: rounds in the magazine (big) and in reserve
	var ab := VBoxContainer.new()
	ab.add_theme_constant_override("separation", 0)
	ab.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(ab, Control.PRESET_BOTTOM_RIGHT, Vector2(-300, -104), Vector2(276, 80))
	_root.add_child(ab)
	_ammo_box = ab
	var acap := UI.caption("AMMO", UI.PINK, 11)
	acap.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	ab.add_child(acap)
	var arow := HBoxContainer.new()
	arow.alignment = BoxContainer.ALIGNMENT_END
	arow.add_theme_constant_override("separation", 8)
	arow.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ab.add_child(arow)
	_ammo = UI.mono("", 44, UI.TEXT)
	_shadow(_ammo)
	arow.add_child(_ammo)
	_reserve = UI.mono("", 18, UI.MUTED)
	_reserve.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	_reserve.size_flags_vertical = Control.SIZE_SHRINK_END
	_shadow(_reserve)
	arow.add_child(_reserve)
	_cross = Crosshair.new()
	_place(_cross, Control.PRESET_CENTER, Vector2(-20, -20), Vector2(40, 40))
	_root.add_child(_cross)
	_center = _shadow_label(34)
	_place(_center, Control.PRESET_CENTER, Vector2(-450, -150), Vector2(900, 120))
	_center.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_center.add_theme_font_override("font", UI.font("display"))
	_center.add_theme_color_override("font_color", Color(0.92, 0.98, 1.0))
	_center.add_theme_color_override("font_outline_color", Color(0.0, 0.6, 0.75, 0.55))
	_center.add_theme_constant_override("outline_size", 6)
	_hint = _shadow_label(13)
	_place(_hint, Control.PRESET_CENTER_BOTTOM, Vector2(-600, -28), Vector2(1200, 22))
	_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_hint.add_theme_font_override("font", UI.font("mono"))
	_hint.add_theme_color_override("font_color", UI.MUTED)
	_hint.add_theme_constant_override("shadow_offset_x", 1)
	_hint.add_theme_constant_override("shadow_offset_y", 1)


var _bar_col := Color(0, 0, 0, 0)


func _set_bar_color(c: Color) -> void:
	if c == _bar_col:
		return
	_bar_col = c
	_hp_bar.add_theme_stylebox_override("fill", UI.glow(UI.box(c, c.lightened(0.3), 3, 0, 0), Color(c.r, c.g, c.b, 0.4), 6))


static func _place(c: Control, preset: int, offset: Vector2, size: Vector2) -> void:
	# Anchor to a screen corner/edge, then an offset rectangle from that anchor.
	c.set_anchors_preset(preset)
	c.offset_left = offset.x
	c.offset_top = offset.y
	c.offset_right = offset.x + size.x
	c.offset_bottom = offset.y + size.y


func _shadow_label(size: int) -> Label:
	var l := Label.new()
	l.add_theme_font_size_override("font_size", size)
	_shadow(l)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(l)
	return l


static func _shadow(l: Control) -> void:
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.85))
	l.add_theme_constant_override("shadow_offset_x", 2)
	l.add_theme_constant_override("shadow_offset_y", 2)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE


func hint(text: String) -> void:
	_hint.text = text


func center(text: String) -> void:
	_center.text = text


# ---------------------------------------------------------------- cards
func _is_story_mode(arena = null) -> bool:
	if arena != null:
		return str(arena.mode) == "story"
	if _arena_ref != null and is_instance_valid(_arena_ref):
		return str(_arena_ref.mode) == "story"
	return str(Session.config.get("mode", "")) == "story"


func _sync_cards_visibility() -> void:
	if _cards == null:
		return
	if _is_story_mode():
		_cards.visible = _telemetry_lab
	else:
		_cards.visible = not bool(Session.get_setting("hud_compact", false))


func _unhandled_input(event: InputEvent) -> void:
	if _is_story_mode() and event is InputEventKey and event.pressed and not event.echo and event.physical_keycode == KEY_F8:
		_telemetry_lab = not _telemetry_lab
		_sync_cards_visibility()
		feed("Telemetry Lab: %s" % ("ON" if _telemetry_lab else "OFF"), UI.ACCENT)
		get_viewport().set_input_as_handled()


func build_cards(fighters: Array) -> void:
	for c in _cards.get_children():
		c.queue_free()
	_card_refs.clear()
	_sync_cards_visibility()
	for f in fighters:
		if f.brain == null or (f.is_human and not f.brain.uses_model()):
			continue
		if f.brain.control_mode == "keys" and f.brain.uses_model():
			_key_card(f)
			continue
		var panel := PanelContainer.new()
		panel.add_theme_stylebox_override("panel", _card_box(f.color))
		panel.custom_minimum_size = Vector2(320, 0)
		panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var v := VBoxContainer.new()
		v.add_theme_constant_override("separation", 1)
		panel.add_child(v)
		var title := UI.label("", 15, f.color.lightened(0.25), true, false)
		var tactic := UI.label("", 14, UI.TEXT, false, false)
		tactic.clip_text = true
		tactic.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		tactic.custom_minimum_size.x = 300
		var status := UI.label("", 12, UI.MUTED, false, false)
		status.clip_text = true
		status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		status.custom_minimum_size.x = 300
		for l in [title, tactic, status]:
			l.mouse_filter = Control.MOUSE_FILTER_IGNORE
			v.add_child(l)
		var lat := {}
		if f.brain.uses_model():
			lat = _latency_row(v)
		_cards.add_child(panel)
		_card_refs[f.fid] = {"title": title, "tactic": tactic, "status": status, "lat": lat}


func _latency_row(parent: Container) -> Dictionary:
	# "latency  1.4 s · median 1.6 s · slowest 2.9 s · 12" and a bar graph of the recent answers.
	var text := UI.label("", 12, UI.MUTED, false, false)
	text.custom_minimum_size.x = 316
	text.clip_text = true
	text.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	text.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var graph = LatencyGraph.new()
	graph.custom_minimum_size = Vector2(316, 14)
	graph.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(text)
	parent.add_child(graph)
	return {"text": text, "graph": graph}


func _update_latency(ai, lat: Dictionary) -> void:
	if lat.is_empty():
		return
	var l: Dictionary = ai.latency()
	if int(l["n"]) == 0:
		lat["text"].text = "latency: no answer yet" if ai.model_ready else "latency: model loading"
		lat["text"].add_theme_color_override("font_color", UI.MUTED)
	else:
		var label := "first key" if l["what"] == "first key" else "latency"
		lat["text"].text = "%s: last %s · median %s · slowest %s" % [label, FighterAI.seconds(l["last"]),
				FighterAI.seconds(l["p50"]), FighterAI.seconds(l["p95"])]
		lat["text"].add_theme_color_override("font_color", LatencyGraph.speed_color(float(l["p50"])))
	lat["graph"].set_values(l["recent"])


static func _card_box(c: Color) -> StyleBoxFlat:
	# An AI card: dark glass, a thin edge in the fighter's colour and a stronger strip on the left.
	var s := UI.box(Color(0.01, 0.018, 0.035, 0.74), Color(c.r, c.g, c.b, 0.3), 10, 1, 11)
	s.border_width_left = 3
	s.border_color = Color(c.r, c.g, c.b, 0.55)
	return s


func _key_card(f) -> void:
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", _card_box(f.color))
	panel.custom_minimum_size = Vector2(340, 0)
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	panel.add_child(v)
	var top := HBoxContainer.new()
	var title := UI.label("", 15, f.color.lightened(0.25), true, false)
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var badge := UI.mono("", 12, UI.GOOD)
	top.add_child(title)
	top.add_child(badge)
	v.add_child(top)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 2)
	var off := UI.box(Color(0.04, 0.06, 0.1, 0.9), Color(0.0, 0.85, 1.0, 0.22), 4, 1, 0)
	var on := UI.glow(UI.box(f.color, f.color.lightened(0.5), 4, 1, 0), Color(f.color.r, f.color.g, f.color.b, 0.55), 5)
	var caps := {}
	for k in FighterAI.KEYBOARD:
		var cap := PanelContainer.new()
		cap.custom_minimum_size = Vector2(23, 25)
		cap.add_theme_stylebox_override("panel", off)
		cap.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var l := UI.mono(str(FighterAI.KEYS[k][0]), 13, UI.TEXT)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		cap.add_child(l)
		row.add_child(cap)
		caps[k] = [cap, l]
	v.add_child(row)
	var recent := UI.mono("", 13, UI.WARN)
	var status := UI.label("", 12, UI.MUTED, false, false)
	for l in [title, recent, status]:
		l.mouse_filter = Control.MOUSE_FILTER_IGNORE
		l.clip_text = true
		l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
	badge.custom_minimum_size.x = 86
	badge.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	recent.custom_minimum_size.x = 320
	status.custom_minimum_size.x = 320
	v.add_child(recent)
	v.add_child(status)
	var lat := _latency_row(v)
	_cards.add_child(panel)
	_card_refs[f.fid] = {"keys": true, "title": title, "badge": badge, "caps": caps, "on": on, "off": off,
			"recent": recent, "status": status, "lat": lat}


func _update_key_card(f, r: Dictionary) -> void:
	var ai = f.brain
	r["title"].text = "%s   %d K · %d D" % [f.fname, f.kills, f.deaths]
	var held: Array = ai.pressed if f.alive and ai.key_mode() and not ai.standing_in else []
	for k in r["caps"]:
		var lit := held.has(k)
		r["caps"][k][0].add_theme_stylebox_override("panel", r["on"] if lit else r["off"])
		r["caps"][k][1].add_theme_color_override("font_color", Color(0.04, 0.04, 0.08) if lit else UI.TEXT)
	var badge := "HYBRID" if ai.hybrid else "KEYS"
	var bcol := UI.GOOD
	if not ai.key_mode():
		badge = "NO MODEL"
		bcol = UI.BAD
	elif ai._from_cache and ai._current != null:
		badge = "CACHED"                     # the model's own earlier answer for a similar moment
		bcol = UI.ACCENT
	elif ai.standing_in:
		badge = "THINKING…"
		bcol = UI.WARN
	elif ai._keys_busy:
		badge = "PRESSING…"
		bcol = UI.ACCENT
	r["badge"].text = badge
	r["badge"].add_theme_color_override("font_color", bcol)
	var line := ""
	if not f.alive:
		line = "down, respawning..."
	elif not ai.key_mode():
		line = "lost its model: it stands still"
	elif ai.standing_in:
		line = "out of keys, waiting for the model..."
	else:
		line = " ".join(ai.recent_keys) if not ai.recent_keys.is_empty() else "waiting for the first key..."
	r["recent"].text = line
	var status := ""
	var failing := false
	if ai.model_error != "":
		status = "model not available: %s" % ai.model_error
		failing = true
	elif not ai.model_ready:
		status = "loading the model..."
	else:
		var ml: Array = ai.model_line()
		status = ml[0]
		failing = ml[1]
	r["status"].text = status
	r["status"].add_theme_color_override("font_color", UI.BAD if failing else UI.MUTED)
	_update_latency(ai, r["lat"])


func _update_cards(arena) -> void:
	for f in arena.fighters:
		if not _card_refs.has(f.fid):
			continue
		var r: Dictionary = _card_refs[f.fid]
		if r.has("keys"):
			_update_key_card(f, r)
			continue
		var ai = f.brain
		r["title"].text = "%s   %d K · %d D%s" % [f.fname, f.kills, f.deaths, "" if f.alive else "   down"]
		var src := "MODEL" if ai.source == "llm" else "PLAYBOOK"
		if ai.tactic == "WAIT":
			r["tactic"].text = "MODEL: waiting for its first call (it stands still)"
		else:
			r["tactic"].text = "%s: %s · %s" % [src, LABELS.get(ai.tactic, ai.tactic), ai.reason]
		r["tactic"].add_theme_color_override("font_color", UI.ACCENT if ai.source == "llm" else UI.TEXT)
		var status := ""
		var col := UI.MUTED
		if not ai.uses_model():
			status = "built-in playbook"
		elif ai.model_error != "":
			status = "lost its model: %s" % ai.model_error
			col = UI.BAD
		elif not ai.model_ready:
			status = "loading the model..."
			col = UI.WARN
		elif ai.last_error != "":
			status = ai.last_error
			col = UI.WARN
		elif ai.waiting and arena.t - ai.asked_t > 1.0:
			status = "model thinking (%.0f s)... keeps its last call meanwhile" % (arena.t - ai.asked_t)
		elif not ai.latencies.is_empty():
			status = "%d calls answered%s" % [ai.valid, (" · paced: asks every %.1f s (provider limit)" % ai.pace_s)
					if ai.pace_s > 0.05 else ""]
		else:
			status = "asking the model..."
		r["status"].text = status
		r["status"].add_theme_color_override("font_color", col)
		_update_latency(ai, r.get("lat", {}))


# ------------------------------------------------------------ messages
func feed(text: String, color := Color(1, 1, 1)) -> void:
	var l := UI.label(text, 14, color, true, false)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	l.custom_minimum_size.x = 410
	l.clip_text = true
	l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	var s := UI.plate(0.6, Color(0, 0, 0, 0), 10)
	s.border_width_right = 2
	s.border_color = Color(color.r, color.g, color.b, 0.8)
	s.content_margin_top = 3
	s.content_margin_bottom = 3
	l.add_theme_stylebox_override("normal", s)
	l.size_flags_horizontal = Control.SIZE_SHRINK_END
	_feed.add_child(l)
	_feed_items.append([l, _clock + 6.0])
	while _feed_items.size() > 6:
		_feed_items.pop_front()[0].queue_free()


func chat(who: String, color: Color, text: String) -> void:
	var l := RichTextLabel.new()
	l.bbcode_enabled = true
	l.fit_content = true
	l.scroll_active = false
	l.custom_minimum_size = Vector2(620, 0)
	l.add_theme_font_size_override("normal_font_size", 16)
	l.add_theme_font_size_override("bold_font_size", 16)
	l.add_theme_font_override("bold_font", UI.font("bold"))
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.9))
	l.add_theme_constant_override("shadow_offset_x", 1)
	l.add_theme_constant_override("shadow_offset_y", 1)
	var s := UI.plate(0.55, Color(0, 0, 0, 0), 12)
	s.border_width_left = 2
	s.border_color = Color(color.r, color.g, color.b, 0.8)
	l.add_theme_stylebox_override("normal", s)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	l.text = "[color=#%s][b]%s[/b][/color]  [color=#dfe9f5]%s[/color]" % [color.lightened(0.25).to_html(false),
			_escape(who).to_upper(), _escape(text)]
	_chat.add_child(l)
	_chat_items.append([l, _clock + 9.0])
	while _chat_items.size() > 4:
		_chat_items.pop_front()[0].queue_free()


func _escape(s: String) -> String:
	return s.replace("[", "(").replace("]", ")")


# -------------------------------------------------------------- update
func _story_objective_line(arena, bp: Dictionary) -> String:
	if arena.quest_engine != null and arena.quest_engine.steps.size() > 0:
		var idx := clampi(int(arena.quest_engine.step_idx), 0, arena.quest_engine.steps.size() - 1)
		return str(arena.quest_engine.steps[idx].get("title", "Complete chapter objective"))
	var obj: Dictionary = bp.get("objective", {})
	return str(obj.get("primary", "eliminate_all")).replace("_", " ").capitalize()


func update(delta: float, arena, me) -> void:
	_arena_ref = arena
	_tick(delta)
	var left: float = maxf(0.0, arena.round_s - arena.t)
	if arena.mode == "story":
		var ch_title := str(arena.story_blueprint.get("title", "Architect Story"))
		_top.text = "%d:%02d  ·  %s\n%s" % [int(left) / 60, int(left) % 60, ch_title,
				_story_objective_line(arena, arena.story_blueprint)]
		_sync_cards_visibility()
		if arena.human != null:
			_hint.text = "[F] Command VEX-09 · [E] Hack · [Shift] Sprint · [RMB] Scope · [K] Parry · [F8] Telemetry Lab"
		_hint.visible = true
	else:
		var goal := "most kills wins" if arena.kills_to_win <= 0 else ("first to %d kill%s" % [arena.kills_to_win,
				"" if arena.kills_to_win == 1 else "s"])
		_top.text = "%d:%02d  ·  %s\n%s" % [int(left) / 60, int(left) % 60, goal, arena.score_line()]
		_hint.visible = _clock < 12.0 or arena.human == null
	_vitals.visible = me != null
	_ammo_box.visible = me != null
	if me != null:
		var ups: String = me.powerups_text()
		var info := "%s%s   ·   %d kills · %d deaths%s" % ["PARRY READY" if me.parry_cooldown <= 0.0 else "parry...",
				"   ·   crouched" if me.crouching else "", me.kills, me.deaths, ("   ·   " + ups) if ups != "" else ""]
		_show_vitals(me.hp, me.max_hp, me.color if me.shield_t <= 0.0 else UI.VIOLET, me.ammo, me.reserve,
				me.reload_timer > 0.0, info, me.alive and not me.scoped and not arena.paused and arena.state == "PLAYING",
				me.fire_timer > FIRE_KICK_S)
	else:
		_info.text = ""
		_cross.visible = false
	if _clock >= _next_cards:
		_next_cards = _clock + 0.25
		_update_cards(arena)


func hitmarker() -> void:
	_cross.hit()


func _tick(delta: float) -> void:
	# The HUD's clock, and the kill feed and chat lines that have been up long enough.
	_clock += delta
	if _hurt_a > 0.0:
		_hurt_a = maxf(0.0, _hurt_a - delta * 2.8)
		_hit_fx.color.a = _hurt_a * 0.28
	for list in [_feed_items, _chat_items]:
		while not list.is_empty() and _clock >= float(list[0][1]):
			list.pop_front()[0].queue_free()


func _show_vitals(hp_now: float, hp_max: float, bar: Color, mag: int, spare: int, reloading: bool, info: String,
		aim: bool, fired: bool) -> void:
	# Bottom left: health bar and number (red when low) and the status line; bottom right: ammo.
	if _prev_hp >= 0.0 and hp_now < _prev_hp - 0.5:
		_hurt_a = 1.0
	_prev_hp = hp_now if hp_now > 0.0 else -1.0
	var hp := maxf(0.0, hp_now)
	var low: bool = hp < 35.0
	_hp.text = "%d" % int(hp)
	_hp.add_theme_color_override("font_color", UI.BAD if low else UI.TEXT)
	_hp_bar.max_value = hp_max
	_hp_bar.value = hp
	_set_bar_color(UI.BAD if low else bar)
	_ammo.text = "%02d" % mag if not reloading else "··"
	_ammo.add_theme_color_override("font_color", UI.WARN if reloading or mag <= 5 else UI.TEXT)
	_reserve.text = "/ %d" % spare if not reloading else "RELOADING"
	_info.text = info
	_cross.visible = aim
	if fired and aim:
		_cross.kick()                                # just fired: the ticks spread


# ---------------------------------------------------------------- loading
func show_loading(title: String, sub := "", progress := 0.2) -> void:
	if _loader == null or not is_instance_valid(_loader):
		_loader = UI.show_loading(_root, title, sub, progress)
	else:
		_loader.set_state(title, sub, progress)


func hide_loading(instant := false) -> void:
	if _loader != null and is_instance_valid(_loader):
		_loader.dismiss(instant)
	_loader = null


# ---------------------------------------------------------------- pause
func _apply_hud_prefs() -> void:
	_sync_cards_visibility()


func _open_pause_settings(resume: Callable, menu: Callable) -> void:
	if _pause != null:
		_pause.get_parent().queue_free()
		_pause = null
	UI.open_settings_modal(_root, {}, func(): show_pause(true, resume, menu))


func show_pause(on: bool, resume: Callable, menu: Callable) -> void:
	if _pause != null:
		_pause.get_parent().queue_free()
		_pause = null
	if not on:
		return
	_pause = _modal(460)
	var v: VBoxContainer = _pause.get_child(0)
	v.add_child(UI.caption("ELDER MIND  //  SIMULATION HALTED", UI.GOLD, 11))
	v.add_child(UI.heading("Paused", 32, UI.TEXT))
	v.add_child(UI.label("Everyone stops until you resume.", 14, UI.MUTED))
	v.add_child(UI.primary(UI.button("Resume", resume, 0, 50)))
	v.add_child(UI.button("Settings", _open_pause_settings.bind(resume, menu), 0, 48))
	v.add_child(UI.button("Back to menu", menu, 0, 48))


func _modal(width: int) -> PanelContainer:
	# A panel in the middle of the screen over a dimmed game (inside a full-screen container, freed with it).
	var wrap := CenterContainer.new()
	wrap.set_anchors_preset(Control.PRESET_FULL_RECT)
	wrap.draw.connect(func(): wrap.draw_rect(Rect2(Vector2.ZERO, wrap.size), Color(0.0, 0.01, 0.03, 0.62)))
	_root.add_child(wrap)
	var p := PanelContainer.new()
	p.custom_minimum_size = Vector2(width, 0)
	var s := UI.glow(UI.box(Color(0.015, 0.025, 0.045, 0.94), Color(0.0, 0.85, 1.0, 0.4), 18, 1, 26), Color(0.0, 0.85, 1.0, 0.12), 18)
	s.border_width_top = 2
	p.add_theme_stylebox_override("panel", s)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 12)
	p.add_child(v)
	wrap.add_child(p)
	return p


func show_notice(title: String, body: String, menu: Callable) -> void:
	var p := _modal(640)
	var v: VBoxContainer = p.get_child(0)
	v.add_child(UI.caption("ELDER MIND  //  NOTICE", UI.WARN, 11))
	v.add_child(UI.heading(title, 24, UI.WARN))
	v.add_child(UI.label(body, 15, UI.TEXT))
	v.add_child(UI.button("Back to menu", menu, 0, 50))


# -------------------------------------------------------------- results
func show_end(title: String, rows: Array, again: Callable, menu: Callable, again_label := "Play again") -> void:
	_center.text = ""
	if _end != null:
		_end.get_parent().queue_free()
	if _is_story_mode(_arena_ref):
		_show_story_end(title, rows, again, menu, again_label)
		return
	_end = _modal(1120)
	var v: VBoxContainer = _end.get_child(0)
	v.add_child(UI.caption("ELDER MIND  //  MATCH REPORT", UI.PINK, 11))
	v.add_child(UI.heading(title, 30, UI.TEXT))
	var grid := GridContainer.new()
	grid.columns = 8
	grid.add_theme_constant_override("h_separation", 22)
	grid.add_theme_constant_override("v_separation", 8)
	for h in ["Fighter", "AI", "Kills", "Deaths", "Damage", "Accuracy", "Model chose", "Latency (median)"]:
		grid.add_child(UI.caption(h, UI.MUTED, 11))
	for r in rows:
		var name_l := UI.label(str(r["name"]), 16, r["color"], true, false)
		grid.add_child(name_l)
		var ai_l := UI.label(str(r["ai"]), 13, UI.MUTED, false, false)
		ai_l.custom_minimum_size.x = 300
		ai_l.clip_text = true
		ai_l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		grid.add_child(ai_l)
		for k in ["kills", "deaths"]:
			grid.add_child(UI.mono(str(r[k]), 17, UI.TEXT))
		grid.add_child(UI.mono("%d" % int(r["damage"]), 17, UI.TEXT))
		grid.add_child(UI.mono("%d%%" % int(round(float(r["accuracy"]) * 100.0)), 17, UI.TEXT))
		grid.add_child(UI.mono(str(r["model_share"]), 17, UI.TEXT))
		var lat_s: float = float(r.get("latency_p50", -1.0))
		grid.add_child(UI.mono(str(r.get("latency", "-")), 17, LatencyGraph.speed_color(lat_s) if lat_s >= 0.0 else UI.TEXT))
	v.add_child(grid)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	row.add_child(UI.primary(UI.button(again_label, again, 300 if again_label.length() > 12 else 220, 50)))
	row.add_child(UI.button("Back to menu", menu, 200, 50))
	v.add_child(row)


func _show_story_end(title: String, rows: Array, again: Callable, menu: Callable, again_label: String) -> void:
	var bp: Dictionary = _arena_ref.story_blueprint if _arena_ref != null else Session.story_session.get("blueprint", {})
	var ch := int(bp.get("chapter_index", 1))
	var ch_title := str(bp.get("title", "Chapter %d" % ch))
	var outcome := str(Session.last_story_result.get("outcome", ""))
	var won := outcome == "win" or (outcome == "" and (title.to_lower().contains("victory") or title.to_lower().contains("complete")))
	_end = _modal(680)
	var v: VBoxContainer = _end.get_child(0)
	v.add_child(UI.caption("ELDER MIND  //  CHAPTER %d %s" % [ch, "COMPLETE" if won else "FALLEN"], UI.GOOD if won else UI.BAD, 11))
	v.add_child(UI.heading("Chapter Complete" if won else "Subject Zero Fallen", 30, UI.GOOD if won else UI.BAD))
	v.add_child(UI.label(ch_title, 17, UI.TEXT, true, true))
	var box := UI.panel()
	var bv := VBoxContainer.new()
	bv.add_theme_constant_override("separation", 6)
	box.add_child(bv)
	var player_row: Dictionary = rows[0] if not rows.is_empty() else {}
	for r in rows:
		if str(r.get("name", "")) == "Subject Zero" or str(r.get("ai", "")).to_lower().contains("you"):
			player_row = r
			break
	if not player_row.is_empty():
		bv.add_child(UI.mono("Kills: %d   ·   Deaths: %d   ·   Damage: %d   ·   Accuracy: %d%%" % [
			int(player_row.get("kills", 0)), int(player_row.get("deaths", 0)),
			int(player_row.get("damage", 0)), int(round(float(player_row.get("accuracy", 0.0)) * 100.0))
		], 14, UI.TEXT))
	bv.add_child(UI.label("The Elder Mind is archiving your choices and combat patterns for the next briefing." if won else
			"The Elder Mind recorded this defeat and adapted its next response.", 14, UI.MUTED, false, true))
	v.add_child(box)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	row.add_child(UI.primary(UI.button(again_label, again, 300 if again_label.length() > 12 else 220, 50)))
	row.add_child(UI.button("Back to menu", menu, 200, 50))
	v.add_child(row)
