# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-1fe1971fe3f0c31bd693
extends Node3D
## A small open world, generated from a seed: rolling terrain, ruins, rocks, crates and trees,
## pickups, and a navigation mesh the bots path on. Units are meters, Y up, which is also the
## brain's frame ({"units_per_meter": 1, "up_axis": "y"} in hello), so positions go to the brain
## server unchanged.

const SIZE := 220.0              # the world is SIZE x SIZE meters, centred on the origin
const CELL := 2.0                # terrain grid spacing (meters)
const HEIGHT := 5.0              # hill height (meters)
const PLAY_RADIUS := 70.0        # the fight happens inside this circle around the origin
const PICKUP_RESPAWN_S := 15.0
const POWERUPS := ["shield", "speed", "triple_shot"]
const PickupVisual := preload("res://scripts/pickup_visual.gd")
const WildsLook := preload("res://scripts/wilds_look.gd")

var seed_value := 1
var noise := FastNoiseLite.new()
var nav_region: NavigationRegion3D
var cover_points: Array = []     # Vector3 spots next to low cover (sent in match_start)
var contested: Array = []        # Vector3 zones worth holding
var pickups: Array = []          # {"kind", "area", "mesh", "alive", "respawn_at"}
var pickup_radius := PLAY_RADIUS * 0.8
var pickup_kinds := ["health", "ammo", "health", "ammo"]   # set before build(); "powerup" = a random power-up
var _rng := RandomNumberGenerator.new()
var _t := 0.0
var look                          # the WildsLook that draws the wilds map (wilds_look.gd)
var _env_node: WorldEnvironment
var _sun: DirectionalLight3D


func build(p_seed: int, p_map := "wilds") -> void:
	# p_map: "wilds" (rolling hills, ruins, trees) or "city" (the downtown block, city_builder.gd).
	seed_value = p_seed
	map = "city" if p_map == "city" else "wilds"
	_rng.seed = p_seed
	noise.seed = p_seed
	noise.frequency = 0.012
	noise.fractal_octaves = 3
	_environment()
	nav_region = NavigationRegion3D.new()
	nav_region.name = "Navigation"
	add_child(nav_region)
	if map == "city":
		_city()
	else:
		look = WildsLook.new(p_seed)
		_ruins()                                       # first: the ground's trails lead to the ruins
		look.plan_trails(contested)
		_terrain()
		_scatter()
		_treeline()
		_edges()
		look.dress(self, self, PLAY_RADIUS + 22.0, contested)   # grass, bushes, stones: drawn only
	_pickups()
	_bake_navigation()


func is_ground(p: Vector3) -> bool:
	# On the ground where fighters walk (not on a roof or a wall top the navigation mesh also covers).
	return absf(p.y - height_at(p.x, p.z)) < 0.6


# ------------------------------------------------------------ the city
const CityBuilder := preload("res://scripts/city_builder.gd")

var map := "wilds"
var city_half := Vector2(40.6, 48.6)
var city                          # the CityBuilder that made the city map


func _city() -> void:
	# A closed downtown block built from code (city_builder.gd): solid buildings whose collision
	# matches what is drawn, streets, an alley through every block, a plaza, props as cover. The ring
	# of buildings around it is the edge of the map.
	city = CityBuilder.new()
	city.build(self, nav_region, seed_value)
	city_half = CityBuilder.HALF + Vector2(0.6, 0.6)
	contested = city.contested


const SPOT_STEP := 2.0            # spawn spots are tested on a grid this fine


var spawn_spots: Array = []       # city: street spots checked for open sky, room and a path (after_navigation)
var spot_rejects := {}            # why grid points were not spawn spots (tools/city_probe.gd prints it)


func in_play_area(p: Vector3) -> bool:
	if map == "city":
		return absf(p.x) <= city_half.x - 0.8 and absf(p.z) <= city_half.y - 0.8
	return Vector2(p.x, p.z).length() <= PLAY_RADIUS


