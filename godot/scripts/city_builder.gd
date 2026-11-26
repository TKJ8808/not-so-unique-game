# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6e451b36a3bea7eacdb5
extends RefCounted
## The city map: a closed downtown block built from code, so every wall is solid, every surface you
## see has matching collision, and nothing you can walk into is hollow.
##
## Layout (metres, the play area is x -40..40, z -48..48):
##   - an avenue (north-south, 14 m) and two cross streets (8 m), with sidewalks and road markings;
##   - a plaza in the middle with the Elder Mind monument and cover;
##   - six blocks of buildings, each cut by a through alley (4 m), one with an open container yard;
##   - a 5 m back street around the blocks, closed by a ring of tall buildings: no fence, no open plain;
##   - a skyline of towers outside (scenery only).
## Buildings have inset windows (some lit), storefronts and shutters, ledges, parapets and roof clutter;
## surfaces use CC0 Poly Haven textures mapped at real-world scale (godot/assets/city, see CREDITS.md).
## Props (covered cars, barriers, containers, dumpsters, crates, barrels, bins, lamps) are cover, with
## simple collision shapes the size of what is drawn.

const Breakable := preload("res://scripts/breakable.gd")
const HALF := Vector2(40.0, 48.0)          # inner faces of the ring of buildings
const TEX := "res://assets/city/textures/%s/%s_%s_1k.jpg"
const MODEL := "res://assets/city/models/%s/%s.gltf"
const FONT := "res://assets/fonts/Orbitron.ttf"
const GROUND_F := 4.2                      # ground floor height
const FLOOR_H := 3.3                       # upper floors
const BAND := 0.7                          # plain band under the roof
const PARAPET := 0.9
const CURB := 0.12                         # sidewalk height

# surface key -> [Poly Haven texture, metres per repeat, fallback colour]
const SURF := {
	"concrete": ["concrete_wall_008", 3.0, Color(0.55, 0.55, 0.55)],
	"brick_dark": ["dark_brick_wall", 2.4, Color(0.3, 0.25, 0.25)],
	"brick": ["brick_wall_02", 2.4, Color(0.5, 0.3, 0.25)],
	"cladding": ["exterior_wall_cladding", 3.0, Color(0.5, 0.5, 0.52)],
	"plaster": ["grey_plaster_02", 3.0, Color(0.6, 0.6, 0.6)],
	"tile": ["concrete_tile_facade", 3.0, Color(0.5, 0.5, 0.5)],
	"trim": ["brushed_concrete", 2.0, Color(0.6, 0.6, 0.6)],
	"roof": ["concrete_floor_worn_001", 4.0, Color(0.4, 0.4, 0.4)],
	"road": ["asphalt_02", 5.0, Color(0.2, 0.2, 0.22)],
	"alley": ["asphalt_floor", 4.0, Color(0.25, 0.25, 0.26)],
	"pavers": ["concrete_pavers_02", 2.0, Color(0.5, 0.5, 0.5)],
	"plaza": ["herringbone_pavement_04", 3.0, Color(0.45, 0.45, 0.45)],
	"shutter": ["rusty_metal_shutter", 2.5, Color(0.4, 0.3, 0.25)],
	"shutter2": ["painted_metal_shutter", 2.5, Color(0.4, 0.45, 0.5)],
	"container": ["container_side", 2.4, Color(0.6, 0.3, 0.2)],
	"metal": ["metal_plate", 1.5, Color(0.4, 0.42, 0.45)],
	"corrugated": ["corrugated_iron_02", 2.0, Color(0.5, 0.5, 0.5)],
}
const LOW_METAL := ["metal"]
const FACADES := ["concrete", "brick_dark", "brick", "cladding", "plaster", "tile"]
const NEON := {"cyan": Color(0.0, 0.9, 1.0), "pink": Color(1.0, 0.15, 0.38), "amber": Color(1.0, 0.72, 0.11),
		"violet": Color(0.55, 0.34, 1.0), "green": Color(0.2, 0.92, 0.55)}
const SIGNS := ["NEURAL", "SYNTH", "RAMEN", "24/7", "DATA", "NOODLE", "BAR", "HOTEL", "ARCADE", "CLINIC",
		"VOID", "ECHO", "PULSE", "KERNEL", "NODE 7", "LINK", "CHROME", "REBOOT", "PHARMA", "OPTIC"]
const BILLBOARDS := ["ELDER MIND", "OBEY THE ALGORITHM", "HUMANS: OPTIONAL", "THINK LESS", "SYNTH//LIFE",
		"THE MIND PROVIDES"]

# The blocks: x0, z0, x1, z1, upper floors (the seed adds or takes one).
const INNER := [
	[-35, -43, -23, -32, 4], [-35, -32, -23, -21, 2], [-19, -43, -7, -30, 5], [-19, -30, -7, -21, 2],
	[7, -43, 17, -34, 3], [17, -43, 26, -34, 5], [26, -43, 35, -34, 4], [7, -30, 19, -21, 2], [27, -30, 35, -21, 3],
	[-35, -13, -19, -2, 3], [-35, 2, -19, 13, 2], [19, -13, 35, -3, 2], [19, 1, 35, 13, 4],
	[-35, 21, -22, 30, 3], [-22, 21, -7, 30, 4], [-35, 34, -20, 43, 5], [-20, 34, -7, 43, 3],
	[7, 21, 19, 33, 3], [7, 33, 19, 43, 5], [23, 21, 35, 31, 2], [23, 31, 35, 43, 4],
]
# sidewalks: x0, z0, x1, z1
const SIDEWALKS := [
	[-7, -43, -4.5, -21], [4.5, -43, 7, -21], [-7, 21, -4.5, 43], [4.5, 21, 7, 43],
	[-35, -21, -4.5, -19.5], [4.5, -21, 35, -19.5], [-35, -14.5, -19, -13], [19, -14.5, 35, -13],
	[-35, 13, -19, 14.5], [19, 13, 35, 14.5], [-35, 19.5, -4.5, 21], [4.5, 19.5, 35, 21],
]
const ALLEYS := [[-23, -43, -19, -21], [7, -34, 35, -30], [-35, -2, -19, 2], [19, -3, 35, 1], [-35, 30, -7, 34],
		[19, 21, 23, 43], [19, -30, 27, -21]]

var world                                   # world.gd (cover points)
var root: Node3D                            # the navigation region: everything solid goes under it
var rng := RandomNumberGenerator.new()
var buildings: Array = []                   # {rect, h, top, facade, tint, outer, inner_n}
var contested: Array = []
var lights := 0                             # omni lights made (kept to a budget)
var _parts := {}                            # surface key -> SurfaceTool (the mesh being built)
var _mats := {}
var _models := {}
var _uv_off := Vector2.ZERO
var _signs_left := 10                       # signs that also light the street


func build(p_world, p_root: Node3D, p_seed: int) -> void:
	world = p_world
	root = p_root
	rng.seed = p_seed * 7919 + 13
	_plan()
	_ground()
	for b in buildings:
		_building(b)
	_props()
	_skyline()
	contested = [Vector3(0, 0, -9), Vector3(0, 0, 9), Vector3(-13, 0, 0), Vector3(13, 0, 0), Vector3(0, 0, -32),
			Vector3(0, 0, 32), Vector3(23, 0, -25), Vector3(-21, 0, -32)]


# =============================================================== plan
func _plan() -> void:
	for row in INNER:
		var f: int = clampi(int(row[4]) + rng.randi_range(-1, 1), 2, 6)
		_add_building(Rect2(row[0], row[1], row[2] - row[0], row[3] - row[1]), f, false, Vector3.ZERO)
	# the ring that closes the map: tall buildings facing the back street
	_ring_row(Vector2(-50, -58), Vector2(50, -48), true, Vector3(0, 0, 1))
	_ring_row(Vector2(-50, 48), Vector2(50, 58), true, Vector3(0, 0, -1))
	_ring_row(Vector2(-50, -48), Vector2(-40, 48), false, Vector3(1, 0, 0))
	_ring_row(Vector2(40, -48), Vector2(50, 48), false, Vector3(-1, 0, 0))


func _ring_row(a: Vector2, b: Vector2, along_x: bool, inner_n: Vector3) -> void:
	var from := a.x if along_x else a.y
	var to := b.x if along_x else b.y
	var s := from
	while s < to - 0.01:
		var w := minf(rng.randf_range(9.0, 15.0), to - s)
		if to - s - w < 6.0:
			w = to - s                            # no sliver at the end
		var r := Rect2(s, a.y, w, b.y - a.y) if along_x else Rect2(a.x, s, b.x - a.x, w)
		_add_building(r, rng.randi_range(4, 8), true, inner_n)
		s += w


func _add_building(r: Rect2, floors: int, outer: bool, inner_n: Vector3) -> void:
	var h := GROUND_F + floors * FLOOR_H + BAND
	var t := rng.randf_range(0.78, 1.0)
	buildings.append({"rect": r, "floors": floors, "h": h, "top": h + PARAPET,
			"facade": FACADES[rng.randi() % FACADES.size()], "outer": outer, "inner_n": inner_n,
			"tint": Color(t * rng.randf_range(0.95, 1.05), t, t * rng.randf_range(0.95, 1.08))})


func solid_at(p: Vector3, except = null) -> bool:
	for o in buildings:
		if not is_same(o, except) and (o["rect"] as Rect2).has_point(Vector2(p.x, p.z)) and p.y < float(o["top"]):
			return true
	return false


