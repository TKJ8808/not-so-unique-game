# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ce984bba262aab513ea7
extends SceneTree
## Renders every pickup (med kit, ammo, shield, speed, triple shot) in a row next to a soldier for
## scale, and saves a screenshot.
##   godot --path godot --script res://tools/preview_pickups.gd -- out.png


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
	sun.shadow_enabled = true
	scene.add_child(sun)
	var floor_mi := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(30, 30)
	floor_mi.mesh = plane
	var fm := StandardMaterial3D.new()
	fm.albedo_color = Color(0.35, 0.5, 0.3)
	floor_mi.material_override = fm
	scene.add_child(floor_mi)
	var PV = load("res://scripts/pickup_visual.gd")
	var kinds := ["health", "ammo", "shield", "speed", "triple_shot"]
	for i in kinds.size():
		var v = PV.new()
		scene.add_child(v)
		v.build(kinds[i])
		v.position = Vector3(-4.0 + i * 2.0, 1.0, 0)
		v.model.rotation.y = 0.6
		var l := Label3D.new()
		l.text = kinds[i]
		l.pixel_size = 0.006
		l.font_size = 48
		l.outline_size = 10
		l.position = Vector3(-4.0 + i * 2.0, 2.0, 0)
		scene.add_child(l)
	var Visual = load("res://scripts/character_visual.gd")
	var s = Visual.new()
	scene.add_child(s)
	s.setup("soldier", Color(0.15, 0.75, 1.0))
	s.position = Vector3(6.0, 0, 0)
	s.rotation.y = PI * 0.8
	var cam := Camera3D.new()
	cam.fov = 45
	cam.position = Vector3(1.0, 2.6, 9.5)
	cam.look_at_from_position(cam.position, Vector3(1.0, 0.9, 0))
	scene.add_child(cam)
	cam.current = true
	for _i in 30:
		await process_frame
	var out: String = OS.get_cmdline_user_args()[0] if OS.get_cmdline_user_args().size() > 0 else "user://pickups.png"
	root.get_texture().get_image().save_png(out)
	print("PREVIEW_SAVED ", out)
	quit()
