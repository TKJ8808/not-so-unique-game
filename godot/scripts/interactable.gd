# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-8c49199a02ab93531dba
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends Node3D
## Interactive adventure objects: Energy Barrier Gates, Co-Op Floor Plates, Shootable Conduits,
## and Hackable Memory Terminals used by quest_engine.gd and companion_ai.gd.

signal activated(obj)
signal deactivated(obj)
signal hack_complete(obj)

var kind := "plate"              # gate | plate | crystal | terminal
var active := false
var label := ""
var radius := 2.4
var hack_progress := 0.0
var hack_duration := 8.0

var _mesh: MeshInstance3D = null
var _mat: StandardMaterial3D = null
var _col: CollisionShape3D = null
var _ring: MeshInstance3D = null
var _base_col := Color(1.0, 0.45, 0.2)
var _on_col := Color(0.2, 0.95, 1.0)
var _occupant_inside := false
var _bodies_ref: Array = []


func setup(p_kind: String, pos: Vector3, p_size := Vector3(16.0, 7.0, 0.8), p_label := "") -> void:
	kind = p_kind
	label = p_label
	position = pos
	match kind:
		"gate":
			_build_gate(p_size)
		"plate":
			_build_plate()
		"crystal":
			_build_crystal()
		"terminal":
			_build_terminal()


func _build_gate(size: Vector3) -> void:
	var body := StaticBody3D.new()
	body.collision_layer = 1
	body.collision_mask = 0
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = size
	cs.shape = bs
	cs.position.y = size.y * 0.5
	body.add_child(cs)
	_col = cs
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.position.y = size.y * 0.5
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(1.0, 0.25, 0.35, 0.36)
	m.emission_enabled = true
	m.emission = Color(1.0, 0.22, 0.32)
	m.emission_energy_multiplier = 2.2
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	mi.material_override = m
	body.add_child(mi)
	_mesh = mi
	_mat = m
	add_child(body)


func _build_plate() -> void:
	var mi := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 1.9
	cm.bottom_radius = 2.05
	cm.height = 0.14
	mi.mesh = cm
	mi.position.y = 0.08
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(1.0, 0.65, 0.15)
	m.emission_enabled = true
	m.emission = Color(1.0, 0.58, 0.12)
	m.emission_energy_multiplier = 1.6
	mi.material_override = m
	add_child(mi)
	_mesh = mi
	_mat = m


func _build_crystal() -> void:
	# Can be shot with weapons (take_hit) OR activated closely with [E]
	var body := StaticBody3D.new()
	body.collision_layer = 1 | 2
	body.collision_mask = 0
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(1.1, 1.8, 1.1)
	cs.shape = bs
	body.add_child(cs)
	var mi := MeshInstance3D.new()
	var pm := PrismMesh.new()
	pm.size = Vector3(1.0, 1.7, 1.0)
	mi.mesh = pm
	var m := StandardMaterial3D.new()
	m.albedo_color = _base_col
	m.emission_enabled = true
	m.emission = _base_col
	m.emission_energy_multiplier = 2.0
	mi.material_override = m
	body.add_child(mi)
	body.position.y = 2.2
	# Forward shootable hit calls from collider StaticBody3D onto this controller
	body.set_script(_relay_script())
	body.set("owner_node", self)
	add_child(body)
	_mesh = mi
	_mat = m


static func _relay_script() -> GDScript:
	var g := GDScript.new()
	g.source_code = "extends StaticBody3D\nvar owner_node = null\nfunc take_hit(_amt: float) -> float:\n\tif owner_node != null:\n\t\towner_node.trigger_crystal()\n\treturn 1.0\nfunc break_hit(_amt: float, _pos: Vector3) -> void:\n\tif owner_node != null:\n\t\towner_node.trigger_crystal()\n"
	g.reload()
	return g


func _build_terminal() -> void:
	var base := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(1.2, 1.5, 0.8)
	base.mesh = bm
	base.position.y = 0.75
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(0.12, 0.16, 0.22)
	m.emission_enabled = true
	m.emission = Color(0.2, 0.85, 1.0)
	m.emission_energy_multiplier = 1.4
	base.material_override = m
	add_child(base)
	_mesh = base
	_mat = m


func bind_fighters(bodies: Array) -> void:
	_bodies_ref = bodies


func open_gate() -> void:
	if active:
		return
	active = true
	if _col != null:
		_col.set_deferred("disabled", true)
	if _mesh != null:
		_mesh.visible = false
	Sfx.play("confirm", -2.0)
	activated.emit(self)


func trigger_crystal() -> void:
	if kind != "crystal" or active:
		return
	active = true
	if _mat != null:
		_mat.albedo_color = _on_col
		_mat.emission = _on_col
		_mat.emission_energy_multiplier = 3.2
	Sfx.play("powerup", -3.0)
	activated.emit(self)


func step(delta: float, actors: Array) -> void:
	if kind == "crystal" and _mesh != null:
		_mesh.rotation.y += delta * (3.0 if active else 1.2)
	elif kind == "plate":
		var weighted := false
		for f in actors:
			if is_instance_valid(f) and f.alive and f.team == 0 and f.global_position.distance_to(global_position) <= radius:
				weighted = true
				break
		if weighted != _occupant_inside:
			_occupant_inside = weighted
			active = weighted
			if _mat != null:
				var c := _on_col if active else Color(1.0, 0.65, 0.15)
				_mat.albedo_color = c
				_mat.emission = c
				_mat.emission_energy_multiplier = 2.8 if active else 1.4
			if active:
				Sfx.play("beep", -5.0)
				activated.emit(self)
			else:
				deactivated.emit(self)
	elif kind == "terminal" and active and hack_progress < hack_duration:
		var guarded := false
		for f in actors:
			if is_instance_valid(f) and f.alive and f.team == 0 and f.global_position.distance_to(global_position) <= 5.5:
				guarded = true
				break
		if guarded:
			hack_progress = minf(hack_duration, hack_progress + delta)
			if hack_progress >= hack_duration:
				if _mat != null:
					_mat.emission = Color(0.25, 1.0, 0.55)
				Sfx.play("confirm", -2.0)
				hack_complete.emit(self)