func _find_spawn_spots() -> void:
	# A grid over the block. A spot must: have open sky above it (not a roof, an awning or inside a
	# building), be on the navigation mesh at street level, have room for a fighter, and reach the
	# middle of the block (not a closed yard).
	spawn_spots.clear()
	var space := get_world_3d().direct_space_state
	var nav := get_world_3d().navigation_map
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.55
	capsule.height = 1.7
	var shape_q := PhysicsShapeQueryParameters3D.new()
	shape_q.shape = capsule
	shape_q.collision_mask = 1
	var found := []
	var x := -city_half.x + 1.5
	while x <= city_half.x - 1.5:
		var z := -city_half.y + 1.5
		while z <= city_half.y - 1.5:
			z += SPOT_STEP
			var hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(Vector3(x, 60, z), Vector3(x, -2, z), 1))
			if hit.is_empty() or float(hit["position"].y) > 0.6:
				_reject("covered")                    # a roof or an awning over it
				continue
			var p := NavigationServer3D.map_get_closest_point(nav, Vector3(x, 0, z))
			if Vector2(p.x - x, p.z - z).length() > 0.6 or not is_ground(p) or not in_play_area(p):
				_reject("off the navigation mesh")
				continue
			shape_q.transform = Transform3D(Basis.IDENTITY, p + Vector3(0, 1.0, 0))
			if not space.intersect_shape(shape_q, 1).is_empty():
				_reject("no room")
				continue
			found.append(p)
		x += SPOT_STEP
	if found.is_empty():
		return
	var hub: Vector3 = found[0]                       # the spot nearest the middle: every spot must reach it
	for p in found:
		if Vector2(p.x, p.z).length() < Vector2(hub.x, hub.z).length():
			hub = p
	for p in found:
		var path := NavigationServer3D.map_get_path(nav, p, hub, true)
		if not path.is_empty() and path[path.size() - 1].distance_to(hub) < 1.5:
			spawn_spots.append(p)
		else:
			_reject("no path to the middle")


func _reject(why: String) -> void:
	spot_rejects[why] = int(spot_rejects.get(why, 0)) + 1


# -------------------------------------------------------------- the ground
func height_at(x: float, z: float) -> float:
	# Terrain height. The middle is flattened a little so the main fight is readable.
	if map == "city":
		return 0.0
	var d := Vector2(x, z).length()
	var flat: float = clamp((d - 25.0) / 60.0, 0.25, 1.0)
	return noise.get_noise_2d(x, z) * HEIGHT * flat


func _terrain() -> void:
	var n := int(SIZE / CELL) + 1
	var half := SIZE / 2.0
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var heights := PackedFloat32Array()
	heights.resize(n * n)
	for j in n:
		for i in n:
			heights[j * n + i] = height_at(-half + i * CELL, -half + j * CELL)
	for j in n - 1:
		for i in n - 1:
			var p := [Vector3(-half + i * CELL, heights[j * n + i], -half + j * CELL),
					Vector3(-half + (i + 1) * CELL, heights[j * n + i + 1], -half + j * CELL),
					Vector3(-half + i * CELL, heights[(j + 1) * n + i], -half + (j + 1) * CELL),
					Vector3(-half + (i + 1) * CELL, heights[(j + 1) * n + i + 1], -half + (j + 1) * CELL)]
			for tri in [[0, 1, 2], [1, 3, 2]]:
				for k in tri:
					var v: Vector3 = p[k]
					st.set_uv(Vector2(v.x, v.z) / 8.0)
					st.add_vertex(v)
	st.index()                                        # shared vertices, so the normals are smooth
	st.generate_normals()
	st.generate_tangents()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = look.terrain_material(seed_value)   # grass, dirt trails, rocky slopes
	var body := StaticBody3D.new()
	body.name = "Terrain"
	body.add_child(mi)
	var shape := HeightMapShape3D.new()
	shape.map_width = n
	shape.map_depth = n
	shape.map_data = heights
	var cs := CollisionShape3D.new()
	cs.shape = shape
	cs.scale = Vector3(CELL, 1.0, CELL)
	body.add_child(cs)
	nav_region.add_child(body)


# ------------------------------------------------------------------ props
func _material(color: Color, rough := 0.85) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.roughness = rough
	return m


func _box(pos: Vector3, size: Vector3, color: Color, yaw := 0.0, low_cover := false, mat: Material = null,
		drawn := true, hit_size := Vector3.ZERO) -> StaticBody3D:
	# A box that collides. drawn = false: the caller adds the visual (a boulder, crates).
	# hit_size: the collision box if it differs from size (size still places it and its cover).
	var body := StaticBody3D.new()
	if drawn:
		var mi := MeshInstance3D.new()
		var mesh := BoxMesh.new()
		mesh.size = size
		mi.mesh = mesh
		mi.material_override = mat if mat != null else _material(color)
		body.add_child(mi)
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = hit_size if hit_size != Vector3.ZERO else size
	cs.shape = shape
	body.add_child(cs)
	body.position = pos + Vector3(0, size.y / 2.0, 0)
	body.rotation.y = yaw
	nav_region.add_child(body)
	if low_cover:
		_cover_around(pos, size, yaw)
	return body


