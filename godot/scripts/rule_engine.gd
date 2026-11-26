# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a668ee7d553043f1e5c8
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends Node
## Lightweight 4 Hz WHEN -> IF -> DO rule evaluator subscribed to arena.gd signals.
## Never parses or executes arbitrary code; evaluates strictly whitelisted BlockScript primitives.

const STEP_S := 0.25              # 4 Hz evaluation

var arena
var builder
var blueprint := {}
var rules: Array = []
var comms := {}
var dilemmas := {}
var soul := {"mercy": 0.0, "revenge": 0.0, "anger": 0.0, "composure": 0.0, "defiance": 0.0, "curiosity": 0.0}
var ai_mood := "curious"
var owned_artifacts: Array = []

var _started := false
var _eval_accum := 0.0
var _fires := {}                  # rule_id -> count
var _cooldown_until := {}         # rule_id -> arena.t
var _yielded_tags := {}
var _killed_tags := {}
var _spared_tags := {}
var _picked_artifacts := {}
var _walls_broken := 0
var _camp_anchor := Vector3.ZERO
var _camp_s := 0.0
var fired_trace: Array = []       # for post-chapter BlockScript Inspector
var dilemma_deltas: Array = []    # chosen dilemma soul deltas for /story/next_chapter


func setup(p_arena, p_builder, bp: Dictionary, p_soul := {}, p_mood := "curious") -> void:
	arena = p_arena
	builder = p_builder
	blueprint = bp
	rules = bp.get("rules", [])
	comms = bp.get("prebaked_comms", {})
	dilemmas = bp.get("dilemmas", {})
	if not p_soul.is_empty():
		soul.merge(p_soul, true)
	ai_mood = p_mood
	arena.unit_killed.connect(_on_unit_killed)
	arena.unit_yielded.connect(_on_unit_yielded)
	arena.wall_broken.connect(_on_wall_broken)
	arena.artifact_picked.connect(_on_artifact_picked)


func start() -> void:
	_started = true
	if arena.human != null:
		_camp_anchor = arena.human.global_position
	_evaluate_rules(true)


func _physics_process(delta: float) -> void:
	if not _started or arena == null or not arena.running():
		return
	_eval_accum += delta
	if _eval_accum < STEP_S:
		return
	var dt := _eval_accum
	_eval_accum = 0.0
	_track_player_camp(dt)
	_evaluate_rules(false)


func _track_player_camp(dt: float) -> void:
	if arena.human == null or not arena.human.alive:
		_camp_s = 0.0
		return
	var p: Vector3 = arena.human.global_position
	if p.distance_to(_camp_anchor) <= 3.2:
		_camp_s += dt
	else:
		_camp_anchor = p
		_camp_s = 0.0


func _on_unit_killed(f, _shooter) -> void:
	if f != null and str(f.tag) != "":
		_killed_tags[str(f.tag)] = true
		_evaluate_rules(false)


func _on_unit_yielded(f) -> void:
	if f != null and str(f.tag) != "":
		_yielded_tags[str(f.tag)] = true
		_evaluate_rules(false)


func _on_wall_broken(_pos: Vector3) -> void:
	_walls_broken += 1


func _on_artifact_picked(_f, artifact_id: String) -> void:
	_picked_artifacts[artifact_id] = true
	if not owned_artifacts.has(artifact_id):
		owned_artifacts.append(artifact_id)
	_evaluate_rules(false)


func _evaluate_rules(on_start: bool) -> void:
	for r in rules:
		var rid := str(r.get("id", ""))
		var max_f := int(r.get("max_fires", 1))
		if int(_fires.get(rid, 0)) >= max_f:
			continue
		if arena.t < float(_cooldown_until.get(rid, 0.0)):
			continue
		if not _when_holds(str(r.get("when", "")), on_start):
			continue
		if not _if_holds(str(r.get("if", "ALWAYS"))):
			continue
		_fires[rid] = int(_fires.get(rid, 0)) + 1
		var cd := float(r.get("cooldown_sec", 0))
		if cd > 0.0:
			_cooldown_until[rid] = arena.t + cd
		var acts: Array = r.get("do", [])
		fired_trace.append({"t": snappedf(arena.t, 0.1), "id": rid, "when": str(r.get("when", "")), "do": acts})
		execute_actions(acts)


static func _parse_prim(expr: String) -> Array:
	var s := expr.strip_edges()
	var open := s.find("(")
	if open == -1:
		return [s, []]
	var op := s.substr(0, open).strip_edges()
	var inner := s.substr(open + 1, s.length() - open - 2).strip_edges()
	var args := []
	if inner != "":
		for a in inner.split(","):
			args.append(a.strip_edges())
	return [op, args]


