# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-baa83114787e64da0f23
extends CharacterBody3D
## One fighter in a Duel, Free-for-all, Teams or AI-vs-AI match. Humans and AIs have exactly this
## body (the same speed, health, rifle, crouch and parry), as in the Pygame game (sim/fighters.py):
## only the thinking differs. A human drives it with the keyboard and mouse; an AI (fighter_ai.gd)
## fills `ctrl` every physics frame instead.
##
## Human controls: WASD move, mouse aim, left click fire, right mouse (hold) 4x scope, Space jump,
## Shift sprint, C crouch (hold), K parry, R reload, V first/third person.

const Visual := preload("res://scripts/character_visual.gd")
const Tracer := preload("res://scripts/tracer.gd")
const Gun := preload("res://scripts/gun.gd")
const ScopeOverlay := preload("res://scripts/scope_overlay.gd")
const Vfx := preload("res://scripts/vfx.gd")

const DASH_SPEED := 26.0          # the Pygame body's dash: 26 m/s for 0.15 s
const DASH_S := 0.15
const DASH_COOLDOWN := 0.8
const SHIELD_S := 5.0             # power-ups, as in the Pygame game
const SPEED_S := 6.0
const SPEED_MULT := 1.5
const TRIPLE_S := 6.0
const TRIPLE_SPREAD_DEG := 2.5
const FOV := 70.0
const SCOPE_FOV := 17.5           # a standard 4x scope: 70 / 4
const SCOPE_SPEED := 3.5          # walking pace while looking through the scope
const ZOOM_RATE := 9.0            # how fast the scope comes up (1 / seconds)
const SCOPE_TRACER_FROM := Vector3(0.07, -0.07, -0.45)   # camera space: where scoped tracers start
const WALK := 6.0
const SPRINT := 9.0
const CROUCH_SPEED := 3.0
const JUMP := 4.8
const MOUSE_SENS := 0.0022
const FIRE_RATE := 0.15           # seconds between shots (settings.PLAYER_FIRE_RATE)
const DAMAGE := 20.0              # settings.PLAYER_BULLET_DMG
const RANGE := 120.0
const MAG := 30
const START_RESERVE := 90
const RELOAD_S := 1.4
const PARRY_WINDOW := 0.3
const PARRY_COOLDOWN := 1.2
const PARRY_ARC_DEG := 70.0
const STAND_H := 1.8
const CROUCH_H := 1.1
const EYE := 1.55
const CROUCH_EYE := 1.0
const LAYER_WORLD := 1
const LAYER_FIGHTERS := 2

var fid := 0
var bot_id := ""
var fname := "Fighter"
var tag := ""
var story_role := ""
var team := 0
var is_human := false
var color := Color.WHITE
var info := ""                    # e.g. the model's name, for the cards and the results table
var arena = null                  # arena.gd: hits, kills and respawns go through it
var brain = null                  # fighter_ai.gd for an AI; null for the human
var yielded := false
var no_respawn := false
var gravity_scale := 1.0
var near_cover := false
var damage_mult := 1.0
var visual_scale := 1.0
# LAN parties (lan.gd): "" a normal fighter; "remote" (on the host) another PC's player, moved by
# its packets; "puppet" (on a joining PC) anything the host runs, drawn from its snapshots;
# "own" (on a joining PC) this PC's player: moves here, its shots and damage go through the host.
var character := ""               # which character folder to show ("" = soldier for humans, alien for AIs)
var net_mode := ""
var peer := ""                    # the player's Colyseus session id (remote / own)
var net_ignore_until := 0.0       # the host: ignore this player's packets until then (just respawned)
var spawn_id := 0                 # counts respawns (a joining PC moves its own player when it changes)
var _net_pos := Vector3.ZERO
var _net_yaw := 0.0
var _net_pitch := 0.0
var _net_vel := Vector3.ZERO
var _net_fire := false
var _net_has := false

