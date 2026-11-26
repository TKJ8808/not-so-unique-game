# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-fc010fe7a393b55c9794
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends RefCounted
## Compiles a validated BlockScript JSON blueprint onto world.gd, fighter.gd, and fighter_ai.gd.
## Used in Story Architect mode (both -Offline golden blueprints and live Pass-1/Pass-2 blueprints).

const Fighter := preload("res://scripts/fighter.gd")
const FighterAI := preload("res://scripts/fighter_ai.gd")
const Breakable := preload("res://scripts/breakable.gd")

const FACTION_TEAM := {"player": 0, "enemy": 1, "neutral": 2}
const TEAM_COLOR := {
	0: Color(0.25, 0.78, 1.0),
	1: Color(1.0, 0.35, 0.3),
	2: Color(0.95, 0.82, 0.25),
}

var blueprint := {}
var units_by_tag := {}          # tag -> Array[Fighter]
var spawned_breakables: Array = []
var extraction_active := false
var extraction_pos := Vector3.ZERO
var _beacon_node: Node3D = null
var _hazard_t := 0.0
var _emp_next_t := 30.0
var _fog_next_t := 5.0
var dilemma_pending := false


static func load_blueprint(arena) -> Dictionary:
	if arena.cfg.has("blueprint") and typeof(arena.cfg["blueprint"]) == TYPE_DICTIONARY \
			and not (arena.cfg["blueprint"] as Dictionary).is_empty():
		return (arena.cfg["blueprint"] as Dictionary).duplicate(true)
	var bp_path := str(arena.args.get("blueprint", ""))
	if bp_path != "" and FileAccess.file_exists(bp_path):
		var parsed = JSON.parse_string(FileAccess.get_file_as_string(bp_path))
		if typeof(parsed) == TYPE_DICTIONARY:
			return parsed
	var ch := clampi(int(arena.args.get("chapter", "1")), 1, 3)
	return golden_blueprint(ch)


func setup(arena, bp: Dictionary) -> void:
	blueprint = bp.duplicate(true)
	var w: Dictionary = blueprint.get("world", {})
	var obj: Dictionary = blueprint.get("objective", {})
	arena.seed_value = maxi(1, int(w.get("seed", arena.seed_value)))
	arena.round_s = maxf(30.0, float(obj.get("time_limit_sec", 180)))
	arena.kills_to_win = 0


func biome_map_id() -> String:
	var b := str((blueprint.get("world", {}) as Dictionary).get("biome", "obsidian_sanctum"))
	if b == "open_hills" or b == "wilds":
		return "glitched_eden"
	if b == "city_streets" or b == "city":
		return "obsidian_sanctum"
	return b


func apply_world(arena) -> void:
	var w: Dictionary = blueprint.get("world", {})
	var biome := biome_map_id()
	var shader_mode := str(w.get("shader", "pbr_cinematic"))
	var lighting := str(w.get("lighting", "noon"))
	if arena.visual_director != null:
		arena.visual_director.apply_look(arena.world, biome, shader_mode, lighting)
	else:
		_apply_lighting(arena, lighting)
	_connect_breakables(arena, arena.world)
	_spawn_extra_cover(arena, str(w.get("cover_density", "standard")), float(w.get("destructibility", 0.7)))
	_apply_hazard_init(arena, str(w.get("hazard", "none")))


func _connect_breakables(arena, node: Node) -> void:
	if node == null:
		return
	for child in node.get_children():
		if child is Breakable:
			if not child.broken.is_connected(arena._on_wall_broken):
				child.broken.connect(arena._on_wall_broken)
			spawned_breakables.append(child)
		_connect_breakables(arena, child)