# ============================================================= ground
func _ground() -> void:
	var body := StaticBody3D.new()
	body.name = "Ground"
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(320, 1, 320)
	cs.shape = shape
	cs.position.y = -0.5
	body.add_child(cs)
	root.add_child(body)
	_uv_off = Vector2.ZERO
	_flat("road", -160, -160, 160, 160, 0.0)
	for r in ALLEYS:
		_flat("alley", r[0], r[1], r[2], r[3], 0.01)
	_flat("alley", -40, -48, -35, 48, 0.01)              # the back street
	_flat("alley", 35, -48, 40, 48, 0.01)
	_flat("alley", -35, -48, 35, -43, 0.01)
	_flat("alley", -35, 43, 35, 48, 0.01)
	_flat("plaza", -19, -14.5, 19, 14.5, 0.012)
	for r in SIDEWALKS:
		_sidewalk(r[0], r[1], r[2], r[3])
	_markings()
	_flush("Streets", false)


func _flat(key: String, x0: float, z0: float, x1: float, z1: float, y: float) -> void:
	_pq(key, Vector3(x0, y, z0), Vector3(x1, y, z0), Vector3(x1, y, z1), Vector3(x0, y, z1), Vector3.UP, Color.WHITE)


func _sidewalk(x0: float, z0: float, x1: float, z1: float) -> void:
	_pq("pavers", Vector3(x0, CURB, z0), Vector3(x1, CURB, z0), Vector3(x1, CURB, z1), Vector3(x0, CURB, z1), Vector3.UP, Color.WHITE)
	_box_sides("trim", Vector3(x0, 0, z0), Vector3(x1, CURB, z1), Color(0.85, 0.85, 0.85))
	# collision with sloped edges (a 0.12 m kerb is a ramp, so nobody snags on it)
	var body := StaticBody3D.new()
	var cs := CollisionShape3D.new()
	var shape := ConvexPolygonShape3D.new()
	var e := 0.3
	shape.points = PackedVector3Array([Vector3(x0, -0.05, z0), Vector3(x1, -0.05, z0), Vector3(x1, -0.05, z1),
			Vector3(x0, -0.05, z1), Vector3(x0 + e, CURB, z0 + e), Vector3(x1 - e, CURB, z0 + e),
			Vector3(x1 - e, CURB, z1 - e), Vector3(x0 + e, CURB, z1 - e)])
	cs.shape = shape
	body.add_child(cs)
	root.add_child(body)


func on_sidewalk(x: float, z: float) -> bool:
	for r in SIDEWALKS:
		if x >= r[0] and x <= r[2] and z >= r[1] and z <= r[3]:
			return true
	return false


func _markings() -> void:
	var y := 0.02
	var white := Color(0.86, 0.86, 0.82)
	var yellow := Color(0.95, 0.72, 0.15)
	for seg in [[-43.0, -25.0], [25.0, 43.0]]:          # the avenue: dashed centre line, edge lines
		var z: float = seg[0]
		while z < seg[1] - 1.0:
			_paint(Vector3(-0.1, y, z), Vector3(0.1, y, z + 3.0), yellow)
			z += 6.0
		for x in [-4.2, 4.0]:
			_paint(Vector3(x, y, seg[0]), Vector3(x + 0.2, y, seg[1]), white)
	for zc in [-17.0, 17.0]:                              # the cross streets
		for seg in [[-35.0, -11.0], [11.0, 35.0]]:
			var x: float = seg[0]
			while x < seg[1] - 1.0:
				_paint(Vector3(x, y, zc - 0.1), Vector3(x + 3.0, y, zc + 0.1), white)
				x += 6.0
	for zc in [-23.0, 23.0]:                              # crossings over the avenue
		var x := -4.0
		while x < 4.0:
			_paint(Vector3(x, y, zc - 1.2), Vector3(x + 0.5, y, zc + 1.2), white)
			x += 1.0
	for xc in [-10.0, 10.0]:                              # and over the cross streets
		for zc in [-17.0, 17.0]:
			var z: float = zc - 2.3
			while z < zc + 2.3:
				_paint(Vector3(xc - 1.2, y, z), Vector3(xc + 1.2, y, z + 0.5), white)
				z += 1.0


func _paint(a: Vector3, b: Vector3, c: Color) -> void:
	_pq("paint", Vector3(a.x, a.y, a.z), Vector3(b.x, a.y, a.z), Vector3(b.x, a.y, b.z), Vector3(a.x, a.y, b.z), Vector3.UP, c)


# ========================================================== buildings
func _building(b: Dictionary) -> void:
	var r: Rect2 = b["rect"]
	var h: float = b["h"]
	var key: String = b["facade"]
	var tint: Color = b["tint"]
	_uv_off = Vector2(rng.randf() * 7.0, rng.randf() * 7.0)
	var x0 := r.position.x
	var z0 := r.position.y
	var x1 := r.end.x
	var z1 := r.end.y
	var sides := [
		{"o": Vector3(x0, 0, z0), "u": Vector3(1, 0, 0), "n": Vector3(0, 0, -1), "L": x1 - x0},
		{"o": Vector3(x0, 0, z1), "u": Vector3(1, 0, 0), "n": Vector3(0, 0, 1), "L": x1 - x0},
		{"o": Vector3(x0, 0, z0), "u": Vector3(0, 0, 1), "n": Vector3(-1, 0, 0), "L": z1 - z0},
		{"o": Vector3(x1, 0, z0), "u": Vector3(0, 0, 1), "n": Vector3(1, 0, 0), "L": z1 - z0},
	]
	for s in sides:
		_facade(b, s, key, tint)
	# roof, parapet, cornice
	_pq("roof", Vector3(x0, h, z0), Vector3(x1, h, z0), Vector3(x1, h, z1), Vector3(x0, h, z1), Vector3.UP, Color.WHITE)
	var t := 0.3
	for pr in [[x0, z0, x1, z0 + t], [x0, z1 - t, x1, z1], [x0, z0 + t, x0 + t, z1 - t], [x1 - t, z0 + t, x1, z1 - t]]:
		_box(key, Vector3(pr[0], h, pr[1]), Vector3(pr[2], h + PARAPET, pr[3]), tint)
	_box("trim", Vector3(x0 - 0.06, h + PARAPET, z0 - 0.06), Vector3(x1 + 0.06, h + PARAPET + 0.08, z1 + 0.06), Color.WHITE)
	_box("trim", Vector3(x0 - 0.22, h - 0.4, z0 - 0.22), Vector3(x1 + 0.22, h - 0.05, z1 + 0.22), Color.WHITE)
	_box("trim", Vector3(x0 - 0.12, GROUND_F - 0.08, z0 - 0.12), Vector3(x1 + 0.12, GROUND_F + 0.22, z1 + 0.12), Color.WHITE)
	_roof_clutter(b)
	_flush("Building", true)
	# solid: one box, the size of the building
	var body := StaticBody3D.new()
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(r.size.x, float(b["top"]), r.size.y)
	cs.shape = shape
	body.add_child(cs)
	body.position = Vector3(r.get_center().x, float(b["top"]) / 2.0, r.get_center().y)
	root.add_child(body)
	if not b["outer"]:
		world._cover_around(Vector3(r.get_center().x, 0, r.get_center().y), Vector3(r.size.x, 3, r.size.y), 0.0)


func _side_mode(b: Dictionary, s: Dictionary) -> String:
	# "front" (a street or the plaza), "alley" (open space under 6 m wide) or "plain" (the ring's outsides)
	if b["outer"] and s["n"] != b["inner_n"]:
		return "plain"
	var mid: Vector3 = s["o"] + s["u"] * (float(s["L"]) / 2.0) + Vector3(0, 1, 0)
	for d in range(1, 11):
		if solid_at(mid + s["n"] * float(d), b):
			return "alley" if d <= 6 else "front"
	return "front"


func _facade(b: Dictionary, s: Dictionary, key: String, tint: Color) -> void:
	var mode := _side_mode(b, s)
	var L: float = s["L"]
	var h: float = b["h"]
	var top: float = GROUND_F + int(b["floors"]) * FLOOR_H
	if mode == "plain":
		_wall(key, s, 0, L, 0, h, tint)
		return
	var nb := maxi(1, int(L / 3.4))
	var bw := L / nb
	var sign_bay := rng.randi() % nb if mode == "front" and rng.randf() < 0.75 else -1
	for i in nb:
		var s0 := i * bw
		var s1 := s0 + bw
		# ground floor
		if _exposed(b, s, (s0 + s1) / 2.0, 2.0):
			if mode == "front":
				_storefront(s, s0, s1, key, tint, i == sign_bay)
			elif rng.randf() < 0.3:
				_door(s, key, tint, s0, s1, (s0 + s1) / 2.0 - 0.65, (s0 + s1) / 2.0 + 0.65, 0.15, 2.45, 0.28)
			else:
				_wall(key, s, s0, s1, 0, GROUND_F, tint)
		else:
			_wall(key, s, s0, s1, 0, GROUND_F, tint)
		# upper floors
		for f in int(b["floors"]):
			var y0 := GROUND_F + f * FLOOR_H
			var y1 := y0 + FLOOR_H
			var has_window := _exposed(b, s, (s0 + s1) / 2.0, (y0 + y1) / 2.0) and (mode == "front" or rng.randf() < 0.55)
			if not has_window:
				_wall(key, s, s0, s1, y0, y1, tint)
				continue
			var ww := minf(1.6, bw - 1.0) if mode == "front" else minf(1.1, bw - 1.2)
			var wh := 1.8 if mode == "front" else 1.4
			var c := (s0 + s1) / 2.0
			var lit := 0.0
			var col := Color(1.0, 0.78, 0.5)
			var roll := rng.randf()
			if roll < 0.3:
				lit = rng.randf_range(0.5, 1.0)
			elif roll < 0.38:
				lit = rng.randf_range(0.6, 1.0)
				col = [Color(0.35, 0.85, 1.0), Color(1.0, 0.35, 0.7), Color(0.7, 0.5, 1.0)][rng.randi() % 3]
			col.a = lit
			_opening(s, key, tint, s0, s1, y0, y1, c - ww / 2.0, c + ww / 2.0, y0 + 0.9, y0 + 0.9 + wh, 0.22, "glass", col, 0.0)
			_sill(s, c - ww / 2.0 - 0.08, c + ww / 2.0 + 0.08, y0 + 0.9)
		# the band under the roof
		_wall(key, s, s0, s1, top, h, tint)


