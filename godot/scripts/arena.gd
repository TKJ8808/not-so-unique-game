# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7a8dd5d1addf76c944e8
extends Node3D
## Fighter matches: Duel, Free-for-all, Teams and AI vs AI (the Godot version of sim/fighters.py
## and client/arena_app.py). Every fighter has the same body (fighter.gd); AIs are piloted by
## fighter_ai.gd and, if they have a model, ask it for tactics through the local AI service.
## First fighter or team to the kill target wins, or the most kills when time runs out. The fallen
## come back after 3 s, away from their enemies.
##
## The menu fills Session.config. For tests the match can also be set up on the command line
## (after "--"):
##   --mode duel|ffa|teams|watch  --ais none,none  --kills 5 --round-s 180 --skill 0.6 --split
##   --control tactics|keys  --offline (no AI service)  --autoplay (the playbook plays for you)
##   --keys-v1 (key mode without the aim lead and the glide, to compare)
##   --seconds S (quit after S s, print AA_ARENA {...})  --screenshot PATH --screenshot-at S

const World := preload("res://scripts/world.gd")
const LevelAssembler := preload("res://scripts/level_assembler.gd")
const Fighter := preload("res://scripts/fighter.gd")
const FighterAI := preload("res://scripts/fighter_ai.gd")
const Link := preload("res://scripts/fighter_link.gd")
const Hud := preload("res://scripts/arena_hud.gd")
const BlockBuilder := preload("res://scripts/block_builder.gd")
const RuleEngine := preload("res://scripts/rule_engine.gd")
const BrainLink := preload("res://scripts/brain_link.gd")
const ArtifactSystem := preload("res://scripts/artifact_system.gd")
const CommsHud := preload("res://scripts/comms_hud.gd")
const VisualDirector := preload("res://scripts/visual_director.gd")
const CompanionAI := preload("res://scripts/companion_ai.gd")
const QuestEngine := preload("res://scripts/quest_engine.gd")
const CutsceneDirector := preload("res://scripts/cutscene_director.gd")
const BossController := preload("res://scripts/boss_controller.gd")

signal unit_killed(fighter, shooter)
signal unit_damaged(fighter, shooter, amount)
signal unit_yielded(fighter)
signal wall_broken(pos)
signal artifact_picked(fighter, artifact_id)

const TEAM_COLORS := [Color(0.25, 0.7, 1.0), Color(1.0, 0.38, 0.32)]
const TEAM_NAMES := ["Blue", "Red"]
const FFA_COLORS := [Color(0.25, 0.75, 1.0), Color(1.0, 0.55, 0.2), Color(1.0, 0.35, 0.7), Color(0.9, 0.9, 0.3),
		Color(0.7, 0.45, 1.0), Color(0.4, 1.0, 0.5)]
const RESPAWN_S := 3.0
const COUNTDOWN_S := 3.0

var args := {}
var cfg := {}
var mode := "duel"
var world
var hud
var link
var fighters: Array = []
var human = null                  # the human's fighter (null when watching)
var t := 0.0
var state := "LOADING"            # LOADING | COUNTDOWN | PLAYING | OVER
var paused := false
var kills_to_win := 5
var round_s := 180.0
var skill := 0.6
var control := "tactics"
var zone_radius := 40.0
var seed_value := 1
var teams_mode := false
var outcome := ""
var winner := ""
var feed_log: Array = []
var pickups_taken := {}
var net := ""                     # multiplayer: "" | "host" | "client" (lan.gd, Colyseus)
var _snap_t := 0.0
var _send_t := 0.0
var _own_spawn := -1
var pending: Array = []           # AI fighters waiting for their model (they join when it loads)
var load_notes: Array = []        # AIs that could not load their model (they do not play)
var _load_started := 0.0
const LOAD_TIMEOUT_S := 180.0
var _wall := 0.0
var _count_t := 0.0
var _spec_cam: Camera3D = null
var _spec_idx := 0
var _overview := false
var _rng := RandomNumberGenerator.new()
var _shot_taken := false
var _quitting := false
var _rec_file: FileAccess = null
var _rec_path := ""
var _rec_label := ""
var _rec_next_t := 0.0
var _rec_flush_t := 0.0
var block_builder = null
var rule_engine = null
var artifact_system = null
var comms_hud = null
var visual_director = null
var companion_ai = null
var quest_engine = null
var cutscene_director = null
var boss_controller = null
var story_blueprint := {}
var brain_link = null
var _cmd_state_t := 0.0
var _cmd_pick_t := 0.0
const REC_KEEP := 50
const REC_STEP_S := 0.2              # 5 Hz movement + perception trace


func running() -> bool:
	return state == "PLAYING"


func _ready() -> void:
	args = _parse_args(OS.get_cmdline_user_args())
	_dbg("ready")
	cfg = _config()
	if cfg.has("lan") and Lan.role != "" and not args.has("mode"):
		net = Lan.role                                # a multiplayer fight: "host" or "client"
		Lan.arena = self
	mode = str(cfg.get("mode", "duel"))
	var rules: Dictionary = cfg.get("rules", {})
	kills_to_win = maxi(0, int(rules.get("kills", 5)))
	round_s = maxf(10.0, float(rules.get("round_s", 180.0)))
	skill = float(rules.get("skill", 0.6))
	control = str(rules.get("control", "tactics"))
	seed_value = int(args.get("seed", str(randi() % 100000)))
	if net != "":
		seed_value = int(cfg["lan"].get("seed", 1))   # every PC builds the same world
	if mode == "story":
		block_builder = BlockBuilder.new()
		story_blueprint = BlockBuilder.load_blueprint(self)
		block_builder.setup(self, story_blueprint)
	_rng.seed = seed_value
	process_mode = Node.PROCESS_MODE_ALWAYS          # menus and tests keep working while paused;
	hud = Hud.new()                                  # the world and the fighters stop (PAUSABLE)
	hud.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(hud)
	var map_id: String = block_builder.biome_map_id() if block_builder != null else str(rules.get("map", "city"))
	var map_label := "Open hills" if map_id == "wilds" else "City streets"
	hud.show_loading("FORGING BATTLEGROUND", "Scouting %s sector..." % map_label, 0.18)
	if DisplayServer.get_name() != "headless":
		await get_tree().process_frame
	world = LevelAssembler.new() if mode == "story" else World.new()
	world.process_mode = Node.PROCESS_MODE_PAUSABLE
	world.pickup_kinds = ["health", "ammo", "health", "powerup"]   # as in sim/fighters.py, plus a med kit
	add_child(world)
	_dbg("build")
	hud.show_loading("FORGING BATTLEGROUND", "Constructing terrain, cover & pickups...", 0.36)
	if DisplayServer.get_name() != "headless":
		await get_tree().process_frame
	world.build(seed_value, map_id)
	_dbg("built")
	Sfx.ambience("ambient_city", -2.0 if world.map == "city" else -6.0)   # wind (and, in the city, a far hum)
	link = Link.new()
	link.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(link)
	link.fighters_ready.connect(_on_models_ready)
	link.message.connect(_on_model_message)
	link.link_lost.connect(_on_link_lost)
	hud.show_loading("WEAVING AI PATHING", "Baking navigation mesh & spawn lanes...", 0.58)
	var map: RID = get_world_3d().navigation_map
	for _i in 240:                                   # the navigation map is live after one sync
		await get_tree().physics_frame
		if NavigationServer3D.map_get_iteration_id(map) > 0:
			break
	for _i in 3:
		await get_tree().physics_frame
	_dbg("nav ready")
	await world.after_navigation()
	_dbg("pickups placed")
	if block_builder != null:
		visual_director = VisualDirector.new()
		add_child(visual_director)
		block_builder.apply_world(self)
		comms_hud = CommsHud.new()
		comms_hud.setup(self)
		add_child(comms_hud)
		rule_engine = RuleEngine.new()
		rule_engine.process_mode = Node.PROCESS_MODE_PAUSABLE
		add_child(rule_engine)
		rule_engine.setup(self, block_builder, story_blueprint)
	hud.show_loading("DEPLOYING FIGHTERS", "Preparing combatants & weapons...", 0.78)
	if block_builder != null:
		block_builder.spawn_fighters(self)
		companion_ai = CompanionAI.new()
		companion_ai.process_mode = Node.PROCESS_MODE_PAUSABLE
		add_child(companion_ai)
		for f in fighters + pending:
			if f.team == 0 and not f.is_human:
				companion_ai.attach_companion(self, f)
			elif f.story_role == "hunter_boss" and boss_controller == null:
				boss_controller = BossController.new()
				boss_controller.setup(self, f)
				add_child(boss_controller)
		quest_engine = QuestEngine.new()
		quest_engine.setup(self, block_builder, companion_ai)
		add_child(quest_engine)
		cutscene_director = CutsceneDirector.new()
		cutscene_director.setup(self)
		add_child(cutscene_director)
		var art = story_blueprint.get("surprise_artifact", null)
		if typeof(art) == TYPE_DICTIONARY and not (art as Dictionary).is_empty():
			artifact_system = ArtifactSystem.new()
			artifact_system.process_mode = Node.PROCESS_MODE_PAUSABLE
			add_child(artifact_system)
			artifact_system.setup(self, block_builder, art)
	else:
		_spawn_fighters()
	_dbg("fighters spawned")
	if human == null:
		_spec_cam = Camera3D.new()
		_spec_cam.fov = 70.0
		add_child(_spec_cam)
		_spec_cam.current = true
		_spec_cam.global_position = Vector3(0, 30, zone_radius)
		_spec_cam.look_at(Vector3.ZERO)
		hud.hint("Tab: follow the next fighter  ·  O: overview  ·  Esc: menu")
	else:
		if mode == "story":
			hud.hint("WASD move · mouse aim · click shoot · [F] Ping VEX-09 · [E] Hack terminal · K parry · R reload · V cam · Esc pause")
		else:
			hud.hint("WASD move · mouse aim · click shoot · right mouse scope · Space jump · Shift sprint · C crouch · K parry · R reload · V camera · Esc pause · F11 window")
	state = "LOADING"
	if net == "client":
		hud.hide_loading(args.has("screenshot"))
		hud.center("Waiting for the host...")
		hud.build_cards([])
		if not args.has("autoplay") and DisplayServer.get_name() != "headless":
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		return                                        # the host's snapshots run this PC's match
	if not args.has("offline") and mode == "story":
		_open_commander_link()
	_open_models()
	if pending.is_empty():
		_begin()


