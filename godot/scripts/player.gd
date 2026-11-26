# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c81c10856d9c7ce1fb6e
extends CharacterBody3D
## The human player: third-person camera (V for first person), WASD, mouse aim, left click fire,
## Space jump, Shift sprint, C crouch (hold), K parry, R reload. Same moves and numbers as the
## Python arena where they exist. Everything the brain needs is reported through `telemetry`
## (brain_link.gd): key categories (never raw keys), shots, hits, damage dealt and taken, pickups.

const Visual := preload("res://scripts/character_visual.gd")
const Tracer := preload("res://scripts/tracer.gd")
const Gun := preload("res://scripts/gun.gd")
const ScopeOverlay := preload("res://scripts/scope_overlay.gd")
const Vfx := preload("res://scripts/vfx.gd")

const FOV := 70.0
const SCOPE_FOV := 17.5           # a standard 4x scope
const SCOPE_SPEED := 3.5
const ZOOM_RATE := 9.0
const SCOPE_TRACER_FROM := Vector3(0.07, -0.07, -0.45)   # camera space: where scoped tracers start
const WALK := 6.0
const SPRINT := 9.0
const CROUCH_SPEED := 3.0
const JUMP := 4.8
const MOUSE_SENS := 0.0022
const FIRE_RATE := 0.15           # seconds between shots (settings.PLAYER_FIRE_RATE)
const DAMAGE := 20.0
const MAG := 30
const RELOAD_S := 1.4
const PARRY_WINDOW := 0.3
const PARRY_COOLDOWN := 1.2
const PARRY_ARC_DEG := 70.0
const STAND_H := 1.8
const CROUCH_H := 1.1

signal died(source_id)

var telemetry = null              # brain_link.gd (or null)
var match_time := Callable()      # returns seconds since match start
var autoplay := false             # a scripted player for headless tests
var bots_ref := Callable()        # returns the bots (autoplay aims at them)
var max_hp := 100.0
var hp := 100.0
var alive := true
var ammo := MAG
var reserve := 90
var crouching := false
var parry_timer := 0.0
var parry_cooldown := 0.0
var fire_timer := 0.0
var reload_timer := 0.0
var first_person := false
var near_cover := false
var cover_points: Array = []
var shots := 0
var hits := 0
var trace_frames := 0             # print this many physics frames (debugging)

var _pitch := -0.15
var _recoil := 0.0
var _in_hands := false            # the rifle follows the soldier's hands (not the aim pivot)
var _shape: CapsuleShape3D
var _pivot: Node3D
var _arm: SpringArm3D
var _cam: Camera3D
var _visual
var _ray: RayCast3D
var _tracer_root: Node3D
var gun
var scoped := false
var _zoom := 0.0
var _scope_ui


func _ready() -> void:
	collision_layer = 2
	collision_mask = 1 | 4
	platform_floor_layers = 1             # only the world is a floor: never ride on a bot
	platform_wall_layers = 0
	var cs := CollisionShape3D.new()
	_shape = CapsuleShape3D.new()
	_shape.radius = 0.4
	_shape.height = STAND_H
	cs.shape = _shape
	cs.position.y = STAND_H / 2.0
	cs.name = "Shape"
	add_child(cs)
	_visual = Visual.new()
	add_child(_visual)
	_visual.setup("soldier", Color(0.15, 0.75, 1.0))
	_pivot = Node3D.new()
	_pivot.position.y = 1.55
	add_child(_pivot)
	_arm = SpringArm3D.new()
	_arm.spring_length = 3.6
	_arm.position.x = 0.55
	_arm.collision_mask = 1
	_arm.add_excluded_object(get_rid())
	_pivot.add_child(_arm)
	_cam = Camera3D.new()
	_cam.fov = FOV
	_cam.current = true
	_arm.add_child(_cam)
	gun = Gun.new()
	_pivot.add_child(gun)
	gun.build(true)
	_in_hands = _visual.attach_gun(gun, self)   # in the soldier's hands (gun_mount.gd)
	_scope_ui = ScopeOverlay.new()
	add_child(_scope_ui)
	_ray = RayCast3D.new()
	_ray.enabled = false
	_ray.collision_mask = 1 | 4
	_ray.add_exception(self)
	_cam.add_child(_ray)
	_tracer_root = Node3D.new()
	get_parent().add_child.call_deferred(_tracer_root)


func camera() -> Camera3D:
	return _cam


