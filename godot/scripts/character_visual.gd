# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7630fb7742de20e7cf74
extends Node3D
## How a fighter or bot looks. With Mixamo files in res://assets/characters/<name>/ it shows the
## rigged character and plays its animations; without them it draws a simple soldier made of
## boxes (so the game runs before any assets are downloaded).
##
## Expected files (see godot/assets/characters/README.md):
##   <name>/character.fbx (or .glb)        the character, exported "With Skin"
##   <name>/anims/idle.fbx, run.fbx, walk.fbx, shoot.fbx, crouch.fbx, death.fbx, jump.fbx
##                                          animations, exported "Without Skin", "In Place" for run/walk
## Missing animations are skipped; the closest one plays instead.

const ANIM_NAMES := ["idle", "walk", "run", "rifle_run", "run_back", "walk_back", "strafe_left", "strafe_right",
		"shoot", "crouch", "death", "jump", "jump_forward", "hit", "dodge", "turn", "throw"]
const LOOPING := ["idle", "walk", "run", "rifle_run", "run_back", "walk_back", "strafe_left", "strafe_right",
		"crouch", "shoot"]
const FALLBACK := {"walk": "run", "run": "walk", "rifle_run": "run", "run_back": "walk_back", "walk_back": "walk",
		"strafe_left": "walk", "strafe_right": "walk", "shoot": "idle", "crouch": "idle", "hit": "idle",
		"jump": "idle", "jump_forward": "jump", "death": "idle", "dodge": "idle", "turn": "idle", "throw": "idle"}

var player: AnimationPlayer = null
var current := ""
var color := Color(0.2, 0.7, 1.0)
var _rig: Node3D = null              # the placeholder body (when there is no Mixamo model)
var _legs: Array = []
var _t := 0.0
var _flash := 0.0
var _materials: Array = []


static var _source_clips := {}       # animation file -> its clip (loaded once per game)
static var _ready_clips := {}        # rig + clip name -> the clip converted for that rig
static var _scenes := {}             # character file -> PackedScene
var _model: Node3D = null
var _skel: Skeleton3D = null
var _fall := 0.0                     # 0..1: how far a character without a death clip has fallen
var _mount = null                    # gun_mount.gd: the rifle in the hands, the spine bent by the aim
var _crouch = null                   # crouch_pose.gd: bends the legs (there is no crouch clip)
var _crouch_k := 0.0                 # 0 standing .. 1 crouched, eased

const GunMount := preload("res://scripts/gun_mount.gd")
const CrouchPose := preload("res://scripts/crouch_pose.gd")
const CROUCH_RATE := 5.0             # how fast the body goes down and up (full crouch in ~0.2 s)


func attach_gun(gun: Node3D, body: Node3D) -> bool:
	## Hold the rifle in this character's hands. False when there is no skeleton (the stand-in):
	## the owner then keeps the rifle on its aim pivot.
	if _skel == null:
		return false
	_mount = GunMount.new()
	_skel.add_child(_mount)
	_mount.setup(gun, body)
	if not _mount.ready_to_hold():
		_mount.gun = null                    # no hand bones: only the spine bend
		return false
	return true


func set_aim(pitch: float, hands := true) -> void:
	## The aim pitch (the spine bends to it) and whether the rifle is in the hands this frame.
	if _mount != null:
		_mount.aim_pitch = pitch
		_mount.hands = hands


