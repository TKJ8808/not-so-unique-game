# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-bd63a8d642efc11e8338
extends SceneTree
## The soldier (player) and the alien (bots, with the soldier's clips) load as rigged characters,
## each clip is there, and every track of every clip points at a bone that exists.
##   godot --headless --path godot --script res://tools/test_characters.gd

const Visual := preload("res://scripts/character_visual.gd")


func _init() -> void:
	var ok := true
	for spec in [["soldier", ""], ["alien", "soldier"]]:
		var holder := Node3D.new()
		root.add_child(holder)
		var v = Visual.new()
		holder.add_child(v)
		v.setup(spec[0], Color(1, 0.4, 0.3), spec[1])
		if v.player == null or v._skel == null:
			print("CHAR %s: NOT LOADED (placeholder)" % spec[0])
			ok = false
			continue
		var line := "CHAR %s: skeleton %d bones, prefix %s |" % [spec[0], v._skel.get_bone_count(),
				v._bone_prefix(v._skel.get_bone_name(0))]
		for n in v.player.get_animation_list():
			var a: Animation = v.player.get_animation(n)
			var missing := 0
			for i in a.get_track_count():
				var bone := str(a.track_get_path(i)).get_slice(":", 1)
				if v._skel.find_bone(bone) < 0:
					missing += 1
			line += " %s %.1fs %d tracks%s |" % [n, a.length, a.get_track_count(), "" if missing == 0 else " (%d MISSING)" % missing]
			ok = ok and missing == 0
		for need in ["idle", "run", "jump", "dodge"]:
			if not v.player.has_animation(need):
				line += " no %s!" % need
				ok = false
		print(line)
	print("CHAR_TEST ", "PASS" if ok else "FAIL")
	quit(0 if ok else 1)