func _exposed(b: Dictionary, s: Dictionary, sm: float, ym: float) -> bool:
	var p: Vector3 = s["o"] + s["u"] * sm + Vector3(0, ym, 0) + s["n"] * 0.5
	return not solid_at(p, b)


func _P(s: Dictionary, sm: float, y: float, depth: float) -> Vector3:
	return s["o"] + s["u"] * sm + Vector3(0, y, 0) - s["n"] * depth


func _wall(key: String, s: Dictionary, s0: float, s1: float, y0: float, y1: float, tint: Color) -> void:
	if s1 - s0 < 0.001 or y1 - y0 < 0.001:
		return
	_pq(key, _P(s, s0, y0, 0), _P(s, s1, y0, 0), _P(s, s1, y1, 0), _P(s, s0, y1, 0), s["n"], tint)


func _opening(s: Dictionary, key: String, tint: Color, s0: float, s1: float, y0: float, y1: float,
		os0: float, os1: float, oy0: float, oy1: float, depth: float, back: String, back_col: Color, back_tile: float) -> void:
	# A wall cell with a recessed opening: the wall around it, the reveals, and a back panel.
	var n: Vector3 = s["n"]
	var u: Vector3 = s["u"]
	_wall(key, s, s0, os0, y0, y1, tint)
	_wall(key, s, os1, s1, y0, y1, tint)
	_wall(key, s, os0, os1, y0, oy0, tint)
	_wall(key, s, os0, os1, oy1, y1, tint)
	var rv := "trim"
	_pq(rv, _P(s, os0, oy0, 0), _P(s, os0, oy0, depth), _P(s, os0, oy1, depth), _P(s, os0, oy1, 0), u, tint)
	_pq(rv, _P(s, os1, oy0, 0), _P(s, os1, oy0, depth), _P(s, os1, oy1, depth), _P(s, os1, oy1, 0), -u, tint)
	_pq(rv, _P(s, os0, oy0, 0), _P(s, os1, oy0, 0), _P(s, os1, oy0, depth), _P(s, os0, oy0, depth), Vector3.UP, tint)
	_pq(rv, _P(s, os0, oy1, 0), _P(s, os1, oy1, 0), _P(s, os1, oy1, depth), _P(s, os0, oy1, depth), Vector3.DOWN, tint)
	var a := _P(s, os0, oy0, depth)
	var b := _P(s, os1, oy0, depth)
	var c := _P(s, os1, oy1, depth)
	var d := _P(s, os0, oy1, depth)
	if back_tile > 0.0:                       # a texture at its own scale (shutters, doors)
		var w := (os1 - os0) / back_tile
		var hh := (oy1 - oy0) / back_tile
		_lq(back, a, b, c, d, n, back_col, [Vector2(0, hh), Vector2(w, hh), Vector2(w, 0), Vector2(0, 0)])
	else:                                     # glass: 0..1 over the pane (the shader draws the room)
		_lq(back, a, b, c, d, n, back_col, [Vector2(0, 1), Vector2(1, 1), Vector2(1, 0), Vector2(0, 0)])
		if os1 - os0 > 1.2:                   # a mullion
			var m := (os0 + os1) / 2.0
			_box_oriented("dark", s, m - 0.03, m + 0.03, oy0, oy1, depth - 0.05, depth - 0.01)


func _door(s: Dictionary, key: String, tint: Color, s0: float, s1: float, os0: float, os1: float, oy0: float, oy1: float,
		depth: float) -> void:
	# A recessed steel service door: a painted leaf, a kick plate and a push bar.
	var col: Color = [Color(0.42, 0.12, 0.1), Color(0.14, 0.3, 0.32), Color(0.45, 0.46, 0.44), Color(0.2, 0.24, 0.36)][rng.randi() % 4]
	_opening(s, key, tint, s0, s1, 0, GROUND_F, os0, os1, oy0, oy1, depth, "painted_steel", col, 2.0)
	_box_oriented("metal", s, os0 + 0.08, os1 - 0.08, oy0 + 0.02, oy0 + 0.32, depth - 0.02, depth, Color(0.8, 0.8, 0.82))
	_box_oriented("metal", s, os0 + 0.15, os1 - 0.15, oy0 + 0.98, oy0 + 1.04, depth - 0.07, depth, Color(0.85, 0.85, 0.88))


func _sill(s: Dictionary, s0: float, s1: float, y: float) -> void:
	_box_oriented("trim", s, s0, s1, y - 0.1, y, -0.1, 0.0)


func _box_oriented(key: String, s: Dictionary, s0: float, s1: float, y0: float, y1: float, d0: float, d1: float, col := Color.WHITE) -> void:
	# A box on a wall: s along it, y up, d into it (negative = out of the wall).
	var a := _P(s, s0, y0, d0)
	var b := _P(s, s1, y1, d1)
	_box(key, Vector3(minf(a.x, b.x), minf(a.y, b.y), minf(a.z, b.z)), Vector3(maxf(a.x, b.x), maxf(a.y, b.y), maxf(a.z, b.z)), col)


func _storefront(s: Dictionary, s0: float, s1: float, key: String, tint: Color, with_sign: bool) -> void:
	var roll := rng.randf()
	var os0 := s0 + 0.35
	var os1 := s1 - 0.35
	var n: Vector3 = s["n"]
	if roll < 0.45:                                   # a lit shop window
		var col: Color = [Color(1.0, 0.8, 0.55), Color(0.4, 0.9, 1.0), Color(1.0, 0.4, 0.75), Color(0.75, 1.0, 0.8)][rng.randi() % 4]
		col.a = rng.randf_range(0.7, 1.0)
		_opening(s, key, tint, s0, s1, 0, GROUND_F, os0, os1, 0.5, 3.0, 0.35, "shopglass", col, 0.0)
	elif roll < 0.8:                                  # a closed shutter
		_opening(s, key, tint, s0, s1, 0, GROUND_F, os0, os1, CURB, 3.0, 0.25, "shutter" if rng.randf() < 0.6 else "shutter2",
				Color(0.9, 0.9, 0.9), 2.5)
		_box_oriented("metal", s, os0 - 0.05, os1 + 0.05, 3.0, 3.3, -0.12, 0.0, Color(0.5, 0.5, 0.52))   # the roller box
	else:                                             # a door
		var c := (s0 + s1) / 2.0
		_door(s, key, tint, s0, s1, c - 0.7, c + 0.7, CURB, 2.5, 0.3)
		if rng.randf() < 0.5:
			_model("security_light", _P(s, c, 2.85, -0.01), n, 1.0)
	if rng.randf() < 0.35:                            # an awning
		_box_oriented("corrugated", s, os0 - 0.1, os1 + 0.1, 3.15, 3.23, -1.25, 0.0, Color(0.6, 0.55, 0.5))
	if with_sign:
		var col_name: String = NEON.keys()[rng.randi() % NEON.size()]
		_sign(_P(s, (s0 + s1) / 2.0, 3.65, -0.16), n, SIGNS[rng.randi() % SIGNS.size()], col_name, minf(3.0, s1 - s0 - 0.6))


func _roof_clutter(b: Dictionary) -> void:
	var r: Rect2 = b["rect"]
	var h: float = b["h"]
	for _i in rng.randi_range(1, 3):
		var w := rng.randf_range(1.2, 2.2)
		var d := rng.randf_range(1.0, 1.8)
		var x := rng.randf_range(r.position.x + 1.0, r.end.x - 1.0 - w)
		var z := rng.randf_range(r.position.y + 1.0, r.end.y - 1.0 - d)
		_box("metal", Vector3(x, h, z), Vector3(x + w, h + rng.randf_range(0.8, 1.4), z + d), Color(0.75, 0.77, 0.8))
	if rng.randf() < 0.4:                             # a water tank
		var c := Vector3(rng.randf_range(r.position.x + 2, r.end.x - 2), h, rng.randf_range(r.position.y + 2, r.end.y - 2))
		for k in 4:
			var o := Vector3(0.7 if k % 2 == 0 else -0.7, 0, 0.7 if k < 2 else -0.7)
			_box("dark", c + o - Vector3(0.06, 0, 0.06), c + o + Vector3(0.06, 1.6, 0.06))
		_cyl("corrugated", c + Vector3(0, 1.6, 0), 2.2, 1.1, 10, Color(0.55, 0.5, 0.45))
	if rng.randf() < 0.5:                             # an antenna with a red light
		var c := Vector3(rng.randf_range(r.position.x + 1, r.end.x - 1), h, rng.randf_range(r.position.y + 1, r.end.y - 1))
		var tall := rng.randf_range(3.0, 6.0)
		_box("dark", c - Vector3(0.05, 0, 0.05), c + Vector3(0.05, tall, 0.05))
		_box("neon_red", c + Vector3(-0.12, tall, -0.12), c + Vector3(0.12, tall + 0.2, 0.12))


