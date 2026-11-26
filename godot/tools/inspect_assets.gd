# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-2e85e65bc1bc6cc82333
extends SceneTree
## Lists what each imported model file contains: meshes, skeleton, animations, size.
##   godot --headless --path godot --script res://tools/inspect_assets.gd -- file1.fbx file2.fbx ...


func _init() -> void:
	for path in OS.get_cmdline_user_args():
		var res := "res://" + path
		if not ResourceLoader.exists(res):
			print("MISSING ", res)
			continue
		var scene: PackedScene = load(res)
		var root := scene.instantiate()
		var meshes := root.find_children("*", "MeshInstance3D", true, false)
		var skels := root.find_children("*", "Skeleton3D", true, false)
		var players := root.find_children("*", "AnimationPlayer", true, false)
		var line := "FILE %s | meshes %d" % [path, meshes.size()]
		var aabb := AABB()
		var surfaces := 0
		var textures := 0
		for m in meshes:
			var mi: MeshInstance3D = m
			if mi.mesh != null:
				aabb = aabb.merge(mi.mesh.get_aabb()) if aabb.size != Vector3.ZERO else mi.mesh.get_aabb()
				surfaces += mi.mesh.get_surface_count()
				for s in mi.mesh.get_surface_count():
					var mat := mi.mesh.surface_get_material(s)
					if mat is StandardMaterial3D and mat.albedo_texture != null:
						textures += 1
		line += " surfaces %d textured %d | size %s" % [surfaces, textures, str(aabb.size.snapped(Vector3.ONE * 0.01))]
		for s in skels:
			var sk: Skeleton3D = s
			var names := []
			for i in min(4, sk.get_bone_count()):
				names.append(sk.get_bone_name(i))
			line += " | skeleton %s (%d bones: %s...) path %s" % [sk.name, sk.get_bone_count(), ", ".join(names),
					str(root.get_path_to(sk))]
		for p in players:
			var ap: AnimationPlayer = p
			for a in ap.get_animation_list():
				var anim := ap.get_animation(a)
				var first := str(anim.track_get_path(0)) if anim.get_track_count() > 0 else ""
				line += " | anim '%s' %.2fs %d tracks first=%s" % [a, anim.length, anim.get_track_count(), first]
		print(line)
		root.free()
	quit()