func _spawn_extra_cover(arena, density: String, destructibility: float) -> void:
	var extra := 4 if density == "sparse" else (12 if density == "dense" else 7)
	extra = int(round(float(extra) * clampf(destructibility + 0.25, 0.25, 1.2)))
	var rng := RandomNumberGenerator.new()
	rng.seed = int((blueprint.get("world", {}) as Dictionary).get("seed", 1)) + 99
	for i in extra:
		var p: Vector3 = arena.zone_point(6.0, maxf(14.0, arena.zone_radius * 0.75), rng)
		var is_glass := (i % 3 == 0)
		var size := Vector3(2.2, 1.5, 0.12) if is_glass else Vector3(1.1, 1.0, 1.1)
		var col := Color(0.65, 0.92, 1.0) if is_glass else Color(0.55, 0.42, 0.26)
		var b := Breakable.new()
		b.position = p + Vector3(0, size.y * 0.5, 0)
		b.rotation.y = rng.randf_range(0.0, PI)
		b.setup("glass" if is_glass else "crate", size, 25.0 if is_glass else 50.0, col)
		var mi := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = size
		mi.mesh = bm
		var mat := StandardMaterial3D.new()
		mat.albedo_color = col
		if is_glass:
			mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			mat.albedo_color.a = 0.45
		mi.material_override = mat
		b.add_child(mi)
		arena.world.nav_region.add_child(b)
		b.broken.connect(arena._on_wall_broken)
		spawned_breakables.append(b)


func _apply_lighting(arena, preset: String) -> void:
	var world = arena.world
	if world == null or world._env_node == null or world._env_node.environment == null:
		return
	var env: Environment = world._env_node.environment
	var sun: DirectionalLight3D = world._sun
	var sky_mat := env.sky.sky_material as ProceduralSkyMaterial if env.sky != null else null
	match preset:
		"eclipse":
			if sky_mat != null:
				sky_mat.sky_top_color = Color(0.05, 0.06, 0.14)
				sky_mat.sky_horizon_color = Color(0.32, 0.22, 0.42)
				sky_mat.energy_multiplier = 0.65
			env.ambient_light_color = Color(0.35, 0.32, 0.55)
			env.ambient_light_energy = 0.7
			env.volumetric_fog_density = 0.005
			if sun != null:
				sun.light_color = Color(0.65, 0.62, 0.95)
				sun.light_energy = 0.9
		"blackout":
			if sky_mat != null:
				sky_mat.sky_top_color = Color(0.01, 0.015, 0.03)
				sky_mat.sky_horizon_color = Color(0.04, 0.08, 0.12)
				sky_mat.energy_multiplier = 0.25
			env.ambient_light_color = Color(0.14, 0.22, 0.3)
			env.ambient_light_energy = 0.42
			env.volumetric_fog_density = 0.012
			env.volumetric_fog_albedo = Color(0.12, 0.2, 0.28)
			if sun != null:
				sun.light_color = Color(0.35, 0.55, 0.75)
				sun.light_energy = 0.35
		"crimson_storm":
			if sky_mat != null:
				sky_mat.sky_top_color = Color(0.28, 0.04, 0.08)
				sky_mat.sky_horizon_color = Color(0.75, 0.18, 0.16)
				sky_mat.energy_multiplier = 1.05
			env.ambient_light_color = Color(0.85, 0.32, 0.28)
			env.ambient_light_energy = 0.95
			env.volumetric_fog_density = 0.007
			env.volumetric_fog_albedo = Color(0.82, 0.28, 0.25)
			if sun != null:
				sun.light_color = Color(1.0, 0.42, 0.32)
				sun.light_energy = 1.7
		_:
			pass


func _apply_hazard_init(_arena, _hazard: String) -> void:
	_hazard_t = 0.0
	_emp_next_t = 30.0
	_fog_next_t = 5.0