func _begin() -> void:
	# Every AI's model has loaded or failed: start with the fighters that can play.
	if state != "LOADING" or net == "client":
		return
	hud.hide_loading(args.has("screenshot"))
	var teams := {}
	for f in fighters:
		teams[f.team] = true
	hud.build_cards(fighters)
	if teams.size() < 2 and mode != "story":
		state = "OVER"
		outcome = "no_match"
		var why := "\n".join(load_notes) if not load_notes.is_empty() else "There is nobody to play against."
		hud.center("")
		hud.show_notice("The match cannot start", "No opponent could load its model, so nobody joined (AIs " +
				"without a working model do not play).\n\n" + why, _to_menu)
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		return
	state = "COUNTDOWN"
	_count_t = 0.0
	_rec_open()
	if cutscene_director != null and mode == "story":
		cutscene_director.play_vista_intro(str(story_blueprint.get("title", "Chapter 1")), block_builder.biome_map_id())
	if human != null and not args.has("autoplay") and DisplayServer.get_name() != "headless":
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _admit(f) -> void:
	# A fighter whose model is ready enters the arena.
	pending.erase(f)
	var p := _spawn_point(f)
	f.position = p
	f.rotation.y = atan2(p.x, p.z)
	add_child(f)
	fighters.append(f)


func _reject(f, why: String) -> void:
	pending.erase(f)
	var note := "%s does not play: %s" % [f.fname, why]
	load_notes.append(note)
	hud.feed(note, Color(1.0, 0.55, 0.45))
	Lan.send_event({"k": "gone", "fid": f.fid, "text": note})
	f.queue_free()


func _loading_text() -> String:
	var lines := ["Loading the AI models..."]
	for f in pending:
		lines.append("%s  (%s)" % [f.fname, f.info])
	return "\n".join(lines)


func _dbg(what: String) -> void:
	if args.has("trace"):
		printerr("MP_TRACE %s at %d ms" % [what, Time.get_ticks_msec()])


func _parse_args(list: PackedStringArray) -> Dictionary:
	var out := {}
	var i := 0
	while i < list.size():
		var a: String = list[i]
		if a.begins_with("--"):
			var k := a.substr(2)
			if i + 1 < list.size() and not list[i + 1].begins_with("--"):
				out[k] = list[i + 1]
				i += 1
			else:
				out[k] = "1"
		i += 1
	return out


func _config() -> Dictionary:
	# What to play: the menu's choice, or the command line (tests), or a duel against the playbook.
	if args.has("mode") or Session.config.is_empty():
		var m: String = args.get("mode", "duel")
		var ids: Array = str(args.get("ais", "none")).split(",", false)
		var slots := []
		for i in ids.size():
			var pid: String = ids[i]
			var label := "Opponent %d" % (i + 1) if m != "ffa" and m != "watch" else "AI %d" % (i + 1)
			if m == "teams" and i < ids.size() / 2 - 1 + (ids.size() % 2):
				label = "Teammate %d" % (i + 1)
			slots.append({"label": label, "ai": {"id": pid, "kind": "none" if pid == "none" else "model",
					"label": "Built-in playbook" if pid == "none" else pid, "short": "Playbook AI" if pid == "none" else pid.split(":")[-1].get_file().trim_suffix(".gguf")}})
		return {"mode": m, "slots": slots, "rules": {"skill": float(args.get("skill", "0.6")), "kills": maxi(0, int(args.get("kills", "5"))),
				"round_s": maxf(10.0, float(args.get("round-s", "180"))), "control": args.get("control", "tactics"),
				"camera": "FPS" if args.has("fps") else "TPS", "split": args.has("split"), "map": args.get("map", "city")}}
	return Session.config


