# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7d01235eae41cd051b0a
extends Node3D
## The rifle every fighter carries: the AKM model from res://assets/props/akm (a box rifle when the
## model is missing) with a standard 4x scope on its top rail. It hangs on the fighter's aim pivot,
## so it points where the fighter aims; shots and tracers start at its muzzle.
##
## The model is real size (0.87 m) with the barrel along +Z; it is turned to face the game's -Z.

const MODEL := "res://assets/props/akm/source/akm/akm_zntc2.fbx"
const HOLD := Vector3(0.2, -0.27, -0.32)      # from the eyes: the right hip of a rifle hold
const MUZZLE := Vector3(0.0, 0.075, -0.37)    # in this node's space, after the turn

var muzzle: Marker3D
# In a character's hands (gun_mount.gd sets the pose every frame, after the animation), or, for first
# person and characters without a skeleton, at HOLD on the aim pivot.
var in_hands := false
var _hand_xf := Transform3D.IDENTITY


func set_hand_transform(xf: Transform3D) -> void:
	in_hands = true
	_hand_xf = xf
	global_transform = xf * _kick_xf()


func use_pivot() -> void:
	in_hands = false


func build(with_scope := true) -> void:
	position = HOLD
	var model: Node3D = null
	if ResourceLoader.exists(MODEL) and not "--no-models" in OS.get_cmdline_user_args():
		var scene: PackedScene = load(MODEL)
		model = scene.instantiate()
		model.rotation.y = PI                    # muzzle toward -Z
		add_child(model)
		_texture(model)
	else:
		_box(Vector3(0, 0.05, -0.05), Vector3(0.05, 0.08, 0.8), Color(0.12, 0.12, 0.13))     # receiver and barrel
		_box(Vector3(0, -0.06, 0.08), Vector3(0.04, 0.16, 0.06), Color(0.3, 0.2, 0.12))     # magazine
	if with_scope:
		_scope()
	muzzle = Marker3D.new()
	muzzle.position = MUZZLE
	add_child(muzzle)


const TEXTURES := "res://assets/props/akm/source/akm/textures/"
static var _materials := {}       # material name -> the textured material (shared by every rifle)


func _texture(model: Node) -> void:
	# The FBX names each material after its texture set (receiver, barrel, ...) but does not link
	# the files: build PBR materials from <name>_BaseColor/_Normal_DirectX/_Metallic/_Roughness/_AO.
	for n in model.find_children("*", "MeshInstance3D", true, false):
		var mi: MeshInstance3D = n
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		for s in mi.mesh.get_surface_count():
			var src := mi.mesh.surface_get_material(s)
			var key: String = src.resource_name if src != null else ""
			if not _materials.has(key):
				_materials[key] = _pbr(key)
			if _materials[key] != null:
				mi.set_surface_override_material(s, _materials[key])


func _pbr(set_name: String) -> StandardMaterial3D:
	var base := TEXTURES + set_name
	if set_name == "" or not ResourceLoader.exists(base + "_BaseColor.png"):
		return null
	var m := StandardMaterial3D.new()
	m.albedo_texture = load(base + "_BaseColor.png")
	if ResourceLoader.exists(base + "_Normal_DirectX.png"):
		m.normal_enabled = true
		m.normal_texture = load(base + "_Normal_DirectX.png")   # imported with Y flipped (OpenGL)
	if ResourceLoader.exists(base + "_Metallic.png"):
		m.metallic = 1.0
		m.metallic_texture = load(base + "_Metallic.png")
		m.metallic_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	if ResourceLoader.exists(base + "_Roughness.png"):
		m.roughness = 1.0
		m.roughness_texture = load(base + "_Roughness.png")
		m.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	if ResourceLoader.exists(base + "_AO.png"):
		m.ao_enabled = true
		m.ao_texture = load(base + "_AO.png")
		m.ao_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	return m


func muzzle_position() -> Vector3:
	return muzzle.global_position


