# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-dfe9c79a52b02c66fadb
extends SceneTree
## Builds the wilds ("Open hills") map and renders it from a few places, with a soldier for scale.
## Prints build time, triangles, cover points and how much grass was placed.
##   godot --path godot --resolution 1600x900 --script res://tools/preview_wilds.gd -- OUT_DIR [seed] [only]

const World := preload("res://scripts/world.gd")


func _init() -> void:
	_run.call_deferred()


func _eye(world, x: float, z: float, up := 1.7) -> Vector3:
	return Vector3(x, world.height_at(x, z) + up, z)


func _run() -> void:
	await process_frame
	var args := OS.get_cmdline_user_args()
	var out: String = args[0] if args.size() > 0 else "user://"
	var seed_value := int(args[1]) if args.size() > 1 else 7
	var only: String = args[2] if args.size() > 2 else ""
	var root3d := Node3D.new()
	root.add_child(root3d)
	var world = World.new()
	root3d.add_child(world)
	var t0 := Time.get_ticks_msec()
	world.build(seed_value, "wilds")
	var t_build := Time.get_ticks_msec() - t0
	for _i in 240:
		await physics_frame
		if NavigationServer3D.map_get_iteration_id(world.get_world_3d().navigation_map) > 0:
			break
	await world.after_navigation()
	var tris := 0
	var meshes := 0
	for n in world.find_children("*", "MeshInstance3D", true, false):
		var mi: MeshInstance3D = n
		if mi.mesh == null:
			continue
		meshes += 1
	var grass := 0
	for n in world.find_children("*", "MultiMeshInstance3D", true, false):
		grass += (n as MultiMeshInstance3D).multimesh.instance_count
	var nm: NavigationMesh = world.nav_region.navigation_mesh
	print("WILDS build_ms=%d meshes=%d multimesh_instances=%d cover=%d contested=%d trails=%d nav_polys=%d" % [
			t_build, meshes, grass, world.cover_points.size(), world.contested.size(), world.look.trails.size(),
			nm.get_polygon_count()])
	var r0: Vector3 = world.contested[0]
	var r1: Vector3 = world.contested[1]
	var out0 := Vector2(r0.x, r0.z).normalized()
	var views := {
		"overview": [Vector3(60, 55, 75), Vector3(0, 0, 0)],
		"centre": [_eye(world, 0, 0), _eye(world, r0.x, r0.z, 1.0)],
		"ruin": [_eye(world, r0.x - out0.x * 13.0 + out0.y * 4.0, r0.z - out0.y * 13.0 - out0.x * 4.0), _eye(world, r0.x, r0.z, 1.2)],
		"ruin_far": [_eye(world, r1.x * 0.45, r1.z * 0.45, 2.5), _eye(world, r1.x, r1.z, 1.5)],
		"field": [_eye(world, -20, 30), _eye(world, -50, 60, 0.5)],
		"low": [_eye(world, 14, -10, 0.9), _eye(world, 30, -25, 0.8)],
	}
	var v = load("res://scripts/character_visual.gd").new()
	root3d.add_child(v)
	v.setup("soldier", Color(0.15, 0.75, 1.0))
	var cam := Camera3D.new()
	cam.fov = 70
	root3d.add_child(cam)
	cam.current = true
	for name in views:
		if only != "" and name != only:
			continue
		var from: Vector3 = views[name][0]
		var at: Vector3 = views[name][1]
		cam.look_at_from_position(from, at)
		var fwd := (at - from) * Vector3(1, 0, 1)
		var spot := from + fwd.normalized() * 4.5 + Vector3(0.8, 0, 0)
		v.position = Vector3(spot.x, world.height_at(spot.x, spot.z), spot.z)
		v.rotation.y = atan2(-fwd.x, -fwd.z)
		for _i in 14:
			await process_frame
		root.get_texture().get_image().save_png(out.path_join("wilds_%s.png" % name))
	print("PREVIEW_SAVED")
	quit()
