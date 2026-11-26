# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-755b1555114e9d04173f
extends SceneTree
## Renders soldiers holding the rifle the way the game does (gun_mount.gd), one per clip, at a few
## aim pitches, from the side and the front. Checks that the rifle sits in both hands.
##   godot --path godot --script res://tools/preview_hold.gd -- OUT.png [clip,clip,...] [pitch]

func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	await process_frame
	var args := OS.get_cmdline_user_args()
	var out: String = args[0] if args.size() > 0 else "user://hold.png"
	var clips: PackedStringArray = (args[1] if args.size() > 1 else "idle,walk,rifle_run,strafe_left,shoot,jump").split(",")
	var pitch := float(args[2]) if args.size() > 2 else 0.0
	var view: String = args[3] if args.size() > 3 else "side"       # side | front
	var scene := Node3D.new()
	root.add_child(scene)
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.12, 0.13, 0.16)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(0.7, 0.7, 0.75)
	env.environment = e
	scene.add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-40, -30, 0)
	scene.add_child(sun)
	var Visual = load("res://scripts/character_visual.gd")
	var Gun = load("res://scripts/gun.gd")
	var n := clips.size()
	for i in n:
		for row in 1:
			var body := Node3D.new()
			scene.add_child(body)
			body.position = Vector3((i - (n - 1) / 2.0) * 1.5, 0, 0)
			body.rotation.y = PI / 2 if view == "side" else PI * 0.82
			var v = Visual.new()
			body.add_child(v)
			v.setup("soldier", Color(0.15, 0.75, 1.0))
			v.play(clips[i])
			var pivot := Node3D.new()
			pivot.position.y = 1.55
			body.add_child(pivot)
			var g = Gun.new()
			pivot.add_child(g)
			g.build(true)
			var ok: bool = v.attach_gun(g, body)
			v.set_aim(pitch, true)
			if not ok:
				print("HOLD no skeleton for ", clips[i])
	var cam := Camera3D.new()
	cam.fov = 38
	scene.add_child(cam)
	cam.look_at_from_position(Vector3(0, 1.45, 1.2 + n * 1.25), Vector3(0, 1.2, 0))
	cam.current = true
	for _i in 40:
		await process_frame
	root.get_texture().get_image().save_png(out)
	print("PREVIEW_SAVED ", out)
	quit()
