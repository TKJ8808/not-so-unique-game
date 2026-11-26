# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a92c891576619e82e626
extends SceneTree
## Renders models in a row (1 m grid on the floor, a 1.8 m post for size), from the front-right.
##   godot --path godot --script res://tools/preview_models.gd -- OUT.png res://a.gltf res://b.gltf ...


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var scene := Node3D.new()
	root.add_child(scene)
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.35, 0.4, 0.5)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(0.7, 0.7, 0.75)
	env.environment = e
	scene.add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-45, -30, 0)
	sun.shadow_enabled = true
	scene.add_child(sun)
	var floor_mi := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(60, 20)
	floor_mi.mesh = pm
	var fm := StandardMaterial3D.new()
	fm.albedo_color = Color(0.25, 0.25, 0.27)
	floor_mi.material_override = fm
	scene.add_child(floor_mi)
	var x := 0.0
	for i in range(1, args.size()):
		var m: Node3D = (load(args[i]) as PackedScene).instantiate()
		scene.add_child(m)
		var aabb := AABB()
		for n in m.find_children("*", "MeshInstance3D", true, false):
			var mi: MeshInstance3D = n
			var b: AABB = mi.global_transform * mi.mesh.get_aabb()
			aabb = b if aabb.size == Vector3.ZERO else aabb.merge(b)
		m.position = Vector3(x - aabb.position.x, -aabb.position.y, -aabb.get_center().z)
		print("MODEL %s aabb pos %s size %s" % [args[i].get_file(), str(aabb.position.snapped(Vector3.ONE * 0.01)), str(aabb.size.snapped(Vector3.ONE * 0.01))])
		x += aabb.size.x + 0.8
	var post := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(0.1, 1.8, 0.1)
	post.mesh = bm
	post.position = Vector3(-0.5, 0.9, 0)
	scene.add_child(post)
	var cam := Camera3D.new()
	cam.fov = 50
	scene.add_child(cam)
	cam.current = true
	cam.look_at_from_position(Vector3(x * 0.5 + 2, 3.5, maxf(6.0, x * 0.75)), Vector3(x * 0.5, 0.8, 0))
	for _i in 30:
		await process_frame
	root.get_texture().get_image().save_png(args[0])
	quit()
