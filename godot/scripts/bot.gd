# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0f13853a245db5b6ea95
extends CharacterBody3D
## An enemy bot. The brain server decides where it goes and what it does (orders in protocol v1:
## action, target, hold, engage range); the bot walks there on the navigation mesh and fights
## by itself within those rules: it shoots when it sees the player inside its engage range, with
## the plan's aim noise and fire rate. It reports what happened to each move (order_result).
## Without a server (offline) its standing order is ATTACK the player.

const Visual := preload("res://scripts/character_visual.gd")
const Tracer := preload("res://scripts/tracer.gd")
const Gun := preload("res://scripts/gun.gd")
const Vfx := preload("res://scripts/vfx.gd")

const SPEED := 5.0
const FIRE_RATE := 0.8            # settings.BOT_FIRE_RATE
const DAMAGE := 8.0               # settings.BOT_BULLET_DMG
const SIGHT := 60.0
const SHOOT_RANGE := 45.0
const ARRIVE := 1.5
const STUCK_S := 4.0

var bot_id := "0"
var max_hp := 80.0
var hp := 80.0
var alive := true
var role := "ASSAULT"
var player: Node3D = null
var link = null                   # brain_link.gd, for order_result
var aim_noise := 0.05             # radians, from the plan
var fire_mult := 1.0
var order := {}                   # {"order_id", "action", "target": Vector3, "hold", "engage_range_m"}
var reported := false             # order_result sent for the current order
var fire_timer := 0.0
var shots := 0
var hits := 0
var blocked_by := ""
var gun                           # gun.gd: the rifle it carries
var _agent: NavigationAgent3D
var _visual
var _last_progress := 0.0
var _best_dist := 1e9
var _rng := RandomNumberGenerator.new()
var _tracer_root: Node


var _step_dist := 0.0
var _color := Color(1.0, 0.35, 0.3)


func setup(id: String, hp_max: float, pl: Node3D, color: Color) -> void:
	bot_id = id
	max_hp = hp_max
	hp = hp_max
	player = pl
	_color = color
	_rng.seed = hash(id) + 17
	_visual = Visual.new()
	add_child(_visual)
	_visual.setup("alien", color, "soldier")         # the aliens move with the soldier's Mixamo clips
	var hold := Node3D.new()
	hold.position.y = 1.55
	add_child(hold)
	gun = Gun.new()
	hold.add_child(gun)
	gun.build(true)
	_visual.attach_gun(gun, self)                     # in the alien's hands (gun_mount.gd)


func _ready() -> void:
	collision_layer = 4
	collision_mask = 1 | 2 | 4
	platform_floor_layers = 1
	platform_wall_layers = 0
	var cs := CollisionShape3D.new()
	var shape := CapsuleShape3D.new()
	shape.radius = 0.4
	shape.height = 1.8
	cs.shape = shape
	cs.position.y = 0.9
	add_child(cs)
	_agent = NavigationAgent3D.new()
	_agent.path_desired_distance = 0.8
	_agent.target_desired_distance = ARRIVE
	_agent.radius = 0.5
	_agent.height = 1.8
	add_child(_agent)
	_tracer_root = get_parent()


func set_order(o: Dictionary) -> void:
	var t: Array = o.get("target_pos", [global_position.x, global_position.y, global_position.z])
	var target := Vector3(float(t[0]), float(t[1]), float(t[2]))
	var at_goal := global_position.distance_to(target) < ARRIVE
	order = {"order_id": int(o.get("order_id", -1)), "action": str(o.get("action", "ATTACK")), "target": target,
			"hold": bool(o.get("hold", false)), "engage": float(o.get("engage_range_m", 20.0))}
	role = str(o.get("role", role))
	reported = false
	_best_dist = 1e9
	_last_progress = Time.get_ticks_msec() / 1000.0
	if _agent != null:
		_agent.target_position = target
	if at_goal and order["order_id"] >= 0 and link != null:
		link.order_result(order["order_id"], bot_id, "ALREADY_AT_GOAL")
		reported = true