var max_hp := 100.0
var hp := 100.0
var alive := true
var ammo := MAG
var reserve := START_RESERVE
var crouching := false
var parry_timer := 0.0
var parry_cooldown := 0.0
var fire_timer := 0.0
var reload_timer := 0.0
var first_person := false
var kills := 0
var deaths := 0
var damage_dealt := 0.0
var shots := 0
var hits := 0
var respawn_at := -1.0
var events: Array = []            # this frame's events for the fighter's AI (like Fighter.events)

# What to do this frame: the human's keys and mouse, or the AI's choice.
var ctrl := {"move": Vector2.ZERO, "sprint": false, "crouch": false, "jump": false, "fire": false,
		"parry": false, "reload": false, "scope": false, "dash": false}
var pitch := -0.1
var _recoil := 0.0
var gun                           # gun.gd: the rifle in its hands (shots leave its muzzle)
var dash_t := 0.0                 # the AI keyboard's X: a short burst of speed
var dash_cooldown := 0.0
var shield_t := 0.0               # power-ups: seconds left
var speed_t := 0.0
var triple_t := 0.0
var _bubble: MeshInstance3D = null
var scoped := false               # looking through the scope
var force_scope := false          # tests: keep the scope up (--scope-at)
var _zoom := 0.0                  # 0 hip .. 1 fully scoped
var _scope_ui = null

var _shape: CapsuleShape3D
var _shape_node: CollisionShape3D
var _visual
var _pivot: Node3D
var _arm: SpringArm3D
var _cam: Camera3D = null
var _tag: Label3D
var _say: Label3D
var _say_until := 0.0
var _clock := 0.0
var _in_hands := false            # the rifle follows the character's hands (not the aim pivot)


func setup(p_fid: int, p_name: String, p_team: int, p_color: Color, human: bool, p_info := "") -> void:
	fid = p_fid
	fname = p_name
	team = p_team
	color = p_color
	is_human = human
	info = p_info


func _ready() -> void:
	collision_layer = LAYER_FIGHTERS
	collision_mask = LAYER_WORLD | LAYER_FIGHTERS
	platform_floor_layers = LAYER_WORLD             # never stand on another fighter's head
	platform_wall_layers = 0
	_shape_node = CollisionShape3D.new()
	_shape = CapsuleShape3D.new()
	_shape.radius = 0.4
	_shape.height = STAND_H
	_shape_node.shape = _shape
	_shape_node.position.y = STAND_H / 2.0
	add_child(_shape_node)
	_visual = Visual.new()
	add_child(_visual)
	if character != "" and ResourceLoader.exists("res://assets/characters/%s/character.fbx" % character):
		_visual.setup(character, color, "soldier", visual_scale)  # e.g. "operator" for Vex-09
	elif is_human:
		_visual.setup("soldier", color, "", visual_scale)
	else:
		_visual.setup("alien", color, "soldier", visual_scale)    # bosses scale up cleanly
	_pivot = Node3D.new()
	_pivot.position.y = EYE
	add_child(_pivot)
	gun = Gun.new()
	_pivot.add_child(gun)                           # at HOLD on the aim pivot when not in the hands
	gun.build(true)
	_in_hands = _visual.attach_gun(gun, self)       # in the character's hands (gun_mount.gd)
	_tag = Label3D.new()
	_tag.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	_tag.no_depth_test = false
	_tag.fixed_size = false
	_tag.pixel_size = 0.006
	_tag.font_size = 36
	_tag.outline_size = 10
	_tag.modulate = color.lightened(0.2)
	_tag.position.y = 2.25
	_tag.text = fname
	add_child(_tag)
	_say = Label3D.new()
	_say.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	_say.pixel_size = 0.005
	_say.font_size = 34
	_say.outline_size = 12
	_say.modulate = Color(1.0, 0.85, 0.55)
	_say.position.y = 2.6
	_say.width = 520.0
	_say.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_say.visible = false
	add_child(_say)


