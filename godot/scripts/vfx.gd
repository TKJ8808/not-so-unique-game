# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-39cff9f19c8ceb39b72c
# Elder Mind (c) 2026 Tarun Kumar Jain and Nirmit Srivastava. All rights reserved.
# Original work of Tarun Kumar Jain and Nirmit Srivastava.
extends GPUParticles3D
## Lightweight one-shot 3D particle bursts (bullet impacts, eliminations, shattered props).
## Skips particle creation in headless runs so automated tests pay zero cost.

var _ttl := 1.0


static func impact(parent: Node, pos: Vector3, normal: Vector3, is_body: bool, color := Color(1.0, 0.72, 0.28)) -> void:
	var dir := normal.normalized() if normal.length() > 0.1 else Vector3.UP
	var col := color if is_body else Color(1.0, 0.78, 0.42)
	var emit := 2.8 if is_body else 1.8
	_burst(parent, pos + dir * 0.04, dir, 52.0, 10 if is_body else 8, 0.32, 3.0, 8.5,
			Vector3(0.045, 0.045, 0.045), col, emit)


static func elim(parent: Node, pos: Vector3, color: Color) -> void:
	# THE FINALS-inspired coin/voxel burst on takedown.
	var gold := Color(1.0, 0.78, 0.18).lerp(color, 0.3)
	_burst(parent, pos, Vector3.UP, 75.0, 28, 0.75, 4.0, 9.5, Vector3(0.085, 0.085, 0.03), gold, 3.0,
			Vector3(0.25, 0.4, 0.25))


static func shatter(parent: Node, pos: Vector3, size: Vector3, kind: String, color: Color) -> void:
	var glass := kind == "glass"
	var chunk := Vector3(0.11, 0.11, 0.025) if glass else Vector3(0.12, 0.09, 0.09)
	var col := Color(0.75, 0.94, 1.0) if glass else color
	_burst(parent, pos, Vector3.UP, 85.0, 22, 0.65, 2.5, 7.5, chunk, col, 1.4 if glass else 0.0, size * 0.42)


static func _burst(parent: Node, pos: Vector3, dir: Vector3, spread_deg: float, count: int, life: float,
		vmin: float, vmax: float, chunk: Vector3, col: Color, emit_energy: float, extents := Vector3.ZERO) -> void:
	if parent == null or not parent.is_inside_tree() or DisplayServer.get_name() == "headless":
		return
	var p = load("res://scripts/vfx.gd").new()
	p.position = pos
	p.one_shot = true
	p.explosiveness = 1.0
	p.amount = count
	p.lifetime = life
	p._ttl = life + 0.15
	p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var pm := ParticleProcessMaterial.new()
	pm.direction = dir
	pm.spread = spread_deg
	pm.initial_velocity_min = vmin
	pm.initial_velocity_max = vmax
	pm.gravity = Vector3(0, -15.0, 0)
	pm.angular_velocity_min = -360.0
	pm.angular_velocity_max = 360.0
	pm.scale_min = 0.6
	pm.scale_max = 1.25
	if extents != Vector3.ZERO:
		pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
		pm.emission_box_extents = extents
	p.process_material = pm
	var mesh := BoxMesh.new()
	mesh.size = chunk
	var mat := StandardMaterial3D.new()
	mat.albedo_color = col
	mat.roughness = 0.25 if emit_energy > 0.0 else 0.75
	if emit_energy > 0.0:
		mat.emission_enabled = true
		mat.emission = col
		mat.emission_energy_multiplier = emit_energy
	mesh.surface_set_material(0, mat)
	p.draw_pass_1 = mesh
	parent.add_child(p)
	p.emitting = true


func _process(delta: float) -> void:
	_ttl -= delta
	if _ttl <= 0.0:
		queue_free()
