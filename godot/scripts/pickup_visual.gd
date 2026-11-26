# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ea82509b1d11ffd827fe
extends Node3D
## How a pickup looks: a model from res://assets/props (the syringe is the med kit; drums, jerry
## cans and nitro tanks from the power-ups pack are ammo and the power-ups) with a soft glow in the
## pickup's colour underneath, so it reads from a distance. Falls back to a glowing prism when the
## model files are missing.
##
##   health       syringe            +40 health
##   ammo         green drum         +30 rounds
##   shield       blue nitro tank    no damage for 5 s
##   speed        red jerry can      1.5x speed for 6 s
##   triple_shot  orange nitro tank  three shots per trigger pull for 6 s

const PACK := "res://assets/props/powerups/source/Powerups_Present.fbx"
const PACK_TEX := "res://assets/props/powerups/textures/"
const SYRINGE := "res://assets/props/syringe/source/rust_syringe/Untitled.obj"
const SYRINGE_TEX := "res://assets/props/syringe/textures/MedicalSyringe_"
# kind -> [mesh in the pack, albedo texture, texture set for normal/metallic/roughness, height m, glow]
const KINDS := {
	"ammo": ["pup_drum_green", "Barrel_Green", "Barrel_Low_Checker", 0.8, Color(1.0, 0.85, 0.2)],
	"shield": ["pup_canister_green", "NitroTank_Blue", "NitroTank_Low_Checker", 0.95, Color(0.3, 0.6, 1.0)],
	"speed": ["pup_jerry_can_yellow", "Jerry_Can_Red", "Jerry_Can_Low_Checker", 0.6, Color(1.0, 0.45, 0.2)],
	"triple_shot": ["pup_canister_blue", "NitroTank_Orange", "NitroTank_Low_Checker", 0.95, Color(1.0, 0.3, 0.8)],
}
const HEALTH_GLOW := Color(0.25, 1.0, 0.45)

static var _cache := {}           # kind -> [Mesh, Material, Transform3D]

var kind := ""
var model: Node3D                 # spun and bobbed by the world


static func color_of(k: String) -> Color:
	return HEALTH_GLOW if k == "health" else (KINDS[k][4] if KINDS.has(k) else Color.WHITE)


func build(p_kind: String) -> void:
	kind = p_kind
	model = Node3D.new()
	add_child(model)
	var part: Array = _part(kind)
	if part.is_empty():
		_prism()
	else:
		var mi := MeshInstance3D.new()
		mi.mesh = part[0]
		mi.material_override = part[1]
		mi.transform = part[2]
		model.add_child(mi)
	_glow()


func _glow() -> void:
	var c := color_of(kind)
	var disc := MeshInstance3D.new()
	var m := CylinderMesh.new()
	m.top_radius = 0.75
	m.bottom_radius = 0.75
	m.height = 0.02
	disc.mesh = m
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.albedo_color = Color(c.r, c.g, c.b, 0.35)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	disc.material_override = mat
	disc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	disc.position.y = -0.95
	add_child(disc)
	var light := OmniLight3D.new()
	light.light_color = c
	light.light_energy = 1.2
	light.omni_range = 3.0
	light.position.y = -0.4
	add_child(light)


func _prism() -> void:
	var mi := MeshInstance3D.new()
	var mesh := PrismMesh.new()
	mesh.size = Vector3(0.6, 0.8, 0.6)
	mi.mesh = mesh
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color_of(kind)
	mat.emission_enabled = true
	mat.emission = color_of(kind) * 0.6
	mi.material_override = mat
	model.add_child(mi)