func make_camera(fps: bool) -> Camera3D:
	# Only the human's fighter has a camera (behind the shoulder, or at the eyes with V).
	first_person = fps
	_arm = SpringArm3D.new()
	_arm.spring_length = 3.6
	_arm.position.x = 0.55
	_arm.collision_mask = LAYER_WORLD
	_arm.add_excluded_object(get_rid())
	_pivot.add_child(_arm)
	_cam = Camera3D.new()
	_cam.fov = FOV
	_cam.current = true
	_arm.add_child(_cam)
	_tag.visible = false
	_scope_ui = ScopeOverlay.new()
	add_child(_scope_ui)
	return _cam


func camera() -> Camera3D:
	return _cam


func eye_position() -> Vector3:
	return global_position + Vector3(0, CROUCH_EYE if crouching else EYE, 0)


func chest() -> Vector3:
	return global_position + Vector3(0, 0.65 if crouching else 1.15, 0)


func forward() -> Vector3:
	# Where the gun points: the body's yaw and the head's pitch.
	return (Basis(Vector3.UP, rotation.y) * Basis(Vector3.RIGHT, pitch) * Vector3.FORWARD).normalized()


func brain_yaw() -> float:
	return fposmod(-rad_to_deg(rotation.y), 360.0)


func set_team_id(new_team: int, new_color: Color) -> void:
	team = new_team
	color = new_color
	if _tag != null:
		_tag.modulate = color.lightened(0.2)


func set_yielded(on: bool) -> void:
	yielded = on
	if on:
		no_respawn = true
		for k in ["move", "fire", "crouch", "jump", "sprint", "parry", "dash", "reload"]:
			ctrl[k] = Vector2.ZERO if k == "move" else false
	if _tag != null:
		_tag.text = ("%s [YIELDED]" % fname) if on else fname


func say(text: String, seconds := 4.5) -> void:
	if text == "":
		return
	_say.text = "\u201c%s\u201d" % text
	_say.visible = true
	_say_until = _clock + seconds


# ----------------------------------------------------------------- input
func _unhandled_input(event: InputEvent) -> void:
	if not is_human or brain != null or not alive or (arena != null and arena.paused):
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var fov_base := clampf(float(Session.get_setting("fov", FOV)), 55.0, 100.0)
		var sens := MOUSE_SENS * float(Session.get_setting("mouse_sens", 1.0)) * (_cam.fov / fov_base if _cam != null else 1.0)
		var y_sign := -1.0 if bool(Session.get_setting("invert_y", false)) else 1.0
		rotation.y -= event.relative.x * sens
		pitch = clampf(pitch - event.relative.y * sens * y_sign, -1.2, 1.0)
	elif event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_V:
			first_person = not first_person
		elif event.physical_keycode == KEY_K:
			ctrl["parry"] = true
		elif event.physical_keycode == KEY_R:
			ctrl["reload"] = true


func _human_ctrl() -> void:
	var v := Vector2.ZERO
	if Input.is_physical_key_pressed(KEY_W) or Input.is_physical_key_pressed(KEY_UP):
		v.y -= 1
	if Input.is_physical_key_pressed(KEY_S) or Input.is_physical_key_pressed(KEY_DOWN):
		v.y += 1
	if Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT):
		v.x -= 1
	if Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT):
		v.x += 1
	ctrl["move"] = v.normalized()
	ctrl["sprint"] = Input.is_physical_key_pressed(KEY_SHIFT)
	ctrl["crouch"] = Input.is_physical_key_pressed(KEY_C)
	ctrl["jump"] = Input.is_physical_key_pressed(KEY_SPACE)
	ctrl["fire"] = Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT) and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	ctrl["scope"] = Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT) and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED


