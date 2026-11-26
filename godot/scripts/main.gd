# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-426b4677da2bfa9ca78a
extends Node3D
## Adaptive Arena 3D: one player against a squad of bots in a small open world. The bots are led by
## the Python brain server (server/app.py): it reads how you play, picks a counter plan every
## decision window and sends each bot its orders. Without a server the bots attack on their own.
##
## Command line (after "--"):
##   --brain-url ws://127.0.0.1:8000/v1/ws   server address (default)
##   --offline                                no server
##   --api-key-file PATH                      the server's client key (default ../data/client_api_key)
##   --llm-preset P --llm-model M --llm-key K your own cloud model for the bots' commander (hello.llm)
##   --level N --seed N --round-s S           start level (1-10), world seed, round length
##   --map city|wilds                         the map (default: the menu's choice, else city)
##   --autoplay                               a scripted player (tests; progress is not saved)
##   --no-save                                do not save the campaign's progress
##   --seconds S                              quit after S seconds and print a JSON summary
##   --screenshot PATH --screenshot-at S      save one frame (not in --headless)

const World := preload("res://scripts/world.gd")
const Player := preload("res://scripts/player.gd")
const Bot := preload("res://scripts/bot.gd")
const Link := preload("res://scripts/brain_link.gd")
const Hud := preload("res://scripts/hud.gd")

const BOT_COLORS := [Color(1.0, 0.35, 0.3), Color(1.0, 0.6, 0.2), Color(0.9, 0.3, 0.6), Color(0.85, 0.85, 0.3),
		Color(0.7, 0.4, 1.0)]

var args := {}
var world
var player
var bots: Array = []
var link
var hud
var level := 1
var seed_value := 1
var round_s := 180.0
var t := 0.0                          # seconds since match start
var match_no := 0
var state := "PLAYING"                # PLAYING | ROUND_END
var end_t := 0.0
var results: Array = []
var _wall := 0.0
var _next_state := 0.0
var _next_events := 0.0
var _next_pickups := 0.0
var _shot_taken := false
var _next_debug := 0.0
var paused := false
const NEXT_MATCH_S := 8.0             # after a win, the round report waits this long before the next level
const MAX_LEVEL := 10                 # the campaign: clear a level to unlock the next (brain/protocol.py allows 10)
var best := 1                         # the highest level unlocked (saved in user://prefs.json)
var _advance := false                 # the round report's button goes to the next level (a win) or replays this one
var _aim_mult := 1.0                  # the level's squad: steadier aim and faster trigger as levels go up
var _fire_mult := 1.0


static func squad_size(lvl: int) -> int:
	return mini(8, 4 + lvl / 2)           # 4, 5, 5, 6, 6, 7, 7, 8, 8, 8