func _physics_process(delta: float) -> void:
	fire_timer = max(0.0, fire_timer - delta)
	if not alive:
		velocity = Vector3.ZERO
		_visual.animate(delta, 0.0, false, true)
		return
	if order.is_empty() or (link == null or not link.connected()) and order.get("order_id", -1) < 0:
		_offline_order()
	var sees := _sees_player()
	var dist_p := global_position.distance_to(player.global_position) if player != null else 1e9
	var engage: float = order.get("engage", 20.0)
	var at_goal := global_position.distance_to(order["target"]) < ARRIVE
	var fight: bool = sees and player.alive and dist_p < engage and engage > 0.0 and (not order.get("hold", false) or at_goal)
	var dir := Vector3.ZERO
	if not fight and not at_goal:
		var nxt := _agent.get_next_path_position()
		dir = nxt - global_position
		dir.y = 0
		dir = dir.normalized()
	velocity.x = dir.x * SPEED
	velocity.z = dir.z * SPEED
	if is_on_floor():
		velocity.y = -0.5
	else:
		velocity.y = max(velocity.y - 9.8 * 1.6 * delta, -30.0)
	move_and_slide()
	if is_on_floor() and Vector2(velocity.x, velocity.z).length() > 1.2:
		_step_dist += Vector2(velocity.x, velocity.z).length() * delta
		if _step_dist >= 2.0:
			_step_dist = 0.0
			Sfx.at("step_concrete", global_position, -8.0, 2.0, 28.0, 0.08)
	if sees and player.alive:
		_face(player.global_position)
		var to_p: Vector3 = player.global_position + Vector3(0, 1.0, 0) - (global_position + Vector3(0, 1.3, 0))
		_visual.set_aim(atan2(to_p.y, Vector2(to_p.x, to_p.z).length()))   # leans its aim up or down at the player
		if dist_p < SHOOT_RANGE or fight:
			_shoot()                            # bots fire on the move too; "engage" only decides when to stop
	elif dir.length() > 0.1:
		rotation.y = lerp_angle(rotation.y, atan2(-dir.x, -dir.z), 0.2)
	_report(at_goal)
	var lv := Basis(Vector3.UP, rotation.y).inverse() * velocity
	_visual.animate(delta, Vector2(velocity.x, velocity.z).length(), order.get("action", "") == "HOLD_COVER" and at_goal, false,
			not is_on_floor(), Vector2(lv.x, -lv.z), fire_timer > FIRE_RATE * 0.7)


func _offline_order() -> void:
	if player == null:
		return
	if order.is_empty() or Time.get_ticks_msec() % 1000 < 20:
		order = {"order_id": -1, "action": "ATTACK", "target": player.global_position, "hold": false, "engage": 25.0}
		_agent.target_position = player.global_position


func _report(at_goal: bool) -> void:
	# SUCCESS on arrival; FAILED if there is no path; BLOCKED if it made no progress for a while.
	if reported or link == null or order.get("order_id", -1) < 0:
		return
	var now := Time.get_ticks_msec() / 1000.0
	if at_goal:
		link.order_result(order["order_id"], bot_id, "SUCCESS")
		reported = true
		return
	if _agent.is_navigation_finished() and not _agent.is_target_reachable():
		link.order_result(order["order_id"], bot_id, "FAILED")
		reported = true
		return
	var d := global_position.distance_to(order["target"])
	if d < _best_dist - 0.5:
		_best_dist = d
		_last_progress = now
	elif now - _last_progress > STUCK_S:
		link.order_result(order["order_id"], bot_id, "BLOCKED")
		reported = true


func _sees_player() -> bool:
	if player == null or not player.alive:
		return false
	var from := global_position + Vector3(0, 1.5, 0)
	var to: Vector3 = player.global_position + Vector3(0, 1.2, 0)
	if from.distance_to(to) > SIGHT:
		return false
	var q := PhysicsRayQueryParameters3D.create(from, to, 1)
	return get_world_3d().direct_space_state.intersect_ray(q).is_empty()


func _face(p: Vector3) -> void:
	var to := p - global_position
	rotation.y = lerp_angle(rotation.y, atan2(-to.x, -to.z), 0.35)


func _shoot() -> void:
	if fire_timer > 0.0:
		return
	fire_timer = FIRE_RATE / max(0.2, fire_mult)
	var from := global_position + Vector3(0, 1.3, 0)
	var aim: Vector3 = (player.global_position + Vector3(0, 1.0, 0)) - from
	var spread := Basis(Vector3.UP, _rng.randfn(0.0, aim_noise)) * Basis(Vector3.RIGHT, _rng.randfn(0.0, aim_noise * 0.6))
	var dir := (spread * aim.normalized()).normalized()
	var q := PhysicsRayQueryParameters3D.create(from, from + dir * SIGHT, 1 | 2)
	q.exclude = [get_rid()]
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	var end: Vector3 = hit.get("position", from + dir * SIGHT)
	shots += 1
	if hit.get("collider") == player:
		hits += 1
		player.take_damage(DAMAGE, int(bot_id) if bot_id.is_valid_int() else -1, global_position)
	elif not hit.is_empty():
		var col = hit.get("collider")
		blocked_by = str(col.name) if col != null else "?"
		if col != null and col.has_method("break_hit"):
			col.break_hit(DAMAGE, end)
	if not hit.is_empty():
		Vfx.impact(_tracer_root, end, hit.get("normal", Vector3.UP), hit.get("collider") == player, _color)
	Tracer.spawn(_tracer_root, gun.muzzle_position(), end, Color(1.0, 0.45, 0.35))
	gun.kick()
	Sfx.at("rifle", gun.muzzle_position(), 0.0, 7.0, 140.0, 0.06)
	if hit.get("collider") != player and not hit.is_empty():
		Sfx.at("impact", end, -6.0, 2.5, 40.0)


func take_damage(amount: float, _source_id: int, _from: Vector3) -> float:
	if not alive:
		return 0.0
	var dealt: float = min(hp, amount)
	hp -= dealt
	_visual.flash()
	if hp <= 0.0:
		alive = false
		collision_layer = 0
		gun.visible = false
		Vfx.elim(_tracer_root, global_position + Vector3(0, 1.0, 0), _color)
	return dealt


func brain_yaw() -> float:
	return fposmod(-rad_to_deg(rotation.y), 360.0)