# ------------------------------------------------------------------ step
func _physics_process(delta: float) -> void:
	_clock += delta
	if _say.visible and _clock >= _say_until:
		_say.visible = false
	fire_timer = maxf(0.0, fire_timer - delta)
	parry_timer = maxf(0.0, parry_timer - delta)
	parry_cooldown = maxf(0.0, parry_cooldown - delta)
	dash_t = maxf(0.0, dash_t - delta)
	dash_cooldown = maxf(0.0, dash_cooldown - delta)
	if arena == null or arena.running():
		shield_t = maxf(0.0, shield_t - delta)
		speed_t = maxf(0.0, speed_t - delta)
		triple_t = maxf(0.0, triple_t - delta)
	_update_bubble()
	if reload_timer > 0.0:
		reload_timer -= delta
		if reload_timer <= 0.0:
			var take: int = mini(MAG - ammo, reserve)
			ammo += take
			reserve -= take
	if net_mode == "remote" or net_mode == "puppet":
		_net_follow(delta)
		return
	if not alive or yielded or (arena != null and not arena.running()):
		velocity.x = 0.0
		velocity.z = 0.0
		if not is_on_floor():
			velocity.y -= 9.8 * 1.6 * delta
			move_and_slide()
		scoped = false
		_update_camera(delta)
		gun.visible = alive and not yielded and _zoom < 0.6
		_visual.animate(delta, 0.0, yielded, not alive)
		return
	if brain != null:
		brain.control(self, delta)
	elif is_human and not arena.paused:
		_human_ctrl()
	else:
		ctrl["move"] = Vector2.ZERO
		ctrl["fire"] = false
	_set_crouch(bool(ctrl["crouch"]) and is_on_floor())
	scoped = (bool(ctrl.get("scope", false)) or force_scope) and reload_timer <= 0.0   # down to reload
	var mv: Vector2 = ctrl["move"]
	var speed := CROUCH_SPEED if crouching else (SPRINT if bool(ctrl["sprint"]) else WALK)
	if scoped:
		speed = minf(speed, SCOPE_SPEED)
	if speed_t > 0.0:
		speed *= SPEED_MULT
	if bool(ctrl.get("dash", false)):
		ctrl["dash"] = false
		if dash_cooldown <= 0.0 and is_on_floor():
			dash_t = DASH_S
			dash_cooldown = DASH_COOLDOWN
			_sound("whoosh", chest(), -4.0)
	if dash_t > 0.0:
		speed = DASH_SPEED
	var dir := (Basis(Vector3.UP, rotation.y) * Vector3(mv.x, 0, mv.y))
	if dir.length() > 1.0:
		dir = dir.normalized()
	velocity.x = dir.x * speed
	velocity.z = dir.z * speed
	if not is_on_floor():
		velocity.y = maxf(velocity.y - 9.8 * 1.6 * gravity_scale * delta, -30.0)
	elif bool(ctrl["jump"]) and not crouching:
		velocity.y = JUMP
	else:
		velocity.y = -0.5
	var was_falling := velocity.y < -6.0 and not is_on_floor()
	move_and_slide()
	_steps(delta, was_falling, is_on_floor(), velocity)
	if bool(ctrl["parry"]):
		ctrl["parry"] = false
		_try_parry()
	if bool(ctrl["reload"]):
		ctrl["reload"] = false
		reload()
	if bool(ctrl["fire"]):
		_fire()
	_pivot.position.y = move_toward(_pivot.position.y, CROUCH_EYE if crouching else EYE, delta * 2.8)   # with the body
	_recoil = move_toward(_recoil, 0.0, delta * 0.14)
	_pivot.rotation.x = clampf(pitch + _recoil, -1.25, 1.05)
	_update_camera(delta)
	_aim_visual()
	var lv := Basis(Vector3.UP, rotation.y).inverse() * velocity
	_visual.animate(delta, Vector2(velocity.x, velocity.z).length(), crouching, false, not is_on_floor(),
			Vector2(lv.x, -lv.z), fire_timer > FIRE_RATE * 0.3 or bool(ctrl["fire"]))


