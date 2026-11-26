# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-33fdb90ef3670d465901
extends SceneTree
## Loads (compiles) every script under res://scripts and res://tools; prints PARSE_OK or the failures.
##   godot --headless --path godot --script res://tools/parse_all.gd


func _init() -> void:
	var bad := []
	for dir in ["res://scripts", "res://tools"]:
		for f in DirAccess.get_files_at(dir):
			var text := FileAccess.get_file_as_string(dir + "/" + f)
			var uses_autoload := text.contains("Session.") or text.contains("Lan.") or text.contains("Colyseus.")
			if f.ends_with(".gd") and f != "parse_all.gd" and not uses_autoload:     # those: run their scene
				var s = load(dir + "/" + f)
				if s == null or not (s as GDScript).can_instantiate():
					bad.append(f)
	print("PARSE_OK" if bad.is_empty() else "PARSE_FAILED " + ", ".join(bad))
	quit(0 if bad.is_empty() else 1)