func _cover_around(pos: Vector3, size: Vector3, yaw: float) -> void:
	# Four spots just outside a piece of cover (where a fighter can duck behind it).
	var basis := Basis(Vector3.UP, yaw)
	for off in [Vector3(size.x / 2 + 0.9, 0, 0), Vector3(-size.x / 2 - 0.9, 0, 0),
			Vector3(0, 0, size.z / 2 + 0.9), Vector3(0, 0, -size.z / 2 - 0.9)]:
		var q: Vector3 = pos + basis * off
		q.y = height_at(q.x, q.z)
		if Vector2(q.x, q.z).length() < PLAY_RADIUS + 10.0:
			cover_points.append(q)


func _prune_cover() -> void:
	# After the navigation mesh exists: keep only cover spots a fighter can stand on.
	var map_rid := get_world_3d().navigation_map
	var keep := []
	for c in cover_points:
		var p := NavigationServer3D.map_get_closest_point(map_rid, c)
		if p.distance_to(c) < 1.0 and is_ground(p):
			keep.append(p)
	cover_points = keep


func _on_ground(x: float, z: float) -> Vector3:
	return Vector3(x, height_at(x, z) - 0.15, z)


func _ruins() -> void:
	# Broken buildings: walls with gaps, in a ring around the middle (they are the landmarks). Each
	# wall is a few blocks of different heights, so its top is crumbled; corners get a pillar stub.
	var stone := Color(0.55, 0.52, 0.48)
	var stone_mat: Material = look.mat("stone")
	for k in 6:
		var a := TAU * k / 6.0 + _rng.randf_range(-0.2, 0.2)
		var r := _rng.randf_range(28.0, 55.0)
		var c := Vector2(cos(a), sin(a)) * r
		var yaw := _rng.randf_range(0.0, PI)
		var basis := Basis(Vector3.UP, yaw)
		var w := _rng.randf_range(8.0, 12.0)
		var ground := height_at(c.x, c.y) - 0.3
		for side in [Vector3(0, 0, -w / 2), Vector3(0, 0, w / 2), Vector3(-w / 2, 0, 0), Vector3(w / 2, 0, 0)]:
			if _rng.randf() < 0.25:
				continue                                    # a fallen wall
			var along_x: bool = abs(side.z) > 0.0
			var length: float = w * _rng.randf_range(0.45, 0.8)
			var size := Vector3(length, _rng.randf_range(2.2, 3.4), 0.6) if along_x else Vector3(0.6, _rng.randf_range(2.2, 3.4), length)
			var offset: Vector3 = side + (Vector3(_rng.randf_range(-1.5, 1.5), 0, 0) if along_x else Vector3(0, 0, _rng.randf_range(-1.5, 1.5)))
			var axis := Vector3(1, 0, 0) if along_x else Vector3(0, 0, 1)
			var parts := 3 if length > 5.0 else 2
			var start := -length / 2.0
			for i in parts:                                 # blocks of the wall, left to right
				var seg := length / parts
				var h := size.y * (1.0 if i == 0 else _rng.randf_range(0.55, 1.0))
				var part_size := Vector3(seg, h, 0.6) if along_x else Vector3(0.6, h, seg)
				var p: Vector3 = Vector3(c.x, ground, c.y) + basis * (offset + axis * (start + seg * (i + 0.5)))
				_box(p, part_size, stone, yaw, false, stone_mat)
			var end: Vector3 = Vector3(c.x, ground, c.y) + basis * (offset + axis * (length / 2.0 if _rng.randf() < 0.5 else -length / 2.0))
			_box(end, Vector3(0.9, size.y + 0.3, 0.9), stone, yaw, false, stone_mat)   # a pillar at one end
		contested.append(Vector3(c.x, height_at(c.x, c.y), c.y))
		_crate_stack(Vector3(c.x + 1.5, height_at(c.x + 1.5, c.y - 1.0) - 0.05, c.y - 1.0), yaw)