func _update_camera(delta: float) -> void:
	# Third/first person, and the scope: the camera moves to the eye and zooms to 4x; once it is
	# nearly there the scope view replaces the rifle and the crosshair.
	if _cam == null:
		gun.visible = alive
		return
	_zoom = move_toward(_zoom, 1.0 if scoped and alive else 0.0, delta * ZOOM_RATE)
	if (scoped and alive) != _was_scoped:
		_was_scoped = scoped and alive
		Sfx.play("scope_in" if _was_scoped else "scope_out", -4.0, 0.02)
	var k := _zoom * _zoom * (3.0 - 2.0 * _zoom)                       # smoothstep
	_cam.fov = lerpf(clampf(float(Session.get_setting("fov", FOV)), 55.0, 100.0), SCOPE_FOV, k)
	var length := 0.0 if first_person else 3.6
	var side := 0.0 if first_person else 0.55
	_arm.spring_length = lerpf(length, 0.0, k)
	_arm.position.x = lerpf(side, 0.0, k)
	_visual.visible = not first_person and _zoom < 0.5
	gun.visible = alive and _zoom < 0.6
	_scope_ui.set_amount((_zoom - 0.6) / 0.4)


# ------------------------------------------------------------------ sound
var _step_dist := 0.0
var _was_scoped := false


func _own() -> bool:
	# This fighter is the one the camera follows (its sounds play in the listener's head, not in 3D).
	return _cam != null


func _sound(name: String, pos: Vector3, volume_db := 0.0, unit := 4.0, max_dist := 60.0) -> void:
	if _own():
		Sfx.play(name, volume_db - 2.0)
	else:
		Sfx.at(name, pos, volume_db, unit, max_dist)


func _shot_sound(muzzle: Vector3) -> void:
	if _own():
		Sfx.play("rifle", -5.0, 0.05)
	else:
		Sfx.at("rifle", muzzle, 0.0, 7.0, 140.0, 0.06)


func _impact_sound(hit: Dictionary) -> void:
	if hit.is_empty():
		return
	var col = hit.get("collider")
	var pos: Vector3 = hit["position"]
	if col != null and col.has_method("take_hit"):
		Sfx.at("body_hit", pos, -3.0, 3.0, 45.0)
	else:
		Sfx.at("impact", pos, -6.0, 2.5, 40.0)


func _steps(delta: float, was_falling: bool, on_floor: bool, vel: Vector3) -> void:
	# Footsteps every stride on the ground (concrete in the city, grass in the hills); a thud on landing.
	if not on_floor or not alive:
		return
	if was_falling:
		_sound("land", global_position, -4.0, 3.0, 35.0)
	var v := Vector2(vel.x, vel.z).length()
	if v < 1.2:
		_step_dist = 0.0
		return
	_step_dist += v * delta
	var stride := 2.6 if v > WALK + 0.5 else 1.9
	if _step_dist >= stride:
		_step_dist = 0.0
		var surface := "step_concrete" if arena != null and arena.world != null and arena.world.map == "city" else "step_grass"
		var vol := (-16.0 if _own() else -8.0) + (-6.0 if crouching else 0.0)
		if _own():
			Sfx.play(surface, vol, 0.08)
		else:
			Sfx.at(surface, global_position, vol, 2.0, 28.0, 0.08)


func _aim_visual() -> void:
	# The body leans into the aim and holds the rifle; in first person (and through the scope) the
	# body is hidden and the rifle stays at HOLD under the eyes, like a view-model.
	var view_model := _cam != null and (first_person or _zoom > 0.0)
	_visual.set_aim(pitch, _in_hands and not view_model)
	if view_model or not _in_hands:
		gun.use_pivot()


func net_set(pos: Vector3, yaw: float, p_pitch: float, crouch: bool, vel: Vector3, firing := false) -> void:
	# The latest position from the network; the body glides there (packets come 20-30 times a second).
	if not _net_has or pos.distance_to(global_position) > 6.0:
		global_position = pos                      # first packet or a respawn: jump there
	_net_pos = pos
	_net_yaw = yaw
	_net_pitch = p_pitch
	_net_vel = vel
	_net_fire = firing
	_net_has = true
	_set_crouch(crouch)


