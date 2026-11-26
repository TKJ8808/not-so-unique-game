# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-2b1bde48616cbf44ac87
extends SceneTree
## Prints a character's bone names (to find the hand, finger and spine bones).
##   godot --headless --path godot --script res://tools/inspect_bones.gd -- assets/characters/soldier/character.fbx


func _init() -> void:
	for path in OS.get_cmdline_user_args():
		var root: Node = (load("res://" + path) as PackedScene).instantiate()
		for s in root.find_children("*", "Skeleton3D", true, false):
			var sk: Skeleton3D = s
			var names := []
			for i in sk.get_bone_count():
				names.append(sk.get_bone_name(i))
			print("BONES %s %s" % [path, ", ".join(names)])
		root.free()
	quit()
