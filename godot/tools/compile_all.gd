# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-3c92d3f7b82a92be072c
extends Node
## Compiles every script under res://scripts and res://tools inside the running game (so the autoloads
## Session, Lan and Sfx exist, unlike --script runs); prints COMPILE_OK or the failures, then quits.
##   godot --headless --path godot res://tools/compile_all.tscn


func _ready() -> void:
	var bad := []
	for dir in ["res://scripts", "res://tools"]:
		for f in DirAccess.get_files_at(dir):
			if not f.ends_with(".gd"):
				continue
			var s = load(dir + "/" + f)
			if s == null or not (s is GDScript) or not (s as GDScript).can_instantiate():
				bad.append(f)
	print("COMPILE_OK" if bad.is_empty() else "COMPILE_FAILED " + ", ".join(bad))
	get_tree().quit(0 if bad.is_empty() else 1)
