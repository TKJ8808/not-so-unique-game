# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5ddb9f4fbc23b8f1fe40
extends SceneTree
## Renders the city street model (assets/props/city_street) at a scale, with a soldier for size,
## from above at an angle and from street level.
##   godot --path godot --script res://tools/preview_street.gd -- out_prefix [scale]


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var prefix: String = args[0] if args.size() > 0 else "user://street"
	var s := float(args[1]) if args.size() > 1 else 4.0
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
	sun.rotation_degrees = Vector3(-50, -35, 0)
	sun.shadow_enabled = true
	scene.add_child(sun)
	var street: Node3D = (load("res://assets/props/city_street/source/street.fbx") as PackedScene).instantiate()
	street.scale = Vector3.ONE * s
	scene.add_child(street)
	var Visual = load("res://scripts/character_visual.gd")
	var v = Visual.new()
	scene.add_child(v)
	v.setup("soldier", Color(0.15, 0.75, 1.0))
	v.position = Vector3(-2.0 * s, 0, 0)
	var cam := Camera3D.new()
	cam.fov = 60
	scene.add_child(cam)
	cam.current = true
	cam.look_at_from_position(Vector3(25, 45, 45) * s / 4.0, Vector3(-2, 0, -5) * s / 4.0)
	for _i in 40:
		await process_frame
	root.get_texture().get_image().save_png(prefix + "_top.png")
	cam.look_at_from_position(v.position + Vector3(4, 2.2, 6), v.position + Vector3(0, 1.5, -8))
	for _i in 10:
		await process_frame
	root.get_texture().get_image().save_png(prefix + "_street.png")
	print("PREVIEW_SAVED")
	quit()