func _scatter() -> void:
	var placed := 0
	var tries := 0
	while placed < 90 and tries < 2000:
		tries += 1
		var x := _rng.randf_range(-SIZE / 2 + 8, SIZE / 2 - 8)
		var z := _rng.randf_range(-SIZE / 2 + 8, SIZE / 2 - 8)
		if Vector2(x, z).length() < 6.0:
			continue                                        # keep the very centre open (spawn area)
		if look.dirt_distance(Vector2(x, z)) < 2.2:
			continue                                        # keep the trails clear
		var roll := _rng.randf()
		var g := _on_ground(x, z)
		if roll < 0.35:                                     # boulder: low cover
			var s := _rng.randf_range(1.2, 2.4)
			var size := Vector3(s, _rng.randf_range(0.9, 1.3), s * _rng.randf_range(0.7, 1.3))
			var body := _box(g, size, Color(0.42, 0.42, 0.45), _rng.randf_range(0, PI), true, null, false,
					Vector3(size.x * 0.9, size.y, size.z * 0.9))
			look.boulder(body, size)
		elif roll < 0.55:                                   # crate stack: low cover
			_crate_stack(g + Vector3(0, 0.1, 0), _rng.randf_range(0, PI))
		else:                                               # tree: blocks sight, not shots over it
			_tree(g)
		placed += 1


func _treeline() -> void:
	# A belt of trees outside the play area, so the horizon is a forest edge, not bare hills.
	for k in 150:
		var a := TAU * k / 150.0 + _rng.randf_range(-0.02, 0.02)
		var r := _rng.randf_range(PLAY_RADIUS + 16.0, SIZE / 2.0 - 3.0)
		_tree(_on_ground(cos(a) * r, sin(a) * r))


const CRATES_SIZE := Vector3(1.1, 0.96, 1.2)       # two wooden crates and one across the top


func _crate_stack(g: Vector3, yaw: float) -> void:
	var body := _box(g, CRATES_SIZE, Color(0.58, 0.42, 0.22), yaw, true, null, false)
	if not look.crates(body, CRATES_SIZE.y):              # no model: a plain box
		var mi := MeshInstance3D.new()
		var mesh := BoxMesh.new()
		mesh.size = CRATES_SIZE
		mi.mesh = mesh
		mi.material_override = _material(Color(0.58, 0.42, 0.22))
		body.add_child(mi)


func _tree(g: Vector3) -> void:
	var body := StaticBody3D.new()
	var trunk_h := _rng.randf_range(3.0, 5.0)
	look.tree(body, trunk_h, _rng.randf_range(1.6, 2.6))
	var cs := CollisionShape3D.new()
	var shape := CylinderShape3D.new()
	shape.radius = 0.35
	shape.height = trunk_h
	cs.shape = shape
	cs.position.y = trunk_h / 2.0
	body.add_child(cs)
	body.position = g
	nav_region.add_child(body)


func _edges() -> void:
	# Invisible walls at the world's edge.
	var half := SIZE / 2.0
	for side in [Vector3(half, 0, 0), Vector3(-half, 0, 0), Vector3(0, 0, half), Vector3(0, 0, -half)]:
		var body := StaticBody3D.new()
		var cs := CollisionShape3D.new()
		var shape := BoxShape3D.new()
		shape.size = Vector3(1.0 if side.x != 0 else SIZE, 30.0, SIZE if side.x != 0 else 1.0)
		cs.shape = shape
		body.add_child(cs)
		body.position = side + Vector3(0, 10, 0)
		add_child(body)


# ---------------------------------------------------------------- pickups
func _pickups() -> void:
	for slot in pickup_kinds:
		var item := {"slot": slot, "kind": "", "area": null, "mesh": null, "alive": true, "respawn_at": 0.0}
		_make_pickup(item, slot if slot != "powerup" else POWERUPS[_rng.randi() % POWERUPS.size()])
		pickups.append(item)
		_place_pickup(item)


func _make_pickup(item: Dictionary, kind: String) -> void:
	# The pickup's node: an Area3D holding its model (pickup_visual.gd). A power-up slot gets a new
	# kind (and so a new model) every time it comes back.
	if item["area"] != null:
		item["area"].queue_free()
	var area := Area3D.new()
	var cs := CollisionShape3D.new()
	var shape := SphereShape3D.new()
	shape.radius = 1.0
	cs.shape = shape
	area.add_child(cs)
	var vis = PickupVisual.new()
	area.add_child(vis)
	vis.build(kind)
	add_child(area)
	item["kind"] = kind
	item["area"] = area
	item["mesh"] = vis.model