func _unhandled_input(event: InputEvent) -> void:
	if autoplay or not alive:
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var fov_base := clampf(float(Session.get_setting("fov", FOV)), 55.0, 100.0)
		var sens := MOUSE_SENS * float(Session.get_setting("mouse_sens", 1.0)) * _cam.fov / fov_base
		var y_sign := -1.0 if bool(Session.get_setting("invert_y", false)) else 1.0
		rotation.y -= event.relative.x * sens
		_pitch = clampf(_pitch - event.relative.y * sens * y_sign, -1.2, 1.0)
	elif event is InputEventKey and event.pressed and not event.echo:
		var cat := _category(event.physical_keycode)
		if cat != "" and telemetry != null:
			telemetry.event({"kind": "key", "cat": cat})
		if event.physical_keycode == KEY_V:
			first_person = not first_person
		elif event.physical_keycode == KEY_K:
			_try_parry()
		elif event.physical_keycode == KEY_R:
			_reload()
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		if telemetry != null:
			telemetry.event({"kind": "key", "cat": "FIRE"})


func _category(code: int) -> String:
	match code:
		KEY_W, KEY_UP: return "MOVE_F"
		KEY_S, KEY_DOWN: return "MOVE_B"
		KEY_A, KEY_LEFT: return "MOVE_L"
		KEY_D, KEY_RIGHT: return "MOVE_R"
		KEY_SPACE: return "JUMP"
		KEY_SHIFT: return "DASH"
		KEY_R: return "RELOAD"
		KEY_E: return "USE"
		KEY_ESCAPE, KEY_V, KEY_TAB, KEY_F1: return ""
	return "OTHER"


func _physics_process(delta: float) -> void:
	fire_timer = max(0.0, fire_timer - delta)
	parry_timer = max(0.0, parry_timer - delta)
	parry_cooldown = max(0.0, parry_cooldown - delta)
	if reload_timer > 0.0:
		reload_timer -= delta
		if reload_timer <= 0.0:
			var take: int = min(MAG - ammo, reserve)
			ammo += take
			reserve -= take
	if not alive:
		velocity = Vector3.ZERO
		scoped = false
		_update_camera(delta)
		_visual.animate(delta, 0.0, false, true)
		return
	var input := _input_vector()
	var want_crouch := Input.is_physical_key_pressed(KEY_C) and not autoplay
	_set_crouch(want_crouch and is_on_floor())
	scoped = Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT) and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED \
			and not autoplay and reload_timer <= 0.0
	var speed := CROUCH_SPEED if crouching else (SPRINT if (Input.is_physical_key_pressed(KEY_SHIFT) and not autoplay) else WALK)
	if scoped:
		speed = minf(speed, SCOPE_SPEED)
	var dir := (transform.basis * Vector3(input.x, 0, input.y)).normalized()
	velocity.x = dir.x * speed
	velocity.z = dir.z * speed
	if not is_on_floor():
		velocity.y -= 9.8 * 1.6 * delta
	elif (Input.is_physical_key_pressed(KEY_SPACE) and not autoplay) and not crouching:
		velocity.y = JUMP
	var before := global_position
	var was_falling := velocity.y < -6.0 and not is_on_floor()
	move_and_slide()
	_steps(delta, was_falling)
	if trace_frames > 0:
		trace_frames -= 1
		var who := []
		for i in get_slide_collision_count():
			var c := get_slide_collision(i)
			who.append("%s n=%s" % [str(c.get_collider().name) if c.get_collider() else "?", str(c.get_normal().snapped(Vector3.ONE * 0.01))])
		print("FRAME pos %s -> %s vel %s floor %s hits %s" % [str(before.snapped(Vector3.ONE * 0.01)),
				str(global_position.snapped(Vector3.ONE * 0.01)), str(velocity.snapped(Vector3.ONE * 0.01)), is_on_floor(), str(who)])
	var firing := (Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT) and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
			and not autoplay)
	if autoplay:
		firing = _autoplay(delta)
	if firing:
		_fire()
	near_cover = _near_cover()
	_recoil = move_toward(_recoil, 0.0, delta * 0.14)
	_pivot.rotation.x = clampf(_pitch + _recoil, -1.25, 1.05)
	_pivot.position.y = move_toward(_pivot.position.y, 1.0 if crouching else 1.55, delta * 2.8)   # with the body
	_update_camera(delta)
	var view_model := first_person or _zoom > 0.0       # body hidden: the rifle stays under the eyes
	_visual.set_aim(_pitch, _in_hands and not view_model)
	if view_model or not _in_hands:
		gun.use_pivot()
	var lv := Basis(Vector3.UP, rotation.y).inverse() * velocity
	_visual.animate(delta, Vector2(velocity.x, velocity.z).length(), crouching, false, not is_on_floor(),
			Vector2(lv.x, -lv.z), fire_timer > 0.0)


