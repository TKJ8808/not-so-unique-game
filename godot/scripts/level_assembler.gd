# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6a4ddf06aeba8c92c00c
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends Node3D
## Stitches connected 3D story rooms (Entry Vista -> Puzzle Chasm -> Combat Courtyard -> Boss Sanctum)
## themed cleanly for all 6 Story Biomes, with animated props, destructibles, gates, and baked NavigationMesh.

const PickupVisual := preload("res://scripts/pickup_visual.gd")
const Breakable := preload("res://scripts/breakable.gd")

const PICKUP_RESPAWN_S := 18.0
const POWERUPS := ["shield", "speed", "triple_shot"]

const BIOME_MAT := {
	"obsidian_sanctum": {"floor": Color(0.11, 0.13, 0.17), "wall": Color(0.07, 0.08, 0.11), "accent": Color(0.15, 0.92, 1.0), "rough": 0.38},
	"clockwork_factory": {"floor": Color(0.24, 0.19, 0.14), "wall": Color(0.32, 0.23, 0.14), "accent": Color(1.0, 0.68, 0.16), "rough": 0.45},
	"glitched_eden": {"floor": Color(0.18, 0.26, 0.24), "wall": Color(0.76, 0.80, 0.82), "accent": Color(0.2, 1.0, 0.68), "rough": 0.55},
	"sunken_archive": {"floor": Color(0.04, 0.08, 0.12), "wall": Color(0.08, 0.12, 0.18), "accent": Color(0.35, 0.88, 1.0), "rough": 0.12},
	"scorched_core": {"floor": Color(0.14, 0.08, 0.08), "wall": Color(0.10, 0.07, 0.07), "accent": Color(1.0, 0.24, 0.14), "rough": 0.65},
	"white_paradox": {"floor": Color(0.92, 0.94, 0.98), "wall": Color(0.84, 0.88, 0.96), "accent": Color(0.18, 0.62, 1.0), "rough": 0.22},
}

var map := "obsidian_sanctum"
var seed_value := 1
var city_half := Vector2(36.0, 96.0)
var nav_region: NavigationRegion3D
var cover_points: Array = []
var contested: Array = []
var spawn_spots: Array = []
var pickups: Array = []
var pickup_kinds := ["health", "ammo", "health", "powerup"]
var pickup_radius := 50.0
var _env_node: WorldEnvironment
var _sun: DirectionalLight3D
var _rng := RandomNumberGenerator.new()
var _t := 0.0
var _spinners: Array = []
var room_anchors := {}            # named adventure anchors for quests, puzzles, gates, bosses
var breakables: Array = []


func build(p_seed: int, p_biome := "obsidian_sanctum") -> void:
	seed_value = p_seed
	map = p_biome if BIOME_MAT.has(p_biome) else _alias_biome(p_biome)
	_rng.seed = p_seed
	_environment()
	nav_region = NavigationRegion3D.new()
	nav_region.name = "Navigation"
	add_child(nav_region)
	_build_adventure_rooms()
	_pickups()
	_bake_navigation()


static func _alias_biome(raw: String) -> String:
	if raw == "open_hills" or raw == "wilds":
		return "glitched_eden"
	return "obsidian_sanctum"


