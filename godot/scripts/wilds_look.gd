# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-863e4ca38498a037f927
extends RefCounted
## How the wilds map looks: textured ground with dirt trails, mossy stone ruins, boulders, pines and
## broadleaf trees, and visual-only grass, bushes, pebbles and rubble. world.gd keeps the gameplay
## (collision, cover, navigation); this file only adds what is drawn. Textures are CC0 from Poly Haven
## (assets/wilds/CREDITS.md). Every texture falls back to a flat colour if it is missing.

const TEX := "res://assets/wilds/textures/%s/%s_%s_1k.jpg"
const CRATE := "res://assets/city/models/wooden_crate_02/wooden_crate_02.gltf"
const TerrainShader := preload("res://shaders/wilds_terrain.gdshader")
const GrassShader := preload("res://shaders/wilds_grass.gdshader")
const TRAIL_HALF := 1.2          # half width of a trail (meters); the terrain shader has the same default
const GRASS_PER_M2 := 1.9
const GRASS_CHUNK := 12.0        # grass is cut into square chunks so far ones are not drawn
const GRASS_RANGE := 54.0

var trails: Array = []           # Vector4(a.x, a.z, b.x, b.z): worn paths between the middle and the ruins
var patches: Array = []          # Vector3(x, z, radius): worn ground in the middle and inside each ruin
var _mats := {}
var _meshes := {}
var _crate: PackedScene
var _rng := RandomNumberGenerator.new()


func _init(p_seed: int) -> void:
	_rng.seed = p_seed * 7919 + 13


# ------------------------------------------------------------- trails
func plan_trails(ruins: Array) -> void:
	# ruins: Vector3 centres. A trail runs from the middle to every ruin, and some ruins are joined
	# to their neighbour round the ring.
	trails.clear()
	patches = [Vector3(0, 0, 7.5)]
	var ring := ruins.duplicate()
	ring.sort_custom(func(a, b): return atan2(a.z, a.x) < atan2(b.z, b.x))
	for i in ring.size():
		var c: Vector3 = ring[i]
		var start := Vector2(c.x, c.z).normalized() * 6.0
		trails.append(Vector4(start.x, start.y, c.x, c.z))
		patches.append(Vector3(c.x, c.z, 4.0))
		var nb: Vector3 = ring[(i + 1) % ring.size()]
		if ring.size() > 2 and _rng.randf() < 0.5 and Vector2(c.x - nb.x, c.z - nb.z).length() < 60.0:
			trails.append(Vector4(c.x, c.z, nb.x, nb.z))


func dirt_distance(p: Vector2) -> float:
	# Distance to the nearest trail or worn patch edge (meters). Mirrors wilds_terrain.gdshader.
	var d := 1e5
	for i in trails.size():
		var tr: Vector4 = trails[i]
		var a := Vector2(tr.x, tr.y)
		var ab := Vector2(tr.z, tr.w) - a
		var length := maxf(ab.length(), 0.01)
		var t := clampf((p - a).dot(ab) / (length * length), 0.0, 1.0)
		var n := Vector2(-ab.y, ab.x) / length
		var along := t * length
		var wob := (sin(along * 0.13 + i * 1.7) * 1.6 + sin(along * 0.31 + i * 0.9) * 0.6) * sin(t * PI)
		d = minf(d, p.distance_to(a + ab * t + n * wob))
	for pt in patches:
		d = minf(d, p.distance_to(Vector2(pt.x, pt.y)) - pt.z + TRAIL_HALF)
	return d


# ---------------------------------------------------------- materials
func _tex(name: String, kind: String) -> Texture2D:
	var path := TEX % [name, name, kind]
	return load(path) if ResourceLoader.exists(path) else null