func setup(character: String, p_color: Color, anims_from := "", scale_m := 1.0) -> void:
	# anims_from: another character folder whose anims/ to use (the alien uses the soldier's);
	# Mixamo rigs share bone names apart from a prefix, so the tracks are retargeted.
	color = p_color
	var base := "res://assets/characters/%s/" % character
	var scene: PackedScene = null
	if "--no-models" in OS.get_cmdline_user_args():
		_placeholder()
		return
	for f in ["character.fbx", "character.glb", "character.gltf"]:
		if ResourceLoader.exists(base + f):
			scene = load(base + f)
			break
	if scene == null:
		_placeholder()
		return
	_model = scene.instantiate()
	_model.scale = Vector3.ONE * scale_m
	_model.rotation.y = PI                # Mixamo characters face +Z; the game's forward is -Z
	add_child(_model)
	var skels := _model.find_children("*", "Skeleton3D", true, false)
	_skel = skels[0] if not skels.is_empty() else null
	player = _find_player(_model)
	var own_jump: Animation = null
	if player != null:
		for n in player.get_animation_list():
			var a := player.get_animation(n)
			if n != "RESET" and a.length > 0.2 and a.length < 5.0:
				own_jump = a                  # a clip that came with the character (Mixamo's "mixamo_com")
		for lib_name in player.get_animation_library_list():
			player.remove_animation_library(lib_name)   # also drops the frozen T-pose clips
	else:
		player = AnimationPlayer.new()
		_model.add_child(player)
	player.root_node = player.get_path_to(_model)
	var lib := AnimationLibrary.new()
	player.add_animation_library("", lib)
	var anim_dirs := [base + "anims/"]
	if anims_from != "":
		anim_dirs.append("res://assets/characters/%s/anims/" % anims_from)
	var rig_key := "%s|%s" % [str(_model.get_path_to(_skel)) if _skel != null else "", _bone_prefix(_skel.get_bone_name(0)) if _skel != null else ""]
	for anim_name in ANIM_NAMES:
		var anim: Animation = null
		var done_key := "%s|%s|%s" % [rig_key, anim_name, ",".join(anim_dirs)]
		if _ready_clips.has(done_key):
			if _ready_clips[done_key] != null:
				lib.add_animation(anim_name, _ready_clips[done_key])   # converted once, shared by everyone
			continue
		for dir in anim_dirs:
			for ext in [".fbx", ".glb", ".gltf"]:
				var path: String = dir + anim_name + ext
				if anim == null and ResourceLoader.exists(path):
					if not _source_clips.has(path):
						_source_clips[path] = _first_animation(load(path))
					anim = _source_clips[path]
		if anim == null and anim_name == "jump" and own_jump != null:
			anim = own_jump
		var ready_clip: Animation = _retarget(anim, anim_name) if anim != null else null
		if anim != own_jump or anim == null:
			_ready_clips[done_key] = ready_clip
		if ready_clip != null:
			lib.add_animation(anim_name, ready_clip)
	_tint(_model)
	if _skel != null and not player.has_animation("crouch"):
		# the first modifier on the skeleton, so gun_mount.gd (added later) works on the crouched pose
		_crouch = CrouchPose.new()
		_skel.add_child(_crouch)
		_crouch.setup(self)
		if not _crouch.ready_to_crouch():
			_crouch.queue_free()
			_crouch = null
	play("idle")


func _retarget(src: Animation, anim_name: String) -> Animation:
	# Copy a clip onto this character: bone prefix and skeleton path, loop mode, and no root motion
	# (the game moves the body itself; a clip that walks off would snap back every loop).
	var anim: Animation = src.duplicate(true)
	anim.loop_mode = Animation.LOOP_LINEAR if anim_name in LOOPING else Animation.LOOP_NONE
	if _skel == null:
		return anim
	var skel_path := str(_model.get_path_to(_skel))
	var prefix := _bone_prefix(_skel.get_bone_name(0))
	for i in anim.get_track_count():
		var path := str(anim.track_get_path(i))
		var bone := path.get_slice(":", 1)
		var src_prefix := _bone_prefix(bone)
		if bone != "" and src_prefix != prefix:
			bone = prefix + bone.substr(src_prefix.length())
		anim.track_set_path(i, NodePath(skel_path + ":" + bone))
		if anim.track_get_type(i) == Animation.TYPE_POSITION_3D and bone.ends_with("Hips"):
			var first: Vector3 = anim.track_get_key_value(i, 0) if anim.track_get_key_count(i) > 0 else Vector3.ZERO
			for k in anim.track_get_key_count(i):
				var v: Vector3 = anim.track_get_key_value(i, k)
				anim.track_set_key_value(i, k, Vector3(first.x, v.y, first.z))
	return anim


func _bone_prefix(bone: String) -> String:
	# "mixamorig10_Hips" -> "mixamorig10_", "mixamorig:Spine" -> "mixamorig:"
	for sep in ["_", ":"]:
		var at := bone.find(sep)
		if at > 0 and bone.begins_with("mixamorig"):
			return bone.substr(0, at + 1)
	return ""


func _find_player(n: Node) -> AnimationPlayer:
	if n is AnimationPlayer:
		return n
	for c in n.get_children():
		var p := _find_player(c)
		if p != null:
			return p
	return null


func _first_animation(scene: PackedScene) -> Animation:
	# A Mixamo animation file imports as a scene whose AnimationPlayer holds one clip ("mixamo_com").
	if scene == null:
		return null
	var inst := scene.instantiate()
	var ap := _find_player(inst)
	var out: Animation = null
	if ap != null:
		for n in ap.get_animation_list():
			if n != "RESET":
				out = ap.get_animation(n)
				break
	inst.queue_free()
	return out


func _tint(model: Node) -> void:
	# A coloured rim on Mixamo meshes so teams can be told apart.
	for c in model.find_children("*", "MeshInstance3D", true, false):
		var mi: MeshInstance3D = c
		var over := StandardMaterial3D.new()
		over.albedo_color = Color(color.r, color.g, color.b, 0.0)
		over.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		over.rim_enabled = true
		over.rim = 1.0
		over.emission_enabled = true
		over.emission = color * 0.25
		mi.material_overlay = over
		_materials.append(over)


func play(anim_name: String) -> void:
	if player == null:
		current = anim_name
		return
	var n := anim_name
	var guard := 0
	while not player.has_animation(n) and guard < 3:
		n = FALLBACK.get(n, "idle")
		guard += 1
	if not player.has_animation(n) or n == current:
		return
	current = n
	player.play(n, 0.15)