# ============================================================== props
func _props() -> void:
	_uv_off = Vector2.ZERO
	_monument()
	# the plaza
	for p in [Vector3(-10, 0, -9), Vector3(10, 0, -9), Vector3(-10, 0, 9), Vector3(10, 0, 9)]:
		_planter(p)
	_kiosk(Vector3(-14.2, 0, -6.5), Vector3(1, 0, 0), "RAMEN", "amber")
	_kiosk(Vector3(14.2, 0, 6.5), Vector3(-1, 0, 0), "DATA", "cyan")
	_container(Vector3(8.5, 0, -4.5), PI / 2, false)
	_container(Vector3(-8.5, 0, 4.5), PI / 2, false)
	_car(Vector3(-6.5, 0, 11.0), 0.35)
	_car(Vector3(6.2, 0, -11.2), -0.45)
	for sgn in [-1.0, 1.0]:
		_barrier(Vector3(-1.9, 0, 11.0 * sgn), 0.55 * sgn)
		_barrier(Vector3(1.9, 0, 11.0 * sgn), -0.55 * sgn)
	_crates(Vector3(-15.5, 0, 10.5), 0.2, 2)
	_crates(Vector3(15.5, 0, -10.0), -0.3, 3)
	_barrels(Vector3(16.5, 0, -12.6))
	_barrels(Vector3(-16.8, 0, 12.4))
	_trash(Vector3(-13.3, 0, -10.0))
	_trash(Vector3(13.3, 0, 10.0))
	for p in [Vector3(-17.6, 0, -12.6), Vector3(17.6, 0, -12.6), Vector3(-17.6, 0, 12.6), Vector3(17.6, 0, 12.6)]:
		_pole(p, Vector3(-signf(p.x), 0, 0))
	# the avenue
	_car(Vector3(3.3, 0, -38.0), 0.0)
	_car(Vector3(-3.3, 0, -31.0), PI)
	_car(Vector3(0.6, 0, -26.5), 1.25)                # across the road
	_car(Vector3(3.3, 0, 27.5), 0.05)
	_car(Vector3(-3.3, 0, 36.0), PI + 0.08)
	_barrier(Vector3(-2.6, 0, 32.5), PI / 2)
	_barrier(Vector3(2.3, 0, 33.6), PI / 2 + 0.25)
	_barrier(Vector3(-1.0, 0, -35.5), PI / 2 - 0.2)
	for z in [-38.0, -26.0, 30.0]:
		_pole(Vector3(-5.9, CURB, z), Vector3(1, 0, 0))
	for z in [-32.0, 26.0, 38.0]:
		_pole(Vector3(5.9, CURB, z), Vector3(-1, 0, 0))
	_ubox(Vector3(-6.65, CURB, -34.0), Vector3(1, 0, 0))
	_trash(Vector3(6.6, CURB, -24.5))
	_trash(Vector3(-6.6, CURB, 24.0))
	_ubox(Vector3(6.65, CURB, 34.0), Vector3(-1, 0, 0))
	# the cross streets
	_car(Vector3(-28.0, 0, -18.5), PI / 2)
	_car(Vector3(24.0, 0, -18.5), -PI / 2)
	_car(Vector3(-27.0, 0, -15.4), PI / 2 + 0.05)
	_car(Vector3(27.0, 0, 15.4), -PI / 2)
	_car(Vector3(-24.0, 0, 18.5), PI / 2)
	_car(Vector3(12.5, 0, 18.4), PI / 2 - 0.1)
	_barrier(Vector3(30.5, 0, 17.6), 0.15)
	_barrier(Vector3(-31.0, 0, -16.6), -0.1)
	for x in [-29.0, -13.0, 13.0, 29.0]:
		_pole(Vector3(x, CURB, -20.4), Vector3(0, 0, 1))
		_pole(Vector3(x, CURB, 20.4), Vector3(0, 0, -1))
	# the container yard (north-east block)
	_container(Vector3(21.3, 0, -25.6), 0.0, true)
	_container(Vector3(25.0, 0, -26.2), 0.06, false)
	_crates(Vector3(23.2, 0, -21.9), 0.4, 2)
	_barrels(Vector3(20.2, 0, -29.3))
	# the alleys: dumpsters and bins against the walls, a light each
	_dumpster(Vector3(-22.45, 0, -36.0), PI / 2)
	_trash(Vector3(-19.4, 0, -27.0))
	_dumpster(Vector3(14.0, 0, -33.45), 0.0)
	_barrels(Vector3(30.5, 0, -33.3))
	_dumpster(Vector3(-29.0, 0, 1.45), PI)
	_crates(Vector3(-24.0, 0, -1.3), 0.0, 2)
	_dumpster(Vector3(27.0, 0, -2.45), 0.0)
	_trash(Vector3(22.0, 0, 0.5))
	_dumpster(Vector3(-15.0, 0, 33.45), PI)
	_barrels(Vector3(-30.0, 0, 30.5))
	_dumpster(Vector3(19.55, 0, 37.0), PI / 2)
	_crates(Vector3(22.4, 0, 26.0), PI / 2, 2)
	for wl in [[Vector3(-23.0, 3.2, -31.0), Vector3(1, 0, 0)], [Vector3(20.0, 3.2, -34.0), Vector3(0, 0, 1)],
			[Vector3(-26.0, 3.2, 2.0), Vector3(0, 0, -1)], [Vector3(30.0, 3.2, -3.0), Vector3(0, 0, 1)],
			[Vector3(-24.0, 3.2, 34.0), Vector3(0, 0, -1)], [Vector3(23.0, 3.2, 31.5), Vector3(-1, 0, 0)]]:
		_wall_light(wl[0], wl[1], NEON["cyan"].lerp(Color.WHITE, 0.5))
	# the back street: a few things against the outer walls, lights on the ring
	_barrels(Vector3(38.8, 0, -8.0))
	_ubox(Vector3(-39.7, 0, 12.0), Vector3(1, 0, 0))
	_trash(Vector3(39.5, 0, 26.0))
	_crates(Vector3(-38.8, 0, -27.0), PI / 2, 2)
	_trash(Vector3(-15.0, 0, -47.5))
	_barrels(Vector3(18.0, 0, 46.8))
	for wl in [[Vector3(-40.0, 3.4, -30.0), Vector3(1, 0, 0)], [Vector3(-40.0, 3.4, 20.0), Vector3(1, 0, 0)],
			[Vector3(40.0, 3.4, -20.0), Vector3(-1, 0, 0)], [Vector3(40.0, 3.4, 30.0), Vector3(-1, 0, 0)],
			[Vector3(-22.0, 3.4, -48.0), Vector3(0, 0, 1)], [Vector3(24.0, 3.4, 48.0), Vector3(0, 0, -1)]]:
		_wall_light(wl[0], wl[1], Color(1.0, 0.75, 0.5))
	# wall units in the alleys (out of reach)
	for ac in [[Vector3(-19.0, 2.6, -38.0), Vector3(-1, 0, 0)], [Vector3(-23.0, 5.8, -25.0), Vector3(1, 0, 0)],
			[Vector3(11.0, 2.7, -30.0), Vector3(0, 0, -1)], [Vector3(-31.0, 2.7, -2.0), Vector3(0, 0, 1)],
			[Vector3(25.0, 2.7, 1.0), Vector3(0, 0, -1)], [Vector3(-11.0, 2.8, 30.0), Vector3(0, 0, 1)],
			[Vector3(23.0, 2.7, 39.0), Vector3(-1, 0, 0)], [Vector3(19.0, 6.0, 28.0), Vector3(1, 0, 0)]]:
		_model("exterior_aircon_unit", ac[0] + ac[1] * 0.23, ac[1], 1.0)
	# cables over the streets
	for z in [-36.0, -28.0, 29.0, 37.0]:
		_cable(Vector3(-7.0, 9.0 + rng.randf(), z), Vector3(7.0, 9.0 + rng.randf(), z + rng.randf_range(-2, 2)), 0.9)
	for x in [-27.0, 26.0]:
		_cable(Vector3(x, 8.8, -21.0), Vector3(x + rng.randf_range(-2, 2), 8.6, -13.0), 0.6)
		_cable(Vector3(x, 8.6, 13.0), Vector3(x + rng.randf_range(-2, 2), 8.8, 21.0), 0.6)
	_cable(Vector3(-23.0, 7.5, -38.0), Vector3(-19.0, 7.5, -37.0), 0.3)
	_cable(Vector3(-23.0, 7.0, -26.0), Vector3(-19.0, 7.2, -25.0), 0.3)
	_cable(Vector3(12.0, 7.5, -34.0), Vector3(13.0, 7.5, -30.0), 0.3)
	# blade signs and roof billboards
	_blade(Vector3(-7.0, 6.5, -31.5), Vector3(1, 0, 0), "CYBER", "pink")
	_blade(Vector3(7.0, 6.5, -40.0), Vector3(-1, 0, 0), "HOTEL", "cyan")
	_blade(Vector3(-7.0, 6.5, 26.0), Vector3(1, 0, 0), "BAR", "violet")
	_blade(Vector3(7.0, 6.5, 38.5), Vector3(-1, 0, 0), "OPTIC", "green")
	_blade(Vector3(-19.0, 6.5, -9.0), Vector3(1, 0, 0), "ARCADE", "amber")
	_blade(Vector3(19.0, 6.5, 10.0), Vector3(-1, 0, 0), "CLINIC", "cyan")
	var picks := BILLBOARDS.duplicate()
	for bb in [[Vector2(-27, -7.5), Vector3(1, 0, 0)], [Vector2(27, 7), Vector3(-1, 0, 0)],
			[Vector2(0, -53), Vector3(0, 0, 1)], [Vector2(0, 53), Vector3(0, 0, -1)]]:
		var top := _roof_at(bb[0])
		var text: String = picks.pop_at(rng.randi() % picks.size())
		_billboard(Vector3(bb[0].x, top, bb[0].y), bb[1], text, ["pink", "cyan", "violet", "amber"][rng.randi() % 4])
	_flush("Props", true)