func terrain_material(noise_seed: int) -> Material:
	var alb := _tex("leafy_grass", "diff")
	if alb == null:                                   # no textures: the old flat green
		var flat := StandardMaterial3D.new()
		flat.albedo_color = Color(0.3, 0.45, 0.22)
		flat.roughness = 0.95
		return flat
	var m := ShaderMaterial.new()
	m.shader = TerrainShader
	for pair in [["grass", "leafy_grass"], ["trail", "rocky_trail"], ["rock", "rock_face_03"]]:
		m.set_shader_parameter(pair[0] + "_alb", _tex(pair[1], "diff"))
		m.set_shader_parameter(pair[0] + "_nor", _tex(pair[1], "nor_gl"))
		m.set_shader_parameter(pair[0] + "_arm", _tex(pair[1], "arm"))
	var fn := FastNoiseLite.new()
	fn.seed = noise_seed
	fn.frequency = 0.02
	fn.fractal_octaves = 3
	var img := fn.get_seamless_image(256, 256)
	m.set_shader_parameter("macro", ImageTexture.create_from_image(img))
	var tv := PackedVector4Array()
	for tr in trails:
		tv.append(tr)
	while tv.size() < 12:
		tv.append(Vector4.ZERO)
	var pv := PackedVector4Array()
	for pt in patches:
		pv.append(Vector4(pt.x, pt.y, pt.z, 0))
	while pv.size() < 8:
		pv.append(Vector4.ZERO)
	m.set_shader_parameter("trails", tv)
	m.set_shader_parameter("trail_count", mini(trails.size(), 12))
	m.set_shader_parameter("patches", pv)
	m.set_shader_parameter("patch_count", mini(patches.size(), 8))
	m.set_shader_parameter("trail_half", TRAIL_HALF)
	return m


func mat(key: String) -> Material:
	# "stone" (ruin walls), "rock", "rock2" (boulders), "bark", "leaf0".."leaf2" (crowns), "bush"
	if _mats.has(key):
		return _mats[key]
	var spec := {
		"stone": ["mossy_stone_wall", 0.42, Color(0.95, 0.95, 0.92), Color(0.55, 0.52, 0.48)],
		"rock": ["mossy_rock", 0.5, Color(0.95, 0.95, 0.95), Color(0.42, 0.42, 0.45)],
		"rock2": ["rock_face_03", 0.35, Color(0.9, 0.88, 0.86), Color(0.45, 0.44, 0.44)],
		"bark": ["pine_bark", 0.9, Color(0.95, 0.9, 0.85), Color(0.36, 0.25, 0.15)],
		"leaf0": ["leafy_grass", 0.7, Color(0.55, 0.72, 0.5), Color(0.16, 0.36, 0.16)],
		"leaf1": ["leafy_grass", 0.7, Color(0.5, 0.62, 0.42), Color(0.18, 0.32, 0.14)],
		"leaf2": ["leafy_grass", 0.7, Color(0.7, 0.78, 0.45), Color(0.24, 0.4, 0.15)],
		"bush": ["leafy_grass", 1.1, Color(0.62, 0.75, 0.5), Color(0.2, 0.38, 0.16)],
	}
	var s: Array = spec.get(key, spec["stone"])
	var m := ORMMaterial3D.new()
	var alb := _tex(s[0], "diff")
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	if alb != null:
		m.albedo_texture = alb
		m.albedo_color = s[2]
		var nor := _tex(s[0], "nor_gl")
		if nor != null:
			m.normal_enabled = true
			m.normal_texture = nor
		var arm := _tex(s[0], "arm")
		if arm != null:
			m.orm_texture = arm
	else:
		m.albedo_color = s[3]
		m.roughness = 0.9
	m.uv1_triplanar = true                            # world-space mapping: no stretching on scaled meshes
	m.uv1_world_triplanar = true
	m.uv1_scale = Vector3.ONE * float(s[1])
	m.uv1_triplanar_sharpness = 4.0
	if key.begins_with("leaf") or key == "bush":
		m.metallic = 0.0
		m.roughness = 0.95
	_mats[key] = m
	return m