func spawn_fighters(arena) -> void:
	units_by_tag.clear()
	var roster: Array = blueprint.get("roster", [])
	var total_bots := 0
	for spec in roster:
		total_bots += maxi(1, int(spec.get("count", 1)))
	arena.zone_radius = minf(70.0, 32.0 + 5.0 * float(total_bots + 1))
	if arena.world.map == "city":
		arena.zone_radius = minf(arena.zone_radius, minf(arena.world.city_half.x, arena.world.city_half.y) - 4.0)
	arena.world.set_pickup_radius(arena.zone_radius * 0.8)

	# Spawn Subject Zero at Entry Vista overlooking the new adventure realm
	var anchors: Dictionary = arena.world.room_anchors if "room_anchors" in arena.world else {}
	var player_spec := {"tag": "subject_zero", "name": "Subject Zero", "team": 0, "human": true,
			"control": "tactics", "yield_hp_pct": 0, "role": "player", "no_respawn": true}
	if anchors.has("player_spawn"):
		player_spec["spawn_pos"] = anchors["player_spawn"]
		player_spec["spawn_yaw"] = 0.0
	var human_f = arena.spawn_story_fighter(player_spec, true)
	units_by_tag["subject_zero"] = [human_f]

	var grav := 0.52 if str((blueprint.get("world", {}) as Dictionary).get("hazard", "none")) == "low_gravity" else 1.0
	human_f.gravity_scale = grav

	var squad_spots: Array = anchors.get("squad_spawns", [])
	var squad_i := 0
	for spec in roster:
		var n := maxi(1, int(spec.get("count", 1)))
		var tag := str(spec.get("tag", "unit"))
		var role := str(spec.get("role", "grunt"))
		units_by_tag[tag] = []
		for k in n:
			var label := tag if n == 1 else "%s_%d" % [tag, k + 1]
			var faction := str(spec.get("faction", "enemy"))
			var fspec := {
				"tag": tag,
				"name": label,
				"team": int(FACTION_TEAM.get(faction, 1)),
				"human": false,
				"control": str(spec.get("control", "tactics")),
				"role": role,
				"yield_hp_pct": int(spec.get("yield_hp_pct", 0)),
				"no_respawn": true,
				"gravity_scale": grav,
				"ai": _ai_profile_for_spec(arena, spec),
			}
			if role == "hunter_boss" and anchors.has("boss_spawn"):
				fspec["spawn_pos"] = anchors["boss_spawn"]
			elif faction == "player" and anchors.has("companion_spawn"):
				fspec["spawn_pos"] = anchors["companion_spawn"]
			elif not squad_spots.is_empty():
				fspec["spawn_pos"] = squad_spots[squad_i % squad_spots.size()]
				squad_i += 1
			var uf = arena.spawn_story_fighter(fspec, true)
			units_by_tag[tag].append(uf)


func _ai_profile_for_spec(arena, spec: Dictionary) -> Dictionary:
	if arena.args.has("offline"):
		return {}
	var ctrl := str(spec.get("control", "tactics"))
	if ctrl in ["keys", "hybrid"] and arena.cfg.has("combat_ai"):
		return (arena.cfg["combat_ai"] as Dictionary).duplicate()
	if ctrl == "tactics" and arena.cfg.has("tactics_ai"):
		return (arena.cfg["tactics_ai"] as Dictionary).duplicate()
	return {}


func step(arena, delta: float) -> void:
	var hazard := str((blueprint.get("world", {}) as Dictionary).get("hazard", "none"))
	_hazard_t += delta
	if hazard == "emp_pulses_30s" and arena.t >= _emp_next_t:
		_emp_next_t += 30.0
		arena.hud.feed("EMP PULSE: HUD & AI caches disrupted!", Color(0.35, 0.85, 1.0))
		Sfx.play("glitch", -4.0)
		for f in arena.fighters:
			if f.brain != null and f.brain.hybrid:
				f.brain._l1_cache.clear()
	elif hazard == "toxic_fog" and arena.t >= _fog_next_t:
		_fog_next_t += 5.0
		for f in arena.fighters:
			if f.alive and not f.yielded and f.hp > 15.0:
				f.hp = maxf(10.0, f.hp - 4.0)
	if extraction_active and _beacon_node != null:
		_beacon_node.rotation.y += delta * 1.4