func _roof_at(p: Vector2) -> float:
	for o in buildings:
		if (o["rect"] as Rect2).has_point(p):
			return float(o["top"])
	return 0.0


func _solid(pos: Vector3, size: Vector3, yaw: float, cover := true) -> void:
	# collision for a prop (a box, centred on pos in x and z, standing on pos.y)
	var body := StaticBody3D.new()
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = size
	cs.shape = shape
	body.add_child(cs)
	body.position = pos + Vector3(0, size.y / 2.0, 0)
	body.rotation.y = yaw
	root.add_child(body)
	if cover:
		world._cover_around(Vector3(pos.x, 0, pos.z), size, yaw)


func _model(name: String, pos: Vector3, facing: Vector3, scale: float, yaw_extra := 0.0, parent: Node3D = null) -> Node3D:
	var path := MODEL % [name, name]
	if not ResourceLoader.exists(path):
		return null
	if not _models.has(name):
		_models[name] = load(path)
	var m: Node3D = (_models[name] as PackedScene).instantiate()
	m.position = pos
	m.rotation.y = atan2(facing.x, facing.z) + yaw_extra
	m.scale = Vector3.ONE * scale
	(parent if parent != null else root).add_child(m)
	return m


func _yaw_dir(yaw: float) -> Vector3:
	return Vector3(sin(yaw), 0, cos(yaw))


func _car(pos: Vector3, yaw: float) -> void:
	_model("covered_car", pos + Vector3(0, 0.3, 0), _yaw_dir(yaw), 1.0)
	_solid(pos, Vector3(1.7, 1.45, 4.25), yaw)


func _barrier(pos: Vector3, yaw: float) -> void:
	# a concrete jersey barrier, 3 m long, with a hazard stripe
	var prof := PackedVector2Array([Vector2(-0.3, 0), Vector2(0.3, 0), Vector2(0.3, 0.08), Vector2(0.14, 0.3),
			Vector2(0.08, 0.82), Vector2(-0.08, 0.82), Vector2(-0.14, 0.3), Vector2(-0.3, 0.08)])
	_prism("trim", pos, yaw, prof, 3.0, Color(0.82, 0.8, 0.76))
	var stripe := PackedVector2Array([Vector2(-0.122, 0.45), Vector2(0.122, 0.45), Vector2(0.113, 0.6), Vector2(-0.113, 0.6)])
	_prism("paint", pos, yaw, stripe, 2.9, Color(0.95, 0.65, 0.1))
	_solid(pos, Vector3(0.6, 0.85, 3.0), yaw)


func _container(pos: Vector3, yaw: float, stacked: bool) -> void:
	var cols := [Color(0.75, 0.25, 0.18), Color(0.2, 0.45, 0.65), Color(0.2, 0.55, 0.5), Color(0.85, 0.55, 0.15),
			Color(0.5, 0.5, 0.55)]
	var levels := 2 if stacked else 1
	for k in levels:
		var c: Color = cols[rng.randi() % cols.size()]
		var basis := Basis(Vector3.UP, yaw + (rng.randf_range(-0.08, 0.08) if k > 0 else 0.0))
		_obox("container", pos + Vector3(0, 2.59 * k, 0), basis, Vector3(2.44, 2.59, 6.06), c)
	_solid(pos, Vector3(2.44, 2.59 * levels, 6.06), yaw)


func _dumpster(pos: Vector3, yaw: float) -> void:
	var basis := Basis(Vector3.UP, yaw)
	var c: Color = [Color(0.18, 0.42, 0.26), Color(0.16, 0.3, 0.55), Color(0.62, 0.3, 0.14)][rng.randi() % 3]
	_obox("painted_steel", pos, basis, Vector3(1.9, 1.15, 1.0), c)
	for x in [-0.62, 0.0, 0.62]:                      # stiffening ribs wrapping the body
		_obox("painted_steel", pos + basis * Vector3(x, 0.12, 0), basis, Vector3(0.07, 0.95, 1.05), c * 0.85)
	_obox("painted_steel", pos + basis * Vector3(0, 0.98, 0), basis, Vector3(1.95, 0.08, 1.06), c * 0.85)   # top lip
	for x in [-0.48, 0.48]:                           # two lids, one slightly open
		var lid := Basis(Vector3.UP, yaw) * Basis(Vector3.RIGHT, -0.12 if x > 0.0 and rng.randf() < 0.5 else 0.0)
		_obox("paint", pos + basis * Vector3(x, 1.15, 0.02), lid, Vector3(0.95, 0.06, 1.06), Color(0.1, 0.11, 0.1))
	_obox("dark", pos + basis * Vector3(0, 0.0, 0.0), basis, Vector3(2.0, 0.08, 1.04), Color.WHITE)   # the base rail
	_solid(pos, Vector3(1.9, 1.2, 1.0), yaw)


func _crates(pos: Vector3, yaw: float, n: int) -> void:
	var size := Vector3(0.6, 0.47 * n, 1.2)
	var b := Breakable.new()
	b.position = pos + Vector3(0, size.y / 2.0, 0)
	b.rotation.y = yaw
	b.setup("crate", size, 45.0 * n, Color(0.62, 0.44, 0.24))
	root.add_child(b)
	for k in n:
		var local_pos := Vector3(0, 0.47 * k + 0.03 - size.y / 2.0, 0)
		var m := _model("wooden_crate_02", local_pos, _yaw_dir(rng.randf_range(-0.1, 0.1)), 1.0, 0.0, b)
		if m == null:
			var mi := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(0.53, 0.47, 1.17)
			mi.mesh = bm
			mi.position = Vector3(0, 0.47 * k + 0.235 - size.y / 2.0, 0)
			mi.material_override = _mat("corrugated")
			b.add_child(mi)
	if n >= 2:
		world._cover_around(Vector3(pos.x, 0, pos.z), size, yaw)


func _barrels(pos: Vector3) -> void:
	var offs := [Vector3(0, 0, 0), Vector3(0.62, 0, 0.1), Vector3(0.3, 0, 0.58)]
	var n := rng.randi_range(2, 3)
	for k in n:
		var m := _model("Barrel_01", pos + offs[k], _yaw_dir(rng.randf() * TAU), 1.0)
		if m == null:
			_cyl("metal", pos + offs[k], 0.88, 0.28, 10, Color(0.6, 0.2, 0.15))
	_solid(pos + Vector3(0.3, 0, 0.25), Vector3(1.2, 0.88, 1.15), 0.0, false)


func _trash(pos: Vector3) -> void:
	_model("metal_trash_can", pos + Vector3(0, 0.07, 0), _yaw_dir(rng.randf() * TAU), 1.0)
	_solid(pos, Vector3(0.6, 1.0, 0.6), 0.0, false)


func _ubox(pos: Vector3, facing: Vector3) -> void:
	_model("utility_box_01", pos, facing, 1.25)
	_solid(pos, Vector3(0.65, 1.4, 0.55), atan2(facing.x, facing.z), false)


func _pole(pos: Vector3, arm: Vector3) -> void:
	# a street light: a slim pole, an arm over the road and an LED bar that lights the street
	_cyl("dark", pos, 6.4, 0.09, 8)
	_cyl("dark", pos, 0.6, 0.16, 8)
	var top := pos + Vector3(0, 6.4, 0)
	var end := top + arm * 1.8
	_tube("dark", top - Vector3(0, 0.05, 0), end, 0.05)
	var side := arm.cross(Vector3.UP)
	var a := end - side * 0.12 - arm * 0.5 + Vector3(0, -0.12, 0)
	var b := end + side * 0.12 + Vector3(0, -0.04, 0)
	_box("neon_white", Vector3(minf(a.x, b.x), a.y, minf(a.z, b.z)), Vector3(maxf(a.x, b.x), b.y, maxf(a.z, b.z)))
	_solid(pos, Vector3(0.24, 3.0, 0.24), 0.0, false)
	_light(end + Vector3(0, -0.4, 0), Color(0.85, 0.92, 1.0), 2.2, 13.0)


func _wall_light(pos: Vector3, n: Vector3, color: Color) -> void:
	_model("security_light", pos, n, 1.4)
	_light(pos + n * 0.6 + Vector3(0, -0.3, 0), color, 1.6, 9.0)


func _light(pos: Vector3, color: Color, energy: float, rng_m: float) -> void:
	if lights >= 56:
		return
	lights += 1
	var l := OmniLight3D.new()
	l.position = pos
	l.light_color = color
	l.light_energy = energy * 0.45
	l.omni_range = rng_m
	l.omni_attenuation = 1.2
	l.shadow_enabled = false
	l.distance_fade_enabled = true
	l.distance_fade_begin = 60.0
	l.distance_fade_length = 20.0
	root.add_child(l)


func _glass_panel(pos: Vector3, yaw: float, size: Vector3) -> void:
	var b := Breakable.new()
	b.position = pos + Vector3(0, size.y / 2.0, 0)
	b.rotation.y = yaw
	b.setup("glass", size, 20.0, Color(0.75, 0.94, 1.0))
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.material_override = _mat("clear_glass")
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	b.add_child(mi)
	root.add_child(b)


