# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-d0e32e8fc9b26ec45fe2
extends SceneTree
## Checks character_visual.gd with the generated test character: the model loads, the animation
## from the separate file is added, and movement picks it (run; walk falls back to run).
##   godot --headless --path godot --script res://tools/test_visual.gd

const Visual := preload("res://scripts/character_visual.gd")


func _init() -> void:
	var holder := Node3D.new()
	root.add_child(holder)
	var v = Visual.new()
	holder.add_child(v)
	v.setup("test", Color(1, 0.4, 0.3))
	var ok: bool = v.player != null and v.player.has_animation("run") and v._rig == null
	v.animate(0.1, 6.0, false, false)
	var running: bool = v.current == "run" and v.player.is_playing()
	v.animate(0.1, 2.0, false, false)                    # walk speed: no walk clip, so run plays
	var fallback: bool = v.current == "run"
	var track: String = str(v.player.get_animation("run").track_get_path(0)) if ok else ""
	var resolves: bool = ok and v.player.get_node(v.player.root_node).get_node_or_null(NodePath(track.get_slice(":", 0))) != null
	var p2 = Visual.new()
	holder.add_child(p2)
	p2.setup("no_such_character", Color.WHITE)
	var placeholder: bool = p2.player == null and p2._rig != null
	print("VISUAL_TEST loaded=%s running=%s fallback=%s track=%s resolves=%s placeholder=%s" % [ok, running,
			fallback, track, resolves, placeholder])
	quit(0 if (ok and running and fallback and resolves and placeholder) else 1)
