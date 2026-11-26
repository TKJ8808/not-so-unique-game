# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-2ac44258d2d70b532fff
extends RefCounted
## An AI fighter's pilot: the Godot version of client/pilot.py. Every couple of seconds (sooner
## under fire) it writes the same situation report as the Pygame game and asks the fighter's model
## (through fighter_link.gd and the local AI service) for a tactic, a reason and a line to say.
## This script carries the tactic out on the navigation mesh, with a person's aim error, reaction
## time and turn speed for the chosen skill. Until the model's first answer, while it is slow, or
## without a model, simple rules pick the tactic (the same rules as Pilot._rule).

const TACTICS := ["RUSH", "FLANK", "HOLD_COVER", "SNIPE", "ADVANCE", "RETREAT", "GRAB_PICKUP"]
const LABELS := {"RUSH": "Rushing in", "FLANK": "Flanking", "HOLD_COVER": "Holding cover", "SNIPE": "Sniping",
		"ADVANCE": "Advancing carefully", "RETREAT": "Falling back", "GRAB_PICKUP": "Going for a pickup"}
const VIEW_RANGE := 110.0
const FOV_DEG := 220.0            # what it can see without turning; closer than HEARING_M it hears you
const HEARING_M := 15.0
const RADAR_S := 6.0              # every 6 s everyone learns roughly where the enemies are (as in Pilot._radar)
const LLM_QUIET_S := 8.0          # no model answer for this long: the rules decide again
const LAYER_WORLD := 1

var me                            # fighter.gd
var arena                         # arena.gd
var skill := 0.6
var profile := {}                 # the AI profile from the service ({} or kind "none": rules only)
var control_mode := "tactics"     # "tactics" (the model calls plays) or "keys" (it presses the keys)
var model_ready := false          # the service loaded the model for this fighter
var model_error := ""             # why it could not
var yield_hp_pct := 0.0           # <=0: fight to KO; >0: yields & freezes once HP% drops below threshold
var _yield_triggered := false
var cmd_order := {}               # Commander mode tactical order override from BrainLink (/v1/ws)

var tactic := "ADVANCE"
var reason := "starting out"
var source := "rules"
var tactic_t := -99.0
var llm_t := -99.0
var next_think := 0.5
var think_s := 2.5
var fail_streak := 0
var waiting := false
var asked_t := 0.0
var calls := 0
var valid := 0
var errors := 0
var latencies: Array = []
var last_error := ""
var history: Array = []           # [t, tactic, source]
var recent_lines: Array = []
var lessons: Array = []
var dealt5: Array = []            # [t, amount] in the last 5 s
var taken5: Array = []

var memory := {}                  # fighter id -> [Vector3, t]: where an enemy was last seen or heard
var visible: Array = []           # enemies in sight now
var target = null
var target_seen_t := -1.0
var last_seen_t := -99.0
var _lost_t := -99.0
var _next_hear := 0.0
var _next_ping := 0.0
var _next_look := 0.0

var aim_sigma_deg := 1.5
var reaction := 0.34
var turn_rate := 440.0            # degrees per second
var _aim_err := Vector2.ZERO      # metres to the side / up of the target's chest
var _aim_err_t := 0.0

var agent: NavigationAgent3D
var _goal = null                  # Vector3 or null (stay)
var _nav_goal := Vector3(INF, INF, INF)
var _nav_t := 0.0
var _spot = null                  # HOLD_COVER's cover spot
var _cover_goal = null            # ADVANCE's next cover spot
var _pause_until := 0.0
var _explore = null
var _explore_t := -99.0
var _flank_side := 1.0
var _flank_t := 0.0
var _strafe_side := 1.0
var _strafe_t := 0.0
var _stuck_pos := Vector3.ZERO
var _stuck_t := 0.0
var _unstick_until := 0.0
var _unstick_dir := Vector3.ZERO
var rng := RandomNumberGenerator.new()


func attach(fighter, p_arena, p_skill: float, p_profile: Dictionary, p_control: String, seed_value: int) -> void:
	me = fighter
	arena = p_arena
	skill = clampf(p_skill, 0.0, 1.0)
	profile = p_profile
	hybrid = p_control == "hybrid"
	control_mode = "keys" if hybrid else p_control      # the hybrid is key mode with the extras below
	rng.seed = seed_value
	aim_sigma_deg = 1.4 * (1.8 - 1.2 * skill)     # sim/agents.py: base aim error x (1.8 - 1.2 skill)
	reaction = 0.55 - 0.35 * skill
	turn_rate = 200.0 + 400.0 * skill
	agent = NavigationAgent3D.new()
	agent.path_desired_distance = 0.8
	agent.target_desired_distance = 1.0
	agent.radius = 0.5
	agent.height = 1.8
	me.add_child(agent)
	_flank_side = 1.0 if rng.randf() < 0.5 else -1.0
	if uses_model():
		tactic = "WAIT"                  # nothing until the model makes its first call
		reason = "waiting for the model's first call"
		source = "llm"


func set_team_id(new_team: int, new_color: Color) -> void:
	if me != null and me.has_method("set_team_id"):
		me.set_team_id(new_team, new_color)
	target = null
	visible = []
	memory.clear()


func apply_commander_order(o: Dictionary) -> void:
	var tp: Array = o.get("target_pos", [])
	if tp.size() < 3:
		return
	var act := str(o.get("action", "ATTACK"))
	cmd_order = {
		"goal": Vector3(float(tp[0]), float(tp[1]), float(tp[2])),
		"hold": bool(o.get("hold", false)),
		"action": act,
		"until": (arena.t if arena != null else 0.0) + 6.0,
	}
	tactic = act if TACTICS.has(act) else "ADVANCE"
	reason = "Commander order: " + act
	source = "llm"


func uses_model() -> bool:
	return str(profile.get("kind", "none")) != "none"


func on_respawn() -> void:
	target = null
	visible = []
	_spot = null
	_cover_goal = null
	_explore = null
	_goal = null
	_nav_goal = Vector3(INF, INF, INF)
	next_think = 0.0
	_last_move = Vector2.ZERO


func on_death(t: float, shooter) -> void:
	if not uses_model() or not model_ready or arena.link == null:
		return
	var dealt := 0.0
	for x in dealt5:
		dealt += float(x[1])
	var taken := 0.0
	for x in taken5:
		taken += float(x[1])
	arena.link.send({"type": "coach", "id": str(me.fid), "facts": {
		"t": int(round(t)),
		"tactic": tactic,
		"dealt5": int(round(dealt)),
		"taken5": int(round(taken)),
		"cause": shooter.fname if shooter != null else "?",
	}})


# ------------------------------------------------------------ the frame
func control(f, delta: float) -> void:
	var t: float = arena.t
	for ev in f.events:
		var kind: String = ev.get("kind", "")
		if kind == "damage_dealt":
			dealt5.append([t, float(ev.get("amount", 0.0))])
		elif kind == "damage_taken":
			taken5.append([t, float(ev.get("amount", 0.0))])
			var src = arena.fighter_by_id(int(ev.get("source", -1)))
			if src != null:
				memory[src.fid] = [src.global_position, t]      # you know where the shots came from
				if not key_mode() and rng.randf() < 0.25 * skill and f.parry_cooldown <= 0.0 \
						and _in_front(src.global_position, 60.0):
					f.ctrl["parry"] = true
			if t + 0.6 < next_think and dealt5.size() == 0:
				next_think = t + 0.6                          # under fire: think again soon
			if t - _sent_t > URGENT_GAP_S:
				_urgent = true                                  # key mode: ask for fresh keys
	f.events.clear()
	dealt5 = dealt5.filter(func(x): return t - float(x[0]) < 5.0)
	taken5 = taken5.filter(func(x): return t - float(x[0]) < 5.0)
	if yield_hp_pct > 0.0 and not _yield_triggered and f.alive and f.hp > 0.0 \
			and (f.hp / maxf(1.0, f.max_hp)) * 100.0 <= yield_hp_pct:
		_yield_triggered = true
		f.set_yielded(true)
		if arena != null and arena.has_method("on_unit_yielded"):
			arena.on_unit_yielded(f)
	if f.yielded:
		_hold_still(f)
		return
	_perceive(t)
	_think(t)
	if key_mode():
		_request_keys(t)
		_key_frame(f, delta, t)                              # only the model's own keys move it
		return
	if control_mode == "keys" and uses_model():
		_hold_still(f)                                       # its model is not ready yet
		return
	if tactic == "WAIT":
		_hold_still(f)                                       # no call from the model yet: do nothing
		return
	var plan := _execute(t)
	_steer(t, delta, plan)
	_aim_and_fire(t, delta)