func _net_follow(delta: float) -> void:
	if _net_has:
		global_position = global_position.lerp(_net_pos + _net_vel * 0.03, clampf(delta * 15.0, 0.0, 1.0))
		rotation.y = lerp_angle(rotation.y, _net_yaw, clampf(delta * 18.0, 0.0, 1.0))
		pitch = lerpf(pitch, _net_pitch, clampf(delta * 18.0, 0.0, 1.0))
	_pivot.position.y = move_toward(_pivot.position.y, CROUCH_EYE if crouching else EYE, delta * 2.8)
	_pivot.rotation.x = pitch
	gun.visible = alive
	_aim_visual()
	_steps(delta, false, absf(_net_vel.y) < 1.0, _net_vel)      # their steps, from the packets' speed
	_update_bubble()
	var lv := Basis(Vector3.UP, rotation.y).inverse() * _net_vel
	_visual.animate(delta, Vector2(_net_vel.x, _net_vel.z).length() if alive else 0.0, crouching, not alive,
			absf(_net_vel.y) > 1.5, Vector2(lv.x, -lv.z), _net_fire)


static func v3(a, i := 0) -> Vector3:
	return Vector3(float(a[i]), float(a[i + 1]), float(a[i + 2]))


static func r2(x: float) -> float:
	return snappedf(x, 0.01)


func net_state() -> Array:
	# What a joining PC sends about its own player:
	# [x, y, z, yaw, pitch, crouched, vx, vy, vz, firing]
	var p := global_position
	return [r2(p.x), r2(p.y), r2(p.z), r2(rotation.y), r2(pitch), crouching, r2(velocity.x), r2(velocity.y),
			r2(velocity.z), bool(ctrl["fire"]) and alive]


func net_apply(s: Array) -> void:
	if s.size() >= 10:
		net_set(v3(s, 0), float(s[3]), float(s[4]), bool(s[5]), v3(s, 6), bool(s[9]))
	if s.size() >= 11 and bool(s[10]) and parry_timer <= 0.0:
		parry_timer = PARRY_WINDOW                     # they pressed parry on their PC
		_visual.one_shot("dodge")


func fire_from(from: Vector3, dir: Vector3) -> void:
	# The host: a shot that another PC's player fired (its own position and aim).
	if not alive or from.distance_to(eye_position()) > 3.0 or dir.length() < 0.5:
		return                                         # not where we know it is: ignored
	shots += 1
	var q := PhysicsRayQueryParameters3D.create(from, from + dir.normalized() * RANGE, LAYER_WORLD | LAYER_FIGHTERS)
	q.exclude = [get_rid()]
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	var end: Vector3 = hit.get("position", from + dir.normalized() * RANGE)
	var target = hit.get("collider")
	if target != null and target != self and target.has_method("take_hit") and arena != null:
		arena.on_hit(self, target, DAMAGE)
	elif target != null and target.has_method("break_hit"):
		target.break_hit(DAMAGE, end)
	if not hit.is_empty():
		Vfx.impact(get_parent(), end, hit.get("normal", Vector3.UP), target != null and target.has_method("take_hit"), color)
	Tracer.spawn(get_parent(), gun.muzzle_position(), end, color.lightened(0.35))
	gun.kick()
	_shot_sound(gun.muzzle_position())
	_impact_sound(hit)
	if arena != null:
		arena.lan_shot(self, gun.muzzle_position(), end)


func show_shot(from: Vector3, to: Vector3) -> void:
	# A joining PC: a shot the host reports (someone else's).
	Tracer.spawn(get_parent(), from, to, color.lightened(0.35))
	gun.kick()
	_shot_sound(from)
	Sfx.at("impact", to, -8.0, 2.5, 40.0)


func _set_crouch(on: bool) -> void:
	if on == crouching:
		return
	crouching = on
	_shape.height = CROUCH_H if on else STAND_H
	_shape_node.position.y = _shape.height / 2.0


