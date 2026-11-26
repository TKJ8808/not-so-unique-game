# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0d504f8ed1317cea46a5
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends Node3D
## Spawns Surprise Artifacts (relics or breakable monoliths), detects Subject Zero pickup,
## applies local gameplay mutators, and notifies /story/artifact_hook for AI interference.

const Breakable := preload("res://scripts/breakable.gd")
const Vfx := preload("res://scripts/vfx.gd")

var arena
var builder
var artifact := {}
var active := false
var picked := false
var _relic_pos := Vector3.ZERO
var _relic_node: Node3D = null
var _monolith: Node = null
var _chrono_active := false
var _seismic_ready := false
var _crown_active := false
var _ping_t := 0.0
var _whisper_active := false
var _scramble_until := -1.0


func setup(p_arena, p_builder, art: Dictionary) -> void:
	arena = p_arena
	builder = p_builder
	artifact = art.duplicate(true)
	if artifact.is_empty():
		return
	var rng := RandomNumberGenerator.new()
	rng.seed = int(arena.seed_value) + 777
	var mode := str(artifact.get("spawn_mode", "hidden_corner"))
	if mode == "center_plaza":
		_relic_pos = arena.on_nav(Vector3(3.5, 0.0, 3.5))
	else:
		_relic_pos = arena.zone_point(minf(15.0, arena.zone_radius * 0.45), arena.zone_radius * 0.8, rng)
	if mode == "inside_breakable_monolith":
		_spawn_monolith(_relic_pos)
	else:
		_spawn_relic(_relic_pos)
	arena.unit_killed.connect(_on_unit_killed)


func _spawn_monolith(p: Vector3) -> void:
	var b := Breakable.new()
	var size := Vector3(1.4, 2.8, 1.4)
	b.position = p + Vector3(0, size.y * 0.5, 0)
	b.setup("glass", size, 40.0, Color(0.95, 0.35, 0.85))
	if DisplayServer.get_name() != "headless":
		var mi := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = size
		mi.mesh = bm
		var mat := StandardMaterial3D.new()
		mat.albedo_color = Color(0.85, 0.25, 0.95, 0.55)
		mat.emission_enabled = true
		mat.emission = Color(0.95, 0.3, 1.0)
		mat.emission_energy_multiplier = 1.6
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		mi.material_override = mat
		b.add_child(mi)
	arena.world.nav_region.add_child(b)
	_monolith = b
	b.broken.connect(func(pos: Vector3, _kind: String):
		_relic_pos = pos
		_spawn_relic(pos))


func _spawn_relic(p: Vector3) -> void:
	active = true
	if DisplayServer.get_name() == "headless":
		return
	var holder := Node3D.new()
	holder.position = p + Vector3(0, 1.1, 0)
	var mi := MeshInstance3D.new()
	var pm := PrismMesh.new()
	pm.size = Vector3(0.65, 0.9, 0.65)
	mi.mesh = pm
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.25, 0.95, 1.0)
	mat.emission_enabled = true
	mat.emission = Color(0.25, 0.95, 1.0)
	mat.emission_energy_multiplier = 2.6
	mi.material_override = mat
	holder.add_child(mi)
	add_child(holder)
	_relic_node = holder


func _on_unit_killed(f, _shooter) -> void:
	if not active and not picked and f != null and f.story_role == "hunter_boss" \
			and str(artifact.get("spawn_mode", "")) == "boss_drop":
		_relic_pos = f.global_position
		_spawn_relic(_relic_pos)


