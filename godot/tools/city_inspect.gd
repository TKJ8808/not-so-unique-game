# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b95e7800261dbea26bd0
extends SceneTree
## Lists every mesh of the city street pack: name, triangles, size (at the game's 4x scale), position,
## and each surface's material (albedo / normal textures, cull mode).
##   godot --headless --path godot --script res://tools/city_inspect.gd


func _init() -> void:
	var model: Node3D = (load("res://assets/props/city_street/source/street.fbx") as PackedScene).instantiate()
	var total := 0
	var mats := {}
	for n in model.find_children("*", "MeshInstance3D", true, false):
		var mi: MeshInstance3D = n
		var xf := Transform3D.IDENTITY
		var cur: Node = mi
		while cur != null and cur != model:
			if cur is Node3D:
				xf = (cur as Node3D).transform * xf
			cur = cur.get_parent()
		var b: AABB = Transform3D(Basis.from_scale(Vector3.ONE * 4.0), Vector3.ZERO) * xf * mi.mesh.get_aabb()
		var tris := 0
		var surf := []
		for s in mi.mesh.get_surface_count():
			var arr := mi.mesh.surface_get_arrays(s)
			var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX] if arr[Mesh.ARRAY_INDEX] != null else PackedInt32Array()
			var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
			tris += (idx.size() if idx.size() > 0 else verts.size()) / 3
			var m := mi.mesh.surface_get_material(s)
			var name := m.resource_name if m != null else "null"
			surf.append(name)
			if m is BaseMaterial3D and not mats.has(name):
				var bm: BaseMaterial3D = m
				mats[name] = "albedo %s normal %s(%s) cull %d uv1 %s tex_filter %d" % [
						bm.albedo_texture.resource_path.get_file() if bm.albedo_texture else "-",
						bm.normal_texture.resource_path.get_file() if bm.normal_texture else "-",
						str(bm.normal_enabled), bm.cull_mode, str(bm.uv1_scale), bm.texture_filter]
				if bm.albedo_texture:
					mats[name] += " %dx%d" % [bm.albedo_texture.get_width(), bm.albedo_texture.get_height()]
		total += tris
		print("MESH %-28s tris %6d size %s at %s mats %s" % [mi.name, tris, str(b.size.snapped(Vector3.ONE * 0.1)),
				str(b.position.snapped(Vector3.ONE * 0.1)), ",".join(surf)])
	for k in mats:
		print("MAT %s: %s" % [k, mats[k]])
	print("TOTAL tris %d" % total)
	model.free()
	quit()