# ---------------------------------------------------------------- combat
func _fire() -> void:
	if fire_timer > 0.0 or reload_timer > 0.0:
		return
	if ammo <= 0:
		if reserve <= 0 and _own():
			Sfx.play("dry_fire", -4.0)                  # nothing left: the trigger clicks
			fire_timer = FIRE_RATE * 2.0
		reload()
		return
	ammo -= 1
	fire_timer = FIRE_RATE
	shots += 1
	events.append({"kind": "shot"})
	var from := eye_position()
	var dir := forward()
	if _cam != null:
		# the human aims with the crosshair: the shot goes where the camera looks
		var cam_from := _cam.global_position
		var cam_dir := -_cam.global_transform.basis.z
		var q0 := PhysicsRayQueryParameters3D.create(cam_from, cam_from + cam_dir * RANGE, LAYER_WORLD | LAYER_FIGHTERS)
		q0.exclude = [get_rid()]
		var h0 := get_world_3d().direct_space_state.intersect_ray(q0)
		var aim_at: Vector3 = h0.get("position", cam_from + cam_dir * RANGE)
		dir = (aim_at - from).normalized()
	# Through the scope the rifle is hidden: the tracer starts just below and right of the eye, so it
	# streaks in from the edge of the lens to the target (from the eye itself it would be a dot).
	var muzzle: Vector3 = gun.muzzle_position() if _zoom < 0.6 else _cam.global_transform * SCOPE_TRACER_FROM
	if _own():
		_recoil = minf(0.06, _recoil + 0.015)
	if net_mode == "own":
		# a joining PC: the host decides what this hits; draw the shot here at once
		var q1 := PhysicsRayQueryParameters3D.create(from, from + dir * RANGE, LAYER_WORLD | LAYER_FIGHTERS)
		q1.exclude = [get_rid()]
		var h1 := get_world_3d().direct_space_state.intersect_ray(q1)
		var end1: Vector3 = h1.get("position", from + dir * RANGE)
		if not h1.is_empty():
			var c1 = h1.get("collider")
			Vfx.impact(get_parent(), end1, h1.get("normal", Vector3.UP), c1 != null and c1.has_method("take_hit"), color)
			if c1 != null and c1.has_method("break_hit"):
				c1.break_hit(DAMAGE, end1)
		Tracer.spawn(get_parent(), muzzle, end1, color.lightened(0.35))
		gun.kick()
		_shot_sound(muzzle)
		_impact_sound(h1)
		var dl := [dir]
		if triple_t > 0.0:
			for side in [-1.0, 1.0]:
				dl.append(dir.rotated(Vector3.UP, deg_to_rad(TRIPLE_SPREAD_DEG) * side))
		for d in dl:
			Lan.send_fire([r2(from.x), r2(from.y), r2(from.z), snappedf(d.x, 0.0001), snappedf(d.y, 0.0001),
					snappedf(d.z, 0.0001)])
		return
	var dirs := [dir]
	if triple_t > 0.0:                    # triple shot: two more rounds fanned out to the sides
		for side in [-1.0, 1.0]:
			dirs.append(dir.rotated(Vector3.UP, deg_to_rad(TRIPLE_SPREAD_DEG) * side))
	for d in dirs:
		var q := PhysicsRayQueryParameters3D.create(from, from + d * RANGE, LAYER_WORLD | LAYER_FIGHTERS)
		q.exclude = [get_rid()]
		var hit := get_world_3d().direct_space_state.intersect_ray(q)
		var end: Vector3 = hit.get("position", from + d * RANGE)
		var target = hit.get("collider")
		if target != null and target != self and target.has_method("take_hit") and arena != null:
			arena.on_hit(self, target, DAMAGE * damage_mult)
		elif target != null and target.has_method("break_hit"):
			target.break_hit(DAMAGE * damage_mult, end)
		if not hit.is_empty():
			Vfx.impact(get_parent(), end, hit.get("normal", Vector3.UP), target != null and target.has_method("take_hit"), color)
		Tracer.spawn(get_parent(), muzzle, end, color.lightened(0.35) if triple_t <= 0.0 else Color(1.0, 0.5, 0.9))
		_impact_sound(hit)
		if arena != null:
			arena.lan_shot(self, muzzle, end)
	shots += dirs.size() - 1              # accuracy counts every round that left the barrel
	gun.kick()
	_shot_sound(muzzle)