func _hold_still(f) -> void:
	for k in ["move", "fire", "crouch", "jump", "sprint", "parry", "dash", "reload"]:
		f.ctrl[k] = Vector2.ZERO if k == "move" else false
	pressed = []


# ----------------------------------------------------------- perception
func _enemies() -> Array:
	if me.yielded or me.team == 2:
		return []
	var out := []
	for o in arena.fighters:
		if o.team != me.team and o.team != 2 and not o.yielded:
			out.append(o)
	return out


func _in_front(p: Vector3, half_deg: float) -> bool:
	var to: Vector3 = p - me.global_position
	var fwd: Vector3 = -me.global_transform.basis.z
	return absf(rad_to_deg(Vector2(fwd.x, fwd.z).angle_to(Vector2(to.x, to.z)))) <= half_deg


func los(a: Vector3, b: Vector3) -> bool:
	var q := PhysicsRayQueryParameters3D.create(a, b, LAYER_WORLD)
	return me.get_world_3d().direct_space_state.intersect_ray(q).is_empty()


func _perceive(t: float) -> void:
	if t < _next_look:
		return
	_next_look = t + 0.1
	visible = []
	var eye: Vector3 = me.eye_position()
	for e in _enemies():
		if not e.alive:
			continue
		var d: float = me.global_position.distance_to(e.global_position)
		if d > VIEW_RANGE:
			continue
		if (d < 4.0 or _in_front(e.global_position, FOV_DEG / 2.0)) and los(eye, e.chest()):
			visible.append(e)
			memory[e.fid] = [e.global_position, t]
			_vel_est[e.fid] = (_vel_est[e.fid] as Vector3).lerp(e.velocity, 0.45) if _vel_est.has(e.fid) else e.velocity
			if hybrid and not _seen.has(e.fid):
				_urgent = true                         # an enemy came into view: ask the model now
	if hybrid:
		_seen = {}
		for e in visible:
			_seen[e.fid] = true
	if t >= _next_hear:
		_next_hear = t + 1.0
		for e in _enemies():
			if e.alive and me.global_position.distance_to(e.global_position) < HEARING_M:
				memory[e.fid] = [e.global_position, t]
	if t >= _next_ping:
		_next_ping = t + RADAR_S
		for e in _enemies():
			if e.alive and not visible.has(e):
				var noisy: Vector3 = e.global_position + Vector3(rng.randf_range(-6, 6), 0, rng.randf_range(-6, 6))
				memory[e.fid] = [arena.on_nav(noisy), t]
	# the target: keep the current one while it is in sight, unless another is much closer
	var best = null
	var best_d := 1e9
	for e in visible:
		var d: float = me.global_position.distance_to(e.global_position)
		if d < best_d:
			best_d = d
			best = e
	if target != null and visible.has(target):
		if best != null and best != target and best_d < 0.6 * me.global_position.distance_to(target.global_position):
			target = best
			target_seen_t = t
	elif best != null:
		if target != best or t - _lost_t > 1.0:
			target_seen_t = t                              # a new sighting: the reaction time starts now
		target = best
	else:
		if target != null:
			_lost_t = t
		target = null
	if target != null:
		last_seen_t = t


func enemy_pos():
	# Where to go for the enemy: the one in sight, else the freshest memory of a living enemy.
	if target != null:
		return target.global_position
	var best = null
	var best_t := -1e9
	for e in _enemies():
		if e.alive and memory.has(e.fid) and float(memory[e.fid][1]) > best_t:
			best_t = float(memory[e.fid][1])
			best = memory[e.fid][0]
	return best


func _nearest_enemy():
	var best = null
	var best_d := 1e9
	for e in _enemies():
		if e.alive:
			var d: float = me.global_position.distance_to(e.global_position)
			if d < best_d:
				best_d = d
				best = e
	return best


# ------------------------------------------------------------- thinking
func _think(t: float) -> void:
	if t < next_think:
		return
	next_think = t + minf(15.0, think_s * pow(2.0, mini(fail_streak, 3)))   # a failing model is asked less often
	if uses_model() and model_ready and not waiting and control_mode == "tactics":
		waiting = true
		asked_t = t
		_asked_ms = Time.get_ticks_msec()
		calls += 1
		var rep := report(t)
		_rec_prompt("think_prompt", {"prompt": rep, "tactic": tactic, "source": source})
		arena.link.send({"type": "think", "id": str(me.fid), "report": rep})
	if not uses_model():
		# only an AI that was chosen as "Built-in playbook" plays by rules; a model's fighter
		# never falls back to them: it keeps its model's last call (or waits for the first one)
		var r: Array = _rule(t)
		if r[0] != tactic or source != "rules":
			_set_tactic(r[0], r[1], "", "rules", t)


func on_tactic(msg: Dictionary) -> void:
	var t: float = arena.t
	waiting = false
	valid += 1
	fail_streak = 0
	llm_t = t
	# from the question leaving the game to the answer arriving (the model plus the trip to the
	# AI service and, for a cloud model, to the provider and back)
	latencies.append((Time.get_ticks_msec() - _asked_ms) / 1000.0 if _asked_ms > 0 else float(msg.get("latency_s", 0.0)))
	if latencies.size() > 400:
		latencies = latencies.slice(latencies.size() - 400)
	_pace(float(latencies[-1]))
	if pace_s > 0.0:
		next_think = maxf(next_think, t + pace_s)        # tactics: the same pacing
	last_error = ""
	_set_tactic(str(msg.get("tactic", "ADVANCE")), str(msg.get("reason", "")), str(msg.get("say", "")), "llm", t)
	_rec_prompt("think_answer", {"tactic": tactic, "reason": reason, "say": str(msg.get("say", "")),
			"latency_s": snappedf(float(latencies[-1]), 0.001) if not latencies.is_empty() else 0.0})


func on_fail(msg: Dictionary) -> void:
	var err := str(msg.get("error", "the model did not answer"))
	if err.begins_with("still answering"):
		return                     # the answer in progress still comes (keys_done / tactic)
	waiting = false
	_keys_busy = false
	_briefing = false
	errors += 1
	fail_streak += 1
	last_error = err
	if hybrid and "429" in err:          # rate limited: wait, twice as long each time (up to 30 s)
		_backoff_s = clampf(maxf(2.0, _backoff_s * 2.0), 2.0, 30.0)
		_backoff_until = arena.t + _backoff_s
	_rec_prompt("fail", {"error": err})


func _set_tactic(new_tactic: String, new_reason: String, line: String, src: String, t: float) -> void:
	if not TACTICS.has(new_tactic):
		return
	if new_tactic != tactic:
		tactic_t = t
		_cover_goal = null
		_spot = null
	tactic = new_tactic
	reason = new_reason
	source = src
	history.append([snappedf(t, 0.1), new_tactic, src])
	_rec_prompt("tactic_change", {"tactic": new_tactic, "reason": new_reason, "source": src, "say": line})
	if line != "":
		var repeat := false
		for s in recent_lines:
			if _similar(line, s):
				repeat = true
		if not repeat:
			me.say(line)
			arena.on_say(me, line)
		recent_lines.append(line)
		if recent_lines.size() > 5:
			recent_lines = recent_lines.slice(recent_lines.size() - 5)


func _similar(a: String, b: String) -> bool:
	# The same idea as brain.llm.commander.similar_line: mostly the same words.
	var wa := _words(a)
	var wb := _words(b)
	if wa.is_empty() or wb.is_empty():
		return false
	var common := 0
	for w in wa:
		if wb.has(w):
			common += 1
	return float(common) / float(maxi(wa.size(), wb.size())) >= 0.7