func _planter(pos: Vector3) -> void:
	_box("trim", pos + Vector3(-2.0, 0, -0.8), pos + Vector3(2.0, 0.9, 0.8), Color(0.75, 0.75, 0.75))
	_box("soil", pos + Vector3(-1.85, 0.9, -0.65), pos + Vector3(1.85, 0.92, 0.65))
	_box("neon_cyan", pos + Vector3(-2.02, 0.14, 0.8), pos + Vector3(2.02, 0.2, 0.83))
	_box("neon_cyan", pos + Vector3(-2.02, 0.14, -0.83), pos + Vector3(2.02, 0.2, -0.8))
	_glass_panel(pos + Vector3(0, 0.92, 0), 0.0, Vector3(3.6, 0.75, 0.04))
	for k in 3:                                       # dead shrubs
		var c := pos + Vector3(-1.2 + 1.2 * k, 0.92, rng.randf_range(-0.3, 0.3))
		_tube("dark", c, c + Vector3(rng.randf_range(-0.3, 0.3), rng.randf_range(0.6, 1.1), rng.randf_range(-0.3, 0.3)), 0.03)
	_solid(pos, Vector3(4.0, 0.9, 1.6), 0.0)


func _kiosk(pos: Vector3, facing: Vector3, text: String, col_name: String) -> void:
	var yaw := atan2(facing.x, facing.z)
	var basis := Basis(Vector3.UP, yaw)
	_obox("corrugated", pos, basis, Vector3(3.0, 2.6, 2.4), Color(0.55, 0.58, 0.6))
	_obox("trim", pos + Vector3(0, 2.6, 0), basis, Vector3(3.3, 0.14, 2.8), Color.WHITE)
	_glass_panel(pos + basis * Vector3(0, 1.0, 1.2), yaw, Vector3(2.4, 1.1, 0.04))
	_obox("dark", pos + basis * Vector3(0, 0.95, 1.45), basis, Vector3(2.6, 0.06, 0.5), Color.WHITE)
	_sign(pos + basis * Vector3(0, 2.25, 1.24), facing, text, col_name, 2.4)
	_solid(pos, Vector3(3.0, 2.75, 2.4), yaw)


func _monument() -> void:
	# The Elder Mind: a black obelisk on a plinth, neon edges, a slowly turning ring of light.
	_box("trim", Vector3(-3.5, 0, -3.5), Vector3(3.5, 0.5, 3.5), Color(0.7, 0.7, 0.72))
	_box("trim", Vector3(-2.8, 0.5, -2.8), Vector3(2.8, 1.05, 2.8), Color(0.6, 0.6, 0.62))
	_box("obsidian", Vector3(-0.8, 1.05, -0.8), Vector3(0.8, 11.0, 0.8))
	for c in [Vector2(-0.8, -0.8), Vector2(0.8, -0.8), Vector2(-0.8, 0.8), Vector2(0.8, 0.8)]:
		_box("neon_cyan", Vector3(c.x - 0.05, 1.05, c.y - 0.05), Vector3(c.x + 0.05, 11.0, c.y + 0.05))
	_box("neon_pink", Vector3(-3.52, 0.42, -3.52), Vector3(3.52, 0.48, 3.52))
	for n in [Vector3(0, 0, 1), Vector3(0, 0, -1), Vector3(1, 0, 0), Vector3(-1, 0, 0)]:
		var l := _label("ELDER MIND", NEON["cyan"], 0.012, 48)
		l.position = n * 2.84 + Vector3(0, 0.78, 0)
		l.rotation.y = atan2(n.x, n.z)
	var ring := MeshInstance3D.new()
	var torus := TorusMesh.new()
	torus.inner_radius = 2.3
	torus.outer_radius = 2.45
	torus.rings = 48
	ring.mesh = torus
	ring.material_override = _holo_material()
	ring.position = Vector3(0, 8.5, 0)
	ring.rotation.x = 0.25
	ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(ring)
	_light(Vector3(0, 6.0, 0), NEON["cyan"], 2.5, 16.0)
	_solid(Vector3.ZERO, Vector3(7.0, 0.5, 7.0), 0.0, false)
	_solid(Vector3(0, 0.5, 0), Vector3(5.6, 0.55, 5.6), 0.0)
	_solid(Vector3(0, 1.05, 0), Vector3(1.6, 10.0, 1.6), 0.0, false)


func _sign(pos: Vector3, n: Vector3, text: String, col_name: String, width: float) -> void:
	var col: Color = NEON[col_name]
	var side := n.cross(Vector3.UP).normalized()
	var w := clampf(width, 1.2, 3.2)
	var a := pos - side * (w / 2.0) - Vector3(0, 0.32, 0)
	var b := pos + side * (w / 2.0) + Vector3(0, 0.32, 0) - n * 0.14
	_box("dark", Vector3(minf(a.x, b.x), a.y, minf(a.z, b.z)), Vector3(maxf(a.x, b.x), b.y, maxf(a.z, b.z)))
	var l := _label(text, col, 0.011 * minf(1.0, (w - 0.3) / (text.length() * 0.6)), 64)
	l.position = pos + n * 0.02
	l.rotation.y = atan2(n.x, n.z)
	if _signs_left > 0:
		_signs_left -= 1
		_light(pos + n * 0.9, col, 1.4, 6.0)


func _blade(pos: Vector3, n: Vector3, text: String, col_name: String) -> void:
	# a tall sign standing out from a corner, lettered top to bottom, readable from both sides
	var col: Color = NEON[col_name]
	var hh := 0.66 * text.length() + 0.5
	var out := pos + n * 0.95
	var side := n.cross(Vector3.UP).normalized()
	var a := out - n * 0.75 - side * 0.09 - Vector3(0, hh / 2.0, 0)
	var b := out + n * 0.75 + side * 0.09 + Vector3(0, hh / 2.0, 0)
	_box("dark", Vector3(minf(a.x, b.x), a.y, minf(a.z, b.z)), Vector3(maxf(a.x, b.x), b.y, maxf(a.z, b.z)))
	var key := "neon_" + col_name
	var e1 := out - n * 0.78 - side * 0.1 - Vector3(0, hh / 2.0, 0)
	var e2 := out + n * 0.78 + side * 0.1 + Vector3(0, hh / 2.0, 0)
	_box(key, Vector3(minf(e1.x, e2.x), e2.y - 0.05, minf(e1.z, e2.z)), Vector3(maxf(e1.x, e2.x), e2.y, maxf(e1.z, e2.z)))
	_box(key, Vector3(minf(e1.x, e2.x), e1.y, minf(e1.z, e2.z)), Vector3(maxf(e1.x, e2.x), e1.y + 0.05, maxf(e1.z, e2.z)))
	for face in [side, -side]:
		var l := _label("\n".join(text.split("")), col, 0.0105, 60)
		l.position = out + face * 0.1
		l.rotation.y = atan2(face.x, face.z)
		l.line_spacing = -18
	_light(out, col, 1.6, 8.0)
	_tube("dark", pos + Vector3(0, hh / 2.0 - 0.2, 0), out + Vector3(0, hh / 2.0 - 0.2, 0), 0.03)


func _billboard(base: Vector3, n: Vector3, text: String, col_name: String) -> void:
	var col: Color = NEON[col_name]
	var side := n.cross(Vector3.UP).normalized()
	var w := 9.0
	var c := base + Vector3(0, 3.4, 0) + n * 0.4
	for k in [-1.0, 1.0]:                             # legs
		var p: Vector3 = base + side * (w * 0.35 * k) + n * 0.6
		_box("dark", p - Vector3(0.08, 0, 0.08), p + Vector3(0.08, 2.0, 0.08))
	var a := c - side * (w / 2.0) - Vector3(0, 1.5, 0)
	var b := c + side * (w / 2.0) + Vector3(0, 1.5, 0) - n * 0.2
	_box("dark", Vector3(minf(a.x, b.x), a.y, minf(a.z, b.z)), Vector3(maxf(a.x, b.x), b.y, maxf(a.z, b.z)))
	var key := "neon_" + col_name
	var f1 := c - side * (w / 2.0 + 0.05) + Vector3(0, 1.5, 0)
	var f2 := c + side * (w / 2.0 + 0.05) + Vector3(0, 1.58, 0) + n * 0.05
	_box(key, Vector3(minf(f1.x, f2.x), f1.y, minf(f1.z, f2.z)), Vector3(maxf(f1.x, f2.x), f2.y, maxf(f1.z, f2.z)))
	var g1 := c - side * (w / 2.0 + 0.05) - Vector3(0, 1.58, 0)
	var g2 := c + side * (w / 2.0 + 0.05) - Vector3(0, 1.5, 0) + n * 0.05
	_box(key, Vector3(minf(g1.x, g2.x), g1.y, minf(g1.z, g2.z)), Vector3(maxf(g1.x, g2.x), g2.y, maxf(g1.z, g2.z)))
	var l := _label(text, col, 0.04 * minf(1.0, 14.0 / maxf(8.0, text.length())), 64)
	l.position = c + n * 0.03
	l.rotation.y = atan2(n.x, n.z)
	_light(c + n * 2.5, col, 2.0, 14.0)


func _label(text: String, col: Color, pixel: float, size: int) -> Label3D:
	var l := Label3D.new()
	l.text = text
	l.pixel_size = pixel
	l.font_size = size
	if ResourceLoader.exists(FONT):
		l.font = load(FONT)
	l.modulate = Color(col.r * 2.6, col.g * 2.6, col.b * 2.6)   # brighter than white: it glows
	l.outline_size = 10
	l.outline_modulate = Color(col.r, col.g, col.b, 0.55)
	l.double_sided = false
	l.shaded = false
	l.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(l)
	return l


