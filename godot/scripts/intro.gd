# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c660df3a3d8ec6ccd4ab
extends Control
## The opening screen: ELDER MIND glitches into focus over the neon grid, a scan line passes, and
## the tagline types itself out. Then the menu. Any key or click skips it.
##   --splash-still --screenshot PATH   save the finished frame (the boot splash image) and quit

const UI := preload("res://scripts/ui_style.gd")
const TAGLINE := "THE  MACHINES  LEARN  HOW  YOU  FIGHT"

var _t := 0.0
var _logo: Control
var _scan: ColorRect
var _line: HBoxContainer
var _tag: Label
var _boot: Label
var _done := false
var _still := false               # --splash-still: hold the full title (to make the boot image)
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	theme = UI.theme()
	_still = "--splash-still" in OS.get_cmdline_user_args()
	UI.backdrop(self, true, not _still)
	var box := VBoxContainer.new()
	box.set_anchors_preset(Control.PRESET_FULL_RECT)
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_theme_constant_override("separation", 16)
	box.offset_top = -60
	add_child(box)
	var lc := CenterContainer.new()
	box.add_child(lc)
	_logo = UI.logo(112)
	lc.add_child(_logo)
	var line_box := CenterContainer.new()
	box.add_child(line_box)
	_line = HBoxContainer.new()
	_line.add_theme_constant_override("separation", 0)
	for spec in [[UI.PINK, 0.12], [UI.ACCENT, 0.76], [UI.PINK, 0.12]]:
		var c := ColorRect.new()
		c.color = spec[0]
		c.custom_minimum_size = Vector2(0, 2)
		c.set_meta("share", spec[1])
		_line.add_child(c)
	line_box.add_child(_line)
	_tag = UI.mono("", 22, Color(0.72, 0.8, 0.9))
	_tag.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(_tag)
	_boot = UI.mono("", 12, UI.DIM)
	_boot.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_boot.position = Vector2(48, -60)
	_boot.offset_top = -64
	_boot.offset_bottom = -24
	_boot.offset_left = 48
	_boot.offset_right = 700
	add_child(_boot)
	_scan = ColorRect.new()
	_scan.color = Color(0.0, 0.94, 1.0, 0.07)
	_scan.anchor_right = 1.0
	_scan.offset_bottom = 3
	_scan.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_scan)
	_pose(0.0 if not _still else 3.0)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if not _still:
		Sfx.play("glitch", -6.0, 0.0, "UI")          # the title flickers in...
		Sfx.play("intro_boom", -3.0, 0.0)            # ...and lands with a low boom (at 1 s, in the sound)


func _pose(t: float) -> void:
	# 0-1.3 s the title flickers in with split colour edges, 0.9-1.9 s the line draws,
	# 1.4-2.6 s the tagline types out.
	var a := smoothstep(0.0, 1.0, t)
	var settle := smoothstep(0.2, 1.3, t)
	var flicker := 1.0 if settle >= 1.0 else (0.35 if _rng.randf() < 0.18 * (1.0 - settle) else 1.0)
	_logo.modulate.a = a * flicker
	var split := 3.0 + 22.0 * (1.0 - settle)
	var jitter := (_rng.randf_range(-1.0, 1.0) * 10.0 * (1.0 - settle)) if not _still else 0.0
	_logo.get_node("pink").position.x = 6 + split + jitter
	_logo.get_node("cyan").position.x = 6 - split - jitter
	_logo.get_node("main").position.x = 6 + jitter * 0.3
	var w := 680.0 * smoothstep(0.9, 1.9, t)
	for c in _line.get_children():
		c.custom_minimum_size.x = w * float(c.get_meta("share"))
	var n := int(TAGLINE.length() * clampf((t - 1.4) / 1.2, 0.0, 1.0))
	var cursor := "_" if (t < 3.4 and int(t * 4.0) % 2 == 0) else " "
	_tag.text = TAGLINE.substr(0, n) + (cursor if n > 0 and not _still else "")
	var lines := ["> neural core .......... online", "> tactics engine ....... loaded", "> opponents ............ learning"]
	var shown := int(clampf((t - 0.3) / 0.5, 0.0, 3.0))
	if t >= 3.3 and not _still:
		_boot.text = "\n".join(lines) + "\n> entering sanctuary ... calibrating AI"
	else:
		_boot.text = "\n".join(lines.slice(0, shown)) if not _still else ""
	_scan.position.y = fmod(t * 520.0, maxf(size.y, 1.0))
	_scan.visible = not _still


func _process(delta: float) -> void:
	if _still:
		_pose(3.0)
		_t += delta
		var args := OS.get_cmdline_user_args()
		var at := args.find("--screenshot")
		if _t > 1.0:                                   # tools: save the full title, then quit
			if at >= 0 and at + 1 < args.size():
				get_viewport().get_texture().get_image().save_png(args[at + 1])
			get_tree().quit()
		return
	_t += delta
	_pose(_t)
	if _t > 3.4:
		var fade := 1.0 - smoothstep(3.4, 3.9, _t)
		_logo.modulate.a *= fade
		_tag.modulate.a = fade
		_line.modulate.a = fade
	if _t > 3.95:
		_go()


func _input(event: InputEvent) -> void:
	if _still:
		return
	if (event is InputEventKey or event is InputEventMouseButton) and event.is_pressed() and _t > 0.3:
		_go()


func _go() -> void:
	if _done:
		return
	_done = true
	get_tree().change_scene_to_file("res://scenes/menu.tscn")
