# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-1b056d360190dadcd978
extends SceneTree
## Renders the soldier and an alien side by side, both running, and saves a screenshot.
##   godot --path godot --script res://tools/preview_characters.gd -- out.png


func _init() -> void:
	var scene := Node3D.new()
	root.add_child(scene)
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.55, 0.65, 0.8)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(0.6, 0.6, 0.65)
	env.environment = e
	scene.add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-40, -30, 0)
	scene.add_child(sun)
	var floor_mi := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(20, 20)
	floor_mi.mesh = plane
	scene.add_child(floor_mi)
	var Visual = load("res://scripts/character_visual.gd")
	var specs := [["soldier", "", Color(0.15, 0.75, 1.0), -0.9, "run"], ["alien", "soldier", Color(1.0, 0.35, 0.3), 0.9, "idle"]]
	for s in specs:
		var v = Visual.new()
		scene.add_child(v)
		v.setup(s[0], s[2], s[1])
		v.position = Vector3(s[3], 0, 0)
		v.rotation.y = PI * 0.85               # turned toward the camera
		v.play(s[4])
	var cam := Camera3D.new()
	cam.position = Vector3(0, 1.3, 4.2)
	cam.look_at_from_position(cam.position, Vector3(0, 0.95, 0))
	scene.add_child(cam)
	cam.current = true
	for _i in 40:
		await process_frame
	var out: String = OS.get_cmdline_user_args()[0] if OS.get_cmdline_user_args().size() > 0 else "user://preview.png"
	root.get_texture().get_image().save_png(out)
	print("PREVIEW_SAVED ", out)
	quit()
