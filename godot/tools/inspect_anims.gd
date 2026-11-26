# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-86dd12e39a637085849b
extends SceneTree
## For Mixamo animation files: the clip length, track count, and how far the hips travel
## (x = sideways, z = forward/back in the file's frame) — tells "strafe left" from "strafe right"
## and whether a clip walks off ("root motion").
##   godot --headless --path godot --script res://tools/inspect_anims.gd -- a.fbx b.fbx ...


func _init() -> void:
	for path in OS.get_cmdline_user_args():
		var root: Node = (load("res://" + path) as PackedScene).instantiate()
		var aps := root.find_children("*", "AnimationPlayer", true, false)
		for ap in aps:
			for n in (ap as AnimationPlayer).get_animation_list():
				if n == "RESET":
					continue
				var a: Animation = (ap as AnimationPlayer).get_animation(n)
				var travel := "no hips track"
				for i in a.get_track_count():
					var tp := str(a.track_get_path(i))
					if a.track_get_type(i) == Animation.TYPE_POSITION_3D and tp.ends_with("Hips"):
						var c := a.track_get_key_count(i)
						var p0: Vector3 = a.track_get_key_value(i, 0)
						var p1: Vector3 = a.track_get_key_value(i, c - 1)
						travel = "hips move %s (from %s)" % [str((p1 - p0).snapped(Vector3.ONE * 0.01)), str(p0.snapped(Vector3.ONE * 0.01))]
				print("ANIM %s | %s %.2fs %d tracks | %s" % [path.get_file(), n, a.length, a.get_track_count(), travel])
		root.free()
	quit()