static func squad_hp(lvl: int) -> float:
	return 80.0 + (lvl - 1) * 10.0        # 80 .. 170


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS          # the pause menu and the link keep working while paused;
	args = _parse_args(OS.get_cmdline_user_args())   # the world, the player and the bots stop (PAUSABLE)
	seed_value = int(args.get("seed", str(randi() % 100000)))
	level = clampi(int(args.get("level", "1")), 1, MAX_LEVEL)
	round_s = float(args.get("round-s", "180"))
	var rules: Dictionary = Session.config.get("rules", {}) if Session.config.get("mode", "") == "commander" else {}
	if rules.has("level") and not args.has("level"):
		level = clampi(int(rules["level"]), 1, MAX_LEVEL)
	best = maxi(level, saved_best())
	if rules.has("round_s") and not args.has("round-s"):
		round_s = float(rules["round_s"])
	var map_name := str(args.get("map", rules.get("map", "city")))
	hud = Hud.new()
	hud.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(hud)
	hud.show_loading("COMMANDER BRIEFING", "Deploying %s battlefield..." % ("Open hills" if map_name == "wilds" else "City streets"), 0.20)
	if DisplayServer.get_name() != "headless":
		await get_tree().process_frame
	world = World.new()
	world.process_mode = Node.PROCESS_MODE_PAUSABLE
	add_child(world)
	world.build(seed_value, map_name)
	Sfx.ambience("ambient_city", -2.0 if world.map == "city" else -6.0)
	link = Link.new()
	link.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(link)
	link.plan_received.connect(_on_plan)
	link.orders_received.connect(_on_orders)
	link.broadcast_received.connect(hud.say)
	link.coach_received.connect(_on_coach_note)
	link.broadcast_received.connect(func(_text): Sfx.play("comms", -6.0))   # the commander's callout
	link.status_changed.connect(hud.status)
	link.summary_received.connect(_on_summary)
	hud.show_loading("WEAVING SQUAD PATHS", "Mapping cover & patrol vectors...", 0.58)
	# the navigation map is usable only after the navigation server has synced it once
	var map: RID = get_world_3d().navigation_map
	for _i in 240:
		await get_tree().physics_frame
		if NavigationServer3D.map_get_iteration_id(map) > 0:
			break
	for _i in 3:
		await get_tree().physics_frame
	await world.after_navigation()
	if args.has("offline"):
		hud.status("offline: no brain server")
	else:
		var llm := {}
		if args.has("llm-preset") and args.has("llm-model") and args.has("llm-key"):
			llm = {"preset": args["llm-preset"], "model": args["llm-model"], "api_key": args["llm-key"]}
		link.configure(args.get("brain-url", "ws://127.0.0.1:8000/v1/ws"), _read_key(), llm, func(): return t)
		link.start()
	hud.show_loading("SPAWNING SQUAD", "Commander link live — entering arena...", 0.92)
	_new_match()
	hud.hide_loading(args.has("screenshot"))
	if not args.has("autoplay") and DisplayServer.get_name() != "headless":
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	_started = true


var _started := false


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


func _read_key() -> String:
	var path: String = args.get("api-key-file", "")
	if path == "":
		path = ProjectSettings.globalize_path("res://").path_join("../data/client_api_key").simplify_path()
	if not FileAccess.file_exists(path):
		hud.status("no client key at %s (start the brain server once to create it)" % path)
		return ""
	return FileAccess.get_file_as_string(path).strip_edges()


# ------------------------------------------------------------- matches
func _new_match() -> void:
	for b in bots:
		b.queue_free()
	bots.clear()
	if player != null:
		player.queue_free()
	t = 0.0
	state = "PLAYING"
	hud.show_center("")
	hud.hide_round_end()
	hud.show_help()
	player = Player.new()
	player.name = "Player"
	player.process_mode = Node.PROCESS_MODE_PAUSABLE
	player.position = world.spawn_point(Vector3.ZERO, 0.0) + Vector3(0, 0.1, 0)   # on the ground, not in a building
	add_child(player)
	player.cover_points = world.cover_points
	player.match_time = func(): return t
	player.died.connect(func(_src): _end_match("loss"))
	if args.get("debug", "") == "frames":
		player.trace_frames = 40
	if args.has("autoplay"):
		player.autoplay = true
		player.first_person = DisplayServer.get_name() == "headless"
		player.bots_ref = func(): return bots
	if not args.has("offline"):
		player.telemetry = link
	var n := squad_size(level)
	var hp := squad_hp(level)
	var k := (level - 1) / float(MAX_LEVEL - 1)
	_aim_mult = lerpf(1.3, 0.65, k)       # level 1 sprays, level 10 aims about twice as tight
	_fire_mult = lerpf(0.8, 1.25, k)
	var roster := []
	for i in n:
		var b = Bot.new()
		b.process_mode = Node.PROCESS_MODE_PAUSABLE
		b.position = world.spawn_point(player.global_position, 35.0)   # placed before it enters the world
		add_child(b)
		b.setup(str(i), hp, player, BOT_COLORS[i % BOT_COLORS.size()])
		b.aim_noise *= _aim_mult
		b.fire_mult *= _fire_mult
		b.link = null if args.has("offline") else link
		bots.append(b)
		roster.append({"bot_id": str(i), "type": "BOT", "max_hp": hp})
	match_no += 1
	hud.level = level
	hud.max_level = MAX_LEVEL
	hud.banner("LEVEL %d\n%d aliens%s" % [level, n, "  ·  final level" if level == MAX_LEVEL else ""], 2.5)
	if args.has("offline"):
		hud.set_offline_plan()
	else:
		link.start_match("godot-%d-%d" % [seed_value, match_no], level, round_s, player.max_hp, roster,
				world.cover_points, world.contested, world.world_bounds())


