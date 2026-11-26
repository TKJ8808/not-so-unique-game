# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-fd119a988d7466e2b78d
extends SceneTree
## Prints every node of an imported model with its type, and for meshes the box they fill in the
## model's own space (to find a gun's barrel axis, a hand bone, and so on).
##   godot --headless --path godot --script res://tools/inspect_nodes.gd -- path/inside/godot.fbx


func _init() -> void:
	for path in OS.get_cmdline_user_args():
		var scene: PackedScene = load("res://" + path)
		var root := scene.instantiate()
		var total := AABB()
		for n in root.find_children("*", "", true, false):
			var line := "%s %s" % [str(root.get_path_to(n)), n.get_class()]
			if n is MeshInstance3D and n.mesh != null:
				var xf := _to_root(n, root)
				var box: AABB = xf * n.mesh.get_aabb()
				total = box if total.size == Vector3.ZERO else total.merge(box)
				line += " | pos %s size %s" % [str(box.position.snapped(Vector3.ONE * 0.001)), str(box.size.snapped(Vector3.ONE * 0.001))]
			print(line)
		print("TOTAL pos %s size %s" % [str(total.position.snapped(Vector3.ONE * 0.001)), str(total.size.snapped(Vector3.ONE * 0.001))])
		root.free()
	quit()


func _to_root(n: Node, root: Node) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur := n
	while cur != null and cur != root:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf
