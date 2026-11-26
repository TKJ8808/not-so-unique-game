# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-9ffc68466318999b9626
extends SceneTree
## Lists the materials of an imported model: per mesh, each surface's material name, type and textures.
##   godot --headless --path godot --script res://tools/inspect_materials.gd -- path/inside/godot.fbx


func _init() -> void:
	for path in OS.get_cmdline_user_args():
		var root: Node = (load("res://" + path) as PackedScene).instantiate()
		var seen := {}
		for n in root.find_children("*", "MeshInstance3D", true, false):
			var mi: MeshInstance3D = n
			for s in mi.mesh.get_surface_count():
				var m := mi.mesh.surface_get_material(s)
				var key := "%s|%s" % [m.resource_name if m != null else "null", m.get_class() if m != null else ""]
				if seen.has(key):
					continue
				seen[key] = true
				var tex := ""
				if m is BaseMaterial3D:
					var bm: BaseMaterial3D = m
					tex = "albedo %s color %s" % [bm.albedo_texture.resource_path if bm.albedo_texture else "none", str(bm.albedo_color)]
				print("MAT %s on %s: %s" % [key, mi.name, tex])
		root.free()
	quit()