func _words(s: String) -> Array:
	var out := []
	for w in s.to_lower().replace(",", " ").replace(".", " ").replace("!", " ").replace("?", " ").split(" ", false):
		if not out.has(w):
			out.append(w)
	return out


func _rule(t: float) -> Array:
	var near = _nearest_enemy()
	var d := 999.0
	if near != null:
		d = me.global_position.distance_to(near.global_position)
		if d < VIEW_RANGE and los(me.eye_position(), near.chest()):
			last_seen_t = t
	var picks: Array = arena.pickup_list()
	var has_ammo := false
	var has_health := false
	for p in picks:
		has_ammo = has_ammo or p["ptype"] == "ammo"
		has_health = has_health or p["ptype"] == "health"
	if me.ammo + me.reserve <= 0 and has_ammo:
		return ["GRAB_PICKUP", "out of ammo"]
	if me.hp < 35:
		return ["GRAB_PICKUP", "low health, find a medkit"] if has_health else ["RETREAT", "low health"]
	if near != null and near.hp < 40 and d < 50:
		return ["RUSH", "they are weak"]
	if d < 18:
		return ["RUSH", "close range"]
	if t - tactic_t < 6.0 and tactic in ["FLANK", "HOLD_COVER", "ADVANCE", "SNIPE"]:
		return [tactic, reason]
	if d < 45:
		if t - last_seen_t > 6.0:
			return ["ADVANCE", "go find them"]
		return ["FLANK", "find an angle"] if rng.randf() < 0.5 else ["HOLD_COVER", "hold and trade"]
	return ["ADVANCE", "move up carefully"]


# -------------------------------------------------------------- report
static func compass(dx: float, dz: float) -> String:
	# North is -z, as in the Pygame game (client/pilot.py compass).
	var ang := fposmod(rad_to_deg(atan2(dx, -dz)), 360.0)
	return ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][int((ang + 22.5) / 45.0) % 8]


func report(t: float) -> String:
	var left := maxf(0.0, arena.round_s - t)
	var goal := "Most kills wins." if arena.kills_to_win <= 0 else ("First to %d kills wins." % arena.kills_to_win)
	var lines := ["Time left %d:%02d. %s" % [int(left) / 60, int(left) % 60, goal]]
	var score := []
	for f in arena.fighters:
		score.append("\"%s\" %d" % [f.fname, f.kills])
	lines.append("Kills: %s." % ", ".join(score))
	var ammo := "%d/%d ammo" % [me.ammo, me.reserve]
	if me.ammo + me.reserve <= 0:
		ammo += ", ALL GUNS EMPTY: get the ammo pickup or fight up close"
	var cover := "near cover" if arena.near_cover(me.global_position) else "in the open"
	var held := maxi(0, int(t - maxf(tactic_t, 0.0)))
	if tactic == "WAIT":
		lines.append("Yourself (\"%s\"): health %d/100, rifle %s, %s. No tactic yet." % [me.fname, int(me.hp), ammo, cover])
	else:
		lines.append("Yourself (\"%s\"): health %d/100, rifle %s, %s. Current tactic %s for %d s." % [me.fname, int(me.hp),
				ammo, cover, tactic, held])
	var enemies := _enemies()
	enemies.sort_custom(func(a, b): return me.global_position.distance_to(a.global_position) < me.global_position.distance_to(b.global_position))
	for e in enemies.slice(0, 3):
		var who := "Enemy \"%s\" (%s)" % [e.fname, "human player" if e.is_human and e.brain == null else "AI"]
		if not e.alive:
			lines.append("%s: down, respawning." % who)
			continue
		var off: Vector3 = e.global_position - me.global_position
		if visible.has(e):
			lines.append("%s: visible, %d m to the %s, health about %d." % [who, int(round(Vector2(off.x, off.z).length())),
					compass(off.x, off.z), int(round(e.hp / 10.0) * 10)])
		elif memory.has(e.fid):
			var m: Vector3 = memory[e.fid][0]
			var mo: Vector3 = m - me.global_position
			lines.append("%s: not visible; last known %d m %s, %d s ago." % [who, int(round(Vector2(mo.x, mo.z).length())),
					compass(mo.x, mo.z), int(round(t - float(memory[e.fid][1])))])
		else:
			lines.append("%s: position unknown." % who)
	var pk: Array = arena.pickup_list()
	pk.sort_custom(func(a, b): return me.global_position.distance_to(a["pos"]) < me.global_position.distance_to(b["pos"]))
	if not pk.is_empty():
		var parts := []
		for p in pk.slice(0, 3):
			var o: Vector3 = p["pos"] - me.global_position
			parts.append("%s %d m %s" % [p["ptype"], int(round(Vector2(o.x, o.z).length())), compass(o.x, o.z)])
		lines.append("Pickups: %s." % "; ".join(parts))
	var dealt := 0.0
	for x in dealt5:
		dealt += float(x[1])
	var taken := 0.0
	for x in taken5:
		taken += float(x[1])
	lines.append("Last 5 s: you dealt %d damage and took %d." % [int(dealt), int(taken)])
	if not lessons.is_empty():
		lines.append("Coach lessons: " + " | ".join(lessons))
	if not recent_lines.is_empty():
		var q := []
		for s in recent_lines:
			q.append("\"%s\"" % s)
		lines.append("Your recent lines (do not repeat): " + " | ".join(q))
	lines.append("Choose your tactic now.")
	return "\n".join(lines)


# ------------------------------------------------------- the tactics
func _explore_point(t: float) -> Vector3:
	var p: Vector3 = me.global_position
	if _explore == null or t - _explore_t > 10.0 or p.distance_to(_explore) < 4.0:
		_explore = arena.zone_point(5.0, arena.zone_radius, rng)
		_explore_t = t
	return _explore


func _cover_points_near(p: Vector3, radius: float) -> Array:
	var out := []
	for c in arena.world.cover_points:
		if p.distance_to(c) < radius:
			out.append(c)
	return out


func _execute(t: float) -> Dictionary:
	# Where to go and how: {"goal": Vector3 or null, "sprint", "crouch", "hold"} ("hold": stand still to shoot).
	var p: Vector3 = me.global_position
	if control_mode == "commander_squad" and not cmd_order.is_empty() and t <= float(cmd_order.get("until", -1.0)):
		var g: Vector3 = cmd_order["goal"]
		var h: bool = bool(cmd_order.get("hold", false)) and p.distance_to(g) < 2.0
		return {"goal": null if h else g, "sprint": p.distance_to(g) > 15.0 and target == null,
				"crouch": h and target == null, "hold": h and target != null}
	var e = enemy_pos()
	var d: float = p.distance_to(e) if e != null else 999.0
	var sees: bool = target != null
	var out := {"goal": null, "sprint": false, "crouch": false, "hold": false}
	match tactic:
		"RUSH":
			if e == null:
				out["goal"] = _explore_point(t)
			elif sees and d < 7.0:
				if t >= _strafe_t:
					_strafe_t = t + rng.randf_range(0.8, 1.6)
					_strafe_side = -_strafe_side
				var to: Vector3 = (e - p).normalized()
				out["goal"] = p + Vector3(-to.z, 0, to.x) * 3.0 * _strafe_side
			else:
				out["goal"] = e
				out["sprint"] = d > 15.0
		"FLANK":
			if e == null:
				out["goal"] = _explore_point(t)
			else:
				if t >= _flank_t:
					_flank_t = t + 9.0
					_flank_side = -_flank_side if rng.randf() < 0.35 else _flank_side
				var to: Vector3 = (e - p)
				to.y = 0
				to = to.normalized()
				var side := Vector3(-to.z, 0, to.x) * _flank_side
				var g: Vector3 = e + side * 13.0 - to * 6.0
				if p.distance_to(g) < 3.0 or (sees and d < 14.0):
					g = e + side * 4.0                         # on their side now: close in
				out["goal"] = g
				out["sprint"] = not sees and d > 20.0
		"HOLD_COVER":
			if _spot == null or p.distance_to(_spot) > 45.0:
				_spot = _best_cover(p, e, 30.0, false)
			if _spot == null:
				out["goal"] = e if e != null and d > 25.0 else null
				out["hold"] = sees
			elif p.distance_to(_spot) > 1.2:
				out["goal"] = _spot
				out["sprint"] = p.distance_to(_spot) > 10.0 and not sees
			else:
				out["hold"] = true
				out["crouch"] = not sees or me.reload_timer > 0.0    # duck, stand up to shoot
		"SNIPE":
			if e == null:
				out["goal"] = _explore_point(t)
			elif d < 25.0:
				var away: Vector3 = (p - e)
				away.y = 0
				out["goal"] = arena.on_nav(p + away.normalized() * 10.0)
			elif d > 50.0 or not sees:
				out["goal"] = e
			else:
				out["hold"] = true
				out["crouch"] = me.reload_timer > 0.0
		"ADVANCE":
			if e == null:
				out["goal"] = _explore_point(t)
			elif t < _pause_until:
				out["hold"] = true
				out["crouch"] = not sees
			else:
				if _cover_goal == null or p.distance_to(_cover_goal) < 1.3:
					if _cover_goal != null:
						_pause_until = t + rng.randf_range(1.0, 2.0)   # a moment at each piece of cover
					_cover_goal = _best_cover(p, e, 22.0, true)
				if _cover_goal != null:
					out["goal"] = _cover_goal
				elif d > 15.0:
					out["goal"] = e
				else:
					out["hold"] = sees
		"RETREAT":
			var hp_goal = _pickup_goal(true)
			if hp_goal != null:
				out["goal"] = hp_goal
			else:
				var best = null
				var best_s := -1e9
				for c in _cover_points_near(p, 40.0):
					if p.distance_to(c) > 8.0:
						var s: float = c.distance_to(e) if e != null else -p.distance_to(c)
						if s > best_s:
							best_s = s
							best = c
				out["goal"] = best
			out["sprint"] = true
		"GRAB_PICKUP":
			var g = _pickup_goal(false)
			out["goal"] = g if g != null else (e if e != null else _explore_point(t))
			out["sprint"] = not sees
	return out