# ------------------------------------------------------------- fighters
func _spawn_fighters() -> void:
	if net != "":
		_spawn_lan()
		return
	var specs := []
	var slots: Array = cfg.get("slots", [])
	var rules: Dictionary = cfg.get("rules", {})
	if mode != "watch":
		specs.append({"name": "You", "team": 0, "human": true, "ai": {}})
	for i in slots.size():
		var s: Dictionary = slots[i]
		var team := i + 1
		match mode:
			"duel":
				team = 1
			"teams":
				team = 0 if str(s.get("label", "")).begins_with("Teammate") else 1
			"watch":
				team = i % 2 if bool(rules.get("split", false)) else i
		var ai: Dictionary = s.get("ai", {})
		specs.append({"name": str(ai.get("short", "AI")), "team": team, "human": false, "ai": ai})
	teams_mode = mode == "teams" or (mode == "watch" and bool(rules.get("split", false)))
	var used := {}
	for s in specs:                                  # two fighters with the same model: "Qwen", "Qwen 2"
		var n: String = s["name"]
		if used.has(n):
			used[n] += 1
			s["name"] = "%s %d" % [n, used[n]]
		else:
			used[n] = 1
	zone_radius = minf(70.0, 30.0 + 5.0 * specs.size())
	if world.map == "city":
		zone_radius = minf(zone_radius, minf(world.city_half.x, world.city_half.y) - 4.0)
	world.set_pickup_radius(zone_radius * 0.8)
	var per_team := {}
	for i in specs.size():
		var s: Dictionary = specs[i]
		var color: Color
		if teams_mode:
			var k: int = per_team.get(s["team"], 0)
			per_team[s["team"]] = k + 1
			color = (TEAM_COLORS[int(s["team"]) % 2] as Color).lightened(0.12 * k)
		else:
			color = FFA_COLORS[i % FFA_COLORS.size()]
		var f = Fighter.new()
		var ai: Dictionary = s["ai"]
		var info: String = "You (keyboard and mouse)" if s["human"] else str(ai.get("label", "Built-in playbook"))
		f.setup(i, s["name"], int(s["team"]), color, s["human"], info)
		f.arena = self
		f.process_mode = Node.PROCESS_MODE_PAUSABLE
		var waits: bool = not s["human"] and str(ai.get("kind", "none")) != "none"
		if waits:
			pending.append(f)                        # joins once its model has loaded
		else:
			var p := _spawn_point(f)
			f.position = p                           # placed before it enters the world
			f.rotation.y = atan2(p.x, p.z)           # facing the middle
			add_child(f)
		if s["human"]:
			human = f
			f.make_camera(str(rules.get("camera", "TPS")) == "FPS")
			if args.has("autoplay"):
				var auto = FighterAI.new()
				auto.attach(f, self, 0.6, {}, "tactics", seed_value * 31 + i)
				f.brain = auto
		else:
			var brain = FighterAI.new()
			brain.attach(f, self, skill, ai, control, seed_value * 31 + i)
			f.brain = brain
		if not waits:
			fighters.append(f)


var _story_fid := 10


func spawn_story_fighter(spec: Dictionary, add_now := true):
	var fid := 0 if bool(spec.get("human", false)) else _story_fid
	if fid != 0:
		_story_fid += 1
	var t_id := int(spec.get("team", 1))
	var col: Color = BlockBuilder.TEAM_COLOR.get(t_id, FFA_COLORS[fid % FFA_COLORS.size()])
	var ai: Dictionary = spec.get("ai", {})
	var info := "Subject Zero (keyboard and mouse)" if bool(spec.get("human", false)) else str(ai.get("label", "Built-in playbook"))
	var f = Fighter.new()
	f.setup(fid, str(spec.get("name", "Unit")), t_id, col, bool(spec.get("human", false)), info)
	f.bot_id = str(fid)
	f.tag = str(spec.get("tag", ""))
	f.story_role = str(spec.get("role", ""))
	if f.story_role in ["defector", "ally_escort", "companion"]:
		f.character = "operator"
	if f.story_role == "hunter_boss":
		f.visual_scale = 1.38
	f.no_respawn = bool(spec.get("no_respawn", true))
	f.gravity_scale = float(spec.get("gravity_scale", 1.0))
	f.arena = self
	f.process_mode = Node.PROCESS_MODE_PAUSABLE
	var waits: bool = not bool(spec.get("human", false)) and str(ai.get("kind", "none")) != "none"
	if waits:
		pending.append(f)
	elif add_now:
		var p: Vector3 = spec.get("spawn_pos", _spawn_point(f))
		f.position = p
		f.rotation.y = float(spec.get("spawn_yaw", 0.0 if spec.has("spawn_pos") else atan2(p.x, p.z)))
		add_child(f)
	if bool(spec.get("human", false)):
		human = f
		f.make_camera(str((cfg.get("rules", {}) as Dictionary).get("camera", "TPS")) == "FPS")
		if args.has("autoplay"):
			var auto = FighterAI.new()
			auto.attach(f, self, 0.6, {}, "tactics", seed_value * 31 + fid)
			f.brain = auto
	else:
		var brain = FighterAI.new()
		brain.attach(f, self, skill, ai, str(spec.get("control", "tactics")), seed_value * 31 + fid)
		brain.yield_hp_pct = float(spec.get("yield_hp_pct", 0.0))
		f.brain = brain
	if not waits and add_now:
		fighters.append(f)
	return f


func fighter_by_id(id: int):
	for f in fighters + pending:
		if f.fid == id:
			return f
	return null


func on_nav(p: Vector3) -> Vector3:
	return NavigationServer3D.map_get_closest_point(get_world_3d().navigation_map, p)


func zone_point(rmin: float, rmax: float, rng: RandomNumberGenerator) -> Vector3:
	# A walkable point on the ground in the zone (not on a roof). On the city map: one of the checked
	# street spots (every one is reachable from the others).
	if world.map == "city" and not world.spawn_spots.is_empty():
		var ring: Array = world.spawn_spots.filter(func(s): return Vector2(s.x, s.z).length() >= rmin and Vector2(s.x, s.z).length() <= rmax)
		var pool: Array = ring if not ring.is_empty() else world.spawn_spots
		return pool[rng.randi() % pool.size()]
	var p := Vector3.ZERO
	for _i in 12:
		var a := rng.randf_range(0.0, TAU)
		var r := rng.randf_range(rmin, rmax)
		var x := cos(a) * r
		var z := sin(a) * r
		p = on_nav(Vector3(x, world.height_at(x, z), z))
		if world.is_ground(p) and Vector2(p.x - x, p.z - z).length() < 3.0 and world.in_play_area(p):
			return p
	return p


func _spawn_point(f) -> Vector3:
	# Somewhere in the zone, as far as possible from the living enemies. On the city map only the
	# street spots that world.gd checked (open sky above, inside the blocks, on the navigation mesh).
	var best := Vector3.ZERO
	var best_d := -1.0
	var city: bool = world.map == "city" and not world.spawn_spots.is_empty()
	for _i in 40:
		var p: Vector3 = world.spawn_spots[_rng.randi() % world.spawn_spots.size()] if city \
				else zone_point(minf(20.0, zone_radius * 0.5), zone_radius, _rng)
		if not city and not world.in_play_area(p):
			continue
		var d := 99.0
		for o in fighters:
			if o != f and o.alive and o.team != f.team:
				d = minf(d, p.distance_to(o.global_position))
		if city:
			d = minf(d, 32.0)                         # far enough is enough: do not push everyone to the edge
		if d > best_d:
			best_d = d
			best = p
	return best + Vector3(0, 0.1, 0)


func near_cover(p: Vector3) -> bool:
	for c in world.cover_points:
		if p.distance_to(c) < 2.0:
			return true
	return false


func pickup_list() -> Array:
	return world.pickup_list()