# ----------------------------------------------------------- the stand-in
func _placeholder() -> void:
	_rig = Node3D.new()
	add_child(_rig)
	var dark := color.darkened(0.55)
	_part(Vector3(0, 1.15, 0), Vector3(0.62, 0.62, 0.36), color)          # torso
	_part(Vector3(0, 1.62, 0), Vector3(0.32, 0.32, 0.32), color.lightened(0.25))   # head
	_part(Vector3(0, 1.64, -0.17), Vector3(0.24, 0.09, 0.04), Color(0.1, 0.9, 1.0))  # visor
	_part(Vector3(0.24, 1.18, -0.42), Vector3(0.1, 0.12, 0.62), Color(0.15, 0.15, 0.17))  # rifle
	for x in [-0.15, 0.15]:
		var leg := _part(Vector3(x, 0.42, 0), Vector3(0.2, 0.84, 0.22), dark)
		_legs.append(leg)


func _part(pos: Vector3, size: Vector3, c: Color) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = size
	mi.mesh = mesh
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	mi.material_override = m
	_materials.append(m)
	mi.position = pos
	_rig.add_child(mi)
	return mi


func flash() -> void:
	_flash = 0.15


var _one_shot_until := 0.0


func one_shot(anim_name: String) -> void:
	# Play a short clip once (dodge on a parry, hit when struck), then go back to moving.
	if player != null and player.has_animation(anim_name):
		current = anim_name
		player.play(anim_name, 0.08)
		_one_shot_until = _t + min(player.get_animation(anim_name).length, 0.9)


func animate(delta: float, speed: float, crouching: bool, dead: bool, airborne := false, move := Vector2.ZERO,
		firing := false) -> void:
	# Called every frame by the owner: picks the animation (or moves the stand-in's legs).
	# move: the body's velocity in its own frame (x to the right, y forward), for strafes and
	# running backwards; firing: shooting while standing.
	_t += delta
	_flash = max(0.0, _flash - delta)
	if player != null:
		for m in _materials:
			m.emission = color * 0.25 + Color.WHITE * (_flash / 0.15) * 0.8
		var has_death := player.has_animation("death")
		_fall = clampf(_fall + (delta * 3.0 if dead else -1.0), 0.0, 1.0)
		if not has_death:                           # no death clip: fall over backwards
			_model.rotation.x = -_fall * PI / 2
			_model.position.y = _fall * 0.25
		var low := crouching and not dead and not airborne
		_crouch_k = move_toward(_crouch_k, 1.0 if low else 0.0, delta * CROUCH_RATE)
		if _crouch != null:
			_crouch.amount = _crouch_k * _crouch_k * (3.0 - 2.0 * _crouch_k)    # smoothstep
		else:
			# no leg bones to bend (and no crouch clip): squash the model as a last resort
			var squash := 0.72 if crouching and not player.has_animation("crouch") else 1.0
			_model.scale.y = lerpf(_model.scale.y, squash * _model.scale.x, 0.3)
		var crouch_clip := crouching and player.has_animation("crouch")
		if dead:
			play("death" if has_death else "idle")
		elif _t < _one_shot_until:
			pass
		elif airborne:
			play("jump")
		elif crouch_clip:
			play("crouch")
		elif speed > 0.5:
			# crouched: the walking clips (the legs are bent on top of them), never a run
			var m := move.normalized() if move.length() > 0.1 else Vector2(0, 1)
			if m.y < -0.5:
				play("run_back" if speed > 4.0 and not crouching else "walk_back")
			elif absf(m.x) > 0.7:
				play("strafe_right" if m.x > 0.0 else "strafe_left")
			elif speed > 4.0 and not crouching:
				play("rifle_run")
			else:
				play("walk")
		elif firing:
			play("shoot")
		else:
			play("idle")
		if current in ["run", "rifle_run", "walk", "run_back", "walk_back", "strafe_left", "strafe_right"]:
			var natural := 2.5 if current in ["walk", "walk_back"] else 5.5
			if crouching:
				natural = 3.4                            # short crouched steps: slower than a walk at this speed
			player.speed_scale = clampf(speed / natural, 0.6, 1.6)
		else:
			player.speed_scale = 1.0
		return
	if _rig == null:
		return
	_crouch_k = move_toward(_crouch_k, 1.0 if crouching and not dead else 0.0, delta * CROUCH_RATE)
	_rig.scale.y = lerpf(1.0, 0.62, _crouch_k)
	_rig.rotation.x = -PI / 2 if dead else 0.0
	_rig.position.y = 0.3 if dead else 0.0
	var swing: float = sin(_t * 9.0) * 0.5 * clampf(speed / 6.0, 0.0, 1.0)
	if _legs.size() == 2:
		_legs[0].rotation.x = swing
		_legs[1].rotation.x = -swing
	var k: float = _flash / 0.15
	for m in _materials:
		if m is StandardMaterial3D and not m.transparency:
			m.emission_enabled = k > 0.0
			m.emission = Color.WHITE * k