func step(delta: float) -> void:
	if _relic_node != null and active and not picked:
		_relic_node.rotation.y += delta * 2.4
		_relic_node.position.y = _relic_pos.y + 1.1 + sin(arena.t * 3.0) * 0.18
	if active and not picked and arena.human != null and arena.human.alive:
		if arena.human.global_position.distance_to(_relic_pos) <= 2.1:
			_collect()
	if _chrono_active and arena.human != null and arena.human.alive:
		var low: bool = arena.human.hp <= arena.human.max_hp * 0.25
		Engine.time_scale = 0.45 if low else 1.0
	if _seismic_ready and arena.human != null and arena.human.fire_timer > 0.12:
		builder.collapse_cover_near(arena, "near_player")
	if _crown_active:
		for f in arena.fighters:
			if f.yielded and f.alive:
				f.take_hit(9999.0)
				arena.hud.feed("Crown of Spite executed yielded %s" % f.fname, Color(1.0, 0.35, 0.35))
	if _whisper_active:
		_ping_t += delta
		if _ping_t >= 5.0:
			_ping_t = 0.0
			for f in arena.fighters:
				if f.team == 1 and f.alive:
					var d := int(round(arena.human.global_position.distance_to(f.global_position)))
					arena.hud.feed("WHISPER: %s detected %dm away" % [f.fname, d], Color(0.85, 0.55, 1.0))
					break


func _collect() -> void:
	picked = true
	active = false
	if _relic_node != null:
		_relic_node.queue_free()
		_relic_node = null
	var aid := str(artifact.get("id", "art_relic"))
	var arch := str(artifact.get("archetype", "cache_scrambler"))
	var aname := str(artifact.get("name", arch.replace("_", " ").capitalize()))
	Sfx.play("powerup", -1.0)
	Vfx.elim(arena, _relic_pos + Vector3(0, 1.0, 0), Color(0.25, 0.95, 1.0))
	arena.hud.feed("ARTIFACT ACQUIRED: %s" % aname, Color(0.25, 0.95, 1.0))
	arena.emit_artifact_picked(arena.human, aid)
	apply_archetype(arch)


func apply_archetype(arch: String) -> void:
	match arch:
		"cache_scrambler":
			scramble_local_caches(10.0)
			_post_hook("cache_scrambler", 10.0)
		"bandit_spoofer":
			_post_hook("bandit_spoofer", 12.0)
		"grammar_fracture":
			_post_hook("grammar_fracture", 8.0)
		"neural_tether":
			for f in arena.fighters:
				if f.team == 1 and f.alive and f.story_role != "hunter_boss" and f.brain != null:
					f.brain.set_team_id(0, Color(0.25, 0.78, 1.0))
					arena.hud.feed("NEURAL TETHER: %s hijacked to your side!" % f.fname, Color(0.25, 0.95, 1.0))
					break
		"seismic_key":
			_seismic_ready = true
		"chrono_lens":
			_chrono_active = true
		"crown_of_spite":
			_crown_active = true
			if arena.human != null:
				arena.human.damage_mult = 1.4
		"whispering_shard":
			_whisper_active = true
		"size_inverter":
			for f in arena.fighters:
				if f.team == 1 and f.alive:
					f.scale = Vector3.ONE * 0.68
			arena.hud.feed("SIZE INVERTER: Enemy scale distorted!", Color(0.25, 0.95, 1.0))
		"gravity_flipper":
			for f in arena.fighters:
				f.gravity_scale = 0.36
			arena.hud.feed("GRAVITY FLIPPER: Low-G arena engaged!", Color(0.25, 0.95, 1.0))


func scramble_local_caches(duration_s: float) -> void:
	_scramble_until = arena.t + duration_s
	for f in arena.fighters:
		if f.brain != null and f.brain.hybrid:
			f.brain._l1_cache.clear()
			f.brain._cache_asked = false
			f.brain._cache_sig_asked = ""


func _post_hook(hook: String, duration_s: float) -> void:
	if arena.args.has("offline") or bool(Session.story_session.get("offline", false)):
		return
	var cid := str(Session.story_session.get("campaign_id", ""))
	if cid == "":
		return
	Session.request(HTTPClient.METHOD_POST, "/story/artifact_hook", {
		"campaign_id": cid, "hook": hook, "duration_s": duration_s,
	}, 6.0)