# ---------------------------------------------------------------- combat
func on_hit(shooter, target, amount: float) -> void:
	if state != "PLAYING" or not target.alive or not shooter.alive or target.team == shooter.team:
		return
	if target.parry_blocks(shooter.global_position):
		target.events.append({"kind": "parry", "source": shooter.fid})
		shooter.events.append({"kind": "parried", "target": target.fid})
		Sfx.at("parry", target.chest(), 0.0, 4.0, 50.0)
		return
	var dealt: float = target.take_hit(amount)
	if dealt <= 0.0:
		if target.shield_t > 0.0:
			Sfx.at("shield_hit", target.chest(), -3.0, 4.0, 50.0)
		return
	if shooter == human:
		Sfx.play("hitmarker", -4.0, 0.08)
		hud.hitmarker()
	shooter.hits += 1
	shooter.damage_dealt += dealt
	unit_damaged.emit(target, shooter, dealt)
	var d: float = shooter.global_position.distance_to(target.global_position)
	shooter.events.append({"kind": "damage_dealt", "amount": dealt, "dist": d, "target": target.fid})
	target.events.append({"kind": "damage_taken", "amount": dealt, "source": shooter.fid})
	if not target.alive:
		if shooter == human:
			Sfx.play("kill", -3.0, 0.0)
		if target == human:
			Sfx.play("death", -2.0, 0.0)
		shooter.kills += 1
		target.deaths += 1
		target.respawn_at = -1.0 if target.no_respawn else (t + RESPAWN_S)
		shooter.events.append({"kind": "kill", "target": target.fid})
		target.events.append({"kind": "death", "source": shooter.fid})
		if target.brain != null:
			target.brain.on_death(t, shooter)
		unit_killed.emit(target, shooter)
		var line := "%s took down %s" % [shooter.fname, target.fname]
		feed_log.append([snappedf(t, 0.1), line])
		record("combat", {"event": "kill", "shooter": shooter.fname, "target": target.fname,
				"amount": snappedf(dealt, 0.1), "dist": snappedf(d, 0.1), "text": line})
		hud.feed(line, shooter.color.lightened(0.2))
		Lan.send_event({"k": "feed", "text": line, "fid": shooter.fid, "victim": target.fid, "by": shooter.fname})
		if target == human:
			hud.center("Taken down by %s\nback in %d s" % [shooter.fname, int(RESPAWN_S)])
		_check_end()
	else:
		record("combat", {"event": "hit", "shooter": shooter.fname, "target": target.fname,
				"amount": snappedf(dealt, 0.1), "dist": snappedf(d, 0.1)})


func on_say(f, line: String) -> void:
	hud.chat(f.fname, f.color, line)
	Sfx.play("comms", -9.0)
	Lan.send_event({"k": "say", "fid": f.fid, "text": line})


func on_unit_yielded(f) -> void:
	var line := "%s yielded!" % f.fname
	hud.feed(line, Color(0.95, 0.82, 0.25))
	record("combat", {"event": "yield", "target": f.fname, "tag": f.tag})
	unit_yielded.emit(f)
	_check_end()


func _on_wall_broken(pos: Vector3, kind: String) -> void:
	record("combat", {"event": "wall_broken", "kind": kind, "pos": [snappedf(pos.x, 0.1), snappedf(pos.z, 0.1)]})
	wall_broken.emit(pos)


func emit_artifact_picked(f, artifact_id: String) -> void:
	record("pickup", {"fighter": f.fname if f != null else "", "kind": "artifact:" + artifact_id})
	artifact_picked.emit(f, artifact_id)


func team_kills() -> Dictionary:
	var out := {}
	for f in fighters:
		out[f.team] = int(out.get(f.team, 0)) + f.kills
	return out


func score_line() -> String:
	if teams_mode:
		var tk := team_kills()
		return "%s %d  :  %d %s" % [TEAM_NAMES[0], int(tk.get(0, 0)), int(tk.get(1, 0)), TEAM_NAMES[1]]
	var order := fighters.duplicate()
	order.sort_custom(func(a, b): return a.kills > b.kills)
	var parts := []
	for f in order:
		var n: String = f.fname if f.fname.length() <= 16 else f.fname.substr(0, 15) + "…"
		parts.append("%s %d" % [n, f.kills])
	return "   ·   ".join(parts)


func _check_end() -> void:
	if state != "PLAYING":
		return
	if block_builder != null:
		var sres: Dictionary = block_builder.evaluate_end(self)
		if bool(sres.get("over", false)):
			_end(str(sres.get("outcome", "win")), sres.get("team", null))
		return
	var tk := team_kills()
	var best_team = null
	var best := -1
	for k in tk:
		if int(tk[k]) > best:
			best = int(tk[k])
			best_team = k
	if kills_to_win > 0 and best >= kills_to_win:
		_end("win", best_team)
	elif t >= round_s:
		var values := tk.values()
		values.sort()
		values.reverse()
		if values.size() > 1 and int(values[0]) == int(values[1]):
			_end("draw", null)
		else:
			_end("timeout", best_team)


func _end_sting(team) -> void:
	# The end of the match: a rising sting if you (or your team) won, a falling one otherwise.
	Sfx.ambience("")
	if human == null:
		Sfx.play("win", -4.0, 0.0)
	else:
		Sfx.play("win" if team != null and human.team == team else "lose", -3.0, 0.0)


func _end(how: String, team) -> void:
	Engine.time_scale = 1.0
	state = "OVER"
	outcome = how
	var title := "Draw"
	if team != null:
		var names := []
		for f in fighters:
			if f.team == team:
				names.append(f.fname)
		winner = " & ".join(names)
		if teams_mode:
			title = "%s team wins" % TEAM_NAMES[int(team) % 2]
			if human != null:
				title = "Your team wins!" if human.team == team else "Your team lost"
		elif human != null and human.team == team:
			title = "You win!"
		else:
			title = "%s wins" % winner
		if how == "timeout":
			title += " (on time)"
	var rows := []
	var order := fighters.duplicate()
	order.sort_custom(func(a, b): return a.kills > b.kills or (a.kills == b.kills and a.deaths < b.deaths))
	for f in order:
		var share := "-"
		if f.brain != null and f.brain.uses_model():
			share = "%d%%%s" % [int(round(float(f.brain.stats()["llm_share"]) * 100.0)),
					" (keys)" if f.brain.control_mode == "keys" else ""]
		var lat_txt := "-"
		var lat_p50 := -1.0
		if f.brain != null and f.brain.uses_model():
			var l: Dictionary = f.brain.latency()
			if int(l["n"]) > 0:
				lat_p50 = float(l["p50"])
				lat_txt = "%s%s (%d)" % [FighterAI.seconds(lat_p50), " first key" if l["what"] == "first key" else "",
						int(l["n"])]
		rows.append({"name": f.fname, "color": f.color.lightened(0.2), "ai": f.info, "kills": f.kills, "deaths": f.deaths,
				"damage": f.damage_dealt, "accuracy": f.accuracy(), "model_share": share, "latency": lat_txt,
				"latency_p50": lat_p50})
	Session.last_result = {"title": title, "fighters": rows.map(func(r): return {"name": r["name"], "kills": r["kills"], "deaths": r["deaths"]})}
	record("end", {"outcome": how, "winner": winner, "fighters": rows})
	_rec_close()
	_end_sting(team)
	link.close()
	if brain_link != null:
		brain_link.end_match(how, t)
		brain_link.close()
	if mode == "story" and bool(Session.story_session.get("active", false)):
		Session.last_story_result = {
			"outcome": how,
			"match_log": _rec_path,
			"fighters": rows,
			"dilemma_deltas": rule_engine.dilemma_deltas if rule_engine != null else [],
		}
		hud.show_end(title, rows, _to_story_intermission, _to_menu, "Continue to Intermission")
	elif net == "host":
		var net_rows := []
		for r in rows:
			var nr: Dictionary = r.duplicate()
			nr["color"] = (r["color"] as Color).to_html(false)
			net_rows.append(nr)
		Lan.send_event({"k": "end", "rows": net_rows, "winner_team": -1 if team == null else int(team), "how": how,
				"title": title})
		Lan.end_match()
		hud.show_end(title, rows, Lan.back_to_lobby, _to_menu, "Back to the fight lobby")
	else:
		hud.show_end(title, rows, _play_again, _to_menu)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _play_again() -> void:
	get_tree().paused = false
	get_tree().reload_current_scene()