func _update_camera(delta: float) -> void:
	# Third/first person and the 4x scope (right mouse): the camera moves to the eye and zooms in,
	# then the scope view replaces the rifle and the crosshair.
	_zoom = move_toward(_zoom, 1.0 if scoped else 0.0, delta * ZOOM_RATE)
	if scoped != _was_scoped:
		_was_scoped = scoped
		Sfx.play("scope_in" if scoped else "scope_out", -4.0, 0.02)
	var k := _zoom * _zoom * (3.0 - 2.0 * _zoom)
	_cam.fov = lerpf(clampf(float(Session.get_setting("fov", FOV)), 55.0, 100.0), SCOPE_FOV, k)
	_arm.spring_length = lerpf(0.0 if first_person else 3.6, 0.0, k)
	_arm.position.x = lerpf(0.0 if first_person else 0.55, 0.0, k)
	_visual.visible = not first_person and _zoom < 0.5
	gun.visible = alive and _zoom < 0.6
	_scope_ui.set_amount((_zoom - 0.6) / 0.4)


func _input_vector() -> Vector2:
	if autoplay:
		return _auto_move
	var v := Vector2.ZERO
	if Input.is_physical_key_pressed(KEY_W) or Input.is_physical_key_pressed(KEY_UP):
		v.y -= 1
	if Input.is_physical_key_pressed(KEY_S) or Input.is_physical_key_pressed(KEY_DOWN):
		v.y += 1
	if Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT):
		v.x -= 1
	if Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT):
		v.x += 1
	return v.normalized()


func _set_crouch(on: bool) -> void:
	if on == crouching:
		return
	crouching = on
	_shape.height = CROUCH_H if on else STAND_H
	get_node("Shape").position.y = _shape.height / 2.0


func _near_cover() -> bool:
	var p := global_position
	for c in cover_points:
		if p.distance_to(c) < 1.6:
			return true
	return false


# ---------------------------------------------------------------- combat
func _fire() -> void:
	if fire_timer > 0.0 or reload_timer > 0.0:
		return
	if ammo <= 0:
		if reserve <= 0:
			Sfx.play("dry_fire", -4.0)
			fire_timer = FIRE_RATE * 2.0
		_reload()
		return
	ammo -= 1
	fire_timer = FIRE_RATE
	shots += 1
	Sfx.play("rifle", -5.0, 0.05)
	if telemetry != null:
		telemetry.event({"kind": "shot"})
	_ray.target_position = Vector3(0, 0, -150)
	_ray.force_raycast_update()
	# through the scope: from just below and right of the eye, so the tracer streaks in (not a dot)
	var from: Vector3 = gun.muzzle_position() if _zoom < 0.6 else _cam.global_transform * SCOPE_TRACER_FROM
	gun.kick()
	_recoil = minf(0.06, _recoil + 0.015)
	var to := _cam.global_position + (-_cam.global_transform.basis.z) * 150.0
	if _ray.is_colliding():
		to = _ray.get_collision_point()
		var hit = _ray.get_collider()
		var is_body := hit != null and hit.has_method("take_damage")
		Sfx.at("body_hit" if is_body else "impact", to, -5.0, 2.5, 40.0)
		Vfx.impact(_tracer_root, to, _ray.get_collision_normal(), is_body, Color(0.5, 0.95, 1.0))
		if hit != null and hit.has_method("break_hit"):
			hit.break_hit(DAMAGE, to)
		if is_body and hit != self:
			var dealt: float = hit.take_damage(DAMAGE, -1, global_position)
			if dealt > 0.0:
				hits += 1
				var parent := get_parent()
				if parent != null and "hud" in parent and parent.hud != null:
					parent.hud.hitmarker()
				Sfx.play("kill" if not hit.alive else "hitmarker", -3.0 if not hit.alive else -4.0, 0.0 if not hit.alive else 0.08)
				if telemetry != null:
					telemetry.event({"kind": "hit", "amount": dealt, "target": hit.bot_id})
					telemetry.event({"kind": "damage_dealt", "amount": dealt, "target": hit.bot_id})
					if not hit.alive:
						telemetry.event({"kind": "kill", "target": hit.bot_id})
	Tracer.spawn(_tracer_root, from, to, Color(0.6, 0.95, 1.0))


