# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5a5fb9f53d9670cea159
extends SceneTree
## Maps the city: for a grid of points, casts a ray down from the sky and records what it hits first.
## Saves a top-down picture (street = grey, roof/overhang = red, the plain outside the street pack =
## green, nothing = black, navmesh = blue tint, spawn spots = yellow) and prints the counts.
##   godot --path godot --script res://tools/city_probe.gd -- OUT.png [seed]

const World := preload("res://scripts/world.gd")


func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	await process_frame
	var args := OS.get_cmdline_user_args()
	var out: String = args[0] if args.size() > 0 else "user://city_probe.png"
	var seed_value := int(args[1]) if args.size() > 1 else 7
	var root3d := Node3D.new()
	root.add_child(root3d)
	var world = World.new()
	root3d.add_child(world)
	world.build(seed_value, "city")
	for _i in 240:                                   # as arena.gd: the navigation map is live after one sync
		await physics_frame
		if NavigationServer3D.map_get_iteration_id(world.get_world_3d().navigation_map) > 0:
			break
	for _i in 3:
		await physics_frame
	await world.after_navigation()
	for _i in 4:
		await physics_frame
	var space := world.get_world_3d().direct_space_state
	var nav := world.get_world_3d().navigation_map
	var hx: float = world.city_half.x + 6.0
	var hz: float = world.city_half.y + 6.0
	var step := 1.0
	var w := int(hx * 2 / step)
	var h := int(hz * 2 / step)
	var img := Image.create(w, h, false, Image.FORMAT_RGB8)
	var counts := {}
	for j in h:
		for i in w:
			var x := -hx + (i + 0.5) * step
			var z := -hz + (j + 0.5) * step
			var q := PhysicsRayQueryParameters3D.create(Vector3(x, 60, z), Vector3(x, -3, z), 1)
			var hit := space.intersect_ray(q)
			var kind := "none"
			var c := Color.BLACK
			if not hit.is_empty():
				var y: float = hit["position"].y
				var col = hit["collider"]
				var backup: bool = col != null and col.has_meta("backup_ground")
				if y > 0.6:
					kind = "roof"
					c = Color(0.7, 0.15, 0.15)
				elif backup:
					kind = "plain"
					c = Color(0.15, 0.45, 0.15)
				else:
					kind = "street"
					c = Color(0.55, 0.55, 0.55)
			var p := NavigationServer3D.map_get_closest_point(nav, Vector3(x, 0, z))
			if Vector2(p.x - x, p.z - z).length() < 0.4 and absf(p.y) < 0.6:
				c = c.lerp(Color(0.2, 0.4, 1.0), 0.35)
				counts["nav_" + kind] = int(counts.get("nav_" + kind, 0)) + 1
			counts[kind] = int(counts.get(kind, 0)) + 1
			img.set_pixel(i, j, c)
	if "spawn_spots" in world:
		for s in world.spawn_spots:
			var i := int((s.x + hx) / step)
			var j := int((s.z + hz) / step)
			if i >= 0 and j >= 0 and i < w and j < h:
				img.set_pixel(i, j, Color(1.0, 0.9, 0.1))
		counts["spawn_spots"] = world.spawn_spots.size()
	img.resize(w * 6, h * 6, Image.INTERPOLATE_NEAREST)
	img.save_png(out)
	print("CITY_PROBE half=%s counts=%s rejected=%s" % [str(world.city_half), JSON.stringify(counts),
			JSON.stringify(world.spot_rejects)])
	quit()
