# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-01906d2ce255dd2ab6fa
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends CanvasLayer
## Streams pre-baked TTS clips via speaker buses, drives 3D unit barks & subtitle feed,
## and presents interactive timed [1/2/3] Dilemma overlays during Story chapters.

const UI := preload("res://scripts/ui_style.gd")

var arena
var _root: Control
var _dilemma_card: PanelContainer = null
var _dilemma_bar: ProgressBar = null
var _dilemma_data := {}
var _dilemma_left := 0.0
var _dilemma_max := 8.0
var _dilemma_active := false
var _toast_card: PanelContainer = null
var _toast_left := 0.0
var _prompt_card: PanelContainer = null
var _prompt_lbl: Label = null
var _tag_re: RegEx = null


func setup(p_arena) -> void:
	arena = p_arena


func _ready() -> void:
	layer = 8
	process_mode = Node.PROCESS_MODE_ALWAYS
	_root = Control.new()
	_root.theme = UI.theme()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	_tag_re = RegEx.new()
	_tag_re.compile("\\s*\\([A-Za-z_ ]+[+-]\\)")
	_build_story_prompt()


func _build_story_prompt() -> void:
	var card := PanelContainer.new()
	card.add_theme_stylebox_override("panel", UI.plate(0.84, UI.GOLD, 12))
	card.set_anchors_preset(Control.PRESET_CENTER)
	card.offset_left = -260
	card.offset_right = 260
	card.offset_top = 56
	card.offset_bottom = 92
	card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.visible = false
	_prompt_lbl = UI.mono("", 13, UI.TEXT)
	_prompt_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_prompt_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(_prompt_lbl)
	_root.add_child(card)
	_prompt_card = card


func set_story_prompt(text: String) -> void:
	if _prompt_card == null or _prompt_lbl == null:
		return
	var clean := text.strip_edges()
	_prompt_lbl.text = clean
	_prompt_card.visible = clean != "" and not _dilemma_active


func notify_artifact(art_name: String, detail := "") -> void:
	if _root == null:
		return
	if _toast_card != null and is_instance_valid(_toast_card):
		_toast_card.queue_free()
	var card := PanelContainer.new()
	var style := UI.glow(UI.box(Color(0.02, 0.035, 0.06, 0.94), UI.ACCENT, 10, 1, 14), Color(0.25, 0.9, 1.0, 0.28), 12)
	style.border_width_left = 3
	card.add_theme_stylebox_override("panel", style)
	card.set_anchors_preset(Control.PRESET_CENTER_TOP)
	card.offset_left = -270
	card.offset_right = 270
	card.offset_top = 84
	card.offset_bottom = 148
	card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 2)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(v)
	v.add_child(UI.caption("WORLD MUTATION  //  ARTIFACT", UI.GOLD, 10))
	v.add_child(UI.label(art_name, 15, UI.TEXT, true, true))
	if detail.strip_edges() != "":
		v.add_child(UI.label(detail.strip_edges(), 12, UI.ACCENT, false, true))
	_root.add_child(card)
	_toast_card = card
	_toast_left = 4.0


func _clean_dilemma_label(raw: String) -> String:
	var txt := raw
	if _tag_re != null:
		txt = _tag_re.sub(txt, "", true)
	return txt.strip_edges()


func speak_line(line: Dictionary) -> void:
	if arena == null:
		return
	var who := str(line.get("speaker", "ELDER_MIND"))
	var text := str(line.get("text", ""))
	if text == "":
		return
	var col := Color(0.25, 0.9, 1.0) if who == "ELDER_MIND" else Color(1.0, 0.85, 0.45)
	arena.hud.chat(who, col, text)
	for f in arena.fighters:
		if is_instance_valid(f) and f.alive and (str(f.tag) == who or f.fname == who):
			f.say(text, 5.0)
			break
	var wav := str(line.get("audio_path", ""))
	if Sfx.play_voice_wav(wav, who):
		return
	if not Sfx.muted:
		Sfx.play("comms", -6.0)