func _best_cover(p: Vector3, e, radius: float, toward: bool):
	# HOLD_COVER: the nearest cover. ADVANCE (toward): the cover that gets closest to the enemy
	# while being at least 6 m nearer to them than here.
	var best = null
	var best_s := 1e9
	var d_now: float = p.distance_to(e) if e != null else 0.0
	for c in _cover_points_near(p, radius):
		var s: float
		if toward:
			if e == null or c.distance_to(e) > d_now - 6.0 or c.distance_to(e) < 8.0:
				continue
			s = c.distance_to(e) + 0.5 * p.distance_to(c)
		else:
			s = p.distance_to(c) + (0.0 if e == null else maxf(0.0, 12.0 - c.distance_to(e)) * 3.0)
		if s < best_s:
			best_s = s
			best = c
	return best


func _pickup_goal(health_only: bool):
	var p: Vector3 = me.global_position
	var low_ammo: bool = me.ammo + me.reserve < 20
	var best = null
	var best_s := -1e9
	for k in arena.pickup_list():
		if health_only and k["ptype"] != "health":
			continue
		var s: float = -p.distance_to(k["pos"]) + (60.0 if k["ptype"] == "health" and me.hp < 70 else 0.0) \
				+ (60.0 if k["ptype"] == "ammo" and low_ammo else 0.0) \
				+ (25.0 if k["ptype"] in ["shield", "speed", "triple_shot"] else 0.0)
		if s > best_s:
			best_s = s
			best = k["pos"]
	return best


# ------------------------------------------------------------ moving
func _steer(t: float, delta: float, plan: Dictionary) -> void:
	var f = me
	var p: Vector3 = f.global_position
	var goal = plan["goal"]
	var hold: bool = plan["hold"] and target != null
	f.ctrl["crouch"] = plan["crouch"]
	f.ctrl["sprint"] = plan["sprint"] and target == null
	f.ctrl["jump"] = false
	var dir := Vector3.ZERO
	if t < _unstick_until:
		dir = _unstick_dir
	elif goal != null and not hold and p.distance_to(goal) > 1.0:
		if goal.distance_to(_nav_goal) > 1.5 or t - _nav_t > 1.0:
			_nav_goal = goal
			_nav_t = t
			agent.target_position = goal
		var nxt := agent.get_next_path_position()
		dir = nxt - p
		dir.y = 0.0
		if dir.length() < 0.05:
			dir = goal - p
			dir.y = 0.0
		dir = dir.normalized()
	# stuck: barely moved in 1.5 s while trying to: jump and step sideways for a moment
	if dir.length() > 0.1:
		if t - _stuck_t > 1.5:
			if p.distance_to(_stuck_pos) < 0.6 and t >= _unstick_until:
				f.ctrl["jump"] = true
				var side := Vector3(-dir.z, 0, dir.x) * (1.0 if rng.randf() < 0.5 else -1.0)
				_unstick_dir = (side - dir * 0.5).normalized()
				_unstick_until = t + 0.7
				_nav_goal = Vector3(INF, INF, INF)
				_explore = null
			_stuck_pos = p
			_stuck_t = t
	else:
		_stuck_pos = p
		_stuck_t = t
	var local := Basis(Vector3.UP, f.rotation.y).inverse() * dir
	f.ctrl["move"] = Vector2(local.x, local.z)
	if target == null:
		# nothing to shoot: look where it goes, or toward the last known enemy while it waits
		var look: Vector3 = dir
		if look.length() < 0.1:
			var e = enemy_pos()
			if e != null:
				look = e - p
		if Vector2(look.x, look.z).length() > 0.1:
			_turn_toward(atan2(-look.x, -look.z), 0.0, delta * 0.6)


func _turn_toward(yaw: float, pitch: float, delta: float) -> void:
	var lim := deg_to_rad(turn_rate) * delta
	var dy := wrapf(yaw - me.rotation.y, -PI, PI)
	me.rotation.y += clampf(dy, -lim, lim)
	me.pitch += clampf(pitch - me.pitch, -lim, lim)


# ------------------------------------------------------------ shooting
func _aim_and_fire(t: float, delta: float) -> void:
	var f = me
	f.ctrl["fire"] = false
	if f.ammo == 0 and f.reserve > 0:
		f.ctrl["reload"] = true
	elif target == null and f.ammo < 10 and f.reserve > 0:
		f.ctrl["reload"] = true
	if target == null or not target.alive:
		return
	var eye: Vector3 = f.eye_position()
	var c: Vector3 = target.chest()
	var d := eye.distance_to(c)
	if t >= _aim_err_t:
		# a person's aim: off by a few degrees (less for a better player), corrected a few times a second
		var sigma := d * tan(deg_to_rad(aim_sigma_deg)) + 0.12 * (1.6 - skill)
		_aim_err = Vector2(rng.randfn(0.0, sigma), rng.randfn(0.0, sigma * 0.6))
		_aim_err_t = t + rng.randf_range(0.25, 0.4)
	var to := c - eye
	var side := Vector3(-to.z, 0, to.x).normalized()
	var aim_at: Vector3 = c + side * _aim_err.x + Vector3.UP * _aim_err.y
	var a := aim_at - eye
	var want_yaw := atan2(-a.x, -a.z)
	var want_pitch := atan2(a.y, Vector2(a.x, a.z).length())
	_turn_toward(want_yaw, want_pitch, delta)
	var err := absf(wrapf(want_yaw - f.rotation.y, -PI, PI)) + absf(want_pitch - f.pitch)
	var reacted := t - target_seen_t >= reaction
	var tol := deg_to_rad(maxf(2.0, minf(14.0, rad_to_deg(atan2(0.32, maxf(d, 0.5))))))
	f.ctrl["fire"] = reacted and err < tol and visible.has(target) and f.reload_timer <= 0.0


var _asked_ms := 0
var _key_sent_ms := 0
var pace_s := 0.0                 # cloud models: seconds to wait after an answer before the next request
var _done_t := -99.0
var _best_answer := 99.0
const PACE_MAX_S := 6.0


