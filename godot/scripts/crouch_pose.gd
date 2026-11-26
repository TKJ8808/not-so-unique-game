# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-dcb117b001ba47df09be
extends SkeletonModifier3D
## A crouch on top of whatever clip is playing (the Mixamo set has no crouch clip): the thighs swing
## forward, the knees bend, the feet stay level, and the hips drop by exactly what the planted foot
## rose, so it stays on the ground. Idle becomes a crouch, walk and strafe become a crouch walk.
## Runs before gun_mount.gd (it is the skeleton's first modifier), so the rifle follows the hands.

const THIGH := 1.05                 # radians the thighs swing forward at a full crouch (60 degrees)
const LEAN := 0.12                  # the pelvis tips forward a little (the chest is turned back upright)

var amount := 0.0                   # 0 standing .. 1 crouched (eased by character_visual.gd)
var body: Node3D = null             # the fighter: its right axis is the knee hinge

var _hips := -1
var _spine := -1
var _legs: Array = []               # [[up_leg, leg, foot], ...] left and right


func setup(p_body: Node3D) -> void:
	body = p_body
	var sk := get_skeleton()
	if sk == null:
		return
	var idx := {}
	for i in sk.get_bone_count():
		var n := sk.get_bone_name(i)
		var base := n.substr(n.find("_") + 1) if n.begins_with("mixamorig") else n
		base = base.substr(base.find(":") + 1) if base.contains(":") else base
		idx[base] = i
	_hips = int(idx.get("Hips", -1))
	_spine = int(idx.get("Spine", -1))
	for side in ["Left", "Right"]:
		var ids := [int(idx.get(side + "UpLeg", -1)), int(idx.get(side + "Leg", -1)), int(idx.get(side + "Foot", -1))]
		if not ids.has(-1):
			_legs.append(ids)


func ready_to_crouch() -> bool:
	return _hips >= 0 and _legs.size() == 2


func _process_modification_with_delta(_delta: float) -> void:
	var sk := get_skeleton()
	if amount <= 0.001 or sk == null or body == null or not is_instance_valid(body) or not ready_to_crouch():
		return
	var to_sk: Basis = sk.global_transform.basis.inverse()
	var right_sk: Vector3 = (to_sk * body.global_transform.basis.x).normalized()
	var up_sk: Vector3 = (to_sk * Vector3.UP).normalized()
	var th := THIGH * amount
	var lean := LEAN * amount
	var before := []
	for l in _legs:
		before.append(sk.get_bone_global_pose(l[2]).origin)
	# A positive turn about the right axis swings a limb that hangs down forward (toward -Z).
	_turn(sk, _hips, right_sk, -lean)               # pelvis tips forward...
	if _spine >= 0:
		_turn(sk, _spine, right_sk, lean)           # ...and the chest stays upright (the aim is unchanged)
	for l in _legs:
		_turn(sk, l[0], right_sk, th + lean)        # thigh forward (and back from the pelvis tip)
		_turn(sk, l[1], right_sk, -2.0 * th)        # shin back: the knee bends
		_turn(sk, l[2], right_sk, th)               # foot level again
	# the foot that was lower is the planted one: put it back on the ground by lowering the hips
	var low := 0 if (before[0] as Vector3).dot(up_sk) <= (before[1] as Vector3).dot(up_sk) else 1
	var after: Vector3 = sk.get_bone_global_pose(_legs[low][2]).origin
	var rise: float = (after - (before[low] as Vector3)).dot(up_sk)
	var shift: Vector3 = -up_sk * rise
	var parent := sk.get_bone_parent(_hips)
	if parent >= 0:
		shift = sk.get_bone_global_pose(parent).basis.inverse() * shift
	sk.set_bone_pose_position(_hips, sk.get_bone_pose_position(_hips) + shift)


static func _turn(sk: Skeleton3D, b: int, axis_sk: Vector3, angle: float) -> void:
	# Rotate bone b by angle about an axis given in the skeleton's space (applied in its parent's space).
	var parent := sk.get_bone_parent(b)
	var pg: Basis = sk.get_bone_global_pose(parent).basis if parent >= 0 else Basis.IDENTITY
	var axis := (pg.inverse() * axis_sk).normalized()
	sk.set_bone_pose_rotation(b, Quaternion(axis, angle) * sk.get_bone_pose_rotation(b))