var _kick := 0.0
var _flash: OmniLight3D = null
var _flash_mesh: MeshInstance3D = null


func kick() -> void:
	# Recoil (the rifle jumps back and up a little) and a muzzle flash, for one shot.
	_kick = 1.0
	if _flash == null:
		_flash = OmniLight3D.new()
		_flash.light_color = Color(1.0, 0.75, 0.4)
		_flash.omni_range = 4.0
		_flash.light_energy = 0.0
		muzzle.add_child(_flash)
		_flash_mesh = MeshInstance3D.new()
		var q := SphereMesh.new()
		q.radius = 0.045
		q.height = 0.12
		_flash_mesh.mesh = q
		_flash_mesh.rotation.x = PI / 2
		_flash_mesh.position.z = -0.04
		var m := StandardMaterial3D.new()
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.albedo_color = Color(1.0, 0.8, 0.35)
		m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		_flash_mesh.material_override = m
		_flash_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		muzzle.add_child(_flash_mesh)
	_flash_mesh.rotation.z = randf() * TAU


func _kick_xf() -> Transform3D:
	# Recoil: back and up a little, muzzle rising.
	return Transform3D(Basis(Vector3.RIGHT, 0.06 * _kick), Vector3(0, 0.012, 0.045) * _kick)


func _process(delta: float) -> void:
	_kick = maxf(0.0, _kick - delta * 12.0)
	if not in_hands:
		transform = Transform3D(Basis.IDENTITY, HOLD) * _kick_xf()
	if _flash != null:
		_flash.light_energy = 2.5 * _kick if _kick > 0.5 else 0.0
		_flash_mesh.visible = _kick > 0.55


func _scope() -> void:
	# A 4x day scope on two rings, on the top rail (the rail is 0.126 m above the bore line).
	var body := StandardMaterial3D.new()
	body.albedo_color = Color(0.07, 0.075, 0.08)
	body.metallic = 0.6
	body.roughness = 0.4
	var tube := _cylinder(0.016, 0.016, 0.2, body)
	tube.position = Vector3(0, 0.17, -0.06)
	var front := _cylinder(0.024, 0.017, 0.06, body)            # objective bell
	front.position = Vector3(0, 0.17, -0.18)
	var back := _cylinder(0.019, 0.021, 0.045, body)            # eyepiece
	back.position = Vector3(0, 0.17, 0.06)
	var turret := MeshInstance3D.new()
	var tm := CylinderMesh.new()
	tm.top_radius = 0.008
	tm.bottom_radius = 0.008
	tm.height = 0.03
	turret.mesh = tm
	turret.material_override = body
	turret.position = Vector3(0, 0.19, -0.05)
	add_child(turret)
	for z in [-0.11, 0.0]:
		_box(Vector3(0, 0.145, z), Vector3(0.03, 0.035, 0.016), Color(0.06, 0.06, 0.065))   # rings
	var glass := StandardMaterial3D.new()
	glass.albedo_color = Color(0.25, 0.45, 0.75)
	glass.metallic = 1.0
	glass.roughness = 0.05
	glass.emission_enabled = true
	glass.emission = Color(0.1, 0.25, 0.45)
	var lens := _cylinder(0.021, 0.021, 0.002, glass)
	lens.position = Vector3(0, 0.17, -0.211)


func _cylinder(r_front: float, r_back: float, length: float, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var m := CylinderMesh.new()
	m.top_radius = r_front
	m.bottom_radius = r_back
	m.height = length
	m.radial_segments = 20
	mi.mesh = m
	mi.material_override = mat
	mi.rotation.x = -PI / 2                       # the cylinder's axis along Z; "top" toward -Z (front)
	add_child(mi)
	return mi


func _box(pos: Vector3, size: Vector3, color: Color) -> void:
	var mi := MeshInstance3D.new()
	var m := BoxMesh.new()
	m.size = size
	mi.mesh = m
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.metallic = 0.5
	mat.roughness = 0.5
	mi.material_override = mat
	mi.position = pos
	add_child(mi)
