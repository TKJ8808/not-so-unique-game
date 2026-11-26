# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-beba65214c8753f9f667
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends CanvasLayer
## Sequential multi-step Quest Director replacing pure match death-counting in Story Mode.
## Manages Barrier Gates, Co-Op Pressure Plates, Shootable Crystals, Hack Terminals, and 3D Waypoints.

const Interactable := preload("res://scripts/interactable.gd")
const UI := preload("res://scripts/ui_style.gd")

var arena
var builder
var companion_mgr = null
var gates := {}                 # name -> Interactable
var plates: Array = []
var crystals: Array = []
var terminal = null

var step_idx := 0
var steps: Array = []           # [{"id", "title", "hint", "target": Vector3, "done": bool}]
var _title_lbl: Label
var _hint_lbl: Label
var _beacon_mesh: MeshInstance3D = null
var _courtyard_resolved := false
var final_room_reached := false


func setup(p_arena, p_builder, p_companion) -> void:
	arena = p_arena
	builder = p_builder
	companion_mgr = p_companion


func _ready() -> void:
	layer = 6
	process_mode = Node.PROCESS_MODE_ALWAYS
	_build_tracker_ui()
	_spawn_world_objectives()
	arena.unit_killed.connect(_on_unit_killed)
	arena.unit_yielded.connect(_on_unit_yielded)


func _build_tracker_ui() -> void:
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", UI.plate(0.72, UI.ACCENT, 12))
	panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	panel.offset_left = -430
	panel.offset_right = -18
	panel.offset_top = 14
	panel.offset_bottom = 80
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(panel)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 2)
	panel.add_child(v)
	v.add_child(UI.caption("ACTIVE QUEST OBJECTIVE", UI.GOLD, 10))
	_title_lbl = UI.label("", 15, UI.TEXT, true, false)
	_hint_lbl = UI.label("", 12, UI.MUTED, false, true)
	v.add_child(_title_lbl)
	v.add_child(_hint_lbl)

	if DisplayServer.get_name() != "headless":
		var m := MeshInstance3D.new()
		var pm := PrismMesh.new()
		pm.size = Vector3(0.55, 0.75, 0.55)
		m.mesh = pm
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.albedo_color = Color(1.0, 0.82, 0.2)
		m.material_override = mat
		arena.add_child(m)
		_beacon_mesh = m


func _spawn_world_objectives() -> void:
	if arena == null or arena.world == null or not ("room_anchors" in arena.world):
		return
	var anc: Dictionary = arena.world.room_anchors
	if anc.is_empty():
		return

	# Portal Gate 1: separates Puzzle Bridge from Combat Courtyard
	var g1 := Interactable.new()
	g1.setup("gate", anc.get("puzzle_gate_pos", Vector3(0, 0, 11.5)), Vector3(16.0, 8.5, 0.8), "Puzzle Seal")
	arena.add_child(g1)
	gates["puzzle"] = g1

	# Portal Gate 2: separates Courtyard from Boss Sanctum
	var g2 := Interactable.new()
	g2.setup("gate", anc.get("sanctum_gate_pos", Vector3(0, 0, -46.0)), Vector3(16.0, 8.5, 0.8), "Sanctum Gate")
	arena.add_child(g2)
	gates["sanctum"] = g2

	# Co-op Plates A & B + Solo-accessible Shootable Crystals above them
	var pa := Interactable.new()
	pa.setup("plate", anc.get("puzzle_plate_a", Vector3(-12, 0.1, 26)))
	arena.add_child(pa)
	plates.append(pa)

	var pb := Interactable.new()
	pb.setup("plate", anc.get("puzzle_plate_b", Vector3(12, 0.1, 26)))
	arena.add_child(pb)
	plates.append(pb)

	for pt in [anc.get("puzzle_plate_a", Vector3(-12, 0, 26)), anc.get("puzzle_plate_b", Vector3(12, 0, 26))]:
		var cr := Interactable.new()
		cr.setup("crystal", pt)
		arena.add_child(cr)
		cr.activated.connect(_check_puzzle_gate)
		crystals.append(cr)

	var term := Interactable.new()
	term.setup("terminal", anc.get("hack_terminal", Vector3(-18, 0.1, -18)))
	arena.add_child(term)
	term.hack_complete.connect(_on_terminal_hack_complete)
	terminal = term

	# Construct multi-step Adventure Quest Chain
	steps = [
		{"id": "vista", "title": "Cross the Entry Vista",
			"hint": "Advance onto the Obsidian Bridge toward the glowing gate.",
			"target": Vector3(0, 1.5, 36.0)},
		{"id": "puzzle_gate", "title": "Unlock the Co-Op Rune Seal",
			"hint": "Shoot both Conduit Crystals, or if an ally is with you, press [F] to send them to the East Plate.",
			"target": anc.get("puzzle_plate_a", Vector3(-12, 1.5, 26))},
		{"id": "courtyard", "title": "Clear the Courtyard & Confront Vessel",
			"hint": "Defeat patrolling Overseer units in the Courtyard to unlock the Sanctum.",
			"target": anc.get("courtyard_center", Vector3(0, 1.5, -18))},
		{"id": "sanctum", "title": "Enter Sanctum & Neutralize Core Threat",
			"hint": "Breach the Boss Sanctum and complete the primary chapter directive.",
			"target": anc.get("boss_spawn", Vector3(0, 1.5, -70))},
	]
	_refresh_hud()


