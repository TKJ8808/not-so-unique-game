# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7a29589c4083163b4ddf
extends SkeletonModifier3D
## Puts the rifle in the character's hands, after the animation of each frame:
## 1. bends the spine by the aim pitch, so the arms (and the rifle) point where the fighter aims;
## 2. places the rifle so its pistol grip is in the right palm and its handguard in the left palm.
## Clips where the hands are not both on a rifle (jumping, dodging, dying) keep the rifle in the
## right hand, in the pose it had there the last time both hands held it.

const GRIP := Vector3(0.0, -0.01, 0.27)      # the rifle's pistol grip, in gun.gd's space
const FORE := Vector3(0.0, 0.04, -0.12)      # where the left hand holds the handguard
const SPINE_SHARE := [0.3, 0.35, 0.35]       # how the pitch is shared out over Spine, Spine1, Spine2
const MAX_BEND := 1.0                        # radians

var gun: Node3D = null                       # gun.gd
var body: Node3D = null                      # the fighter: its right axis is the bend axis
var aim_pitch := 0.0
var hands := true                            # false: the owner holds the rifle on its aim pivot (first person)

var _spine: Array[int] = []
var _rh := -1
var _lh := -1
var _rm := -1                                # middle finger roots: the palm is between wrist and knuckles
var _lm := -1
var _rel := Transform3D.IDENTITY             # the rifle relative to the right hand bone, learned two-handed
var _have_rel := false
var _two := 1.0                              # 1 both hands on the rifle .. 0 right hand only (blended)


func setup(p_gun: Node3D, p_body: Node3D) -> void:
	gun = p_gun
	body = p_body
	var sk := get_skeleton()
	if sk == null:
		return
	for i in sk.get_bone_count():
		var n := sk.get_bone_name(i)
		var base := n.substr(n.find("_") + 1) if n.begins_with("mixamorig") else n
		base = base.substr(base.find(":") + 1) if base.contains(":") else base
		match base:
			"Spine", "Spine1", "Spine2":
				_spine.append(i)
			"RightHand":
				_rh = i
			"LeftHand":
				_lh = i
			"RightHandMiddle1":
				_rm = i
			"LeftHandMiddle1":
				_lm = i
	_spine.sort()


func ready_to_hold() -> bool:
	return _rh >= 0 and _lh >= 0 and _rm >= 0 and _lm >= 0


func _process_modification_with_delta(delta: float) -> void:
	var sk := get_skeleton()
	if sk == null or body == null or not is_instance_valid(body):
		return
	# 1. the spine follows the aim (about the fighter's right axis, in the skeleton's space)
	var right_sk: Vector3 = (sk.global_transform.basis.inverse() * body.global_transform.basis.x).normalized()
	var bend := clampf(aim_pitch, -MAX_BEND, MAX_BEND)
	for k in _spine.size():
		var b: int = _spine[k]
		var parent := sk.get_bone_parent(b)
		var pg: Basis = sk.get_bone_global_pose(parent).basis if parent >= 0 else Basis.IDENTITY
		var axis := (pg.inverse() * right_sk).normalized()
		var share: float = SPINE_SHARE[k] if k < SPINE_SHARE.size() else 0.0
		sk.set_bone_pose_rotation(b, Quaternion(axis, bend * share) * sk.get_bone_pose_rotation(b))
	# 2. the rifle in the hands
	if gun == null or not hands or not ready_to_hold():
		return
	var xf := sk.global_transform
	var rh: Transform3D = xf * sk.get_bone_global_pose(_rh)
	var r_palm: Vector3 = rh.origin.lerp((xf * sk.get_bone_global_pose(_rm)).origin, 0.5)
	var l_palm: Vector3 = (xf * sk.get_bone_global_pose(_lh)).origin.lerp((xf * sk.get_bone_global_pose(_lm)).origin, 0.5)
	var span := l_palm - r_palm
	var fwd_body := -body.global_transform.basis.z
	var both := span.length() > 0.18 and span.length() < 0.75 and span.normalized().dot(fwd_body) > 0.25
	_two = move_toward(_two, 1.0 if both else 0.0, delta * 6.0)
	var two_hands := _two_handed(r_palm, span.normalized(), body.global_transform.basis.y)
	if both:
		_rel = rh.affine_inverse() * two_hands         # remembered for clips that let go with one hand
		_have_rel = true
	var target := two_hands
	if _two < 1.0 and _have_rel:
		var one_hand: Transform3D = rh * _rel
		one_hand.basis = one_hand.basis.orthonormalized()
		target = one_hand.interpolate_with(two_hands, _two)
	gun.set_hand_transform(target)


static func _frame(fwd: Vector3, up: Vector3) -> Basis:
	# A rotation whose -Z is fwd and whose Y is as close to up as possible.
	var z := -fwd.normalized()
	var x := up.cross(z)
	if x.length() < 0.001:
		x = Vector3.RIGHT
	x = x.normalized()
	return Basis(x, z.cross(x), z)


func _two_handed(r_palm: Vector3, toward_left: Vector3, up: Vector3) -> Transform3D:
	# The rifle's grip-to-handguard line laid along the right-to-left palm line, upright.
	var g := (FORE - GRIP).normalized()
	var rot := _frame(toward_left, up) * _frame(g, Vector3.UP).inverse()
	return Transform3D(rot, r_palm - rot * GRIP)