func _reload() -> void:
	if reload_timer <= 0.0 and ammo < MAG and reserve > 0:
		reload_timer = RELOAD_S
		Sfx.play("reload", -6.0)
		if telemetry != null:
			telemetry.event({"kind": "key", "cat": "RELOAD"})


func _try_parry() -> void:
	if parry_cooldown <= 0.0:
		parry_timer = PARRY_WINDOW
		parry_cooldown = PARRY_COOLDOWN
		_visual.one_shot("dodge")
		Sfx.play("whoosh", -7.0)


var _step_dist := 0.0
var _was_scoped := false


func _steps(delta: float, was_falling: bool) -> void:
	# Footsteps on the ground, and a thud on landing (as fighter.gd).
	if not is_on_floor() or not alive:
		return
	if was_falling:
		Sfx.play("land", -6.0)
	var v := Vector2(velocity.x, velocity.z).length()
	if v < 1.2:
		_step_dist = 0.0
		return
	_step_dist += v * delta
	if _step_dist >= (2.6 if v > WALK + 0.5 else 1.9):
		_step_dist = 0.0
		var city: bool = get_parent() != null and "world" in get_parent() and get_parent().world != null \
				and get_parent().world.map == "city"
		Sfx.play("step_concrete" if city else "step_grass", -16.0 + (-6.0 if crouching else 0.0), 0.08)


func parry_blocks(from: Vector3) -> bool:
	if parry_timer <= 0.0:
		return false
	var to_src := from - global_position
	var fwd := -global_transform.basis.z
	return abs(rad_to_deg(Vector2(fwd.x, fwd.z).angle_to(Vector2(to_src.x, to_src.z)))) <= PARRY_ARC_DEG


func take_damage(amount: float, source_id: int, from: Vector3) -> float:
	if not alive:
		return 0.0
	if parry_blocks(from):
		Sfx.play("parry", -2.0)
		return 0.0
	var dealt: float = min(hp, amount)
	hp -= dealt
	_visual.flash()
	if hp > 0.0:
		Sfx.play("hurt", -3.0)
	if telemetry != null:
		telemetry.event({"kind": "damage_taken", "amount": dealt, "source": str(source_id)})
	if hp <= 0.0:
		alive = false
		if telemetry != null:
			telemetry.event({"kind": "death"})
		died.emit(source_id)
	return dealt


func pickup(kind: String) -> void:
	if kind == "health":
		hp = min(max_hp, hp + 40.0)
	elif kind == "ammo":
		reserve += 30
	if telemetry != null:
		telemetry.event({"kind": "pickup", "ptype": kind})


func brain_yaw() -> float:
	# Godot turns counter-clockwise for +rotation.y and faces -Z; the brain's yaw has forward
	# (sin yaw, -cos yaw), so brain yaw = -rotation.y.
	return fposmod(-rad_to_deg(rotation.y), 360.0)


# -------------------------------------------------------------- autoplay
var _auto_move := Vector2.ZERO
var _auto_strafe_t := 0.0
var _auto_err := Vector2.ZERO
var _auto_err_t := 0.0


func _autoplay(delta: float) -> bool:
	# Headless tests: walk toward the nearest bot, strafe a little, shoot when it is in sight.
	var target = null
	var best := 1e9
	for b in bots_ref.call():
		if b.alive:
			var d: float = global_position.distance_to(b.global_position)
			if d < best:
				best = d
				target = b
	_auto_strafe_t += delta
	if target == null:
		_auto_move = Vector2.ZERO
		return false
	var to: Vector3 = target.global_position - global_position
	if _auto_strafe_t >= _auto_err_t:              # a person's aim wanders: new error every 0.3 s
		_auto_err_t = _auto_strafe_t + 0.3
		_auto_err = Vector2(randfn(0.0, 0.03), randfn(0.0, 0.02))
	rotation.y = atan2(-to.x, -to.z) + _auto_err.x
	_pitch = atan2(target.global_position.y + 1.0 - (global_position.y + 1.55), Vector2(to.x, to.z).length()) + _auto_err.y
	_auto_move = Vector2(sin(_auto_strafe_t * 0.8) * 0.6, -1.0 if best > 12.0 else 0.0)
	_ray.target_position = Vector3(0, 0, -150)
	_ray.force_raycast_update()
	return best < 40.0 and _ray.is_colliding() and (_ray.get_collider() == target or randf() < 0.1)