# ---------------------------------------------------------------- meshes
func blob(variant: int, round := 3.0, bump := 0.12) -> ArrayMesh:
	# A lumpy boulder (or leafy crown) filling the cube -1..1: a sphere pushed out towards a
	# rounded cube (round = superellipse exponent, 2 = sphere) and roughened with noise.
	var key := "blob_%d_%.1f_%.2f" % [variant, round, bump]
	if _meshes.has(key):
		return _meshes[key]
	var sm := SphereMesh.new()
	sm.radial_segments = 20
	sm.rings = 12
	var arr := sm.get_mesh_arrays()
	var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
	var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX]
	var fn := FastNoiseLite.new()
	fn.seed = 101 + variant * 37
	fn.frequency = 0.9
	for i in verts.size():
		var d := verts[i].normalized()
		var s := pow(pow(absf(d.x), round) + pow(absf(d.y), round) + pow(absf(d.z), round), 1.0 / round)
		var r := 1.0 + bump * fn.get_noise_3dv(d * 1.6) + bump * 0.5 * fn.get_noise_3dv(d * 4.0 + Vector3(9, 3, 1))
		var v := d / s * r
		if v.y < -0.75:
			v.y = -0.75 - (v.y + 0.75) * 0.2              # a flatter base
		verts[i] = v
	var acc := {}                                     # smooth normals shared across the UV seam
	for t in range(0, idx.size(), 3):
		var a := verts[idx[t]]
		var b := verts[idx[t + 1]]
		var c := verts[idx[t + 2]]
		var fnorm := (b - a).cross(c - a)
		if fnorm.dot(a + b + c) < 0.0:
			fnorm = -fnorm
		for k in 3:
			var kk := verts[idx[t + k]].snappedf(0.0001)
			acc[kk] = acc.get(kk, Vector3.ZERO) + fnorm
	var normals := PackedVector3Array()
	normals.resize(verts.size())
	for i in verts.size():
		normals[i] = (acc[verts[i].snappedf(0.0001)] as Vector3).normalized()
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = normals
	arr[Mesh.ARRAY_TANGENT] = null
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	_meshes[key] = mesh
	return mesh


func _tuft() -> ArrayMesh:
	# Five bent blades, 1 m tall before scaling. UV.y is 0 at the root and 1 at the tip.
	if _meshes.has("tuft"):
		return _meshes["tuft"]
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for b in 7:
		var yaw := TAU * b / 7.0 + 0.5 * sin(b * 2.3)
		var out := Vector3(cos(yaw), 0, sin(yaw))
		var side := Vector3(-out.z, 0, out.x)
		var root := out * (0.03 + 0.05 * fmod(b * 0.61, 1.0))
		var lean := 0.12 + 0.16 * fmod(b * 0.37, 1.0)
		var w := 0.02
		var pts := [root - side * w, root + side * w,
				root + out * lean * 0.35 + Vector3(0, 0.55, 0) - side * w * 0.6,
				root + out * lean * 0.35 + Vector3(0, 0.55, 0) + side * w * 0.6,
				root + out * lean + Vector3(0, 0.75 + 0.25 * fmod(b * 0.53, 1.0), 0)]
		var uvs := [Vector2(0, 0), Vector2(1, 0), Vector2(0, 0.55), Vector2(1, 0.55), Vector2(0.5, 1)]
		for tri in [[0, 1, 2], [1, 3, 2], [2, 3, 4]]:
			for k in tri:
				st.set_color(Color.WHITE)
				st.set_uv(uvs[k])
				st.set_normal(Vector3.UP)
				st.add_vertex(pts[k])
	var mesh := st.commit()
	_meshes["tuft"] = mesh
	return mesh


# --------------------------------------------------------------- props
func boulder(body: Node3D, size: Vector3) -> void:
	# The drawn rock for a box-shaped boulder (body is centred on the box). Slightly larger than the
	# box sideways and sunk into the ground, so its collision stays inside what is drawn.
	var mi := MeshInstance3D.new()
	mi.mesh = blob(_rng.randi() % 6, 3.0, 0.13)
	mi.material_override = mat("rock" if _rng.randf() < 0.6 else "rock2")
	mi.scale = Vector3(size.x * 0.58, size.y * 0.56, size.z * 0.58)
	mi.position.y = -size.y * 0.04
	mi.rotation.y = _rng.randf() * TAU
	body.add_child(mi)


func crates(body: Node3D, height: float) -> bool:
	# Two wooden crates side by side and one across the top (1.06 x 0.94 x 1.17 m). body sits at
	# the ground, height is the collision box height. Returns false if the model is missing.
	if _crate == null:
		if not ResourceLoader.exists(CRATE):
			return false
		_crate = load(CRATE)
	var base := -height / 2.0
	for k in 3:
		var m: Node3D = _crate.instantiate()
		if k < 2:
			m.position = Vector3(-0.265 if k == 0 else 0.265, base + 0.02, 0)
			m.rotation.y = _rng.randf_range(-0.06, 0.06)
		else:
			m.position = Vector3(_rng.randf_range(-0.05, 0.05), base + 0.49, _rng.randf_range(-0.1, 0.1))
			m.rotation.y = PI / 2.0 + _rng.randf_range(-0.2, 0.2)
		body.add_child(m)
	return true