func _pace(answer_s: float) -> void:
	# Cloud providers slow a key down when it asks too often (Gemini's free tier: a few quick answers,
	# then ~11 s each). An answer much slower than this model's best means "too often": wait twice as
	# long between requests (up to 6 s); fast answers again: wait less. Local models are never paced.
	if str(profile.get("kind", "")) != "cloud":
		return
	_best_answer = minf(_best_answer, answer_s)
	if answer_s > maxf(3.0, _best_answer * 3.0):
		pace_s = clampf(maxf(1.0, pace_s * 2.0), 0.0, PACE_MAX_S)
	elif answer_s < maxf(1.5, _best_answer * 1.5):
		pace_s = maxf(0.0, pace_s * 0.75 - 0.1)
var _first_seen := false
var key_totals: Array = []        # seconds for each whole key answer (key mode)


func latency() -> Dictionary:
	# How fast this fighter's model answers, measured in the game (see on_tactic / on_key):
	# what: "answer" (tactics) or "first key" (key mode); last, median (p50), p95, best, n
	# answers, recent (the last 24, for the card's graph); total_p50: whole key answers.
	var keys_mode := control_mode == "keys"
	var src: Array = key_latencies if keys_mode else latencies
	var out := {"what": "first key" if keys_mode else "answer", "n": src.size(), "recent": src.slice(maxi(0, src.size() - 24))}
	if src.is_empty():
		return out
	var s := src.duplicate()
	s.sort()
	out["last"] = float(src[-1])
	out["p50"] = float(s[s.size() / 2])
	out["p95"] = float(s[mini(s.size() - 1, int(0.95 * s.size()))])
	out["best"] = float(s[0])
	if keys_mode and not key_totals.is_empty():
		var tt := key_totals.duplicate()
		tt.sort()
		out["total_p50"] = float(tt[tt.size() / 2])
	return out


static func seconds(x: float) -> String:
	return ("%d ms" % int(round(x * 1000.0))) if x < 1.0 else ("%.1f s" % x)


func stats() -> Dictionary:
	if control_mode == "keys" and uses_model():
		return key_stats()
	var lat := latencies.duplicate()
	lat.sort()
	var llm_n := 0
	for h in history:
		if h[2] == "llm":
			llm_n += 1
	return {"calls": calls, "valid": valid, "errors": errors, "p50_s": snappedf(float(lat[lat.size() / 2]), 0.01) if not lat.is_empty() else null,
			"last_error": last_error, "llm_share": snappedf(float(llm_n) / float(maxi(1, history.size())), 0.01)}


# ================================================================ key mode
# "Presses every key" (client/key_pilot.py): the model sees a short situation and answers with up
# to six key presses ("R R M S S Q+S"), streamed: each key is pressed the moment the model writes
# it. There is no scripted aim, movement or tactic while its keys drive the fighter. The only help
# is what any shooter does by itself: reload an empty gun, and the gun follows the ground up and
# down (the AI keyboard has no look-up/down key; the Pygame arena is flat).
# Two things cover the model's delay (off with --keys-v1, to compare):
#  - the aim hints lead a moving enemy by the time the answer's keys will take to arrive
#    (_lead_s), so the shot goes where the enemy will be, not where it was when we asked;
#  - out of keys, the fighter keeps its last move (a strafe, say) for up to GLIDE_S while there is
#    room, instead of stopping dead. It still never shoots or turns without the model.
# Out of keys for 0.3 s or more counts as "not the model" on the card and in the results.

const KEYS := {"U": ["↑", 6], "D": ["↓", 6], "L": ["←", 1], "R": ["→", 1], "N": ["‹", 1], "M": ["›", 1],
		"Q": ["Q", 6], "E": ["E", 6], "J": ["␣", 1], "X": ["⇧", 4], "C": ["C", 10], "K": ["K", 1],
		"S": ["S", 3], "W": ["wait", 5]}         # letter -> [key cap, steps the press lasts at 20 Hz]
const KEYBOARD := ["Q", "U", "E", "L", "N", "D", "M", "R", "J", "X", "C", "K", "S"]   # on-screen order
const TURNS := {"L": -10.0, "R": 10.0, "N": -2.0, "M": 2.0}     # degrees, + = to the right
const KEY_STEP_S := 0.05
const MAX_PRESSES := 6
const URGENT_GAP_S := 0.6          # taking damage asks for fresh keys at most this often
const STANDIN_AFTER_S := 0.3       # no keys for this long: the playbook moves the fighter
const KEYS_LOST_S := 6.0           # an answer with no news for this long is given up (local models)
const CLOUD_LOST_S := 25.0         # ... and for cloud models, which providers may slow down
const LEAD_EXTRA_S := 0.15         # after the first key: the aim keys and the shot that follow it
const LEAD_MAX_S := 0.8            # longer guesses about where someone runs are mostly wrong
const GLIDE_S := 1.0               # out of keys: keep the last move this long (when there is room)
const GLIDE_ROOM_M := 2

var pressed: Array = []            # keys held right now (lit on the card)
var recent_keys: Array = []        # the last keys pressed, as key caps
var key_counts := {}
var key_calls := 0
var key_valid := 0
var keys_sent := 0
var key_latencies: Array = []      # seconds to the first key of each answer
var briefed_s := -1.0
var model_s := 0.0                 # time the model's keys drove the fighter
var standin_s := 0.0               # time the playbook stood in
var standing_in := false
var _queue: Array = []             # presses waiting: {"keys": [...], "left": seconds, "started": bool}
var _current = null
var _answer := -1
var _keys_busy := false
var _urgent := true
var _sent_t := -99.0
var _ema_first := 0.4
var _idle_since := -1.0
var _last_key_t := -99.0
var _last_move := Vector2.ZERO     # the last move the model's keys made (kept while out of keys)
var glide_s := 0.0                 # time spent keeping that move

# "Hybrid" control (docs/report/arch_compare/r3/findings.md): key mode, and out of keys the model's
# own last move for HYB_CACHE_AFTER_S, then a cached FIRST ACTION of this model for a similar
# situation (server/answer_base.py: nearest neighbours, trusted per situation type by shadow checks
# against every live answer), then standing still. The live answer always replaces a cached one.
# Requests go out at once on events (an enemy comes into view, damage, respawn) and back off after
# HTTP 429. Never the playbook.
const HYB_L1_AFTER_S := 0.12
const HYB_CACHE_AFTER_S := 0.4
var hybrid := false
var cache_s := 0.0                 # time cached answers drove the fighter
var cache_served := 0
var _feats := {}                   # the last situation as numbers (for the answer base)
var _hint_keys: Array = []         # aim keys toward the enemy that matters, from the last situation
var _last_sig := ""                # current AnswerCache signature bucket for L1 hot lookup
var _l1_cache := {}                # in-process L1 cache: sig -> head ("AIM S", "U", ...)
var _cache_asked := false          # asked the answer base during this gap
var _cache_sig_asked := ""         # signature that triggered the last L2 lookup
var _from_cache := false           # the presses in the queue came from the answer base
var _cache_tier := ""              # "L1" or "L2" for current cached queue
var _answer_keys: Array = []       # streamed key tokens collected for the current LLM reply
var _backoff_s := 0.0
var _backoff_until := -1.0
var _seen := {}                    # enemy fid -> true while in view
var _vel_est := {}                 # enemy fid -> smoothed velocity Vector3 (alpha-beta tracker)
var _briefing := false             # true while waiting on initial brief() warm-up


func key_mode() -> bool:
	return control_mode == "keys" and uses_model() and model_ready


func brief() -> void:
	# Before the match: the model reads the rules and examples once (llama.cpp keeps them cached).
	_keys_busy = true
	_briefing = true
	_sent_t = maxf(0.0, arena.t)
	_last_key_t = _sent_t
	arena.link.send({"type": "brief", "id": str(me.fid)})


func on_briefed(msg: Dictionary) -> void:
	_keys_busy = false
	_briefing = false
	briefed_s = float(msg.get("s", 0.0))