func _to_story_intermission() -> void:
	Engine.time_scale = 1.0
	get_tree().paused = false
	link.close()
	if brain_link != null:
		brain_link.close()
	get_tree().change_scene_to_file("res://scenes/story.tscn")


func _to_menu() -> void:
	Engine.time_scale = 1.0
	get_tree().paused = false
	link.close()
	if net != "":
		Lan.arena = null
		Lan.leave("You left the fight.")
	get_tree().change_scene_to_file("res://scenes/menu.tscn")


func _open_commander_link() -> void:
	var roster := []
	for f in fighters + pending:
		if f.team == 1 and f.brain != null and f.brain.control_mode == "commander_squad":
			roster.append({"bot_id": f.bot_id, "type": "BOT", "max_hp": f.max_hp})
	if roster.is_empty():
		return
	brain_link = BrainLink.new()
	brain_link.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(brain_link)
	brain_link.orders_received.connect(func(orders: Array):
		for o in orders:
			var bid := str(o.get("bot_id", ""))
			for f in fighters:
				if f.bot_id == bid and f.brain != null:
					f.brain.apply_commander_order(o))
	brain_link.broadcast_received.connect(func(txt: String):
		if txt != "":
			hud.chat("OVERSEER CORTEX", Color(1.0, 0.55, 0.25), txt))
	var combat_ai: Dictionary = Session.story_session.get("combat_ai", {})
	var profile_id := str(combat_ai.get("id", ""))
	brain_link.configure(args.get("brain-url", "ws://127.0.0.1:%d/v1/ws" % Session.PORT),
			Session.client_key(), {}, func(): return t, profile_id, Session.local_key)
	brain_link.start()
	var ch := int(story_blueprint.get("chapter_index", 1))
	brain_link.start_match("story_ch%d_%d" % [ch, seed_value], clampi(ch, 1, 10), round_s,
			human.max_hp if human != null else 100.0, roster, world.cover_points, world.contested, world.world_bounds())


# ---------------------------------------------------------------- models
func _open_models() -> void:
	var ns := str(Session.story_session.get("campaign_id", "")) if mode == "story" else ""
	var want := []
	for f in pending:
		if f.brain != null and f.brain.uses_model():
			var spec := {"id": str(f.fid), "profile": str(f.brain.profile.get("id", "none")), "control": f.brain.control_mode,
					"hybrid": f.brain.hybrid}
			if ns != "":
				spec["faiss_namespace"] = ns
			want.append(spec)
	if want.is_empty():
		return
	_load_started = _wall
	var names := []
	for f in pending:
		if f.brain != null and f.brain.uses_model():
			names.append("%s (%s)" % [f.fname, f.info])
	hud.show_loading("WAKING AI FIGHTERS", "Loading models: " + ", ".join(names), 0.88)
	hud.center("")
	if args.has("offline"):
		_on_link_lost("offline (no AI service)")
		return
	if not await Session.ensure_service():
		_on_link_lost("AI service not available (%s)" % Session.service_note)
		return
	var dt := Time.get_datetime_dict_from_system(false)
	var meta := {
		"date": "%04d-%02d-%02d" % [int(dt["year"]), int(dt["month"]), int(dt["day"])],
		"time": "%02d:%02d:%02d" % [int(dt["hour"]), int(dt["minute"]), int(dt["second"])],
		"mode": mode, "control_type": control, "map": world.map, "kills_to_win": kills_to_win,
		"round_s": round_s, "skill": skill, "seed": seed_value, "system": _sys_info(),
	}
	link.open("ws://127.0.0.1:%d/local/fighter" % Session.PORT, Session.local_key, want, meta)


func _on_models_ready(list: Array) -> void:
	for r in list:
		var f = fighter_by_id(int(str(r.get("id", "-1"))))
		if f == null or f.brain == null:
			continue
		f.brain.model_ready = bool(r.get("ok", false)) and r.get("engine") != null
		f.brain.model_error = "" if f.brain.model_ready else str(r.get("error", "not available"))
		f.brain.next_think = t
		if pending.has(f):
			if f.brain.model_ready:
				_admit(f)
			else:
				_reject(f, "its model could not be loaded (%s)" % f.brain.model_error)
				continue
		if f.brain.key_mode():
			f.brain.brief()                          # the briefing runs while the countdown does
	for f in pending.duplicate():                    # not in the answer at all
		_reject(f, "the AI service did not load its model")
	hud.center("")
	_begin()


func _on_model_message(m: Dictionary) -> void:
	if args.has("debug-keys") and str(m.get("type", "")) != "key":
		print("KEYS_RECV t=%.2f %s" % [t, JSON.stringify(m)])
	var f = fighter_by_id(int(str(m.get("id", "-1"))))
	if f == null or f.brain == null:
		return
	match str(m.get("type", "")):
		"tactic":
			f.brain.on_tactic(m)
		"fail":
			f.brain.on_fail(m)
		"key":
			f.brain.on_key(m)
		"keys_done":
			f.brain.on_keys_done(m)
		"cached":
			f.brain.on_cached(m)
		"cache_sync":
			f.brain.on_cache_sync(m)
		"briefed":
			f.brain.on_briefed(m)
		"lesson":
			f.brain.on_lesson(m)


func _on_link_lost(reason: String) -> void:
	for f in pending.duplicate():
		_reject(f, reason)
	if state == "LOADING":
		hud.center("")
		_begin()
	for f in fighters:
		if f.brain != null and f.brain.uses_model():
			f.brain.model_ready = false
			f.brain.waiting = false
			if f.brain.model_error == "":
				f.brain.model_error = reason


# ------------------------------------------------------------------ loop
func _physics_process(delta: float) -> void:
	if net == "client":
		_client_step(delta)
		return
	if net == "host":
		_snap_t += delta
		if _snap_t >= 0.05:
			_snap_t = 0.0
			Lan.send_snapshot(_snapshot())
	if paused:
		return
	if state == "COUNTDOWN":
		_count_t += delta
		var left := COUNTDOWN_S - _count_t
		hud.center("%d" % int(ceil(left)) if left > 0.0 else "")
		_count_beep(left)
		if left <= 0.0:
			state = "PLAYING"
			hud.center("FIGHT!")
			Sfx.play("go", -2.0)
			get_tree().create_timer(0.8).timeout.connect(_clear_center_if.bind("FIGHT!"))
			if rule_engine != null:
				rule_engine.start()
		return
	if state != "PLAYING":
		return
	t += delta
	if block_builder != null:
		block_builder.step(self, delta)
	if artifact_system != null:
		artifact_system.step(delta)
	if brain_link != null:
		brain_link.poll()
		_cmd_state_t += delta
		if _cmd_state_t >= 0.1 and human != null:
			_cmd_state_t = 0.0
			_cmd_pick_t += 0.1
			human.near_cover = near_cover(human.global_position)
			var cmd_bots := []
			for f in fighters:
				if f.team == 1 and f.brain != null and f.brain.control_mode == "commander_squad":
					cmd_bots.append(f)
			var send_pk := _cmd_pick_t >= 2.0
			if send_pk:
				_cmd_pick_t = 0.0
			brain_link.send_state(t, human, cmd_bots, world.pickup_list(), send_pk)
			brain_link.flush_events()
	_hurt_cue()
	for f in fighters:
		if f.brain == null:
			f.events.clear()
		if f.alive and f.net_mode != "remote" and (f.global_position.y < -6.0 or f.global_position.y > 40.0
				or not world.in_play_area(f.global_position * Vector3(0.97, 1.0, 0.97))):
			var back := _spawn_point(f)                # fell through the map or got outside the fence
			f.global_position = back
			f.velocity = Vector3.ZERO
			_dbg("out of the play area: %s moved back to %s" % [f.fname, str(back)])
		if not f.alive and not f.no_respawn and f.respawn_at >= 0.0 and t >= f.respawn_at:
			var p := _spawn_point(f)
			f.respawn_at_point(p, atan2(p.x, p.z))
			if f.net_mode == "remote":
				f.net_ignore_until = t + 0.6           # its old packets must not pull it back
				f.net_set(p, atan2(p.x, p.z), 0.0, false, Vector3.ZERO)
			if f == human:
				hud.center("")
	for pair in world.collect_pickups(delta, fighters):
		pair[0].pickup(pair[1])
		_pickup_sound(pair[0], str(pair[1]))
		pickups_taken[pair[1]] = int(pickups_taken.get(pair[1], 0)) + 1
		record("pickup", {"fighter": pair[0].fname, "kind": str(pair[1])})
		Lan.send_event({"k": "pickup", "fid": pair[0].fid, "kind": pair[1]})
		if pair[1] in ["shield", "speed", "triple_shot"]:
			hud.feed("%s picked up %s" % [pair[0].fname, str(pair[1]).replace("_", " ")], Color(0.85, 0.85, 1.0))
	if t >= _rec_next_t:
		_rec_next_t = t + REC_STEP_S
		_rec_moves()
	_check_end()