func tree(body: Node3D, trunk_h: float, crown_r: float) -> void:
	# A pine (stacked cones) or a broadleaf (a cluster of leafy lumps) on a bark trunk. Only the
	# trunk collides (world.gd::_tree), as before.
	var pine := _rng.randf() < 0.55
	var trunk := MeshInstance3D.new()
	var cyl := CylinderMesh.new()
	cyl.top_radius = 0.13 if pine else 0.2
	cyl.bottom_radius = 0.36
	cyl.height = trunk_h + (1.6 if pine else 0.4)
	cyl.radial_segments = 10
	trunk.mesh = cyl
	trunk.material_override = mat("bark")
	trunk.position.y = cyl.height / 2.0 - 0.1
	body.add_child(trunk)
	var leaf := mat("leaf%d" % (_rng.randi() % 3))
	if pine:
		var layers := 5
		var base := trunk_h * 0.4
		var span := trunk_h * 0.55 + crown_r * 1.5
		for k in layers:
			var f := float(k) / layers
			var cone := MeshInstance3D.new()
			var cm := CylinderMesh.new()
			cm.top_radius = 0.0
			cm.bottom_radius = crown_r * (1.05 - f * 0.6)
			cm.height = span * 0.42
			cm.radial_segments = 12
			cm.rings = 1
			cone.mesh = cm
			cone.material_override = leaf
			cone.position = Vector3(_rng.randf_range(-0.08, 0.08), base + span * f * 0.62 + cm.height * 0.5,
					_rng.randf_range(-0.08, 0.08))
			cone.rotation.y = _rng.randf() * TAU
			body.add_child(cone)
	else:
		var lumps := _rng.randi_range(4, 6)
		for k in lumps:
			var a := TAU * k / lumps + _rng.randf_range(-0.4, 0.4)
			var r := crown_r * _rng.randf_range(0.55, 0.8)
			var off := Vector3(cos(a), 0, sin(a)) * crown_r * _rng.randf_range(0.35, 0.6) if k > 0 else Vector3.ZERO
			var mi := MeshInstance3D.new()
			mi.mesh = blob(_rng.randi() % 6, 2.0, 0.22)
			mi.material_override = leaf
			mi.scale = Vector3(r, r * 0.8, r)
			mi.position = off + Vector3(0, trunk_h + crown_r * (0.25 if k > 0 else 0.6) + _rng.randf_range(-0.2, 0.3), 0)
			mi.rotation.y = _rng.randf() * TAU
			body.add_child(mi)


# --------------------------------------------- visual only: grass and stones
func dress(root: Node3D, world, radius: float, ruins: Array) -> void:
	# Grass, bushes, pebbles and rubble. Drawn only (nothing here collides or changes navigation).
	if DisplayServer.get_name() == "headless":
		return
	_grass(root, world, radius)
	_scatter_multi(root, world, radius, "pebbles", blob(7, 2.6, 0.18), mat("rock2"), 900,
			Vector2(0.06, 0.22), 0.55, -2.0)
	_scatter_multi(root, world, radius, "bushes", blob(8, 2.0, 0.25), mat("bush"), 140,
			Vector2(0.35, 0.7), 0.75, 2.0)
	_rubble(root, world, ruins)


func _ok_spot(world, x: float, z: float, keep_off_dirt: float) -> bool:
	if keep_off_dirt > -1.0 and dirt_distance(Vector2(x, z)) < keep_off_dirt:
		return false
	var gx: float = world.height_at(x + 0.5, z) - world.height_at(x - 0.5, z)
	var gz: float = world.height_at(x, z + 0.5) - world.height_at(x, z - 0.5)
	return gx * gx + gz * gz < 0.11                     # not on the rocky slopes