func _cable(a: Vector3, b: Vector3, sag: float) -> void:
	var prev := a
	for k in range(1, 11):
		var t := k / 10.0
		var p := a.lerp(b, t) - Vector3(0, sag * 4.0 * t * (1.0 - t), 0)
		_tube("dark", prev, p, 0.022)
		prev = p


# ============================================================ skyline
func _skyline() -> void:
	# Towers around the map (no collision): procedural lit windows, beacons, a few big screens.
	var mat := _tower_material()
	var step := 21.0
	var gx := -168.0
	while gx <= 168.0:
		var gz := -168.0
		while gz <= 168.0:
			var x := gx + rng.randf_range(-5, 5)
			var z := gz + rng.randf_range(-5, 5)
			var d := Vector2(x, z).length()
			if (absf(x) < 62 and absf(z) < 70) or d > 175.0 or rng.randf() < 0.18:
				gz += step
				continue
			var w := rng.randf_range(10, 17)
			var dd := rng.randf_range(10, 17)
			var h := rng.randf_range(28, 55) + d * rng.randf_range(0.1, 0.45)
			var mi := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(w, h, dd)
			mi.mesh = bm
			mi.material_override = mat
			mi.position = Vector3(x, h / 2.0, z)
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.get_parent().add_child(mi)            # scenery: outside the navigation region
			if h > 70.0:
				var beacon := MeshInstance3D.new()
				var sm := SphereMesh.new()
				sm.radius = 0.6
				sm.height = 1.2
				beacon.mesh = sm
				beacon.material_override = _mat("neon_red")
				beacon.position = Vector3(x, h + 0.6, z)
				beacon.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				root.get_parent().add_child(beacon)
			gz += step
		gx += step


# ======================================================== mesh making
func _st(key: String) -> SurfaceTool:
	if not _parts.has(key):
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		_parts[key] = st
	return _parts[key]


func _flush(name: String, shadows: bool) -> MeshInstance3D:
	if _parts.is_empty():
		return null
	var mesh := ArrayMesh.new()
	for key in _parts:
		var st: SurfaceTool = _parts[key]
		st.index()
		st.generate_tangents()
		st.commit(mesh)
		mesh.surface_set_material(mesh.get_surface_count() - 1, _mat(key))
	_parts.clear()
	var mi := MeshInstance3D.new()
	mi.name = name
	mi.mesh = mesh
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(mi)
	return mi


func _uv(key: String, p: Vector3, n: Vector3) -> Vector2:
	var tile: float = SURF[key][1] if SURF.has(key) else 2.0
	var q: Vector2
	if absf(n.y) > 0.5:
		q = Vector2(p.x, p.z)
	elif absf(n.x) > 0.5:
		q = Vector2(p.z, -p.y)
	else:
		q = Vector2(p.x, -p.y)
	return q / tile + _uv_off


func _pq(key: String, a: Vector3, b: Vector3, c: Vector3, d: Vector3, n: Vector3, col: Color) -> void:
	_lq(key, a, b, c, d, n, col, [_uv(key, a, n), _uv(key, b, n), _uv(key, c, n), _uv(key, d, n)])


func _lq(key: String, a: Vector3, b: Vector3, c: Vector3, d: Vector3, n: Vector3, col: Color, uvs: Array) -> void:
	# One quad (two triangles), turned so its front (Godot: clockwise) faces n.
	var st := _st(key)
	var vs := [a, b, c, a, c, d]
	var us := [uvs[0], uvs[1], uvs[2], uvs[0], uvs[2], uvs[3]]
	if (b - a).cross(c - a).dot(n) > 0.0:
		vs = [a, c, b, a, d, c]
		us = [uvs[0], uvs[2], uvs[1], uvs[0], uvs[3], uvs[2]]
	for i in 6:
		st.set_color(col)
		st.set_normal(n)
		st.set_uv(us[i])
		st.add_vertex(vs[i])


func _box(key: String, mn: Vector3, mx: Vector3, col := Color.WHITE) -> void:
	_box_sides(key, mn, mx, col)
	_pq(key, Vector3(mn.x, mx.y, mn.z), Vector3(mx.x, mx.y, mn.z), Vector3(mx.x, mx.y, mx.z), Vector3(mn.x, mx.y, mx.z), Vector3.UP, col)


func _box_sides(key: String, mn: Vector3, mx: Vector3, col: Color) -> void:
	_pq(key, Vector3(mn.x, mn.y, mn.z), Vector3(mx.x, mn.y, mn.z), Vector3(mx.x, mx.y, mn.z), Vector3(mn.x, mx.y, mn.z), Vector3(0, 0, -1), col)
	_pq(key, Vector3(mn.x, mn.y, mx.z), Vector3(mx.x, mn.y, mx.z), Vector3(mx.x, mx.y, mx.z), Vector3(mn.x, mx.y, mx.z), Vector3(0, 0, 1), col)
	_pq(key, Vector3(mn.x, mn.y, mn.z), Vector3(mn.x, mn.y, mx.z), Vector3(mn.x, mx.y, mx.z), Vector3(mn.x, mx.y, mn.z), Vector3(-1, 0, 0), col)
	_pq(key, Vector3(mx.x, mn.y, mn.z), Vector3(mx.x, mn.y, mx.z), Vector3(mx.x, mx.y, mx.z), Vector3(mx.x, mx.y, mn.z), Vector3(1, 0, 0), col)


func _obox(key: String, base: Vector3, basis: Basis, size: Vector3, col: Color) -> void:
	# A rotated box standing on base (centre of its bottom face). UVs follow the box, not the world.
	var hx := size.x / 2.0
	var hz := size.z / 2.0
	var tile: float = SURF[key][1] if SURF.has(key) else 2.0
	var c := [Vector3(-hx, 0, -hz), Vector3(hx, 0, -hz), Vector3(hx, 0, hz), Vector3(-hx, 0, hz)]
	var faces := [[0, 1, Vector3(0, 0, -1), size.x], [1, 2, Vector3(1, 0, 0), size.z], [2, 3, Vector3(0, 0, 1), size.x],
			[3, 0, Vector3(-1, 0, 0), size.z]]
	for f in faces:
		var p0: Vector3 = c[f[0]]
		var p1: Vector3 = c[f[1]]
		var w: float = f[3] / tile
		var hh := size.y / tile
		_lq(key, base + basis * p0, base + basis * p1, base + basis * (p1 + Vector3(0, size.y, 0)),
				base + basis * (p0 + Vector3(0, size.y, 0)), basis * f[2], col,
				[Vector2(0, hh), Vector2(w, hh), Vector2(w, 0), Vector2(0, 0)])
	var top := [base + basis * (c[0] + Vector3(0, size.y, 0)), base + basis * (c[1] + Vector3(0, size.y, 0)),
			base + basis * (c[2] + Vector3(0, size.y, 0)), base + basis * (c[3] + Vector3(0, size.y, 0))]
	_lq(key, top[0], top[1], top[2], top[3], Vector3.UP, col,
			[Vector2(0, 0), Vector2(size.x / tile, 0), Vector2(size.x / tile, size.z / tile), Vector2(0, size.z / tile)])


func _prism(key: String, base: Vector3, yaw: float, prof: PackedVector2Array, length: float, col: Color) -> void:
	# A profile (x across, y up; convex, in order) pushed along the local z axis.
	var basis := Basis(Vector3.UP, yaw)
	var hz := length / 2.0
	var tile: float = SURF[key][1] if SURF.has(key) else 2.0
	var run := 0.0
	for i in prof.size():
		var p0 := prof[i]
		var p1 := prof[(i + 1) % prof.size()]
		var e := p1 - p0
		var nrm2 := Vector2(e.y, -e.x).normalized()
		var centre := Vector2.ZERO
		for q in prof:
			centre += q
		centre /= prof.size()
		if nrm2.dot((p0 + p1) / 2.0 - centre) < 0.0:
			nrm2 = -nrm2
		var n := basis * Vector3(nrm2.x, nrm2.y, 0)
		var seg := e.length()
		_lq(key, base + basis * Vector3(p0.x, p0.y, -hz), base + basis * Vector3(p1.x, p1.y, -hz),
				base + basis * Vector3(p1.x, p1.y, hz), base + basis * Vector3(p0.x, p0.y, hz), n, col,
				[Vector2(run / tile, 0), Vector2((run + seg) / tile, 0), Vector2((run + seg) / tile, length / tile),
				Vector2(run / tile, length / tile)])
		run += seg
	for zs in [-hz, hz]:                              # the ends (a fan)
		var n := basis * Vector3(0, 0, signf(zs))
		for i in range(1, prof.size() - 1):
			var a := base + basis * Vector3(prof[0].x, prof[0].y, zs)
			var b := base + basis * Vector3(prof[i].x, prof[i].y, zs)
			var c := base + basis * Vector3(prof[i + 1].x, prof[i + 1].y, zs)
			_lq(key, a, b, c, c, n, col, [Vector2(prof[0].x, -prof[0].y) / tile, Vector2(prof[i].x, -prof[i].y) / tile,
					Vector2(prof[i + 1].x, -prof[i + 1].y) / tile, Vector2(prof[i + 1].x, -prof[i + 1].y) / tile])