func _pickup_sound(f, kind: String) -> void:
	var name := "powerup" if kind in ["shield", "speed", "triple_shot"] else "pickup"
	if f == human:
		Sfx.play(name, -3.0, 0.0)
	else:
		Sfx.at(name, f.chest(), -4.0, 3.0, 40.0)


var _beeped := -1
var _last_hp := -1.0


func _count_beep(left: float) -> void:
	# One beep as each number of the countdown appears.
	var n := int(ceil(left))
	if n > 0 and n != _beeped:
		_beeped = n
		Sfx.play("beep", -4.0, 0.0)


func _hurt_cue() -> void:
	# Your health went down (by a shot here, or as the host reports it in a multiplayer fight).
	if human == null:
		return
	if human.alive and _last_hp >= 0.0 and human.hp < _last_hp - 0.5:
		Sfx.play("hurt", -3.0)
	_last_hp = human.hp if human.alive else -1.0


func _clear_center_if(_text: String) -> void:
	if state == "PLAYING" and (human == null or human.alive):
		hud.center("")


func _process(delta: float) -> void:
	_wall += delta
	if hud == null:
		return
	if state == "LOADING" and not pending.is_empty():
		hud.center(_loading_text())
		if _wall - _load_started > LOAD_TIMEOUT_S:
			_on_link_lost("its model took more than %d s to load" % int(LOAD_TIMEOUT_S))
	hud.update(delta, self, human)
	if _spec_cam != null and not fighters.is_empty():
		_follow(delta)
	if args.has("pause-at") and not _paused_once and _wall >= float(args["pause-at"]) and human != null:
		_paused_once = true                          # tests: show the pause menu once
		set_paused(true)
	if args.has("scope-at") and human != null:
		human.force_scope = _wall >= float(args["scope-at"])      # tests: look through the scope
	_maybe_screenshot()
	if args.has("seconds") and _wall >= float(args["seconds"]):
		_quit()


var _paused_once := false


