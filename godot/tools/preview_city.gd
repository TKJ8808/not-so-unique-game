# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5015ceef0129d75f4121
extends SceneTree
## Builds the city map and renders it from a few places (overview, avenue, plaza, alley, back street,
## yard), with a soldier for scale. Prints build time, triangles, lights and spawn spots.
##   godot --path godot --resolution 1600x900 --script res://tools/preview_city.gd -- OUT_DIR [seed] [only]

const World := preload("res://scripts/world.gd")

const VIEWS := {
	"overview": [Vector3(55, 60, 70), Vector3(0, 0, 0)],
	"avenue": [Vector3(1.5, 1.7, -41), Vector3(0, 2.5, -10)],
	"plaza": [Vector3(-14, 1.7, 13), Vector3(4, 3.0, -4)],
	"alley": [Vector3(-21, 1.7, -42), Vector3(-21, 2.2, -22)],
	"backstreet": [Vector3(37.5, 1.7, 45), Vector3(37.5, 2.5, 10)],
	"yard": [Vector3(15, 1.7, -17.5), Vector3(23, 1.5, -27)],
	"street_b": [Vector3(-34, 1.7, 17), Vector3(0, 2.5, 17)],
	"monument": [Vector3(0, 1.7, -19), Vector3(0, 5.0, 0)],
}


func _init() -> void:
	_run.call_deferred()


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
	world.build(seed_value, "city")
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
		if not (mi.mesh is ArrayMesh):
			continue
		meshes += 1
		for s in mi.mesh.get_surface_count():
			tris += mi.mesh.surface_get_array_index_len(s) / 3 if mi.mesh.surface_get_array_index_len(s) > 0 else mi.mesh.surface_get_array_len(s) / 3
	var lights := world.find_children("*", "OmniLight3D", true, false).size()
	print("CITY build_ms=%d meshes=%d tris=%d lights=%d spawn_spots=%d cover=%d rejects=%s" % [t_build, meshes, tris,
			lights, world.spawn_spots.size(), world.cover_points.size(), JSON.stringify(world.spot_rejects)])
	var v = load("res://scripts/character_visual.gd").new()
	root3d.add_child(v)
	v.setup("soldier", Color(0.15, 0.75, 1.0))
	var cam := Camera3D.new()
	cam.fov = 70
	root3d.add_child(cam)
	cam.current = true
	for name in VIEWS:
		if only != "" and name != only:
			continue
		var from: Vector3 = VIEWS[name][0]
		var at: Vector3 = VIEWS[name][1]
		cam.look_at_from_position(from, at)
		var fwd := (at - from) * Vector3(1, 0, 1)
		v.position = from + fwd.normalized() * 4.0 + Vector3(0.8, -1.7, 0)
		v.rotation.y = atan2(-fwd.x, -fwd.z)
		for _i in 12:
			await process_frame
		root.get_texture().get_image().save_png(out.path_join("city_%s.png" % name))
	print("PREVIEW_SAVED")
	quit()