func on_key(msg: Dictionary) -> void:
	var key := str(msg.get("key", ""))
	if not KEYS.has(key):
		return
	_last_key_t = arena.t
	if not _first_seen and _key_sent_ms > 0:
		_first_seen = true                     # the first key of this answer reached the game
		key_latencies.append((Time.get_ticks_msec() - _key_sent_ms) / 1000.0)
		_ema_first = 0.7 * _ema_first + 0.3 * float(key_latencies[-1])
		if key_latencies.size() > 400:
			key_latencies = key_latencies.slice(key_latencies.size() - 400)
	var aid := int(msg.get("answer", 0))
	var chord := bool(msg.get("chord", false))
	if aid != _answer:
		_answer = aid
		_queue.clear()                 # the press in progress finishes; the rest is replaced
		_from_cache = false            # a live answer always replaces a cached one
		_cache_tier = ""
		_answer_keys = []
	_answer_keys.append(("+" if chord else "") + key)
	var last = _queue.back() if not _queue.is_empty() else _current
	if chord and last != null:
		last["keys"].append(key)
		last["left"] = maxf(float(last["left"]), KEYS[key][1] * KEY_STEP_S)
	else:
		_queue.append({"keys": [key], "left": KEYS[key][1] * KEY_STEP_S, "started": false})
	recent_keys.append(("+" if chord else "") + str(KEYS[key][0]))
	if recent_keys.size() > 10:
		recent_keys = recent_keys.slice(recent_keys.size() - 10)
	key_counts[key] = int(key_counts.get(key, 0)) + 1


func on_keys_done(msg: Dictionary) -> void:
	_keys_busy = false
	_briefing = false
	var n := int(msg.get("n", 0))
	var fb := bool(msg.get("cache_fallback", false))
	var err_msg := str(msg.get("error", ""))
	if fb:
		cache_served += 1
		_from_cache = true
		_cache_tier = "KNN"
	if n > 0:
		key_valid += 1
		keys_sent += n
		if fb and err_msg != "":
			last_error = err_msg
			errors += 1
			fail_streak += 1
			if err_msg.find("429") != -1 or err_msg.to_lower().find("rate") != -1:
				_backoff_s = minf(12.0, maxf(1.5, _backoff_s * 2.0))
		else:
			last_error = ""
			_backoff_s = 0.0
		if not fb and _key_sent_ms > 0:
			key_totals.append((Time.get_ticks_msec() - _key_sent_ms) / 1000.0)   # the whole answer
			if key_totals.size() > 400:
				key_totals = key_totals.slice(key_totals.size() - 400)
			_pace(float(key_totals[-1]))
	else:
		last_error = "answer had no keys"
	_done_t = arena.t
	_rec_prompt("keys_answer", {"answer_id": _answer, "keys": _answer_keys.duplicate(), "n": n,
			"first_s": snappedf(float(key_latencies[-1]), 0.001) if not key_latencies.is_empty() else null,
			"total_s": snappedf(float(key_totals[-1]), 0.001) if not key_totals.is_empty() else null,
			"error": last_error})


func _play_cached(head: String, tier := "L2") -> bool:
	if head == "" or _current != null or not _queue.is_empty():
		return false
	for tok in head.split(" ", false):
		var ks: Array = _hint_keys if tok == "AIM" else [tok.trim_prefix("+")]
		for k in ks:
			if KEYS.has(k):
				_queue.append({"keys": [k], "left": KEYS[k][1] * KEY_STEP_S, "started": false})
	if _queue.is_empty():
		return false
	_answer = -2                       # the next live answer replaces these presses
	_from_cache = true
	_cache_tier = tier
	cache_served += 1
	return true


func on_cached(msg: Dictionary) -> void:
	# Hybrid L2 reply: sync L1 hot table and play immediately if still out of keys.
	var head := str(msg.get("head", ""))
	var sig := str(msg.get("sig", ""))
	if sig != "":
		if head != "":
			_l1_cache[sig] = head
		else:
			_l1_cache.erase(sig)
	var played := _play_cached(head, "L2")
	_rec_prompt("cache_l2", {"sig": sig, "head": head, "played": played, "hint_keys": _hint_keys.duplicate()})


func on_cache_sync(msg: Dictionary) -> void:
	var sig := str(msg.get("sig", ""))
	var head := str(msg.get("head", ""))
	if sig != "":
		if head != "":
			_l1_cache[sig] = head
		else:
			_l1_cache.erase(sig)
		_rec_prompt("cache_sync", {"sig": sig, "head": head})


func on_lesson(msg: Dictionary) -> void:
	var s := str(msg.get("lesson", "")).strip_edges()
	if s == "" or (not lessons.is_empty() and str(lessons[-1]) == s):
		return
	lessons.append(s)
	if lessons.size() > 3:
		lessons = lessons.slice(lessons.size() - 3)


func _remaining_s() -> float:
	var s: float = float(_current["left"]) if _current != null else 0.0
	for p in _queue:
		s += float(p["left"])
	return s


func _request_keys(t: float) -> void:
	if _keys_busy:
		# a cloud provider may hold answers back (rate limits: Gemini's free tier answers in ~11 s after
		# a few quick requests), so cloud models get much longer before an answer counts as lost
		var lost := maxf(KEYS_LOST_S if str(profile.get("kind", "")) != "cloud" else CLOUD_LOST_S, _ema_first * 5.0)
		if _briefing:
			lost = maxf(lost, 45.0)            # cold CPU prefix eval (~1882 tokens) needs >25 s once per engine
		if t - _sent_t > lost and t - _last_key_t > lost:
			# no key and no end of answer for this long: drop that answer and ask again
			arena.link.send({"type": "cancel", "id": str(me.fid)})
			_keys_busy = false
			_briefing = false
			_urgent = true
			if not _first_seen and _key_sent_ms > 0:
				var waited := (Time.get_ticks_msec() - _key_sent_ms) / 1000.0
				key_latencies.append(waited)   # at least this slow
				_ema_first = clampf(maxf(_ema_first, waited), 0.1, 4.0)
			last_error = "no answer for %d s; asking again" % int(lost)
			return
		if not _briefing and _urgent and t - _sent_t > URGENT_GAP_S and _ema_first < 1.0:
			arena.link.send({"type": "cancel", "id": str(me.fid)})   # a fast model's old answer: ask again
			_urgent = false
		return
	var lead := clampf(_ema_first * 1.3, 0.1, 1.5)       # ask before the keys run out
	if pace_s > 0.0 and t - _done_t < pace_s and not (hybrid and _urgent):
		return                                           # a cloud model that is being slowed down: wait
	if hybrid and t < _backoff_until:
		return                                           # the provider said 429: wait before asking again
	if _urgent or _remaining_s() <= lead:
		_keys_busy = true
		_sent_t = t
		_key_sent_ms = Time.get_ticks_msec()
		_first_seen = false
		_urgent = false
		key_calls += 1
		if arena.args.has("debug-keys"):
			print("KEYS_SEND t=%.2f link=%s remaining=%.2f" % [t, arena.link.state, _remaining_s()])
		var sit := situation(t)
		var msg := {"type": "keys", "id": str(me.fid), "situation": sit}
		if hybrid:
			msg["feats"] = _feats                        # the answer base checks itself against this answer
			msg["hint_keys"] = _hint_keys
		_rec_prompt("keys_prompt", {"prompt": sit, "sig": _last_sig, "feats": _feats.duplicate(),
				"hint_keys": _hint_keys.duplicate()})
		arena.link.send(msg)