func _place_pickup(item: Dictionary) -> void:
	# A random spot in the pickup area, on walkable ground (not inside a building or on a roof).
	var map_rid := get_world_3d().navigation_map if is_inside_tree() else RID()
	var ready_nav := map_rid.is_valid() and NavigationServer3D.map_get_iteration_id(map_rid) > 0
	if map == "city" and not spawn_spots.is_empty():
		var near := spawn_spots.filter(func(s): return Vector2(s.x, s.z).length() <= maxf(pickup_radius, 12.0))
		var pool: Array = near if not near.is_empty() else spawn_spots
		item["area"].position = pool[_rng.randi() % pool.size()] + Vector3(0, 1.0, 0)   # open street
		return
	for _i in 30:
		var a := _rng.randf_range(0, TAU)
		var r := _rng.randf_range(minf(8.0, pickup_radius * 0.3), pickup_radius)
		var p := Vector3(cos(a) * r, 0.0, sin(a) * r)
		p.y = height_at(p.x, p.z)
		if ready_nav:
			var q := NavigationServer3D.map_get_closest_point(map_rid, p)
			if q.distance_to(p) > 2.0 or not is_ground(q):
				continue
			p = q
		item["area"].position = p + Vector3(0, 1.0, 0)
		return
	item["area"].position = Vector3(0, height_at(0, 0) + 1.0, 0)


func set_pickup_radius(radius: float) -> void:
	# Fighter matches use a smaller battle zone (a duel is 40 m across): keep the pickups inside it.
	pickup_radius = radius
	for item in pickups:
		_place_pickup(item)


func pickup_net() -> Array:
	# Multiplayer (host): every pickup slot as [kind, alive, x, y, z].
	var out := []
	for item in pickups:
		var p: Vector3 = item["area"].position
		out.append([item["kind"], item["alive"], snappedf(p.x, 0.01), snappedf(p.y, 0.01), snappedf(p.z, 0.01)])
	return out


func sync_pickups(list: Array, delta: float) -> void:
	# Multiplayer (joining PC): show the pickups where the host has them.
	_t += delta
	for i in mini(list.size(), pickups.size()):
		var s: Array = list[i]
		var item: Dictionary = pickups[i]
		if str(s[0]) != item["kind"]:
			_make_pickup(item, str(s[0]))
		item["alive"] = bool(s[1])
		item["area"].visible = item["alive"]
		item["area"].position = Vector3(float(s[2]), float(s[3]), float(s[4]))
		item["mesh"].rotation.y = _t * 2.0
		item["mesh"].position.y = sin(_t * 3.0) * 0.15


func pickup_list() -> Array:
	var out := []
	for item in pickups:
		if item["alive"]:
			out.append({"ptype": item["kind"], "pos": item["area"].position})
	return out


func update_pickups(delta: float, player) -> Array:
	# Spin, respawn and collect pickups. Returns the kinds the player collected this frame.
	var got := []
	for pair in collect_pickups(delta, [player] if player != null else []):
		got.append(pair[1])
	return got


func collect_pickups(delta: float, bodies: Array) -> Array:
	# Spin, respawn and collect pickups. Returns [body, kind] for each pickup taken this frame.
	_t += delta
	var got := []
	for item in pickups:
		var area: Area3D = item["area"]
		if not item["alive"]:
			if _t >= item["respawn_at"]:
				item["alive"] = true
				if item["slot"] == "powerup":
					_make_pickup(item, POWERUPS[_rng.randi() % POWERUPS.size()])
				item["area"].visible = true
				_place_pickup(item)
			continue
		item["mesh"].rotation.y = _t * 2.0
		item["mesh"].position.y = sin(_t * 3.0) * 0.15
		for b in bodies:
			if b.alive and b.global_position.distance_to(area.position) < 1.6:
				item["alive"] = false
				item["respawn_at"] = _t + PICKUP_RESPAWN_S
				area.visible = false
				got.append([b, item["kind"]])
				break
	return got