func _follow(delta: float) -> void:
	var want_pos: Vector3
	var look: Vector3
	if _overview:
		var a := _wall * 0.08
		want_pos = Vector3(cos(a) * zone_radius * 1.1, 38.0, sin(a) * zone_radius * 1.1)
		look = Vector3.ZERO
	else:
		var f = fighters[_spec_idx % fighters.size()]
		var b := Basis(Vector3.UP, f.rotation.y)
		want_pos = f.global_position + b * Vector3(0.8, 3.0, 6.5)
		look = f.global_position + Vector3(0, 1.3, 0) + b * Vector3(0, 0, -6.0)
	_spec_cam.global_position = _spec_cam.global_position.lerp(want_pos, clampf(delta * 4.0, 0.0, 1.0))
	if _spec_cam.global_position.distance_to(look) > 0.5:
		_spec_cam.look_at(look)


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_ESCAPE:
			if state == "OVER":
				_to_menu()
			elif human == null:
				_to_menu()
			else:
				set_paused(not paused)
		elif event.physical_keycode == KEY_TAB and _spec_cam != null:
			_overview = false
			_spec_idx = (_spec_idx + 1) % maxi(1, fighters.size())
		elif event.physical_keycode == KEY_O and _spec_cam != null:
			_overview = not _overview
	elif event is InputEventMouseButton and event.pressed and human != null and not paused and state != "OVER" \
			and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED and not args.has("autoplay"):
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func set_paused(on: bool) -> void:
	paused = on
	if net == "":
		get_tree().paused = on                    # a multiplayer fight never stops for one player
	hud.show_pause(on, set_paused.bind(false), _to_menu)
	if DisplayServer.get_name() != "headless" and not args.has("autoplay"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if on else Input.MOUSE_MODE_CAPTURED


# --------------------------------------------------------------- testing
func _maybe_screenshot() -> void:
	if _shot_taken or not args.has("screenshot") or DisplayServer.get_name() == "headless":
		return
	if _wall >= float(args.get("screenshot-at", "8")):
		_shot_taken = true
		get_viewport().get_texture().get_image().save_png(args["screenshot"])


func _quit() -> void:
	if _quitting:
		return
	_quitting = true
	var out := []
	for f in fighters:
		var row := {"name": f.fname, "team": f.team, "human": f.is_human, "kills": f.kills, "deaths": f.deaths,
				"shots": f.shots, "hits": f.hits, "damage": int(f.damage_dealt), "alive": f.alive}
		if f.brain != null:
			row["tactic"] = f.brain.tactic
			row["source"] = f.brain.source
			row["model"] = {"ready": f.brain.model_ready, "error": f.brain.model_error}
			row["stats"] = f.brain.stats()
			row["said"] = f.brain.recent_lines
			var lat: Dictionary = f.brain.latency()
			lat.erase("recent")
			row["latency"] = lat
			var tactics := {}
			for h in f.brain.history:
				tactics[h[1]] = int(tactics.get(h[1], 0)) + 1
			row["tactics_used"] = tactics
		out.append(row)
	if _rec_file != null:
		record("end", {"outcome": outcome if outcome != "" else "quit", "winner": winner, "fighters": out})
		_rec_close()
	print("AA_ARENA " + JSON.stringify({"net": net, "mode": mode, "t": snappedf(t, 0.1), "state": state, "outcome": outcome,
			"winner": winner, "zone_radius": zone_radius, "feed": feed_log, "fighters": out, "pickups": pickups_taken,
			"sounds": Sfx.played, "spawn_spots": world.spawn_spots.size(), "match_log": _rec_path,
			"link": {"state": link.state, "error": link.last_error}}))
	link.close()
	get_tree().quit()


# ------------------------------------------------------------ recording
static func _sys_info() -> Dictionary:
	return {
		"os": OS.get_name(),
		"cpu": OS.get_processor_name(),
		"cores": OS.get_processor_count(),
		"gpu": RenderingServer.get_video_adapter_name(),
		"godot": str(Engine.get_version_info().get("string", "")),
		"headless": DisplayServer.get_name() == "headless",
	}


func _rec_open() -> void:
	if _rec_file != null or Session.repo == "":
		return
	var dir_path := Session.repo.path_join("data/logs/matches")
	DirAccess.make_dir_recursive_absolute(dir_path)
	var files: Array = Array(DirAccess.get_files_at(dir_path)).filter(func(n): return str(n).ends_with(".jsonl"))
	files.sort()
	for old_f in files.slice(0, maxi(0, files.size() - REC_KEEP + 1)):
		DirAccess.remove_absolute(dir_path.path_join(str(old_f)))
	var dt := Time.get_datetime_dict_from_system(false)
	var date_s := "%04d-%02d-%02d" % [int(dt["year"]), int(dt["month"]), int(dt["day"])]
	var time_s := "%02d:%02d:%02d" % [int(dt["hour"]), int(dt["minute"]), int(dt["second"])]
	var tag_t := "%02d-%02d-%02d" % [int(dt["hour"]), int(dt["minute"]), int(dt["second"])]
	var net_tag := ("_" + net) if net != "" else ""
	_rec_label = "match_%s_%s_%s_%s%s_%d" % [date_s, tag_t, mode, control, net_tag, OS.get_process_id() % 10000]
	_rec_path = dir_path.path_join(_rec_label + ".jsonl")
	_rec_file = FileAccess.open(_rec_path, FileAccess.WRITE)
	if _rec_file == null:
		return
	var roster := []
	for f in fighters:
		var item := {"id": f.fid, "name": f.fname, "team": f.team, "human": f.is_human, "info": f.info}
		if f.brain != null:
			item.merge({
				"profile_id": str(f.brain.profile.get("id", "none")),
				"ai_label": str(f.brain.profile.get("label", "Built-in playbook")),
				"ai_kind": str(f.brain.profile.get("kind", "none")),
				"model": str(f.brain.profile.get("model", "")),
				"control_mode": f.brain.control_mode,
				"hybrid": f.brain.hybrid,
				"model_ready": f.brain.model_ready,
			})
		roster.append(item)
	_rec_file.store_line(JSON.stringify({
		"rec": "meta",
		"label": _rec_label,
		"file": _rec_path,
		"date": date_s,
		"time": time_s,
		"datetime_iso": Time.get_datetime_string_from_system(false, true),
		"mode": mode,
		"control_type": control,
		"map": world.map,
		"kills_to_win": kills_to_win,
		"round_s": round_s,
		"skill": skill,
		"seed": seed_value,
		"teams_mode": teams_mode,
		"net": net,
		"system": _sys_info(),
		"fighters": roster,
	}))
	_rec_file.flush()


func record(kind: String, data: Dictionary) -> void:
	if _rec_file == null:
		return
	var row := {"rec": kind, "t": snappedf(t, 0.01), "wall_s": snappedf(_wall, 0.01)}
	row.merge(data, true)
	_rec_file.store_line(JSON.stringify(row))
	if _wall - _rec_flush_t >= 1.0 or kind in ["meta", "end", "combat"]:
		_rec_flush_t = _wall
		_rec_file.flush()


func _rec_moves() -> void:
	if _rec_file == null:
		return
	var rows := []
	for f in fighters:
		var p: Vector3 = f.global_position
		var v: Vector3 = f.velocity
		var mv: Vector2 = f.ctrl.get("move", Vector2.ZERO)
		var item := {
			"id": f.fid, "name": f.fname, "team": f.team, "alive": f.alive,
			"hp": int(ceil(f.hp)), "ammo": f.ammo, "reserve": f.reserve,
			"kills": f.kills, "deaths": f.deaths, "crouching": f.crouching,
			"pos": [snappedf(p.x, 0.02), snappedf(p.y, 0.02), snappedf(p.z, 0.02)],
			"yaw_deg": snappedf(fposmod(-rad_to_deg(f.rotation.y), 360.0), 0.1),
			"pitch_deg": snappedf(rad_to_deg(f.pitch), 0.1),
			"vel": [snappedf(v.x, 0.02), snappedf(v.y, 0.02), snappedf(v.z, 0.02)],
			"speed": snappedf(Vector2(v.x, v.z).length(), 0.02),
			"ctrl": {
				"move": [snappedf(mv.x, 0.02), snappedf(mv.y, 0.02)],
				"fire": bool(f.ctrl.get("fire", false)),
				"dash": bool(f.ctrl.get("dash", false)),
				"jump": bool(f.ctrl.get("jump", false)),
				"crouch": bool(f.ctrl.get("crouch", false)),
				"parry": bool(f.ctrl.get("parry", false)),
			},
		}
		if f.brain != null:
			item["ai"] = f.brain.trace_snapshot()
		rows.append(item)
	record("move", {"fighters": rows})


func _rec_close() -> void:
	if _rec_file != null:
		_rec_file.flush()
		_rec_file.close()
		_rec_file = null


# ============================================================ multiplayer
# A multiplayer fight (lan.gd over Colyseus). The host's PC runs this match as usual, with every
# AI; other players' fighters are "remote" (moved by their packets, hit and killed here). On a
# joining PC everything is a "puppet" drawn from the host's snapshots, except its own fighter,
# which it moves itself; its shots go to the host, which decides what they hit.

func _spawn_lan() -> void:
	var lan: Dictionary = cfg["lan"]
	teams_mode = mode == "teams"
	var specs := []
	for p in lan.get("players", []):
		specs.append({"name": str(p["name"]), "team": int(p["team"]), "human": true, "peer": str(p["peer"]), "ai": {}})
	for s in cfg.get("slots", []):
		var ai: Dictionary = s.get("ai", {})
		specs.append({"name": str(ai.get("short", "AI")), "team": int(s.get("team", 1)), "human": false, "peer": "",
				"ai": ai})
	if not teams_mode:
		for i in specs.size():
			specs[i]["team"] = i                       # free-for-all: everyone on their own
	var used := {}
	for s in specs:
		var n: String = s["name"]
		if used.has(n):
			used[n] += 1
			s["name"] = "%s %d" % [n, used[n]]
		else:
			used[n] = 1
	zone_radius = minf(70.0, 30.0 + 5.0 * specs.size())
	if world.map == "city":
		zone_radius = minf(zone_radius, minf(world.city_half.x, world.city_half.y) - 4.0)
	world.set_pickup_radius(zone_radius * 0.8)
	var me_id: String = Lan.my_id()
	var per_team := {}
	for i in specs.size():
		var s: Dictionary = specs[i]
		var color: Color
		if teams_mode:
			var k: int = per_team.get(s["team"], 0)
			per_team[s["team"]] = k + 1
			color = (TEAM_COLORS[int(s["team"]) % 2] as Color).lightened(0.12 * k)
		else:
			color = FFA_COLORS[i % FFA_COLORS.size()]
		var f = Fighter.new()
		var mine: bool = s["human"] and s["peer"] == me_id
		var info: String = ("Player on another PC" if not mine else "You (keyboard and mouse)") if s["human"] \
				else str(s["ai"].get("label", "AI"))
		f.setup(i, s["name"], int(s["team"]), color, s["human"], info)
		f.arena = self
		f.process_mode = Node.PROCESS_MODE_PAUSABLE
		if s["human"] and not mine:
			f.character = "operator"                   # other players look different from you
		var waits := false
		if net == "host":
			if mine:
				human = f
			elif s["human"]:
				f.net_mode = "remote"
				f.peer = s["peer"]
			else:
				var brain = FighterAI.new()
				brain.attach(f, self, skill, s["ai"], control, seed_value * 31 + i)
				f.brain = brain
				waits = str(s["ai"].get("kind", "none")) != "none"
		else:
			if mine:
				human = f
				f.net_mode = "own"
				f.peer = me_id
			else:
				f.net_mode = "puppet"
				f.visible = false                      # until the host's snapshots show it
		if waits:
			pending.append(f)
			continue
		var p := _spawn_point(f)
		f.position = p
		f.rotation.y = atan2(p.x, p.z)
		add_child(f)
		fighters.append(f)
		if f == human:
			f.make_camera(false)
			if args.has("autoplay"):                    # tests: the playbook plays for this PC's player
				var auto = FighterAI.new()
				auto.attach(f, self, 0.6, {}, "tactics", seed_value * 31 + i + (0 if net == "host" else 7))
				f.brain = auto


func _snapshot() -> Dictionary:
	var fs := []
	for f in fighters:
		var p: Vector3 = f.global_position
		var v: Vector3 = f._net_vel if f.net_mode == "remote" else f.velocity
		fs.append([f.fid, snappedf(p.x, 0.01), snappedf(p.y, 0.01), snappedf(p.z, 0.01), snappedf(f.rotation.y, 0.01),
				snappedf(f.pitch, 0.01), f.crouching, snappedf(v.x, 0.01), snappedf(v.y, 0.01), snappedf(v.z, 0.01),
				int(ceil(f.hp)), f.alive, f.kills, f.deaths, f.shield_t > 0.0,
				f.fire_timer > Fighter.FIRE_RATE * 0.3 or f._net_fire, f.spawn_id])
	var snap := {"t": snappedf(t, 0.01), "st": state, "f": fs, "s": _shots}
	_shots = []
	if state == "COUNTDOWN":
		snap["cd"] = snappedf(COUNTDOWN_S - _count_t, 0.1)
	_snap_n += 1
	if _snap_n % 5 == 0:
		snap["p"] = world.pickup_net()
	return snap


var _shots: Array = []
var _snap_n := 0


func lan_shot(f, from: Vector3, to: Vector3) -> void:
	# The host: a shot to draw on the other PCs (sent with the next snapshot).
	if net == "host" and _shots.size() < 64:
		_shots.append([f.fid, snappedf(from.x, 0.01), snappedf(from.y, 0.01), snappedf(from.z, 0.01),
				snappedf(to.x, 0.01), snappedf(to.y, 0.01), snappedf(to.z, 0.01)])


func lan_remote_state(sid: String, d) -> void:
	for f in fighters:
		if f.net_mode == "remote" and f.peer == sid:
			if t >= f.net_ignore_until and d is Array:
				f.net_apply(d)
			return


func lan_remote_fire(sid: String, d) -> void:
	if state != "PLAYING" or not (d is Array) or d.size() < 6:
		return
	for f in fighters:
		if f.net_mode == "remote" and f.peer == sid:
			f.fire_from(Fighter.v3(d, 0), Fighter.v3(d, 3))
			return


func lan_peer_left(sid: String) -> void:
	for f in fighters.duplicate():
		if f.peer == sid and f.net_mode == "remote":
			hud.feed("%s left the fight" % f.fname, Color(1.0, 0.7, 0.5))
			Lan.send_event({"k": "gone", "fid": f.fid, "text": "%s left the fight" % f.fname})
			fighters.erase(f)
			f.queue_free()
	hud.build_cards(fighters)


func lan_host_gone() -> void:
	if state == "OVER" and net == "client":
		return
	state = "OVER"
	hud.center("")
	hud.show_notice("The fight is over", "The host left the fight (or the connection to the multiplayer server was lost).", _to_menu)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _client_step(delta: float) -> void:
	# A joining PC: send this player's fighter to the host ~30 times a second.
	if human == null or state == "OVER":
		return
	_send_t += delta
	if _send_t >= 0.033:
		_send_t = 0.0
		var s: Array = human.net_state()
		s.append(human.parry_timer > 0.0)
		Lan.send_state(s)


func lan_snapshot(snap: Dictionary) -> void:
	if net != "client":
		return
	t = float(snap.get("t", t))
	var st := str(snap.get("st", state))
	if st == "COUNTDOWN":
		var left := float(snap.get("cd", 0.0))
		hud.center("%d" % int(ceil(left)) if left > 0.0 else "")
		_count_beep(left)
	elif st == "PLAYING" and state != "PLAYING":
		hud.center("FIGHT!")
		Sfx.play("go", -2.0)
		get_tree().create_timer(0.8).timeout.connect(_clear_center_if.bind("FIGHT!"))
	if st == "PLAYING":
		_hurt_cue()
	if state != "OVER":
		state = st
	for e in snap.get("f", []):
		var f = fighter_by_id(int(e[0]))
		if f == null:
			continue
		var pos := Vector3(float(e[1]), float(e[2]), float(e[3]))
		f.hp = float(e[10])
		f.kills = int(e[12])
		f.deaths = int(e[13])
		f.shield_t = 1.0 if bool(e[14]) else 0.0
		var alive := bool(e[11])
		if f == human:
			if int(e[16]) != _own_spawn:
				_own_spawn = int(e[16])
				f.respawn_at_point(pos, float(e[4]))   # placed (or back from the dead) where the host says
				if state == "PLAYING":
					hud.center("")
			elif f.alive and not alive:
				f.alive = false
				f.collision_layer = 0
			continue
		f.visible = true
		f.net_set(pos, float(e[4]), float(e[5]), bool(e[6]), Vector3(float(e[7]), float(e[8]), float(e[9])), bool(e[15]))
		if alive != f.alive:
			f.alive = alive
			f.collision_layer = Fighter.LAYER_FIGHTERS if alive else 0
	for s in snap.get("s", []):
		var f = fighter_by_id(int(s[0]))
		if f != null and f != human:
			f.show_shot(Vector3(float(s[1]), float(s[2]), float(s[3])), Vector3(float(s[4]), float(s[5]), float(s[6])))
	if snap.has("p"):
		world.sync_pickups(snap["p"], 0.05)


func lan_event(ev: Dictionary) -> void:
	if net != "client":
		return
	match str(ev.get("k", "")):
		"feed":
			var by = fighter_by_id(int(ev.get("fid", -1)))
			hud.feed(str(ev.get("text", "")), by.color.lightened(0.2) if by != null else Color.WHITE)
			if human != null and int(ev.get("victim", -1)) == human.fid:
				hud.center("Taken down by %s\nback in %d s" % [str(ev.get("by", "?")), int(RESPAWN_S)])
				Sfx.play("death", -2.0, 0.0)
			elif human != null and int(ev.get("fid", -1)) == human.fid:
				Sfx.play("kill", -3.0, 0.0)
		"say":
			var f = fighter_by_id(int(ev.get("fid", -1)))
			if f != null:
				f.say(str(ev.get("text", "")))
				hud.chat(f.fname, f.color, str(ev.get("text", "")))
				Sfx.play("comms", -9.0)
		"pickup":
			if human != null and int(ev.get("fid", -1)) == human.fid:
				human.pickup(str(ev.get("kind", "")))
				_pickup_sound(human, str(ev.get("kind", "")))
		"gone":
			var f = fighter_by_id(int(ev.get("fid", -1)))
			hud.feed(str(ev.get("text", "")), Color(1.0, 0.6, 0.5))
			if f != null and f != human:
				fighters.erase(f)
				f.queue_free()
		"end":
			state = "OVER"
			var rows := []
			for r in ev.get("rows", []):
				var nr: Dictionary = r.duplicate()
				nr["color"] = Color.html(str(r.get("color", "ffffff")))
				rows.append(nr)
			var title := str(ev.get("title", "The fight is over"))
			if human != null and int(ev.get("winner_team", -2)) >= 0:
				var won: bool = human.team == int(ev["winner_team"])
				title = ("Your team wins!" if won else "Your team lost") if teams_mode else ("You win!" if won else title)
			_end_sting(int(ev.get("winner_team", -1)) if int(ev.get("winner_team", -1)) >= 0 else null)
			hud.show_end(title, rows, Lan.back_to_lobby, _to_menu, "Back to the fight lobby")
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
