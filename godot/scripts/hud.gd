# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-77966ed6fa30ed8b502b
extends "res://scripts/arena_hud.gd"
## Commander mode's screen. It is the fighter matches' screen (arena_hud.gd) with the same vitals,
## ammo, clock bar, crosshair, chat and modals, so every mode and map looks the same. On top of that:
## the commander's card (its plan and its read of your play style), its callouts in the chat, the link
## status, the level bar, the pause menu and the round report with the campaign's progress.

var level := 1
var max_level := 10
var best := 1                        # the highest level unlocked (for the round report's level strip)

var _plan_title: Label
var _plan: Label
var _read: Label
var _status: Label
var _end_note: Label
var _hint_until := 12.0
var _banner_until := -1.0


func _ready() -> void:
	super._ready()
	# the commander's card, where the arena shows its AI fighters' cards
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", _card_box(UI.PINK))
	panel.custom_minimum_size = Vector2(340, 0)
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 1)
	panel.add_child(v)
	_plan_title = UI.label("COMMANDER", 15, UI.PINK.lightened(0.25), true, false)
	_plan = UI.label("", 14, UI.ACCENT, false, false)
	_read = UI.label("", 12, UI.MUTED, false, false)
	for l in [_plan, _read]:
		l.custom_minimum_size.x = 316
		l.clip_text = true
		l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	for l in [_plan_title, _plan, _read]:
		l.mouse_filter = Control.MOUSE_FILTER_IGNORE
		v.add_child(l)
	_cards.add_child(panel)
	# top right: the link to the brain server, and how to get out
	_status = _shadow_label(13)
	_place(_status, Control.PRESET_TOP_RIGHT, Vector2(-330, 12), Vector2(310, 20))
	_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_status.add_theme_font_override("font", UI.font("mono"))
	_status.add_theme_color_override("font_color", UI.MUTED)
	_status.clip_text = true
	_status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	var esc := _shadow_label(12)
	_place(esc, Control.PRESET_TOP_RIGHT, Vector2(-330, 34), Vector2(310, 20))
	esc.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	esc.add_theme_font_override("font", UI.font("mono"))
	esc.add_theme_color_override("font_color", UI.DIM)
	esc.text = "ESC  PAUSE · LEAVE MATCH"
	hint("WASD move · mouse aim · click shoot · right mouse scope · Space jump · Shift sprint · C crouch · K parry · R reload · V camera · Esc pause")


func update_commander(delta: float, player, bots_left: int, total: int, t_left: float) -> void:
	_tick(delta)
	_top.text = "%d:%02d  ·  LEVEL %d / %d\n%d of %d aliens left" % [int(t_left) / 60, int(t_left) % 60, level,
			max_level, bots_left, total]
	_hint.visible = _clock < _hint_until
	if _banner_until >= 0.0 and _clock >= _banner_until:
		_center.text = ""
		_banner_until = -1.0
	var info := "%s%s%s" % ["PARRY READY" if player.parry_cooldown <= 0.0 else "parry...",
			"   ·   crouched" if player.crouching else "", "   ·   in cover" if player.near_cover else ""]
	_show_vitals(player.hp, player.max_hp, Color(0.15, 0.75, 1.0), player.ammo, player.reserve,
			player.reload_timer > 0.0, info, player.alive and not player.scoped, player.fire_timer > FIRE_KICK_S)


func set_plan(plan: Dictionary) -> void:
	var arch: Dictionary = plan.get("archetype", {}) if typeof(plan.get("archetype")) == TYPE_DICTIONARY else {}
	var label = arch.get("label")
	_plan.text = "PLAN: %s · %s" % [str(plan.get("plan_id", "?")).replace("_", " ").to_lower(), plan.get("rationale", "")]
	_read.text = "reads you as: %s" % (label if label != null else "not sure yet")


func set_offline_plan() -> void:
	_plan.text = "OFFLINE: the aliens attack on their own"
	_read.text = "start the brain server for adaptive plans"


func say(text: String) -> void:
	chat("Commander", UI.PINK, text)


func status(text: String) -> void:
	_status.text = text


func show_center(text: String) -> void:
	center(text)
	_banner_until = -1.0


func banner(text: String, seconds: float) -> void:
	# A centre line that clears itself (the level at the start of a match).
	center(text)
	_banner_until = _clock + seconds


func show_help() -> void:
	_hint_until = _clock + 12.0


# ------------------------------------------------------------ menus
func show_pause(on: bool, resume: Callable, menu: Callable) -> void:
	if _pause != null:
		_pause.get_parent().queue_free()
		_pause = null
	if not on:
		return
	_pause = _modal(460)
	var v: VBoxContainer = _pause.get_child(0)
	v.add_child(UI.caption("ELDER MIND  //  COMMANDER LINK HELD", UI.GOLD, 11))
	v.add_child(UI.heading("Paused", 32, UI.TEXT))
	v.add_child(UI.label("Level %d of %d. The squad waits until you resume; leaving ends this match." % [level,
			max_level], 14, UI.MUTED))
	v.add_child(UI.primary(UI.button("Resume", resume, 0, 50)))
	v.add_child(UI.button("Settings", _open_pause_settings.bind(resume, menu), 0, 48))
	v.add_child(UI.button("Back to menu", menu, 0, 48))


func show_round_end(title: String, body: String, next_label: String, won: bool, next: Callable, menu: Callable) -> void:
	hide_round_end()
	_center.text = ""
	_banner_until = -1.0
	_end = _modal(600)
	var v: VBoxContainer = _end.get_child(0)
	v.add_child(UI.caption("ELDER MIND  //  ROUND REPORT  ·  LEVEL %d" % level, UI.PINK, 11))
	v.add_child(UI.heading(title, 30, UI.GOOD if won else UI.TEXT))
	v.add_child(UI.label(body, 15, UI.TEXT))
	v.add_child(_level_strip())
	_end_note = UI.mono("", 12, UI.MUTED)
	v.add_child(_end_note)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	row.add_child(UI.primary(UI.button(next_label, next, 230, 50)))
	row.add_child(UI.button("Back to menu", menu, 200, 50))
	v.add_child(row)


func _level_strip() -> Control:
	# The campaign at a glance: cleared levels lit, this one outlined, locked ones dim.
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 4)
	box.add_child(UI.caption("CAMPAIGN  ·  %d of %d unlocked" % [best, max_level], UI.MUTED, 10))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 5)
	for i in range(1, max_level + 1):
		var cell := PanelContainer.new()
		cell.custom_minimum_size = Vector2(46, 22)
		var col := UI.DIM
		var fill := Color(0.03, 0.05, 0.09, 0.9)
		if i < best:
			col = UI.ACCENT
			fill = Color(0.0, 0.5, 0.6, 0.55)
		elif i == best:
			col = UI.PINK
		if i == level:
			col = Color.WHITE
		cell.add_theme_stylebox_override("panel", UI.box(fill, col, 4, 2 if i == level else 1, 0))
		var l := UI.mono(str(i), 12, UI.TEXT if i <= best else UI.DIM)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		cell.add_child(l)
		row.add_child(cell)
	box.add_child(row)
	return box


func round_end_note(text: String) -> void:
	if _end_note != null and is_instance_valid(_end_note):
		_end_note.text = text


func hide_round_end() -> void:
	if _end != null:
		_end.get_parent().queue_free()
		_end = null
		_end_note = null
