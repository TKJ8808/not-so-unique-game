# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5006796b6b102bfcf52b
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends CanvasLayer
## Smooth non-blocking cinematic camera transitions (Opening Biome Vista Pan, Letterbox Bars,
## Dialogue framing). Automatically skips in headless or autoplay mode.

const UI := preload("res://scripts/ui_style.gd")

var arena
var active := false
var _cam: Camera3D = null
var _t := 0.0
var _dur := 3.2
var _from_pos := Vector3.ZERO
var _to_pos := Vector3.ZERO
var _look_at := Vector3.ZERO
var _top_bar: ColorRect
var _bot_bar: ColorRect
var _title_lbl: Label
var _sub_lbl: Label


func setup(p_arena) -> void:
	arena = p_arena


func _ready() -> void:
	layer = 7
	process_mode = Node.PROCESS_MODE_ALWAYS
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	_top_bar = ColorRect.new()
	_top_bar.color = Color(0.01, 0.015, 0.025, 0.96)
	_top_bar.anchor_right = 1.0
	_top_bar.offset_bottom = 0
	root.add_child(_top_bar)

	_bot_bar = ColorRect.new()
	_bot_bar.color = Color(0.01, 0.015, 0.025, 0.96)
	_bot_bar.anchor_top = 1.0
	_bot_bar.anchor_bottom = 1.0
	_bot_bar.anchor_right = 1.0
	_bot_bar.offset_top = 0
	root.add_child(_bot_bar)

	_title_lbl = UI.heading("", 38, UI.TEXT)
	_title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_title_lbl.set_anchors_preset(Control.PRESET_CENTER_TOP)
	_title_lbl.offset_left = -450
	_title_lbl.offset_right = 450
	_title_lbl.offset_top = 120
	_title_lbl.visible = false
	root.add_child(_title_lbl)

	_sub_lbl = UI.caption("", UI.GOLD, 13)
	_sub_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_sub_lbl.set_anchors_preset(Control.PRESET_CENTER_TOP)
	_sub_lbl.offset_left = -350
	_sub_lbl.offset_right = 350
	_sub_lbl.offset_top = 96
	_sub_lbl.visible = false
	root.add_child(_sub_lbl)


func set_letterbox(on: bool, height := 64.0) -> void:
	if DisplayServer.get_name() == "headless":
		return
	var h := height if on else 0.0
	_top_bar.offset_bottom = h
	_bot_bar.offset_top = -h


func play_vista_intro(title: String, biome_name: String) -> void:
	if DisplayServer.get_name() == "headless" or (arena != null and arena.args.has("autoplay")):
		return
	if arena == null or arena.human == null or arena.human.camera() == null:
		return
	_cam = Camera3D.new()
	_cam.fov = 62.0
	arena.add_child(_cam)
	_from_pos = Vector3(14.0, 14.0, 44.0)
	_to_pos = Vector3(0.0, 5.5, 48.0)
	_look_at = Vector3(0.0, 3.0, -24.0)
	_t = 0.0
	_dur = 3.0
	active = true
	_cam.current = true
	set_letterbox(true, 62.0)
	_title_lbl.text = title
	_sub_lbl.text = biome_name.replace("_", " ").to_upper()
	_title_lbl.visible = true
	_sub_lbl.visible = true


func _process(delta: float) -> void:
	if not active or _cam == null:
		return
	_t += delta
	var k := clampf(_t / _dur, 0.0, 1.0)
	var ease_k := k * k * (3.0 - 2.0 * k)
	_cam.global_position = _from_pos.lerp(_to_pos, ease_k)
	_cam.look_at(_look_at)
	if k >= 1.0:
		stop_intro()


func stop_intro() -> void:
	active = false
	_title_lbl.visible = false
	_sub_lbl.visible = false
	set_letterbox(false)
	if arena != null and arena.human != null and arena.human.camera() != null:
		arena.human.camera().current = true
	if _cam != null:
		_cam.queue_free()
		_cam = null