func _key_frame(f, delta: float, t: float) -> bool:
	# Press the model's keys for this frame. False: no keys for a while, the playbook drives.
	if _current == null or float(_current["left"]) <= 0.0:
		_current = _queue.pop_front() if not _queue.is_empty() else null
	if _current != null:
		_idle_since = -1.0
		_cache_asked = false
		_cache_sig_asked = ""
	elif _idle_since < 0.0:
		_idle_since = t
		_from_cache = false
	if _current == null:
		# out of keys while the model thinks: check L1 hot cache first, else ask L2 async after gap
		var idle := t - _idle_since
		if hybrid and idle >= HYB_L1_AFTER_S:
			situation(t)
			var l1_head := str(_l1_cache.get(_last_sig, ""))
			if l1_head != "" and _play_cached(l1_head, "L1"):
				_rec_prompt("cache_l1", {"sig": _last_sig, "head": l1_head, "hint_keys": _hint_keys.duplicate()})
				_current = _queue.pop_front()
		if _current == null:
			if hybrid and _cache_sig_asked != _last_sig:
				_cache_asked = false         # situation changed: allow fresh L2 lookup
			if hybrid and idle >= HYB_CACHE_AFTER_S and not _cache_asked:
				_cache_asked = true          # async L2 lookup (on_cached updates L1 too)
				_cache_sig_asked = _last_sig
				situation(t)
				var cache_msg := {"type": "cache", "id": str(me.fid), "feats": _feats}
				if fail_streak > 0:
					cache_msg["fallback"] = true
				arena.link.send(cache_msg)
			_hold_still(f)
			_level_gun(f, delta)
			var glide := _glide_move(idle)
			if glide != Vector2.ZERO:
				f.ctrl["move"] = glide
				glide_s += delta
			standing_in = idle >= STANDIN_AFTER_S
			if standing_in:
				standin_s += delta           # counted as "not the model" on the card
			else:
				model_s += delta             # a short gap between answers
			return true
		_idle_since = -1.0
		_cache_asked = false
		_cache_sig_asked = ""
	standing_in = false
	if _from_cache:
		cache_s += delta                         # the model's own earlier answer, not a live one
	else:
		model_s += delta
	for k in ["move", "fire", "crouch", "jump", "sprint", "parry", "dash"]:
		f.ctrl[k] = Vector2.ZERO if k == "move" else false
	_level_gun(f, delta)
	var keys: Array = _current["keys"]
	var first: bool = not _current["started"]
	_current["started"] = true
	var fwd := (1.0 if keys.has("U") else 0.0) - (1.0 if keys.has("D") else 0.0)
	var strafe := (1.0 if keys.has("E") else 0.0) - (1.0 if keys.has("Q") else 0.0)
	if keys.has("X") and fwd == 0.0 and strafe == 0.0:
		fwd = 1.0                            # a dash on its own goes forward
	f.ctrl["move"] = Vector2(strafe, -fwd)
	_last_move = f.ctrl["move"]              # a press without a move (shoot, wait) ends the glide too
	f.ctrl["fire"] = keys.has("S")
	f.ctrl["crouch"] = keys.has("C")
	if first:
		var turn := 0.0
		for k in keys:
			turn += float(TURNS.get(k, 0.0))
		f.rotation.y -= deg_to_rad(turn)    # + is a right turn; Godot's yaw grows to the left
		f.ctrl["jump"] = keys.has("J")
		f.ctrl["parry"] = keys.has("K")
		f.ctrl["dash"] = keys.has("X")
	_current["left"] = float(_current["left"]) - delta
	pressed = keys.duplicate()
	if f.ammo == 0 and f.reserve > 0:
		f.ctrl["reload"] = true              # an empty gun reloads by itself
	return true


func _glide_move(idle: float) -> Vector2:
	# The last move of the model's keys, kept while out of keys (a moving target is harder to hit),
	# for up to GLIDE_S and only while there are GLIDE_ROOM_M metres of room that way.
	if arena.args.has("keys-v1") or _last_move == Vector2.ZERO or idle >= GLIDE_S:
		return Vector2.ZERO
	var side := rad_to_deg(atan2(_last_move.x, -_last_move.y))    # move = (strafe, -forward)
	if _free(_yaw_deg() + side) < GLIDE_ROOM_M:
		return Vector2.ZERO
	return _last_move


func _lead_s() -> float:
	# How far ahead the aim hints look: the answer's first key arrives after about _ema_first (as
	# measured in this match), and its aim keys and shot follow within LEAD_EXTRA_S.
	if arena.args.has("keys-v1"):
		return 0.0
	return clampf(_ema_first + LEAD_EXTRA_S, 0.0, LEAD_MAX_S)


func _led_bearing(e) -> float:
	# The enemy's bearing when the model's shot goes out: smoothed velocity, capped by distance so
	# close-range targets are never projected metres past their body.
	var d: float = me.global_position.distance_to(e.global_position)
	var lead := minf(_lead_s(), maxf(0.05, d / 16.0))
	var ev: Vector3 = _vel_est.get(e.fid, e.velocity)
	var mv: Vector3 = me.velocity
	var at: Vector3 = e.global_position + Vector3(ev.x, 0.0, ev.z) * lead
	var from: Vector3 = me.global_position + Vector3(mv.x, 0.0, mv.z) * lead
	var o: Vector3 = at - from
	return wrapf(rad_to_deg(atan2(o.x, -o.z)) - _yaw_deg(), -180.0, 180.0)


func _level_gun(f, delta: float) -> void:
	# Up/down aim follows the ground toward the enemy in front (there is no key for it).
	var want := 0.0
	if target != null and _in_front(target.global_position, 30.0):
		var a: Vector3 = target.chest() - f.eye_position()
		want = atan2(a.y, Vector2(a.x, a.z).length())
	f.pitch = move_toward(f.pitch, want, delta * 2.0)


# ---------------------------------------------------------- the situation
static func aim_keys(rel_deg: float) -> Array:
	# The turn keys that face a direction rel_deg to the right (negative: left), as key_pilot.aim_keys.
	var units := int(round(rel_deg / 2.0))
	var coarse := absi(units) / 5
	var fine := absi(units) % 5
	var big := "R" if units > 0 else "L"
	var small := "M" if units > 0 else "N"
	var out := []
	for _i in coarse:
		out.append(big)
	for _i in fine:
		out.append(small)
	return out


static func aim_hint(rel_deg: float) -> String:
	var keys := aim_keys(rel_deg)
	if keys.is_empty():
		return "aim ahead"
	return "aim " + " ".join(keys.slice(0, MAX_PRESSES)) + (" (more)" if keys.size() > MAX_PRESSES else "")


func _yaw_deg() -> float:
	return fposmod(-rad_to_deg(me.rotation.y), 360.0)      # 0 = north (-z), 90 = east


func _bearing(p: Vector3) -> float:
	var o: Vector3 = p - me.global_position
	return wrapf(rad_to_deg(atan2(o.x, -o.z)) - _yaw_deg(), -180.0, 180.0)


func _free(yaw_deg: float) -> int:
	# Metres it can walk in a direction before a wall or another fighter blocks it (up to 15).
	var a := deg_to_rad(yaw_deg)
	var dir := Vector3(sin(a), 0.0, -cos(a))
	var from: Vector3 = me.global_position + Vector3(0, 0.6, 0)
	var q := PhysicsRayQueryParameters3D.create(from, from + dir * 15.0, LAYER_WORLD | 2)
	q.exclude = [me.get_rid()]
	var hit: Dictionary = me.get_world_3d().direct_space_state.intersect_ray(q)
	if hit.is_empty():
		return 15
	return maxi(0, int(from.distance_to(hit["position"]) - 0.45))


static func _cache_sig(f: Dictionary) -> String:
	# Matches client.answer_cache.AnswerCache.key for Godot L1 hot lookup.
	var hp := float(f.get("hp", 100.0))
	var ammo := float(f.get("ammo", 0.0))
	var enemy := str(f.get("enemy", "unknown"))
	var parts: Array[String] = [
		"h0" if hp < 30.0 else ("h1" if hp < 60.0 else "h2"),
		"a0" if ammo <= 0.0 else ("a1" if ammo < 10.0 else "a2"),
		enemy,
	]
	if (enemy == "visible" or enemy == "last_seen") and f.get("rel") != null:
		var rel := float(f["rel"])
		var a := absf(rel)
		var side := "r" if rel > 0.0 else "l"
		parts.append("ahead" if a < 3.0 else (side + ("1" if a < 20.0 else ("2" if a < 60.0 else "3"))))
		var d := float(f.get("dist", 0.0)) if f.get("dist") != null else 0.0
		parts.append("d0" if d < 10.0 else ("d1" if d < 25.0 else ("d2" if d < 50.0 else "d3")))
	if bool(f.get("aiming", false)):
		parts.append("aim")
	if bool(f.get("incoming", false)):
		parts.append("inc")
	if float(f.get("free_ahead", 15.0)) < 2.0:
		parts.append("wall")
	if bool(f.get("health_pick", false)) and hp < 30.0:
		parts.append("hp!")
	return "|".join(parts)


