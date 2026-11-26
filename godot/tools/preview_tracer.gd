# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5b3b50ee11899ceb20f6
extends SceneTree
## Renders what a scoped shot looks like: the 4x scope camera, the scope overlay, and tracers fired
## the way fighter.gd fires them through the scope (from SCOPE_TRACER_FROM in camera space). Glow is
## on, as in the game (it hides strips thinner than tracer.gd's PIXELS).
##   godot --path godot --script res://tools/preview_tracer.gd -- OUT.png

const Tracer := preload("res://scripts/tracer.gd")
const ScopeOverlay := preload("res://scripts/scope_overlay.gd")
const SCOPE_FOV := 17.5                                   # fighter.gd (it uses autoloads, so not preloaded)
const SCOPE_TRACER_FROM := Vector3(0.07, -0.07, -0.45)


func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	await process_frame
	var out: String = OS.get_cmdline_user_args()[0] if not OS.get_cmdline_user_args().is_empty() else "user://tracer.png"
	var scene := Node3D.new()
	root.add_child(scene)
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.35, 0.4, 0.5)
	e.glow_enabled = true
	e.glow_hdr_threshold = 1.0
	env.environment = e
	scene.add_child(env)
	var ground := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(200, 200)
	ground.mesh = pm
	var gmat := StandardMaterial3D.new()
	gmat.albedo_color = Color(0.3, 0.45, 0.3)
	ground.material_override = gmat
	scene.add_child(ground)
	scene.add_child(DirectionalLight3D.new())
	var cam := Camera3D.new()
	cam.fov = SCOPE_FOV
	scene.add_child(cam)
	cam.look_at_from_position(Vector3(0, 1.55, 0), Vector3(0, 1.2, -40))
	cam.current = true
	var scope = ScopeOverlay.new()
	root.add_child(scope)
	await process_frame
	scope.set_amount(1.0)
	for d in [25.0, 40.0, 70.0]:
		var to := cam.global_transform * Vector3(0.0, 0.0, -d)
		Tracer.spawn(scene, cam.global_transform * SCOPE_TRACER_FROM, to, Color(0.25, 0.7, 1.0).lightened(0.35))
		await process_frame
	await process_frame
	root.get_texture().get_image().save_png(out)
	print("PREVIEW_SAVED ", out)
	quit()