func _end_match(outcome: String) -> void:
	if state != "PLAYING":
		return
	state = "ROUND_END"
	end_t = _wall
	if not args.has("offline"):
		link.end_match(outcome, t)
	var kills := 0
	for b in bots:
		if not b.alive:
			kills += 1
	results.append({"match": match_no, "level": level, "outcome": outcome, "duration_s": snappedf(t, 0.1),
			"bots_down": kills, "shots": player.shots, "hits": player.hits, "hp_left": max(0.0, player.hp)})
	if outcome == "abort":
		return                                         # leaving or quitting: no report, no sounds
	# Progression: a win unlocks the next level; a loss or running out of time replays this one.
	var won := outcome == "win"
	_advance = won and level < MAX_LEVEL
	if won and level + 1 > best and level < MAX_LEVEL:
		best = level + 1
		_save_best()
	var title: String
	var next_line: String
	if won and level == MAX_LEVEL:
		title = "All %d levels cleared" % MAX_LEVEL
		next_line = "The commander has nothing left to send. Play the final level again, or go back to the menu."
	elif won:
		title = "Level %d cleared" % level
		next_line = "Next: level %d  ·  %d aliens  ·  %d HP each, steadier aim" % [level + 1, squad_size(level + 1),
				int(squad_hp(level + 1))]
	else:
		title = "You were taken down" if outcome == "loss" else "Time is up"
		next_line = "Level %d again: take down every alien to unlock level %d." % [level, mini(level + 1, MAX_LEVEL)] \
				if level < MAX_LEVEL else "Level %d again: take down every alien to finish the campaign." % level
	var acc: float = 100.0 * player.hits / maxf(1.0, player.shots)
	var stats := "%d of %d aliens down  ·  accuracy %d%%  ·  %d:%02d played" % [kills, bots.size(), int(acc),
			int(t) / 60, int(t) % 60]
	hud.best = best
	hud.show_round_end(title, stats + "\n" + next_line, "Next level" if _advance else "Play again", won,
			_next_match, _to_menu)
	if outcome == "loss":
		Sfx.play("death", -2.0, 0.0)
	Sfx.play("win" if outcome == "win" else "lose", -3.0, 0.0)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if not args.has("autoplay") else Input.mouse_mode


func _process(delta: float) -> void:
	if not _started:
		return
	if link != null and not args.has("offline"):
		link.poll()                                    # also while paused: the connection stays open
	if paused:
		return
	_wall += delta
	if state == "PLAYING":
		t += delta
		for kind in world.update_pickups(delta, player):
			player.pickup(kind)
		var left := 0
		for b in bots:
			if b.alive:
				left += 1
		if t >= _next_state:
			_next_state = t + 0.1
			if not args.has("offline"):
				var with_pickups := t >= _next_pickups
				if with_pickups:
					_next_pickups = t + 1.0
				link.send_state(t, player, bots, world.pickup_list(), with_pickups)
		if t >= _next_events:
			_next_events = t + 0.25
			if not args.has("offline"):
				link.flush_events()
		hud.update_commander(delta, player, left, bots.size(), max(0.0, round_s - t))
		if left == 0:
			_end_match("win")
		elif t >= round_s:
			_end_match("timeout")
	elif (_advance and _wall - end_t > NEXT_MATCH_S) or Input.is_physical_key_pressed(KEY_ENTER):
		_next_match()
	elif _advance:
		hud.round_end_note("level %d starts in %d s  ·  Enter: now  ·  Esc: menu" % [level + 1,
				int(ceil(NEXT_MATCH_S - (_wall - end_t)))])
	else:
		hud.round_end_note("Enter: play again  ·  Esc: menu")   # a loss waits for the player
	_maybe_screenshot()
	if args.has("debug") and _wall >= _next_debug:
		_next_debug = _wall + (0.5 if args["debug"] == "fast" else 5.0)
		var line := "t=%.0f player %s vy %.1f floor %s hp %d |" % [t, str(player.global_position.snapped(Vector3.ONE * 0.1)),
				player.velocity.y, str(player.is_on_floor()), int(player.hp)]
		for b in bots:
			line += " bot%s d=%.0f %s %s shots %d hits %d blocked %s |" % [b.bot_id,
					b.global_position.distance_to(player.global_position), b.order.get("action", "-"),
					"alive" if b.alive else "down", b.shots, b.hits, b.blocked_by]
		print(line)
	if args.has("seconds") and _wall >= float(args["seconds"]):
		_quit()