func show_dilemma(d: Dictionary) -> void:
	if d.is_empty() or _dilemma_active or arena == null:
		return
	_dilemma_data = d
	_dilemma_max = maxf(3.0, float(d.get("timer_sec", 8.0)))
	_dilemma_left = _dilemma_max
	_dilemma_active = true
	if _prompt_card != null:
		_prompt_card.visible = false
	if arena.block_builder != null:
		arena.block_builder.dilemma_pending = true
	if arena.cutscene_director != null:
		arena.cutscene_director.set_letterbox(true, 56.0)
	Engine.time_scale = 0.15
	if DisplayServer.get_name() != "headless":
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE

	if _dilemma_card != null:
		_dilemma_card.queue_free()
	var card := PanelContainer.new()
	var s := UI.glow(UI.box(Color(0.02, 0.03, 0.06, 0.95), UI.GOLD, 12, 1, 18), Color(1.0, 0.78, 0.2, 0.25), 14)
	card.add_theme_stylebox_override("panel", s)
	card.custom_minimum_size = Vector2(560, 0)
	card.set_anchors_preset(Control.PRESET_CENTER)
	card.offset_left = -280
	card.offset_right = 280
	card.offset_top = -150
	card.offset_bottom = 40
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	card.add_child(v)
	v.add_child(UI.caption("TACTICAL DILEMMA  //  " + str(d.get("speaker", "VESSEL")).to_upper(), UI.GOLD, 11))
	v.add_child(UI.label(str(d.get("prompt", "")), 15, UI.TEXT, false, true))
	var bar := ProgressBar.new()
	bar.max_value = _dilemma_max
	bar.value = _dilemma_left
	bar.show_percentage = false
	bar.custom_minimum_size.y = 6
	v.add_child(bar)
	_dilemma_bar = bar
	var opts: Array = d.get("options", [])
	for i in opts.size():
		var opt: Dictionary = opts[i]
		var k := str(opt.get("key", str(i + 1)))
		var clean_lbl := _clean_dilemma_label(str(opt.get("label", "Choose")))
		var btn := UI.button("[%s]  %s" % [k, clean_lbl], _choose_dilemma.bind(i), 0, 38)
		v.add_child(btn)
	_root.add_child(card)
	_dilemma_card = card
	var wav := str(d.get("audio_path", ""))
	Sfx.play_voice_wav(wav, str(d.get("speaker", "VESSEL")))


func _process(delta: float) -> void:
	var real_dt := delta / maxf(0.05, Engine.time_scale)
	if _toast_left > 0.0:
		_toast_left -= real_dt
		if _toast_left <= 0.0 and _toast_card != null and is_instance_valid(_toast_card):
			_toast_card.queue_free()
			_toast_card = null
	if not _dilemma_active:
		return
	# Use real frame delta divided by slow-mo scale so countdown runs in wall time
	_dilemma_left -= real_dt
	if _dilemma_bar != null:
		_dilemma_bar.value = maxf(0.0, _dilemma_left)
	if _dilemma_left <= 0.0:
		_choose_dilemma(0)


func _unhandled_input(event: InputEvent) -> void:
	if not _dilemma_active:
		return
	if event is InputEventKey and event.pressed and not event.echo:
		var idx := -1
		if event.physical_keycode == KEY_1:
			idx = 0
		elif event.physical_keycode == KEY_2:
			idx = 1
		elif event.physical_keycode == KEY_3:
			idx = 2
		if idx >= 0 and idx < (_dilemma_data.get("options", []) as Array).size():
			_choose_dilemma(idx)
			get_viewport().set_input_as_handled()


func _choose_dilemma(idx: int) -> void:
	if not _dilemma_active:
		return
	_dilemma_active = false
	Engine.time_scale = 1.0
	if arena != null and arena.cutscene_director != null:
		arena.cutscene_director.set_letterbox(false)
	if _dilemma_card != null:
		_dilemma_card.queue_free()
		_dilemma_card = null
	if arena != null and arena.block_builder != null:
		arena.block_builder.dilemma_pending = false
	if DisplayServer.get_name() != "headless" and arena != null and arena.human != null and not arena.args.has("autoplay"):
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	var opts: Array = _dilemma_data.get("options", [])
	if idx < 0 or idx >= opts.size() or arena == null or arena.rule_engine == null:
		return
	var opt: Dictionary = opts[idx]
	var delta_map = opt.get("delta", {})
	if typeof(delta_map) == TYPE_DICTIONARY and not (delta_map as Dictionary).is_empty():
		arena.rule_engine.dilemma_deltas.append(delta_map)
	arena.hud.feed("CHOICE: " + _clean_dilemma_label(str(opt.get("label", ""))), UI.GOLD)
	arena.rule_engine.execute_actions(opt.get("do", []))
	arena._check_end()