func situation(t: float) -> String:
	var yaw := _yaw_deg()
	var extra := []
	if arena.near_cover(me.global_position):
		extra.append("near cover")
	if me.crouching:
		extra.append("crouched")
	extra.append("parry ready" if me.parry_cooldown <= 0.0 else "parry recharging")
	var lines := ["you hp %d, rifle %d/%d, %s" % [int(me.hp), me.ammo, me.reserve, ", ".join(extra)]]
	lines.append("free: ahead %dm, left %dm, right %dm, back %dm" % [_free(yaw), _free(yaw - 90.0), _free(yaw + 90.0),
			_free(yaw + 180.0)])
	var enemies := _enemies()
	enemies.sort_custom(func(a, b): return me.global_position.distance_to(a.global_position) < me.global_position.distance_to(b.global_position))
	var incoming := ""
	var free_ahead := _free(yaw)
	# the situation as numbers, for the hybrid's answer base (same fields as client/answer_cache.vec_of)
	var feats := {"hp": int(me.hp), "ammo": me.ammo + me.reserve, "free_ahead": free_ahead, "enemy": "unknown",
			"rel": null, "dist": null, "aiming": false, "incoming": false, "health_pick": false}
	var hint: Array = []
	var first := true
	for e in enemies.slice(0, 2):
		if not e.alive:
			lines.append("enemy %s: down" % e.fname)
			if first:
				feats["enemy"] = "down"
			first = false
			continue
		var d: float = me.global_position.distance_to(e.global_position)
		if visible.has(e):
			var rel := _led_bearing(e)                  # where it will be when the shot goes out
			var to_me: Vector3 = me.global_position - e.global_position
			var e_fwd: Vector3 = -e.global_transform.basis.z
			var aiming := absf(rad_to_deg(Vector2(e_fwd.x, e_fwd.z).angle_to(Vector2(to_me.x, to_me.z)))) < 12.0
			lines.append("enemy %s: %s (%+.0f) %dm, visible, hp %d%s%s" % [e.fname, aim_hint(rel), rel, int(round(d)),
					int(round(e.hp / 10.0) * 10), ", crouched" if e.crouching else "", ", aiming at you" if aiming else ""])
			if first:
				feats.merge({"enemy": "visible", "rel": rel, "dist": d, "aiming": aiming}, true)
				hint = aim_keys(rel)
			if aiming and e.fire_timer > 0.0 and incoming == "":
				# hitscan rounds arrive at once: a shot from someone aiming at you is the warning
				var r := absf(rel)
				incoming = "ahead" if r < 45.0 else (("the right" if rel > 0 else "the left") if r < 135.0 else "behind")
		elif memory.has(e.fid):
			var m: Vector3 = memory[e.fid][0]
			var mrel := _bearing(m)
			lines.append("enemy %s: not visible, last seen %s %dm %ds ago" % [e.fname, aim_hint(mrel),
					int(round(me.global_position.distance_to(m))), int(round(t - float(memory[e.fid][1])))])
			if first:
				feats.merge({"enemy": "last_seen", "rel": mrel, "dist": me.global_position.distance_to(m)}, true)
				hint = aim_keys(mrel)
		else:
			var o: Vector3 = e.global_position - me.global_position
			var heard := d < 30.0
			lines.append(("enemy %s: not visible, heard to the %s" % [e.fname, compass(o.x, o.z)]) if heard
					else "enemy %s: position unknown" % e.fname)
			if first and heard:
				feats["enemy"] = "heard"
		first = false
	if incoming != "":
		lines.append("bullet incoming from %s" % incoming)
		feats["incoming"] = true
	var pk: Array = arena.pickup_list()
	pk.sort_custom(func(a, b): return me.global_position.distance_to(a["pos"]) < me.global_position.distance_to(b["pos"]))
	if not pk.is_empty():
		var parts := []
		for k in pk.slice(0, 2):
			parts.append("%s %s %dm" % [k["ptype"], aim_hint(_bearing(k["pos"])), int(round(me.global_position.distance_to(k["pos"])))])
			if k["ptype"] == "health":
				feats["health_pick"] = true
		lines.append("pickups: " + ", ".join(parts))
	_feats = feats
	_hint_keys = hint
	_last_sig = _cache_sig(feats)
	var dealt := 0.0
	var taken := 0.0
	for x in dealt5:
		if t - float(x[0]) < 2.0:
			dealt += float(x[1])
	for x in taken5:
		if t - float(x[0]) < 2.0:
			taken += float(x[1])
	lines.append("last 2s: dealt %d, took %d" % [int(dealt), int(taken)])
	if not lessons.is_empty():
		lines.append("coach: " + str(lessons[-1]))
	return "\n".join(lines)


func _rec_prompt(ev: String, extra := {}) -> void:
	var row := {"event": ev, "fid": me.fid, "name": me.fname, "control_mode": control_mode, "hybrid": hybrid}
	row.merge(extra, true)
	arena.record("prompt", row)


func trace_snapshot() -> Dictionary:
	var sees := []
	for e in visible:
		sees.append({
			"id": e.fid,
			"name": e.fname,
			"dist": snappedf(me.global_position.distance_to(e.global_position), 0.1),
			"bearing_deg": snappedf(_bearing(e.global_position), 0.1),
			"hp": int(ceil(e.hp)),
			"crouching": e.crouching,
		})
	var yaw := _yaw_deg()
	var action_mode := source
	if key_mode():
		if _current == null:
			action_mode = "glide" if me.ctrl.get("move", Vector2.ZERO) != Vector2.ZERO else "idle"
		elif _from_cache:
			action_mode = "keys_cache_" + _cache_tier.to_lower()
		else:
			action_mode = "keys_live"
	elif not uses_model():
		action_mode = "playbook"
	return {
		"control_mode": control_mode,
		"hybrid": hybrid,
		"action_mode": action_mode,
		"tactic": tactic,
		"source": source,
		"pressed": pressed.duplicate(),
		"target": target.fname if target != null else "",
		"sees": sees,
		"free": [_free(yaw), _free(yaw - 90.0), _free(yaw + 90.0), _free(yaw + 180.0)],
	}


func model_line() -> Array:
	# [text, failing] for the card: how fast the keys come and how much the model drove.
	if key_calls == 0:
		if briefed_s >= 0.0:
			return ["briefed in %.1f s · waiting for the first key..." % briefed_s, false]
		return ["reading the briefing...", false]
	if errors > 0 and key_valid == 0:
		return [last_error, not last_error.begins_with("slow")]
	var lat := key_latencies.slice(maxi(0, key_latencies.size() - 20))
	lat.sort()
	var p50: float = float(lat[lat.size() / 2]) if not lat.is_empty() else 0.0
	var speed := ("first key %d ms" % int(p50 * 1000.0)) if p50 < 1.0 else ("first key %.1f s" % p50)
	var paced := (" · paced: asks every %.1f s (provider limit)" % pace_s) if pace_s > 0.05 else ""
	var cached := (" · cached %d%%" % int(round(100.0 * cache_s / maxf(0.001, model_s + standin_s + cache_s)))) if hybrid else ""
	return ["%s · model drove %d%% of the time%s%s" % [speed, int(round(drive_share() * 100.0)), cached, paced], false]


static func _median(a: Array) -> float:
	var s := a.duplicate()
	s.sort()
	return float(s[s.size() / 2]) if not s.is_empty() else 0.0


func drive_share() -> float:
	return model_s / maxf(0.001, model_s + standin_s)


func key_stats() -> Dictionary:
	var lat := key_latencies.duplicate()
	lat.sort()
	return {"control": "keys", "calls": key_calls, "valid": key_valid, "errors": errors, "keys": keys_sent,
			"first_key_p50_s": snappedf(float(lat[lat.size() / 2]), 0.001) if not lat.is_empty() else null,
			"key_mix": key_counts, "llm_share": snappedf(drive_share(), 0.001), "briefed_s": briefed_s,
			"glide_s": snappedf(glide_s, 0.01), "lead_s": snappedf(_lead_s(), 0.001),
			"hybrid": hybrid, "cache_s": snappedf(cache_s, 0.01), "cache_served": cache_served,
			"total_p50_s": snappedf(float(_median(key_totals)), 0.001) if not key_totals.is_empty() else null,
			"last_error": last_error}