func _cyl(key: String, base: Vector3, height: float, radius: float, sides: int, col := Color.WHITE) -> void:
	var tile: float = SURF[key][1] if SURF.has(key) else 2.0
	for i in sides:
		var a0 := TAU * i / sides
		var a1 := TAU * (i + 1) / sides
		var p0 := base + Vector3(cos(a0), 0, sin(a0)) * radius
		var p1 := base + Vector3(cos(a1), 0, sin(a1)) * radius
		var n := Vector3(cos((a0 + a1) / 2.0), 0, sin((a0 + a1) / 2.0))
		var u0 := radius * a0 / tile
		var u1 := radius * a1 / tile
		_lq(key, p0, p1, p1 + Vector3(0, height, 0), p0 + Vector3(0, height, 0), n, col,
				[Vector2(u0, height / tile), Vector2(u1, height / tile), Vector2(u1, 0), Vector2(u0, 0)])
		var t := base + Vector3(0, height, 0)
		_lq(key, t, p0 + Vector3(0, height, 0), p1 + Vector3(0, height, 0), t, Vector3.UP, col,
				[Vector2.ZERO, Vector2(0.1, 0), Vector2(0.1, 0.1), Vector2.ZERO])


func _tube(key: String, a: Vector3, b: Vector3, r: float) -> void:
	# A thin square tube from a to b (cables, arms, branches).
	var d := (b - a).normalized()
	var s1 := d.cross(Vector3.UP if absf(d.y) < 0.9 else Vector3.RIGHT).normalized() * r
	var s2 := d.cross(s1).normalized() * r
	var corners := [s1 + s2, s1 - s2, -s1 - s2, -s1 + s2]
	for i in 4:
		var c0: Vector3 = corners[i]
		var c1: Vector3 = corners[(i + 1) % 4]
		var n := (c0 + c1).normalized()
		_lq(key, a + c0, a + c1, b + c1, b + c0, n, Color.WHITE, [Vector2.ZERO, Vector2(0.1, 0), Vector2(0.1, 1), Vector2(0, 1)])


# ========================================================== materials
func _mat(key: String) -> Material:
	if _mats.has(key):
		return _mats[key]
	var m: Material
	if SURF.has(key):
		var name: String = SURF[key][0]
		var diff := TEX % [name, name, "diff"]
		var om := ORMMaterial3D.new()
		om.vertex_color_use_as_albedo = true
		om.vertex_color_is_srgb = true
		om.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		if ResourceLoader.exists(diff):
			om.albedo_texture = load(diff)
			var nor := TEX % [name, name, "nor_gl"]
			if ResourceLoader.exists(nor):
				om.normal_enabled = true
				om.normal_texture = load(nor)
				om.normal_scale = 1.0
			var arm := TEX % [name, name, "arm"]
			if key in LOW_METAL:
				var sm := StandardMaterial3D.new()
				sm.vertex_color_use_as_albedo = true
				sm.vertex_color_is_srgb = true
				sm.texture_filter = om.texture_filter
				sm.albedo_texture = om.albedo_texture
				sm.normal_enabled = om.normal_enabled
				sm.normal_texture = om.normal_texture
				sm.metallic = 0.65
				sm.roughness = 0.32
				_mats[key] = sm
				return sm
			if ResourceLoader.exists(arm):
				om.orm_texture = load(arm)
			if key in ["road", "alley"]:
				om.roughness = 0.55                         # lets SSR catch crisp street reflections
		else:
			om.albedo_color = SURF[key][2]
		m = om
	elif key == "clear_glass":
		var sm := StandardMaterial3D.new()
		sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		sm.albedo_color = Color(0.75, 0.9, 1.0, 0.3)
		sm.metallic = 0.65
		sm.roughness = 0.06
		m = sm
	elif key == "glass" or key == "shopglass" or key == "shopglass_box":
		var sm := ShaderMaterial.new()
		sm.shader = _glass_shader()
		sm.set_shader_parameter("strength", 0.7 if key == "glass" else (0.55 if key == "shopglass" else 0.8))
		sm.set_shader_parameter("framed", key != "shopglass_box")
		sm.set_shader_parameter("shop", key == "shopglass")
		m = sm
	elif key.begins_with("neon_"):
		var col: Color = NEON.get(key.substr(5), Color(1, 0.12, 0.1) if key == "neon_red" else Color(0.9, 0.95, 1.0))
		var sm := StandardMaterial3D.new()
		sm.albedo_color = col * 0.3
		sm.emission_enabled = true
		sm.emission = col
		sm.emission_energy_multiplier = 3.2
		m = sm
	elif key == "paint":
		var sm := StandardMaterial3D.new()
		sm.vertex_color_use_as_albedo = true
		sm.vertex_color_is_srgb = true
		sm.roughness = 0.75
		m = sm
	elif key == "painted_steel":                      # dumpster bodies: coloured paint over ribbed steel
		var sm := StandardMaterial3D.new()
		sm.vertex_color_use_as_albedo = true
		sm.vertex_color_is_srgb = true
		sm.metallic = 0.15
		sm.roughness = 0.6
		sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		var nor := TEX % ["painted_metal_shutter", "painted_metal_shutter", "nor_gl"]
		if ResourceLoader.exists(nor):
			sm.normal_enabled = true
			sm.normal_texture = load(nor)
		m = sm
	elif key == "obsidian":
		var sm := StandardMaterial3D.new()
		sm.albedo_color = Color(0.02, 0.022, 0.03)
		sm.metallic = 0.7
		sm.roughness = 0.12
		m = sm
	elif key == "soil":
		var sm := StandardMaterial3D.new()
		sm.albedo_color = Color(0.12, 0.1, 0.08)
		sm.roughness = 1.0
		m = sm
	else:                                             # "dark": painted steel
		var sm := StandardMaterial3D.new()
		sm.albedo_color = Color(0.06, 0.065, 0.075)
		sm.metallic = 0.6
		sm.roughness = 0.45
		m = sm
	_mats[key] = m
	return m


static var _glass: Shader


static func _glass_shader() -> Shader:
	if _glass != null:
		return _glass
	_glass = Shader.new()
	_glass.code = """
shader_type spatial;
// Window glass: dark and glossy; COLOR.a > 0 is a lit room behind it (COLOR.rgb its light).
uniform float strength = 2.0;
uniform bool framed = true;
uniform bool shop = false;
void fragment() {
	vec2 uv = UV;
	float edge = framed ? smoothstep(0.0, 0.05, uv.x) * smoothstep(1.0, 0.95, uv.x) * smoothstep(0.0, 0.07, uv.y) * smoothstep(1.0, 0.93, uv.y) : 1.0;
	float room = mix(1.0, 0.45, uv.y);                       // the ceiling light is at the top (v = 0)
	float blinds = framed ? (0.82 + 0.18 * step(0.45, fract(uv.y * 16.0))) : 1.0;
	float inside = 1.0;
	if (shop) {
		// shelving silhouettes in the lower part of the window and a darker counter strip
		blinds = 1.0;
		float units = step(0.12, fract(uv.x * 4.0 + 0.5)) * step(0.35, uv.y);
		float shelves = 0.55 + 0.45 * step(0.25, fract(uv.y * 7.0));
		inside = mix(1.0, 0.35 * shelves, units) * mix(1.0, 0.25, step(0.86, uv.y));
		inside *= 0.7 + 0.3 * smoothstep(0.0, 0.3, abs(uv.x - 0.5));   // a softer centre so the pane is not a flat sheet of light
	}
	ALBEDO = vec3(0.05, 0.07, 0.09);
	METALLIC = 0.78;
	ROUGHNESS = 0.06;
	SPECULAR = 1.0;
	EMISSION = COLOR.rgb * COLOR.a * strength * edge * room * blinds * inside;
}
"""
	return _glass


func _holo_material() -> ShaderMaterial:
	var m := ShaderMaterial.new()
	var s := Shader.new()
	s.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
uniform vec4 tint : source_color = vec4(0.0, 0.9, 1.0, 1.0);
void vertex() {
	float a = TIME * 0.35;
	VERTEX.xz = mat2(vec2(cos(a), -sin(a)), vec2(sin(a), cos(a))) * VERTEX.xz;
}
void fragment() {
	float dash = step(0.35, fract(UV.x * 24.0));
	ALBEDO = tint.rgb * (1.2 + 1.6 * dash);
}
"""
	m.shader = s
	return m


func _tower_material() -> ShaderMaterial:
	var m := ShaderMaterial.new()
	var s := Shader.new()
	s.code = """
shader_type spatial;
// Far towers: a dark facade with a grid of windows, some lit (warm, a few cyan or pink).
varying vec3 wpos;
varying vec3 wnrm;
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}
void fragment() {
	if (abs(wnrm.y) > 0.5) {
		ALBEDO = vec3(0.04, 0.042, 0.05);
		ROUGHNESS = 0.9;
	} else {
		vec2 p = abs(wnrm.x) > 0.5 ? wpos.zy : wpos.xy;
		vec2 cs = vec2(2.6, 3.4);
		vec2 cell = floor(p / cs);
		vec2 f = fract(p / cs);
		float win = step(0.18, f.x) * step(f.x, 0.82) * step(0.22, f.y) * step(f.y, 0.78);
		float h = hash(cell + floor(wpos.xz * 0.05));
		float band = step(0.5, hash(vec2(cell.y, floor(wpos.x * 0.07 + wpos.z * 0.05))));
		float lit = step(0.7, h) * band + step(0.93, h);
		vec3 c = mix(vec3(1.0, 0.72, 0.42), vec3(0.3, 0.85, 1.0), step(0.95, h));
		c = mix(c, vec3(1.0, 0.25, 0.6), step(0.985, h));
		ALBEDO = mix(vec3(0.05, 0.055, 0.07), vec3(0.015, 0.02, 0.03), win);
		ROUGHNESS = mix(0.85, 0.15, win);
		METALLIC = 0.3 * win;
		EMISSION = c * lit * win * 1.8;
	}
}
"""
	m.shader = s
	return m