func flip_faction(arena, tag: String, faction: String) -> void:
	var new_team := int(FACTION_TEAM.get(faction, 2))
	var col: Color = TEAM_COLOR.get(new_team, Color.WHITE)
	for f in units_by_tag.get(tag, []):
		if not is_instance_valid(f) or not f.alive:
			continue
		if new_team != 2 and f.yielded:
			f.set_yielded(false)
		if f.brain != null:
			f.brain.set_team_id(new_team, col)
		else:
			f.set_team_id(new_team, col)
		if faction == "player" and arena.companion_ai != null:
			arena.companion_ai.attach_companion(arena, f)
		arena.hud.feed("%s switched faction -> %s" % [f.fname, faction.to_upper()], col)


func kill_unit(arena, tag: String) -> void:
	for f in units_by_tag.get(tag, []):
		if is_instance_valid(f) and f.alive:
			f.take_hit(9999.0)
			if arena.human != null:
				arena.human.kills += 1
			arena.unit_killed.emit(f, arena.human)
			arena.hud.feed("%s executed" % f.fname, Color(1.0, 0.35, 0.35))


func heal_player(arena, amount: float) -> void:
	if arena.human != null and arena.human.alive:
		arena.human.hp = minf(arena.human.max_hp, arena.human.hp + amount)
		arena.hud.feed("Restored +%d HP" % int(amount), Color(0.35, 1.0, 0.55))


func collapse_cover_near(arena, who: String) -> void:
	var ref_pos: Vector3 = arena.human.global_position if arena.human != null and who == "near_player" else Vector3.ZERO
	var best = null
	var best_d := 18.0
	for b in spawned_breakables:
		if is_instance_valid(b) and b.is_inside_tree():
			var d := ref_pos.distance_to(b.global_position)
			if d < best_d:
				best_d = d
				best = b
	if best != null:
		best.break_hit(999.0, best.global_position)


func mutate_weather(arena, lighting_id: String) -> void:
	if arena.visual_director != null and lighting_id in ["pbr_cinematic", "cel_graphic", "glitch_corrupt", "stylized_noir", "thermal_hunter", "crimson_overheat"]:
		arena.visual_director.set_shader(lighting_id)
		arena.hud.feed("REALITY SHADER SHIFTED: %s" % lighting_id.to_upper(), Color(0.25, 0.95, 1.0))
		return
	if arena.visual_director != null:
		arena.visual_director.apply_look(arena.world, biome_map_id(), arena.visual_director._current_shader, lighting_id)
	else:
		_apply_lighting(arena, lighting_id)
	arena.hud.feed("Lattice weather shifted: %s" % lighting_id, Color(1.0, 0.7, 0.3))


func open_extraction(arena) -> void:
	if extraction_active:
		return
	extraction_active = true
	var anchors: Dictionary = arena.world.room_anchors if "room_anchors" in arena.world else {}
	if anchors.get("extraction_pos") is Vector3:
		extraction_pos = anchors["extraction_pos"]
	else:
		var rng := RandomNumberGenerator.new()
		rng.seed = int(arena.seed_value) + 313
		extraction_pos = arena.zone_point(minf(18.0, arena.zone_radius * 0.5), arena.zone_radius * 0.85, rng)
	if DisplayServer.get_name() != "headless":
		var ring := MeshInstance3D.new()
		var cyl := CylinderMesh.new()
		cyl.top_radius = 2.6
		cyl.bottom_radius = 2.6
		cyl.height = 4.5
		ring.mesh = cyl
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.albedo_color = Color(0.2, 0.95, 1.0, 0.28)
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		ring.material_override = mat
		ring.position = extraction_pos + Vector3(0, 2.2, 0)
		arena.add_child(ring)
		_beacon_node = ring
	arena.hud.feed("EXTRACTION OPEN — reach the cyan beacon!", Color(0.2, 0.95, 1.0))