func _unhandled_input(event: InputEvent) -> void:
	if not _started or _quitting:
		return
	if event is InputEventKey and event.pressed and not event.echo and event.physical_keycode == KEY_ESCAPE:
		if state == "ROUND_END":
			_to_menu()                                 # as the arena's end screen
		else:
			set_paused(not paused)
	elif event is InputEventMouseButton and event.pressed and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED \
			and state == "PLAYING" and not paused and not args.has("autoplay"):
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func set_paused(on: bool) -> void:
	paused = on
	get_tree().paused = on
	hud.show_pause(on, set_paused.bind(false), _to_menu)
	Sfx.ui("open" if on else "back", -6.0)
	if DisplayServer.get_name() != "headless" and not args.has("autoplay"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if on else Input.MOUSE_MODE_CAPTURED


func _next_match() -> void:
	if state != "ROUND_END" or _quitting:
		return
	if _advance:
		level += 1                                     # a win: on to the next level
	_advance = false
	_next_state = 0.0
	_next_events = 0.0
	_next_pickups = 0.0
	_new_match()
	if not args.has("autoplay") and DisplayServer.get_name() != "headless":
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _to_menu() -> void:
	# Leave commander mode: tell the brain server the match was abandoned, close the link, go back.
	if _quitting:
		return
	_quitting = true
	if state == "PLAYING":
		_end_match("abort")
	get_tree().paused = false
	link.close()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	get_tree().change_scene_to_file("res://scenes/menu.tscn")


# ------------------------------------------------------------- progress
static func saved_best() -> int:
	var c = Session.prefs.get("commander", {})
	return clampi(int(c.get("best", 1)), 1, MAX_LEVEL) if typeof(c) == TYPE_DICTIONARY else 1


func _save_best() -> void:
	if args.has("autoplay") or args.has("no-save"):
		return                                         # test runs do not touch the player's progress
	Session.prefs["commander"] = {"best": best}
	Session.save_prefs()


# ------------------------------------------------------------- the brain
func _on_plan(plan: Dictionary) -> void:
	hud.set_plan(plan)
	for b in bots:
		# the plan picks the squad's aim and trigger for its tactic; the level scales both
		b.aim_noise = float(plan.get("aim_noise", 0.05)) * _aim_mult
		b.fire_mult = float(plan.get("fire_mult", 1.0)) * _fire_mult


func _on_orders(orders: Array) -> void:
	for o in orders:
		for b in bots:
			if b.bot_id == str(o.get("bot_id", "")):
				b.set_order(o)


func _on_coach_note(note: Dictionary) -> void:
	var lesson := str(note.get("lesson", "")).strip_edges()
	if lesson != "":
		hud.say("Coach: " + lesson)


func _on_summary(summary: Dictionary) -> void:
	if not results.is_empty():
		results[-1]["brain"] = {"windows": summary.get("windows"), "used": summary.get("windows_used_for_update"),
				"policy_version": summary.get("policy_version")}


# -------------------------------------------------------------- testing
func _maybe_screenshot() -> void:
	if _shot_taken or not args.has("screenshot") or DisplayServer.get_name() == "headless":
		return
	if _wall >= float(args.get("screenshot-at", "6")):
		_shot_taken = true
		var img := get_viewport().get_texture().get_image()
		img.save_png(args["screenshot"])


var _quitting := false


func _quit() -> void:
	if _quitting:
		return
	_quitting = true
	if state == "PLAYING":
		_end_match("abort")
	for _i in 30:                      # let match_end go out and the summary come back
		link.poll()
		await get_tree().process_frame
	var summary := {"matches": results, "link": {"state": link.state, "counts": link.counts, "llm": link.llm_on,
			"last_error": link.last_error, "session": link.session_id}, "cover_points": world.cover_points.size(),
			"seed": seed_value}
	print("AA_SUMMARY " + JSON.stringify(summary))
	link.close()
	get_tree().quit()