# ------------------------------------------------------------- navigation
func _bake_navigation() -> void:
	var nm := NavigationMesh.new()
	nm.geometry_parsed_geometry_type = NavigationMesh.PARSED_GEOMETRY_STATIC_COLLIDERS
	nm.cell_size = 0.3
	nm.cell_height = 0.25
	nm.agent_radius = 0.6                              # whole multiples of the cell size and height
	nm.agent_height = 2.0
	nm.agent_max_climb = 0.5
	nm.agent_max_slope = 40.0
	nm.filter_baking_aabb = AABB(Vector3(-PLAY_RADIUS - 20, -20, -PLAY_RADIUS - 20),
			Vector3((PLAY_RADIUS + 20) * 2, 40, (PLAY_RADIUS + 20) * 2))
	if map == "city":
		nm.filter_baking_aabb = AABB(Vector3(-city_half.x - 2, -2, -city_half.y - 2),
				Vector3(city_half.x * 2 + 4, 30, city_half.y * 2 + 4))
	var map := get_world_3d().navigation_map
	NavigationServer3D.map_set_cell_size(map, nm.cell_size)
	NavigationServer3D.map_set_cell_height(map, nm.cell_height)
	# Recast reads colliders as surfaces, not solids: the ground inside a closed box (a building, a
	# container) would bake as a sealed island of floor. Each box is marked as an obstruction so the
	# mesh only covers open ground. Baked on this thread: ready before the match starts.
	var src := NavigationMeshSourceGeometryData3D.new()
	NavigationServer3D.parse_source_geometry_data(nm, src, nav_region)
	_box_obstructions(nav_region, Transform3D.IDENTITY, src, nm.agent_max_climb)
	NavigationServer3D.bake_from_source_geometry_data(nm, src)
	nav_region.navigation_mesh = nm


func _box_obstructions(node: Node, xf: Transform3D, src: NavigationMeshSourceGeometryData3D, climb: float) -> void:
	# Walks the region's children; xf is the node's transform relative to the region.
	for child in node.get_children():
		var n3 := child as Node3D
		if n3 == null:
			continue
		var t: Transform3D = xf * n3.transform
		var cs := child as CollisionShape3D
		if cs != null and cs.shape is BoxShape3D and not cs.disabled:
			var size: Vector3 = (cs.shape as BoxShape3D).size
			var ex: Vector3 = t.basis.x * size.x * 0.5
			var ez: Vector3 = t.basis.z * size.z * 0.5
			var h: float = absf(t.basis.y.y) * size.y
			# skip the ground slab and anything an agent steps onto
			if size.x * t.basis.x.length() < 150.0 and h > climb:
				var c: Vector3 = t.origin
				var bottom: float = c.y - h * 0.5
				var poly := PackedVector3Array([c - ex - ez, c + ex - ez, c + ex + ez, c - ex + ez])
				# from a little under its base to just over its top, so the roof is not walkable either
				src.add_projected_obstruction(poly, bottom - 0.5, h + 1.0, false)
		_box_obstructions(child, t, src, climb)


func after_navigation() -> void:
	# Called once the navigation map is live: drop unusable cover and re-place the pickups on it.
	# Callers await it: the map's first sync can come before the baked region is in it (queries then
	# answer (0, 0, 0)), so it first waits until a query lands on the mesh.
	var nav := get_world_3d().navigation_map
	var probe := Vector3(7.0, height_at(7.0, 7.0), 7.0)
	for _i in 180:
		if NavigationServer3D.map_get_closest_point(nav, probe) != Vector3.ZERO:
			break
		await get_tree().physics_frame
	if map == "city":
		_find_spawn_spots()
	_prune_cover()
	for item in pickups:
		_place_pickup(item)