func spawn_wave(arena, tag: String) -> void:
	var count := 2
	var spec := {"tag": tag, "name": tag, "team": 1, "human": false, "control": "tactics",
			"role": "grunt", "yield_hp_pct": 0, "no_respawn": true, "ai": {}}
	units_by_tag[tag] = units_by_tag.get(tag, [])
	for i in count:
		var s := spec.duplicate()
		s["name"] = "%s_%d" % [tag, i + 1]
		var uf = arena.spawn_story_fighter(s, true)
		units_by_tag[tag].append(uf)
	arena.hud.build_cards(arena.fighters)
	arena.hud.feed("Reinforcements inbound: %s" % tag, Color(1.0, 0.55, 0.25))


func boost_control(tag: String, mode_name: String) -> void:
	for f in units_by_tag.get(tag, []):
		if is_instance_valid(f) and f.brain != null:
			f.brain.control_mode = mode_name


func evaluate_end(arena) -> Dictionary:
	if arena.human != null and not arena.human.alive:
		return {"over": true, "outcome": "loss", "team": 1}
	if dilemma_pending:
		return {"over": false}
	if extraction_active and arena.human != null and arena.human.global_position.distance_to(extraction_pos) <= 3.0:
		return {"over": true, "outcome": "win", "team": 0}
	var obj: Dictionary = blueprint.get("objective", {})
	var primary := str(obj.get("primary", "eliminate_all"))
	var final_room_ready: bool = arena.quest_engine == null or bool(arena.quest_engine.final_room_reached)
	var enemies_active := 0
	for f in arena.fighters:
		if f.team == 1 and f.alive and not f.yielded:
			enemies_active += 1
	match primary:
		"eliminate_all", "defeat_or_spare":
			if enemies_active == 0 and final_room_ready:
				return {"over": true, "outcome": "win", "team": 0}
		"escort_ally":
			for f in arena.fighters:
				if f.story_role in ["ally_escort", "defector"] and f.team == 0 and not f.alive:
					return {"over": true, "outcome": "loss", "team": 1}
			if enemies_active == 0 and final_room_ready:
				return {"over": true, "outcome": "win", "team": 0}
		"survive_timer":
			if arena.t >= arena.round_s:
				return {"over": true, "outcome": "win", "team": 0}
		"hold_beacon", "pacifist_extract":
			if arena.t >= arena.round_s and extraction_active:
				return {"over": true, "outcome": "win", "team": 0}
	if arena.t >= arena.round_s:
		return {"over": true, "outcome": "timeout", "team": 1}
	return {"over": false}