func _refresh_hud() -> void:
	if _title_lbl == null or step_idx >= steps.size():
		return
	var s: Dictionary = steps[step_idx]
	_title_lbl.text = "%d/%d · %s" % [step_idx + 1, steps.size(), str(s["title"])]
	_hint_lbl.text = str(s["hint"])
	if _beacon_mesh != null:
		var t: Vector3 = s["target"]
		_beacon_mesh.position = Vector3(t.x, 3.8, t.z)


func _advance_step() -> void:
	step_idx = mini(step_idx + 1, steps.size() - 1)
	Sfx.play("confirm", -4.0)
	_refresh_hud()


func _check_puzzle_gate(_obj = null) -> void:
	var both_plates: bool = plates.size() >= 2 and bool(plates[0].active) and bool(plates[1].active)
	var both_crystals: bool = crystals.size() >= 2 and bool(crystals[0].active) and bool(crystals[1].active)
	var any_combo: bool = (plates.size() >= 2 and crystals.size() >= 2) and (
			(bool(plates[0].active) and bool(crystals[1].active)) or (bool(plates[1].active) and bool(crystals[0].active)))
	if (both_plates or both_crystals or any_combo) and gates.has("puzzle") and not gates["puzzle"].active:
		gates["puzzle"].open_gate()
		arena.hud.feed("PUZZLE SOLVED: Courtyard Portal Unsealed!", Color(0.25, 0.95, 1.0))
		if step_idx <= 1:
			step_idx = 2
			_refresh_hud()


func _unhandled_input(event: InputEvent) -> void:
	if arena == null or not arena.running() or arena.human == null or not arena.human.alive:
		return
	if event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_F:
			if companion_mgr == null or not companion_mgr.has_active_companion():
				var msg := "No active ally can receive this ping."
				if gates.has("puzzle") and not gates["puzzle"].active:
					msg += " Shoot both Conduit Crystals to unseal the gate."
				arena.hud.feed(msg, Color(1.0, 0.72, 0.3))
			elif gates.has("puzzle") and not gates["puzzle"].active and plates.size() >= 2:
				companion_mgr.ping_to(plates[1].global_position, "hold_anchor", "Holding the east rune plate.")
			elif terminal != null and not terminal.active:
				companion_mgr.ping_to(terminal.global_position, "hack_anchor", "Holding the memory terminal. Keep the area clear.")
			elif steps.size() > 3:
				companion_mgr.ping_to(steps[3]["target"], "hold_anchor", "Moving ahead to the core chamber.")
		elif event.physical_keycode == KEY_E and terminal != null:
			if arena.human.global_position.distance_to(terminal.global_position) <= 4.0 and not terminal.active:
				terminal.active = true
				arena.hud.feed("HACK INITIATED: Defend near the terminal!", Color(0.25, 0.95, 1.0))


func _physics_process(delta: float) -> void:
	if arena == null or not arena.running():
		return
	if _beacon_mesh != null:
		_beacon_mesh.rotation.y += delta * 2.2
		if step_idx < steps.size():
			var base_t: Vector3 = steps[step_idx]["target"]
			_beacon_mesh.position.y = 3.8 + sin(arena.t * 3.5) * 0.35

	for p in plates:
		p.step(delta, arena.fighters)
	for c in crystals:
		c.step(delta, arena.fighters)
	if terminal != null:
		terminal.step(delta, arena.fighters)
	_check_puzzle_gate()

	if step_idx == 0 and arena.human != null and arena.human.global_position.z < 36.5:
		_advance_step()
	elif step_idx == 2 and _courtyard_resolved:
		_advance_step()
	if step_idx == 3 and not final_room_reached and arena.human != null \
			and arena.human.global_position.z < -50.0:
		final_room_reached = true
		_hint_lbl.text = "Directive complete when the remaining threats are neutralized."
		arena.hud.feed("CORE CHAMBER REACHED — Complete the chapter directive.", Color(1.0, 0.78, 0.2))


func _on_unit_killed(_f, _shooter) -> void:
	_check_courtyard_progress()


func _on_unit_yielded(_f) -> void:
	_check_courtyard_progress()


func _check_courtyard_progress() -> void:
	if _courtyard_resolved:
		return
	# Unlock Sanctum Gate once non-boss Courtyard guards are neutralized/yielded
	var guards_left := 0
	for f in arena.fighters:
		if f.team == 1 and f.alive and not f.yielded and f.story_role != "hunter_boss":
			guards_left += 1
	if guards_left == 0:
		_courtyard_resolved = true
		if gates.has("sanctum") and not gates["sanctum"].active:
			gates["sanctum"].open_gate()
			arena.hud.feed("SANCTUM UNSEALED — Advance into the Core Chamber!", Color(1.0, 0.78, 0.2))
		_check_courtyard_step()


func _on_terminal_hack_complete(_obj) -> void:
	_courtyard_resolved = true
	if gates.has("sanctum") and not gates["sanctum"].active:
		gates["sanctum"].open_gate()
	arena.hud.feed("MEMORY TERMINAL HACKED — Sanctum gate unsealed.", Color(0.25, 0.95, 1.0))
	_check_courtyard_step()


func _check_courtyard_step() -> void:
	if step_idx < 3 and _courtyard_resolved:
		step_idx = 3
		_refresh_hud()