# ---------------------------------------------------------------- lighting
func _environment() -> void:
	var env := WorldEnvironment.new()
	var e := Environment.new()
	var sky := Sky.new()
	# Bright game-show daylight (THE FINALS style): crisp azure sky, AgX tone mapping, GI/SSR, glow.
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.24, 0.56, 0.94)
	sky_mat.sky_horizon_color = Color(0.76, 0.86, 0.98)
	sky_mat.sky_curve = 0.25
	sky_mat.ground_horizon_color = Color(0.62, 0.66, 0.72)
	sky_mat.ground_bottom_color = Color(0.32, 0.34, 0.38)
	sky_mat.energy_multiplier = 1.55
	sky.sky_material = sky_mat
	e.background_mode = Environment.BG_SKY
	e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	e.ambient_light_color = Color(0.78, 0.86, 0.96)
	e.ambient_light_sky_contribution = 0.65
	e.ambient_light_energy = 1.45
	e.tonemap_mode = Environment.TONE_MAPPER_AGX
	e.tonemap_exposure = 1.15
	e.tonemap_white = 4.0
	var fancy := DisplayServer.get_name() != "headless"
	if fancy:
		e.sdfgi_enabled = true
		e.sdfgi_use_occlusion = false
		e.sdfgi_bounce_feedback = 0.75
		e.sdfgi_energy = 1.4
		e.ssao_enabled = true
		e.ssao_radius = 0.9
		e.ssao_intensity = 0.9
		e.ssao_power = 1.2
		e.ssil_enabled = true
		e.ssil_radius = 4.0
		e.ssil_intensity = 1.0
		e.ssr_enabled = true
		e.ssr_max_steps = 40
		e.ssr_fade_in = 0.15
		e.ssr_fade_out = 2.0
		e.volumetric_fog_enabled = true
		e.volumetric_fog_density = 0.0014
		e.volumetric_fog_albedo = Color(0.96, 0.98, 1.0)
		e.volumetric_fog_anisotropy = 0.65
		e.volumetric_fog_length = 95.0
	e.glow_enabled = true
	e.glow_intensity = 0.45
	e.glow_strength = 0.9
	e.glow_bloom = 0.04
	e.glow_hdr_threshold = 1.15
	e.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	e.adjustment_enabled = true
	e.adjustment_contrast = 1.06
	e.adjustment_saturation = 1.1
	env.environment = e
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-62, -28, 0)
	sun.light_color = Color(1.0, 0.97, 0.92)
	sun.light_energy = 2.8
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	sun.directional_shadow_max_distance = 140.0
	sun.shadow_bias = 0.03
	sun.shadow_normal_bias = 1.2
	add_child(sun)
	_env_node = env
	_sun = sun
	if not Session.settings_changed.is_connected(apply_graphics):
		Session.settings_changed.connect(apply_graphics)
	apply_graphics()


func apply_graphics() -> void:
	Session.apply_display()
	if _env_node == null or _env_node.environment == null:
		return
	var e := _env_node.environment
	var fancy := DisplayServer.get_name() != "headless"
	e.sdfgi_enabled = fancy and bool(Session.get_setting("gi", false))
	e.ssao_enabled = fancy and bool(Session.get_setting("ssao", true))
	e.ssil_enabled = fancy and bool(Session.get_setting("ssil", true))
	e.ssr_enabled = fancy and bool(Session.get_setting("ssr", false))
	e.volumetric_fog_enabled = fancy and bool(Session.get_setting("fog", true))
	e.glow_enabled = fancy and bool(Session.get_setting("glow", true))
	if _sun != null:
		var sh := int(Session.get_setting("shadows", 2))
		_sun.shadow_enabled = sh > 0
		_sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS if sh >= 2 else DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
		_sun.directional_shadow_max_distance = 140.0 if sh >= 2 else 90.0


func world_bounds() -> Array:
	return [[-PLAY_RADIUS - 15.0, 0.0, -PLAY_RADIUS - 15.0], [PLAY_RADIUS + 15.0, 0.0, PLAY_RADIUS + 15.0]]


func spawn_point(min_from: Vector3, min_dist: float) -> Vector3:
	if map == "city" and not spawn_spots.is_empty():
		# a checked street spot at least min_dist away (the farthest one if none is that far)
		var far := []
		var best: Vector3 = spawn_spots[0]
		for s in spawn_spots:
			var d: float = s.distance_to(min_from)
			if d >= min_dist:
				far.append(s)
			if d > best.distance_to(min_from):
				best = s
		var pick: Vector3 = far[_rng.randi() % far.size()] if not far.is_empty() else best
		return pick + Vector3(0, 0.1, 0)
	for _i in 60:
		var a := _rng.randf_range(0, TAU)
		var r := _rng.randf_range(min_dist, PLAY_RADIUS)
		var x := min_from.x + cos(a) * r
		var z := min_from.z + sin(a) * r
		if Vector2(x, z).length() > PLAY_RADIUS:
			continue
		if map == "city" and (absf(x) > city_half.x - 3.0 or absf(z) > city_half.y - 3.0):
			continue
		var p := NavigationServer3D.map_get_closest_point(get_world_3d().navigation_map, Vector3(x, height_at(x, z), z))
		if p.distance_to(min_from) >= min_dist * (0.8 if map != "city" else 0.5) and is_ground(p):
			return p + Vector3(0, 0.1, 0)
	return Vector3(0, height_at(0, 0) + 0.1, 0)