# ------------------------------------------------------------- the models
static func _part(k: String) -> Array:
	# [mesh, material, transform] for a kind: the model scaled to its height, standing centred
	# on the origin (the world places the pickup ~1 m above the ground and bobs it).
	if _cache.has(k):
		return _cache[k]
	if "--no-models" in OS.get_cmdline_user_args():
		_cache[k] = []
		return []
	if k == "health":
		var out := []
		if ResourceLoader.exists(SYRINGE):
			out = _fit_part(load(SYRINGE), _syringe_material(), 1.0, false, Transform3D.IDENTITY)
		_cache[k] = out
		return out
	if KINDS.has(k):
		var pack: Node = (load(PACK) as PackedScene).instantiate() if ResourceLoader.exists(PACK) else null
		for kk in KINDS.keys():
			if _cache.has(kk):
				continue
			var out := []
			var spec: Array = KINDS[kk]
			var src: MeshInstance3D = pack.find_child(spec[0], true, false) if pack != null else null
			if src != null and src.mesh != null:
				var node_xf := Transform3D.IDENTITY
				var n: Node = src
				while n != null and n != pack:
					if n is Node3D:
						node_xf = (n as Node3D).transform * node_xf
					n = n.get_parent()
				node_xf.origin = Vector3.ZERO
				out = _fit_part(src.mesh, _pack_material(spec[1], spec[2]), spec[3], false, node_xf)
			_cache[kk] = out
		if pack != null:
			pack.free()
		return _cache[k]
	_cache[k] = []
	return []


static func _fit_part(mesh: Mesh, mat: Material, height: float, lay_down: bool, node_xf: Transform3D) -> Array:
	var box: AABB = node_xf * mesh.get_aabb()
	var longest: float = maxf(box.size.y, maxf(box.size.x, box.size.z))
	var s: float = height / maxf(box.size.y if not lay_down else longest, 0.0001)
	var basis := Basis.from_scale(Vector3.ONE * s) * node_xf.basis
	box = Transform3D(Basis.from_scale(Vector3.ONE * s), Vector3.ZERO) * box
	var tilt := Basis.IDENTITY
	if lay_down:
		# the syringe: its longest axis tilted 30 degrees above level
		if box.size.y == longest:
			tilt = Basis(Vector3.FORWARD, PI / 2 - 0.52)
		elif box.size.x == longest:
			tilt = Basis(Vector3.FORWARD, 0.52)
		else:
			tilt = Basis(Vector3.RIGHT, 0.52)
	basis = tilt * basis
	var centre: Vector3 = tilt * (box.position + box.size / 2.0)
	return [mesh, mat, Transform3D(basis, -centre)]


static func _tex(path: String) -> Texture2D:
	return load(path) if ResourceLoader.exists(path) else null


static func _pack_material(albedo: String, set_name: String) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_texture = _tex(PACK_TEX + albedo + ".png")
	var n := _tex(PACK_TEX + set_name + "_Normal.png")
	if n != null:
		m.normal_enabled = true
		m.normal_texture = n
	var met := _tex(PACK_TEX + set_name + "_Metallic.png")
	if met != null:
		m.metallic = 1.0
		m.metallic_texture = met
		m.metallic_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	var rough := _tex(PACK_TEX + set_name + "_Roughness.png")
	if rough != null:
		m.roughness = 1.0
		m.roughness_texture = rough
		m.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	else:
		m.roughness = 0.55
	if albedo.begins_with("Jerry"):
		var ao := _tex(PACK_TEX + "Jerry_Can_AO.png")
		if ao != null:
			m.ao_enabled = true
			m.ao_texture = ao
			m.ao_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	return m


static func _syringe_material() -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_texture = _tex(SYRINGE_TEX + "basecolor.png")
	var n := _tex(SYRINGE_TEX + "normal.png")
	if n != null:
		m.normal_enabled = true
		m.normal_texture = n
	var met := _tex(SYRINGE_TEX + "metallic.png")
	if met != null:
		m.metallic = 1.0
		m.metallic_texture = met
		m.metallic_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	m.roughness = 0.35
	var ao := _tex(SYRINGE_TEX + "AO.png")
	if ao != null:
		m.ao_enabled = true
		m.ao_texture = ao
		m.ao_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	m.emission_enabled = true                            # a faint green so the med kit stands out
	m.emission = HEALTH_GLOW * 0.12
	return m
