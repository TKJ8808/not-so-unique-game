# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0974b76214550ca45b26
extends SceneTree
## Renders the soldier holding the rifle (as fighter.gd sets it up) from the side and from the
## front, idle and running, and saves a screenshot: checks where the gun sits on the body.
##   godot --path godot --script res://tools/preview_gun.gd -- out.png [anim]


func _init() -> void:
	var args := OS.get_cmdline_user_args()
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
	var Gun = load("res://scripts/gun.gd")
	var anim: String = args[1] if args.size() > 1 else "idle"
	for s in [[-0.8, PI / 2], [0.8, PI * 0.8]]:   # side view (facing left), front three-quarter view
		var body := Node3D.new()
		scene.add_child(body)
		body.position = Vector3(s[0], 0, 0)
		body.rotation.y = s[1]
		var v = Visual.new()
		body.add_child(v)
		v.setup("soldier", Color(0.15, 0.75, 1.0))
		v.play(anim)
		var pivot := Node3D.new()
		pivot.position.y = 1.55
		pivot.rotation.x = -0.05
		body.add_child(pivot)
		var g = Gun.new()
		pivot.add_child(g)
		g.build(true)
	var cam := Camera3D.new()
	cam.fov = 40
	cam.position = Vector3(0, 1.35, 4.6)
	cam.look_at_from_position(cam.position, Vector3(0, 1.15, 0))
	scene.add_child(cam)
	cam.current = true
	for _i in 30:
		await process_frame
	var out: String = args[0] if args.size() > 0 else "user://gun.png"
	root.get_texture().get_image().save_png(out)
	print("PREVIEW_SAVED ", out)
	quit()
