# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-584ff088f042cb64c047
extends SceneTree
## Commander mode can be left, and its levels progress: Esc pauses (the world stops, a menu shows),
## "Back to menu" returns to the menu; after a loss the round report offers "Play again" (same level),
## after a win "Next level" (one level up, more aliens); the last level does not wrap round to level 1.
##   godot --path godot --script res://tools/test_commander_exit.gd -- --offline --mute --no-save [--shots DIR]

var _shots := ""


func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	var args := OS.get_cmdline_user_args()
	var i := args.find("--shots")
	if i >= 0 and i + 1 < args.size():
		_shots = args[i + 1]
	root.get_node("Session").config = {"mode": "commander", "rules": {"map": "city", "level": 1, "round_s": 180}}
	change_scene_to_file("res://scenes/main.tscn")
	var main: Node = null
	for _f in 900:
		await process_frame
		main = current_scene
		if main != null and main.get("_started") == true:
			break
	_check(main != null and main._started, "commander mode started")
	for _f in 30:
		await process_frame
	# 1) Esc pauses
	_esc()
	for _f in 10:
		await process_frame
	_check(main.paused and paused, "Esc paused the match")
	var p0: Vector3 = main.bots[0].global_position
	var t0: float = main.t
	for _f in 30:
		await process_frame
	_check(main.t == t0 and main.bots[0].global_position == p0, "nothing moves while paused")
	_check(_button(main, "Back to menu") != null and _button(main, "RESUME") != null, "pause menu shows Resume and Back to menu")
	await _shot("pause")
	# 2) Esc again resumes
	_esc()
	for _f in 20:
		await process_frame
	_check(not main.paused and not paused and main.t > t0, "Esc resumed")
	# 3) the same screen as the fighter matches: the clock bar shows the level
	_check(str(main.hud._top.text).contains("LEVEL 1 / 10") and main.hud._hp_bar.max_value == main.player.max_hp,
			"HUD shows the level and the health bar")
	# 4) a loss: Play again, same level, no automatic restart
	var saved = root.get_node("Session").prefs.get("commander", null)
	main._end_match("loss")
	for _f in 10:
		await process_frame
	_check(_button(main, "PLAY AGAIN") != null and _button(main, "Back to menu") != null and not main._advance,
			"after a loss the report offers Play again and Back to menu")
	await _shot("round_end_loss")
	_button(main, "PLAY AGAIN").pressed.emit()
	for _f in 10:
		await process_frame
	_check(main.state == "PLAYING" and main.level == 1 and _button(main, "PLAY AGAIN") == null, "Play again replays level 1")
	# 5) a win: Next level, one more alien, and the level is unlocked
	var n1: int = main.bots.size()
	main._end_match("win")
	for _f in 10:
		await process_frame
	_check(_button(main, "NEXT LEVEL") != null and main._advance and main.best >= 2, "after a win the report offers Next level")
	await _shot("round_end_win")
	_button(main, "NEXT LEVEL").pressed.emit()
	for _f in 10:
		await process_frame
	_check(main.state == "PLAYING" and main.level == 2 and main.bots.size() == n1 + 1, "Next level starts level 2 with more aliens")
	# 6) the last level does not wrap round to level 1
	main.level = main.MAX_LEVEL
	main._end_match("win")
	for _f in 10:
		await process_frame
	_check(_button(main, "PLAY AGAIN") != null and not main._advance, "the final level offers Play again (no wrap to level 1)")
	_button(main, "PLAY AGAIN").pressed.emit()
	for _f in 10:
		await process_frame
	_check(main.level == main.MAX_LEVEL, "the final level is replayed")
	if saved == null:                                  # leave the player's saved progress as it was
		root.get_node("Session").prefs.erase("commander")
	else:
		root.get_node("Session").prefs["commander"] = saved
	root.get_node("Session").save_prefs()
	# 7) pause, then Back to menu
	_esc()
	for _f in 5:
		await process_frame
	_button(main, "Back to menu").pressed.emit()
	for _f in 60:
		await process_frame
	_check(current_scene != null and current_scene.scene_file_path == "res://scenes/menu.tscn" and not paused,
			"Back to menu returned to the menu")
	print("COMMANDER_EXIT_OK")
	quit()


func _esc() -> void:
	var e := InputEventKey.new()
	e.physical_keycode = KEY_ESCAPE
	e.keycode = KEY_ESCAPE
	e.pressed = true
	Input.parse_input_event(e)
	var up := e.duplicate()
	up.pressed = false
	Input.parse_input_event(up)


func _button(from: Node, text: String) -> Button:
	for n in from.find_children("*", "Button", true, false):
		if (n as Button).text == text and not n.is_queued_for_deletion() and n.is_visible_in_tree():
			return n
	return null


func _shot(name: String) -> void:
	if _shots == "" or DisplayServer.get_name() == "headless":
		return
	await process_frame
	root.get_texture().get_image().save_png(_shots.path_join("commander_%s.png" % name))


func _check(ok: bool, what: String) -> void:
	print(("PASS " if ok else "FAIL ") + what)
	if not ok:
		print("COMMANDER_EXIT_FAILED")
		quit(1)