func _mat(col: Color, rough := 0.6, emit := Color.BLACK, emit_e := 0.0, alpha := 1.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(col.r, col.g, col.b, alpha)
	m.roughness = rough
	if emit_e > 0.0:
		m.emission_enabled = true
		m.emission = emit
		m.emission_energy_multiplier = emit_e
	if alpha < 0.99:
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	return m


func _box(pos: Vector3, size: Vector3, mat: Material, solid := true, cover := false, yaw := 0.0) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.position = pos + Vector3(0, size.y * 0.5, 0)
	body.rotation.y = yaw
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.material_override = mat
	body.add_child(mi)
	if solid:
		var cs := CollisionShape3D.new()
		var bs := BoxShape3D.new()
		bs.size = size
		cs.shape = bs
		body.add_child(cs)
	nav_region.add_child(body)
	if cover:
		_cover_around(pos, size, yaw)
	return body


func _cover_around(pos: Vector3, size: Vector3, yaw: float) -> void:
	var b := Basis(Vector3.UP, yaw)
	for off in [Vector3(size.x * 0.5 + 1.0, 0, 0), Vector3(-size.x * 0.5 - 1.0, 0, 0),
			Vector3(0, 0, size.z * 0.5 + 1.0), Vector3(0, 0, -size.z * 0.5 - 1.0)]:
		var q: Vector3 = pos + b * off
		cover_points.append(Vector3(q.x, 0.0, q.z))


func _build_adventure_rooms() -> void:
	var pal: Dictionary = BIOME_MAT[map]
	var fmat := _mat(pal["floor"], float(pal["rough"]))
	var wmat := _mat(pal["wall"], 0.65)
	var amat := _mat(pal["accent"], 0.25, pal["accent"], 2.4)
	var trim := _mat((pal["wall"] as Color).lightened(0.18), 0.45)

	# Room 1: Entry Vista (z = +42..+62) -> sweeping overlook looking North (-Z)
	_box(Vector3(0, -1.0, 52), Vector3(24, 1.0, 20), fmat)
	_box(Vector3(-12, 0, 52), Vector3(1.2, 6, 20), wmat)
	_box(Vector3(12, 0, 52), Vector3(1.2, 6, 20), wmat)
	_box(Vector3(0, 0, 62), Vector3(24, 6, 1.2), wmat)

	# Room 2: Traversal & Co-Op Puzzle Bridge (z = +10..+42)
	_box(Vector3(0, -1.0, 26), Vector3(16, 1.0, 32), fmat)
	# Flanking neon rails + puzzle conduit alcoves (left/right side platforms)
	_box(Vector3(-12, -1.0, 26), Vector3(8, 1.0, 14), trim)
	_box(Vector3(12, -1.0, 26), Vector3(8, 1.0, 14), trim)
	_box(Vector3(-16, 0, 26), Vector3(1.0, 5, 16), wmat)
	_box(Vector3(16, 0, 26), Vector3(1.0, 5, 16), wmat)
	# Vista archway pillars
	for sx in [-7.5, 7.5]:
		for z in [42.0, 12.0]:
			_box(Vector3(sx, 0, z), Vector3(1.8, 9.5, 1.8), wmat)
			_box(Vector3(sx, 9.5, z), Vector3(2.1, 0.35, 2.1), amat, false)
	# Overarching bridge lintel at z = 12 framing the Courtyard reveal
	_box(Vector3(0, 9.0, 12), Vector3(17.0, 1.4, 2.0), wmat)

	# Room 3: Main Action & Sabotage Courtyard (z = -46..+10)
	_box(Vector3(0, -1.0, -18), Vector3(58, 1.0, 56), fmat)
	_box(Vector3(-29, 0, -18), Vector3(1.5, 8, 56), wmat)
	_box(Vector3(29, 0, -18), Vector3(1.5, 8, 56), wmat)
	# Entry & Exit wing walls leaving wide 16m central portals
	for sx in [-18.5, 18.5]:
		_box(Vector3(sx, 0, 10), Vector3(21, 8, 1.5), wmat)
		_box(Vector3(sx, 0, -46), Vector3(21, 8, 1.5), wmat)

	# Room 4: Boss Sanctum & Extraction Chamber (z = -92..-46)
	_box(Vector3(0, -1.0, -69), Vector3(44, 1.0, 46), fmat)
	_box(Vector3(-22, 0, -69), Vector3(1.5, 10, 46), wmat)
	_box(Vector3(22, 0, -69), Vector3(1.5, 10, 46), wmat)
	_box(Vector3(0, 0, -92), Vector3(44, 10, 1.5), wmat)
	# Flanking cover monoliths inside Boss Sanctum
	for sx in [-10.0, 10.0]:
		for sz in [-58.0, -76.0]:
			_box(Vector3(sx, 0, sz), Vector3(2.4, 4.2, 2.4), wmat, true, true)
			_box(Vector3(sx, 4.2, sz), Vector3(2.5, 0.22, 2.5), amat, false)

	# Populate Courtyard tactical cover + destructibles
	for row in [-32.0, -18.0, -4.0]:
		for col in [-15.0, 0.0, 15.0]:
			if col == 0.0 and row == -18.0:
				continue
			var sz := Vector3(3.4, 1.6, 1.2)
			_box(Vector3(col, 0, row), sz, trim, true, true, _rng.randf_range(-0.4, 0.4))
	_spawn_biome_signature(pal)
	_spawn_breakable_barriers(pal["accent"])

	# Register adventure anchors for Milestone 2 Quests, Puzzles & Bosses
	room_anchors = {
		"player_spawn": Vector3(0, 0.1, 56.0),
		"companion_spawn": Vector3(2.4, 0.1, 55.0),
		"vista_focus": Vector3(0, 4.0, -18.0),
		"puzzle_gate_pos": Vector3(0, 0.0, 11.5),
		"puzzle_plate_a": Vector3(-12.0, 0.1, 26.0),
		"puzzle_plate_b": Vector3(12.0, 0.1, 26.0),
		"courtyard_center": Vector3(0, 0.1, -18.0),
		"hack_terminal": Vector3(-18.0, 0.1, -18.0),
		"sanctum_gate_pos": Vector3(0, 0.0, -46.0),
		"boss_spawn": Vector3(0, 0.1, -70.0),
		"extraction_pos": Vector3(0, 0.1, -84.0),
		"squad_spawns": [
			Vector3(-12, 0.1, -8), Vector3(12, 0.1, -8),
			Vector3(-16, 0.1, -30), Vector3(16, 0.1, -30),
			Vector3(0, 0.1, -38), Vector3(-12, 0.1, 18),
		],
	}
	contested = [Vector3(0, 0, 26), Vector3(0, 0, -18), Vector3(-16, 0, -18), Vector3(16, 0, -18), Vector3(0, 0, -68)]


func _spawn_biome_signature(pal: Dictionary) -> void:
	var amat := _mat(pal["accent"], 0.25, pal["accent"], 2.8)
	var glow_sub := _mat(pal["accent"], 0.2, pal["accent"], 1.4, 0.35)
	if map == "clockwork_factory":
		# Giant rotating central brass gear hub inside courtyard
		var gear := Node3D.new()
		gear.position = Vector3(0, 0.05, -18)
		var hub := MeshInstance3D.new()
		var cm := CylinderMesh.new()
		cm.top_radius = 6.5
		cm.bottom_radius = 6.5
		cm.height = 0.35
		hub.mesh = cm
		hub.material_override = _mat(Color(0.68, 0.48, 0.2), 0.32)
		gear.add_child(hub)
		for k in 8:
			var tooth := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(1.5, 0.4, 2.0)
			tooth.mesh = bm
			var a := TAU * k / 8.0
			tooth.position = Vector3(cos(a) * 7.2, 0, sin(a) * 7.2)
			tooth.rotation.y = -a
			tooth.material_override = amat
			gear.add_child(tooth)
		add_child(gear)
		_spinners.append([gear, 0.55])
	elif map == "obsidian_sanctum" or map == "sunken_archive":
		# Central floating holo obelisk monument & rotating ring
		_box(Vector3(0, 0, -18), Vector3(2.2, 10.5, 2.2), _mat(Color(0.05, 0.06, 0.09), 0.2), true, true)
		var ring := MeshInstance3D.new()
		var torus := TorusMesh.new()
		torus.inner_radius = 3.2
		torus.outer_radius = 3.45
		ring.mesh = torus
		ring.material_override = glow_sub
		ring.position = Vector3(0, 7.5, -18)
		add_child(ring)
		_spinners.append([ring, 0.85])
		if map == "sunken_archive":
			var water := MeshInstance3D.new()
			var pm := PlaneMesh.new()
			pm.size = Vector2(58, 56)
			water.mesh = pm
			water.position = Vector3(0, 0.06, -18)
			water.material_override = _mat(Color(0.05, 0.18, 0.25), 0.08, Color(0.05, 0.25, 0.35), 0.4, 0.45)
			add_child(water)
	elif map == "glitched_eden":
		for sx in [-20.0, 20.0]:
			for sz in [-32.0, -4.0]:
				_box(Vector3(sx, 0, sz), Vector3(1.2, 6.5, 1.2), _mat(Color(0.18, 0.42, 0.32), 0.7), true, false)
				_box(Vector3(sx, 6.5, sz), Vector3(4.5, 1.4, 4.5), glow_sub, false)
	elif map == "scorched_core":
		for sx in [-22.0, 22.0]:
			var lava := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(5.0, 0.08, 52.0)
			lava.mesh = bm
			lava.position = Vector3(sx, 0.03, -18)
			lava.material_override = amat
			add_child(lava)
	elif map == "white_paradox":
		for k in 6:
			var step := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(4.0, 0.35, 3.0)
			step.mesh = bm
			step.position = Vector3(-12.0 + k * 4.8, 3.0 + (k % 3) * 1.4, -18.0 + sin(k) * 8.0)
			step.material_override = glow_sub
			add_child(step)
			_spinners.append([step, 0.25 * (1 if k % 2 == 0 else -1)])


func _spawn_breakable_barriers(accent: Color) -> void:
	for pos in [Vector3(-4, 0, 28), Vector3(4, 0, 28), Vector3(-8, 0, -10), Vector3(8, 0, -10), Vector3(0, 0, -56)]:
		var b := Breakable.new()
		var size := Vector3(2.8, 1.8, 0.22)
		b.position = pos + Vector3(0, size.y * 0.5, 0)
		b.setup("glass", size, 25.0, accent)
		var mi := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = size
		mi.mesh = bm
		mi.material_override = _mat(accent, 0.2, accent, 0.9, 0.48)
		b.add_child(mi)
		nav_region.add_child(b)
		breakables.append(b)


func _process(delta: float) -> void:
	for entry in _spinners:
		var node: Node3D = entry[0]
		if is_instance_valid(node):
			node.rotation.y += delta * float(entry[1])


# ------------------------------------------------------------ Nav & Compatibility API
func _bake_navigation() -> void:
	var nm := NavigationMesh.new()
	nm.geometry_parsed_geometry_type = NavigationMesh.PARSED_GEOMETRY_STATIC_COLLIDERS
	nm.cell_size = 0.3
	nm.cell_height = 0.25
	nm.agent_radius = 0.6
	nm.agent_height = 2.0
	nm.agent_max_climb = 0.5
	nm.agent_max_slope = 40.0
	nm.filter_baking_aabb = AABB(Vector3(-40, -5, -100), Vector3(80, 30, 170))
	var nav := get_world_3d().navigation_map
	NavigationServer3D.map_set_cell_size(nav, nm.cell_size)
	NavigationServer3D.map_set_cell_height(nav, nm.cell_height)
	var src := NavigationMeshSourceGeometryData3D.new()
	NavigationServer3D.parse_source_geometry_data(nm, src, nav_region)
	NavigationServer3D.bake_from_source_geometry_data(nm, src)
	nav_region.navigation_mesh = nm


func after_navigation() -> void:
	var nav := get_world_3d().navigation_map
	var probe := Vector3(0.0, 0.0, -18.0)
	for _i in 180:
		if NavigationServer3D.map_get_closest_point(nav, probe) != Vector3.ZERO:
			break
		await get_tree().physics_frame
	spawn_spots = [
		Vector3(0, 0.1, 48), Vector3(-6, 0.1, 26), Vector3(6, 0.1, 26),
		Vector3(-15, 0.1, -10), Vector3(15, 0.1, -10), Vector3(0, 0.1, -28),
		Vector3(-14, 0.1, -36), Vector3(14, 0.1, -36), Vector3(-12, 0.1, -64),
		Vector3(12, 0.1, -64), Vector3(0, 0.1, -78),
	]
	for item in pickups:
		_place_pickup(item)


func height_at(_x: float, _z: float) -> float:
	return 0.0


func is_ground(p: Vector3) -> bool:
	return absf(p.y) < 0.8


func in_play_area(p: Vector3) -> bool:
	return absf(p.x) <= 32.0 and p.z >= -94.0 and p.z <= 64.0


func world_bounds() -> Array:
	return [[-32.0, 0.0, -94.0], [32.0, 0.0, 64.0]]


func spawn_point(min_from: Vector3, min_dist: float) -> Vector3:
	for s in spawn_spots:
		if s.distance_to(min_from) >= min_dist:
			return s
	return Vector3(0, 0.1, -18.0)


func set_pickup_radius(r: float) -> void:
	pickup_radius = r


func _pickups() -> void:
	var locs := [Vector3(-10, 1.0, 26), Vector3(10, 1.0, -18), Vector3(-10, 1.0, -28), Vector3(0, 1.0, -56)]
	for i in locs.size():
		var slot: String = pickup_kinds[i % pickup_kinds.size()]
		var item := {"slot": slot, "kind": "", "area": null, "mesh": null, "alive": true, "respawn_at": 0.0, "home": locs[i]}
		_make_pickup(item, slot if slot != "powerup" else POWERUPS[i % POWERUPS.size()])
		pickups.append(item)


func _make_pickup(item: Dictionary, kind: String) -> void:
	if item["area"] != null:
		item["area"].queue_free()
	var area := Area3D.new()
	var cs := CollisionShape3D.new()
	var shape := SphereShape3D.new()
	shape.radius = 1.0
	cs.shape = shape
	area.add_child(cs)
	var vis := PickupVisual.new()
	area.add_child(vis)
	vis.build(kind)
	area.position = item["home"]
	add_child(area)
	item["kind"] = kind
	item["area"] = area
	item["mesh"] = vis.model


func _place_pickup(item: Dictionary) -> void:
	if item["area"] != null:
		item["area"].position = item["home"]


func pickup_list() -> Array:
	var out := []
	for item in pickups:
		if item["alive"]:
			out.append({"ptype": item["kind"], "pos": item["area"].position})
	return out


func collect_pickups(delta: float, bodies: Array) -> Array:
	_t += delta
	var got := []
	for item in pickups:
		var area: Area3D = item["area"]
		if not item["alive"]:
			if _t >= item["respawn_at"]:
				item["alive"] = true
				area.visible = true
			continue
		item["mesh"].rotation.y = _t * 2.0
		item["mesh"].position.y = sin(_t * 3.0) * 0.15
		for b in bodies:
			if b.alive and b.global_position.distance_to(area.position) < 1.8:
				item["alive"] = false
				item["respawn_at"] = _t + PICKUP_RESPAWN_S
				area.visible = false
				got.append([b, item["kind"]])
				break
	return got


func _environment() -> void:
	var env := WorldEnvironment.new()
	var e := Environment.new()
	var sky := Sky.new()
	sky.sky_material = ProceduralSkyMaterial.new()
	e.background_mode = Environment.BG_SKY
	e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	e.tonemap_mode = Environment.TONE_MAPPER_AGX
	e.tonemap_exposure = 1.15
	e.glow_enabled = true
	e.volumetric_fog_enabled = DisplayServer.get_name() != "headless"
	env.environment = e
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-56, -24, 0)
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 160.0
	add_child(sun)
	_env_node = env
	_sun = sun