func reload() -> void:
	if reload_timer <= 0.0 and ammo < MAG and reserve > 0:
		reload_timer = RELOAD_S
		_sound("reload", gun.muzzle_position(), -4.0, 2.5, 30.0)


func _try_parry() -> void:
	if parry_cooldown <= 0.0:
		parry_timer = PARRY_WINDOW
		parry_cooldown = PARRY_COOLDOWN
		events.append({"kind": "parry_start"})
		_visual.one_shot("dodge")
		_sound("whoosh", chest(), -5.0)


func parry_blocks(from: Vector3) -> bool:
	if parry_timer <= 0.0:
		return false
	var to_src := from - global_position
	var fwd := -global_transform.basis.z
	return absf(rad_to_deg(Vector2(fwd.x, fwd.z).angle_to(Vector2(to_src.x, to_src.z)))) <= PARRY_ARC_DEG


func take_hit(amount: float) -> float:
	# Called by the arena (which already checked teams and the parry). Returns the damage dealt.
	if not alive or shield_t > 0.0:        # the shield takes the hit
		return 0.0
	var dealt: float = minf(hp, amount)
	hp -= dealt
	_visual.flash()
	if hp <= 0.0:
		alive = false
		collision_layer = 0
		_say.visible = false
		shield_t = 0.0
		speed_t = 0.0
		triple_t = 0.0
		Vfx.elim(get_parent(), global_position + Vector3(0, 1.0, 0), color)
	return dealt


func respawn_at_point(p: Vector3, yaw: float) -> void:
	global_position = p
	rotation.y = yaw
	pitch = -0.1
	velocity = Vector3.ZERO
	hp = max_hp
	alive = true
	yielded = false
	ammo = MAG
	reserve = START_RESERVE
	reload_timer = 0.0
	parry_timer = 0.0
	collision_layer = LAYER_FIGHTERS
	_set_crouch(false)
	respawn_at = -1.0
	spawn_id += 1
	_net_has = false
	if brain != null:
		brain.on_respawn()


func pickup(kind: String) -> void:
	# The Pygame game's pickups (sim/fighters.py): health, ammo, and the three power-ups.
	match kind:
		"health":
			hp = minf(max_hp, hp + 40.0)
		"ammo":
			reserve += 30
		"shield":
			shield_t = SHIELD_S
		"speed":
			speed_t = SPEED_S
		"triple_shot":
			triple_t = TRIPLE_S
	events.append({"kind": "pickup", "ptype": kind})


func powerups_text() -> String:
	var parts := []
	if shield_t > 0.0:
		parts.append("SHIELD %.0f s" % ceilf(shield_t))
	if speed_t > 0.0:
		parts.append("SPEED %.0f s" % ceilf(speed_t))
	if triple_t > 0.0:
		parts.append("TRIPLE SHOT %.0f s" % ceilf(triple_t))
	return "   ·   ".join(parts)


func _update_bubble() -> void:
	# A see-through blue bubble while the shield is up (it flickers in its last second).
	if shield_t > 0.0 and alive:
		if _bubble == null:
			_bubble = MeshInstance3D.new()
			var s := SphereMesh.new()
			s.radius = 1.05
			s.height = 2.3
			_bubble.mesh = s
			var m := StandardMaterial3D.new()
			m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			m.albedo_color = Color(0.3, 0.6, 1.0, 0.18)
			m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			m.cull_mode = BaseMaterial3D.CULL_DISABLED
			m.rim_enabled = true
			_bubble.material_override = m
			_bubble.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			_bubble.position.y = 1.0
			add_child(_bubble)
		_bubble.visible = shield_t > 1.0 or int(shield_t * 10.0) % 2 == 0
	elif _bubble != null:
		_bubble.visible = false


func accuracy() -> float:
	return float(hits) / float(maxi(1, shots))
