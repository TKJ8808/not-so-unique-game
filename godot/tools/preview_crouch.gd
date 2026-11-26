# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b5fa855b08f40fdbf8da
extends SceneTree
## Renders the crouch: soldier standing, crouched still, crouch-walking, and the alien crouched, seen
## from the side and from the front-quarter, next to a 1.8 m and a 1.1 m post (the standing and
## crouched collision heights).
##   godot --path godot --resolution 1600x700 --script res://tools/preview_crouch.gd -- OUT_DIR

const Visual := preload("res://scripts/character_visual.gd")


func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	var out: String = OS.get_cmdline_user_args()[0] if OS.get_cmdline_user_args().size() > 0 else "user://"
	var scene := Node3D.new()
	root.add_child(scene)
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.5, 0.6, 0.72)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(0.65, 0.65, 0.7)
	env.environment = e
	scene.add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-35, -60, 0)
	sun.shadow_enabled = true
	scene.add_child(sun)
	var floor_mi := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(30, 30)
	floor_mi.mesh = plane
	scene.add_child(floor_mi)
	# [character, anims_from, colour, x, crouching, speed]
	var specs := [["soldier", "", Color(0.15, 0.75, 1.0), -3.0, false, 0.0],
			["soldier", "", Color(0.15, 0.75, 1.0), -1.0, true, 0.0],
			["soldier", "", Color(0.15, 0.75, 1.0), 1.0, true, 3.0],
			["alien", "soldier", Color(1.0, 0.35, 0.3), 3.0, true, 0.0]]
	var bodies := []
	for s in specs:
		var holder := Node3D.new()
		holder.position = Vector3(s[3], 0, 0)
		scene.add_child(holder)
		var v = Visual.new()
		holder.add_child(v)
		v.setup(s[0], s[2], s[1])
		bodies.append([holder, v, s])
	for h in [1.8, 1.1]:
		var post := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.08, h, 0.08)
		post.mesh = bm
		post.position = Vector3(4.6, h / 2.0, 0.0 if h > 1.5 else 0.3)
		scene.add_child(post)
	var cam := Camera3D.new()
	scene.add_child(cam)
	cam.current = true
	for view in [["side", Vector3(0.5, 0.9, 5.2), PI / 2], ["quarter", Vector3(4.5, 1.4, 4.6), PI * 0.8]]:
		for b in bodies:
			b[0].rotation.y = view[2]
		cam.look_at_from_position(view[1], Vector3(0.5, 0.8, 0))
		for _i in 70:
			for b in bodies:
				var s: Array = b[2]
				b[1].animate(1.0 / 60.0, s[5], s[4], false, false, Vector2(0, 1) * s[5])
			await process_frame
		root.get_texture().get_image().save_png(out.path_join("crouch_%s.png" % view[0]))
	print("CROUCH_PREVIEW_SAVED ", out)
	quit()