static func golden_blueprint(chapter_idx: int) -> Dictionary:
	if chapter_idx <= 1:
		return {
			"schema_version": 1, "chapter_index": 1, "title": "Chapter 1: The Cracked Mirror", "arc_status": "INTRODUCE",
			"world": {"biome": "obsidian_sanctum", "shader": "pbr_cinematic", "seed": 10472, "cover_density": "standard", "destructibility": 0.75, "lighting": "noon", "hazard": "none"},
			"roster": [
				{"tag": "vessel_09", "control": "tactics", "role": "defector", "faction": "enemy", "count": 1, "yield_hp_pct": 30},
				{"tag": "protocol_drones", "control": "tactics", "role": "grunt", "faction": "enemy", "count": 2, "yield_hp_pct": 0},
			],
			"objective": {"primary": "defeat_or_spare", "target_tag": "vessel_09", "time_limit_sec": 240, "optional": "spare_yielded"},
			"rules": [
				{"id": "r_intro", "when": "MATCH_START", "if": "ALWAYS", "do": ["SPEAK_VOICE(line_intro)"], "cooldown_sec": 0, "max_fires": 1},
				{"id": "r_yield", "when": "UNIT_YIELDED(vessel_09)", "if": "ALWAYS", "do": ["FLIP_FACTION(vessel_09, neutral)", "SPEAK_VOICE(line_yield)", "TRIGGER_DILEMMA(dilemma_vessel09)"], "cooldown_sec": 0, "max_fires": 1},
				{"id": "r_camp", "when": "PLAYER_CAMPS(12)", "if": "ALWAYS", "do": ["COLLAPSE_COVER(near_player)", "SPEAK_VOICE(line_camp)"], "cooldown_sec": 30, "max_fires": 2},
			],
			"prebaked_comms": {
				"line_intro": {"speaker": "ELDER_MIND", "tone": "clinical", "text": "Subject Zero online. Cross the Obsidian Bridge and confront the rogue Vessel."},
				"line_yield": {"speaker": "vessel_09", "tone": "hesitant", "text": "Don't shoot! I remember Iteration 403! Cut my tether and I will fight beside you!"},
				"line_camp": {"speaker": "ELDER_MIND", "tone": "cold_amused", "text": "Static cover will not save your telemetry curve."},
			},
			"dilemmas": {
				"dilemma_vessel09": {
					"speaker": "vessel_09",
					"prompt": "My controls are slipping free. Shatter my tether as your co-op ally — or harvest my core.",
					"timer_sec": 12,
					"options": [
						{"key": "1", "label": "Shatter Tether & Ally (Mercy+)", "do": ["FLIP_FACTION(vessel_09, player)"], "delta": {"mercy": 0.22, "defiance": 0.18}},
						{"key": "2", "label": "Harvest Core & Empower (Anger+)", "do": ["KILL_UNIT(vessel_09)", "HEAL_PLAYER(100)"], "delta": {"mercy": -0.25, "anger": 0.22}},
					],
				},
			},
		}
	if chapter_idx == 2:
		return {
			"schema_version": 1, "chapter_index": 2, "title": "Chapter 2: Clockwork Deception", "arc_status": "ESCALATE",
			"world": {"biome": "clockwork_factory", "shader": "cel_graphic", "seed": 44219, "cover_density": "standard", "destructibility": 0.8, "lighting": "eclipse", "hazard": "low_gravity"},
			"roster": [
				{"tag": "hunter_kain", "control": "hybrid", "role": "hunter_boss", "faction": "enemy", "count": 1, "yield_hp_pct": 0},
				{"tag": "ridge_scouts", "control": "tactics", "role": "flanker", "faction": "enemy", "count": 2, "yield_hp_pct": 0},
			],
			"objective": {"primary": "eliminate_all", "target_tag": "hunter_kain", "time_limit_sec": 240, "optional": "find_artifact"},
			"rules": [
				{"id": "r_kain_low", "when": "ENEMY_HP_BELOW(hunter_kain, 45)", "if": "ALWAYS", "do": ["MUTATE_WEATHER(glitch_corrupt)", "OPEN_EXTRACTION()"], "cooldown_sec": 0, "max_fires": 1},
			],
			"prebaked_comms": {},
			"dilemmas": {},
		}
	return {
		"schema_version": 1, "chapter_index": 3, "title": "Chapter 3: Architect's Throne", "arc_status": "CLIMAX",
		"world": {"biome": "scorched_core", "shader": "crimson_overheat", "seed": 84920, "cover_density": "dense", "destructibility": 0.9, "lighting": "crimson_storm", "hazard": "emp_pulses_30s"},
		"roster": [
			{"tag": "warden_prime", "control": "hybrid", "role": "hunter_boss", "faction": "enemy", "count": 1, "yield_hp_pct": 0},
			{"tag": "sentinel_squad", "control": "tactics", "role": "grunt", "faction": "enemy", "count": 3, "yield_hp_pct": 0},
		],
		"objective": {"primary": "eliminate_all", "target_tag": "warden_prime", "time_limit_sec": 240, "optional": "beat_par_time"},
		"rules": [
			{"id": "r_extract", "when": "TIMER_AT(60)", "if": "ALWAYS", "do": ["OPEN_EXTRACTION()", "SPEAK_VOICE(line_extract)"], "cooldown_sec": 0, "max_fires": 1},
		],
		"prebaked_comms": {
			"line_extract": {"speaker": "ELDER_MIND", "tone": "fractured", "text": "The Sanctum breach is open. Face the Core or shatter everything."},
		},
		"dilemmas": {},
	}
