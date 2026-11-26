# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-92783c80455da54baa61
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends CanvasLayer
## Multi-phase Story Boss Controller (Phase I Shield -> Phase II Overload -> Phase III Desperation),
## showing a towering boss nameplate & HP bar and mutating world shaders/buffs at phase thresholds.

const UI := preload("res://scripts/ui_style.gd")

var arena
var boss = null
var phase := 1
var _bar: ProgressBar = null
var _name_lbl: Label = null
var _phase_lbl: Label = null
var _box: PanelContainer = null


func setup(p_arena, p_boss) -> void:
	arena = p_arena
	boss = p_boss
	if boss != null:
		var ch := int(arena.story_blueprint.get("chapter_index", 1)) if arena != null else 1
		boss.max_hp = 240.0 + 40.0 * float(ch)
		boss.hp = boss.max_hp


func _ready() -> void:
	layer = 6
	process_mode = Node.PROCESS_MODE_ALWAYS
	if boss == null:
		visible = false
		return
	_box = PanelContainer.new()
	_box.add_theme_stylebox_override("panel", UI.plate(0.82, UI.PINK, 10))
	_box.set_anchors_preset(Control.PRESET_CENTER_TOP)
	_box.offset_left = -260
	_box.offset_right = 260
	_box.offset_top = 82
	_box.offset_bottom = 138
	_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_box)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 3)
	_box.add_child(v)
	var row := HBoxContainer.new()
	_name_lbl = UI.heading(str(boss.fname).to_upper(), 16, UI.PINK)
	_name_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_phase_lbl = UI.mono("PHASE I // FIREWALL", 11, UI.GOLD)
	row.add_child(_name_lbl)
	row.add_child(_phase_lbl)
	v.add_child(row)
	_bar = ProgressBar.new()
	_bar.max_value = boss.max_hp
	_bar.value = boss.hp
	_bar.show_percentage = false
	_bar.custom_minimum_size.y = 10
	v.add_child(_bar)


func _process(_delta: float) -> void:
	if boss == null or not is_instance_valid(boss) or _bar == null:
		return
	if not boss.alive:
		_box.visible = false
		return
	_bar.max_value = boss.max_hp
	_bar.value = boss.hp
	var frac: float = float(boss.hp) / maxf(1.0, float(boss.max_hp))
	if phase == 1 and frac <= 0.65:
		_enter_phase(2)
	elif phase == 2 and frac <= 0.30:
		_enter_phase(3)


func _enter_phase(p: int) -> void:
	phase = p
	if p == 2:
		_phase_lbl.text = "PHASE II // ADAPTIVE OVERLOAD"
		boss.shield_t = 3.0
		boss.speed_t = 8.0
		boss.say("FAISS weights locked! Adapting phase patterns!", 4.5)
		arena.hud.feed("%s entered PHASE II!" % boss.fname, Color(1.0, 0.5, 0.2))
		if arena.visual_director != null:
			arena.visual_director.set_shader("glitch_corrupt")
	elif p == 3:
		_phase_lbl.text = "PHASE III // CORE DESPERATION"
		boss.triple_t = 12.0
		boss.say("All firewall locks fractured!", 4.5)
		arena.hud.feed("%s entered FINAL PHASE!" % boss.fname, Color(1.0, 0.22, 0.25))
		if arena.visual_director != null:
			arena.visual_director.set_shader("crimson_overheat")