func _when_holds(expr: String, on_start: bool) -> bool:
	var p := _parse_prim(expr)
	var op: String = p[0]
	var args: Array = p[1]
	match op:
		"MATCH_START":
			return on_start
		"TIMER_AT":
			return args.size() >= 1 and arena.t >= float(args[0])
		"PLAYER_HP_BELOW":
			return args.size() >= 1 and arena.human != null and (arena.human.hp / maxf(1.0, arena.human.max_hp)) * 100.0 <= float(args[0])
		"ENEMY_HP_BELOW":
			if args.size() < 2:
				return false
			for f in builder.units_by_tag.get(str(args[0]), []):
				if is_instance_valid(f) and f.alive and (f.hp / maxf(1.0, f.max_hp)) * 100.0 <= float(args[1]):
					return true
			return false
		"UNIT_YIELDED":
			return args.size() >= 1 and _yielded_tags.has(str(args[0]))
		"PLAYER_KILLS_UNIT":
			return args.size() >= 1 and _killed_tags.has(str(args[0]))
		"PLAYER_SPARES_UNIT":
			return args.size() >= 1 and _spared_tags.has(str(args[0]))
		"PLAYER_CAMPS":
			return args.size() >= 1 and _camp_s >= float(args[0])
		"WALLS_BROKEN":
			return args.size() >= 1 and _walls_broken >= int(args[0])
		"ARTIFACT_PICKED":
			return args.size() >= 1 and _picked_artifacts.has(str(args[0]))
		"CACHE_HIT_RATE_ABOVE":
			if args.size() < 1:
				return false
			for f in arena.fighters:
				if f.brain != null and f.brain.hybrid:
					var tot: float = maxf(0.001, float(f.brain.model_s) + float(f.brain.cache_s))
					if (float(f.brain.cache_s) / tot) * 100.0 >= float(args[0]):
						return true
			return false
	return false


func _if_holds(expr: String) -> bool:
	var p := _parse_prim(expr)
	var op: String = p[0]
	var args: Array = p[1]
	match op:
		"ALWAYS":
			return true
		"SOUL_GT":
			return args.size() >= 2 and float(soul.get(str(args[0]), 0.0)) > float(args[1])
		"SOUL_LT":
			return args.size() >= 2 and float(soul.get(str(args[0]), 0.0)) < float(args[1])
		"AI_MOOD_IS":
			return args.size() >= 1 and ai_mood == str(args[0])
		"UNIT_ALIVE":
			if args.size() < 1:
				return false
			for f in builder.units_by_tag.get(str(args[0]), []):
				if is_instance_valid(f) and f.alive:
					return true
			return false
		"HAS_ARTIFACT":
			return args.size() >= 1 and owned_artifacts.has(str(args[0]))
	return false


func execute_actions(actions: Array) -> void:
	for raw in actions:
		var p := _parse_prim(str(raw))
		var op: String = p[0]
		var args: Array = p[1]
		match op:
			"FLIP_FACTION":
				if args.size() >= 2:
					builder.flip_faction(arena, str(args[0]), str(args[1]))
					if str(args[1]) == "player":
						_spared_tags[str(args[0])] = true
			"KILL_UNIT":
				if args.size() >= 1:
					builder.kill_unit(arena, str(args[0]))
			"HEAL_PLAYER":
				if args.size() >= 1:
					builder.heal_player(arena, float(args[0]))
			"COLLAPSE_COVER":
				if args.size() >= 1:
					builder.collapse_cover_near(arena, str(args[0]))
			"MUTATE_WEATHER":
				if args.size() >= 1:
					builder.mutate_weather(arena, str(args[0]))
			"OPEN_EXTRACTION":
				builder.open_extraction(arena)
			"SPAWN_WAVE":
				if args.size() >= 1:
					builder.spawn_wave(arena, str(args[0]))
			"BOOST_CONTROL":
				if args.size() >= 2:
					builder.boost_control(str(args[0]), str(args[1]))
			"SPEAK_VOICE":
				if args.size() >= 1:
					_speak(str(args[0]))
			"SCRAMBLE_AI_CACHE":
				var dur := float(args[0]) if args.size() >= 1 else 10.0
				if arena.artifact_system != null:
					arena.artifact_system.scramble_local_caches(dur)
					arena.artifact_system._post_hook("cache_scrambler", dur)
				else:
					for f in arena.fighters:
						if f.brain != null and f.brain.hybrid:
							f.brain._l1_cache.clear()
			"TRIGGER_DILEMMA":
				if args.size() >= 1:
					_trigger_dilemma(str(args[0]))


func _speak(line_id: String) -> void:
	var line: Dictionary = comms.get(line_id, {})
	if line.is_empty():
		return
	if arena.comms_hud != null:
		arena.comms_hud.speak_line(line)
		return
	var who := str(line.get("speaker", "ELDER_MIND"))
	var text := str(line.get("text", ""))
	if text != "":
		arena.hud.chat(who, Color(0.25, 0.9, 1.0) if who == "ELDER_MIND" else Color(1.0, 0.85, 0.45), text)
		Sfx.play("comms", -6.0)


func _trigger_dilemma(dilemma_id: String) -> void:
	var d: Dictionary = dilemmas.get(dilemma_id, {})
	if d.is_empty():
		return
	if arena.comms_hud != null:
		arena.comms_hud.show_dilemma(d)
		return
	arena.hud.feed("DILEMMA [%s]: %s" % [str(d.get("speaker", "")), str(d.get("prompt", ""))], Color(1.0, 0.82, 0.35))