func _grass(root: Node3D, world, radius: float) -> void:
	var buckets := {}
	var count := int(PI * radius * radius * GRASS_PER_M2)
	for _i in count:
		var a := _rng.randf() * TAU
		var r := radius * sqrt(_rng.randf())
		var x := cos(a) * r
		var z := sin(a) * r
		if not _ok_spot(world, x, z, TRAIL_HALF * 0.75 + _rng.randf_range(0.0, 0.9)):
			continue
		var key := Vector2i(floori(x / GRASS_CHUNK), floori(z / GRASS_CHUNK))
		if not buckets.has(key):
			buckets[key] = []
		var s := _rng.randf_range(0.9, 1.5)
		var basis := Basis(Vector3.UP, _rng.randf() * TAU) * Basis.from_scale(Vector3(s, _rng.randf_range(0.24, 0.45), s))
		var col := Color.WHITE * _rng.randf_range(0.8, 1.15)
		if _rng.randf() < 0.18:
			col = Color(1.35, 1.15, 0.6)                    # dry tufts
		buckets[key].append([Transform3D(basis, Vector3(x, world.height_at(x, z) - 0.03, z)), col])
	var shader := ShaderMaterial.new()
	shader.shader = GrassShader
	shader.set_shader_parameter("fade_start", GRASS_RANGE - 16.0)
	shader.set_shader_parameter("fade_end", GRASS_RANGE - 2.0)
	var holder := Node3D.new()
	holder.name = "Grass"
	root.add_child(holder)
	for key in buckets:
		var list: Array = buckets[key]
		# the chunk node sits at the chunk's middle (visibility ranges are measured from it)
		var centre := Vector3((key.x + 0.5) * GRASS_CHUNK, 0, (key.y + 0.5) * GRASS_CHUNK)
		centre.y = world.height_at(centre.x, centre.z)
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_colors = true
		mm.mesh = _tuft()
		mm.instance_count = list.size()
		for i in list.size():
			var xf: Transform3D = list[i][0]
			xf.origin -= centre
			mm.set_instance_transform(i, xf)
			mm.set_instance_color(i, list[i][1])
		var mmi := MultiMeshInstance3D.new()
		mmi.multimesh = mm
		mmi.material_override = shader
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mmi.visibility_range_end = GRASS_RANGE + GRASS_CHUNK * 0.75
		mmi.visibility_range_end_margin = 4.0
		mmi.position = centre
		holder.add_child(mmi)


func _scatter_multi(root: Node3D, world, radius: float, name: String, mesh: Mesh, material: Material,
		count: int, size: Vector2, flat: float, keep_off_dirt: float) -> void:
	var xfs := []
	for _i in count * 2:
		if xfs.size() >= count:
			break
		var a := _rng.randf() * TAU
		var r := radius * sqrt(_rng.randf())
		var x := cos(a) * r
		var z := sin(a) * r
		if Vector2(x, z).length() < 7.0 or not _ok_spot(world, x, z, keep_off_dirt):
			continue
		var s := _rng.randf_range(size.x, size.y)
		var basis := Basis(Vector3.UP, _rng.randf() * TAU) * Basis.from_scale(Vector3(s * _rng.randf_range(0.8, 1.3), s * flat, s))
		xfs.append(Transform3D(basis, Vector3(x, world.height_at(x, z) + s * flat * 0.35, z)))
	_multi(root, name, mesh, material, xfs, name != "pebbles")


func _rubble(root: Node3D, world, ruins: Array) -> void:
	# Fallen blocks around each ruin.
	var xfs := []
	for c in ruins:
		for _i in 36:
			var a := _rng.randf() * TAU
			var r := _rng.randf_range(2.0, 7.5)
			var x: float = c.x + cos(a) * r
			var z: float = c.z + sin(a) * r
			var s := _rng.randf_range(0.14, 0.34)
			var basis := Basis.from_euler(Vector3(_rng.randf_range(-0.3, 0.3), _rng.randf() * TAU, _rng.randf_range(-0.3, 0.3)))
			basis = basis * Basis.from_scale(Vector3(s * _rng.randf_range(1.0, 1.8), s * 0.8, s))
			xfs.append(Transform3D(basis, Vector3(x, world.height_at(x, z) + s * 0.2, z)))
	var bm := BoxMesh.new()
	bm.size = Vector3.ONE
	_multi(root, "Rubble", bm, mat("stone"), xfs, true)


func _multi(root: Node3D, name: String, mesh: Mesh, material: Material, xfs: Array, shadows: bool) -> void:
	if xfs.is_empty():
		return
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = xfs.size()
	for i in xfs.size():
		mm.set_instance_transform(i, xfs[i])
	var mmi := MultiMeshInstance3D.new()
	mmi.name = name
	mmi.multimesh = mm
	mmi.material_override = material
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(mmi)
