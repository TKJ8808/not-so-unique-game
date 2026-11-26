# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ba1071f20f9da057385c
extends SceneTree
## Writes a tiny rigged test character and a separate animation file, laid out like a Mixamo
## download, to res://assets/characters/test/. Used by tools/test_visual.gd to check the loader
## without Mixamo files:  godot --headless --path godot --script res://tools/make_test_character.gd


func _init() -> void:
	var dir := "res://assets/characters/test/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(dir + "anims"))
	_export(_rig(false), dir + "character.glb")
	_export(_rig(true), dir + "anims/run.glb")
	print("TEST_CHARACTER_WRITTEN")
	quit()


func _rig(with_animation: bool) -> Node3D:
	var root := Node3D.new()
	root.name = "Armature"
	var skel := Skeleton3D.new()
	skel.name = "Skeleton3D"
	root.add_child(skel)
	skel.owner = root
	skel.add_bone("mixamorig_Hips")
	skel.add_bone("mixamorig_Spine")
	skel.set_bone_parent(1, 0)
	skel.set_bone_rest(1, Transform3D(Basis(), Vector3(0, 0.5, 0)))
	var mi := MeshInstance3D.new()
	mi.name = "Body"
	var box := BoxMesh.new()
	box.size = Vector3(0.5, 1.6, 0.3)
	mi.mesh = box
	skel.add_child(mi)
	mi.owner = root
	if with_animation:
		var ap := AnimationPlayer.new()
		ap.name = "AnimationPlayer"
		root.add_child(ap)
		ap.owner = root
		var anim := Animation.new()
		anim.length = 1.0
		var tr := anim.add_track(Animation.TYPE_ROTATION_3D)
		anim.track_set_path(tr, "Skeleton3D:mixamorig_Spine")
		anim.rotation_track_insert_key(tr, 0.0, Quaternion.IDENTITY)
		anim.rotation_track_insert_key(tr, 0.5, Quaternion(Vector3.FORWARD, 0.4))
		anim.rotation_track_insert_key(tr, 1.0, Quaternion.IDENTITY)
		var lib := AnimationLibrary.new()
		lib.add_animation("mixamo_com", anim)
		ap.add_animation_library("", lib)
	return root


func _export(root: Node3D, path: String) -> void:
	var doc := GLTFDocument.new()
	var state := GLTFState.new()
	var err := doc.append_from_scene(root, state)
	if err == OK:
		err = doc.write_to_filesystem(state, ProjectSettings.globalize_path(path))
	print("%s -> %s" % [path, error_string(err)])
	root.free()
