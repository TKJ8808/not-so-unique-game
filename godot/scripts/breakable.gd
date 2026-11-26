# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-39888fc7cb045517377a
# Elder Mind (c) 2026 Tarun Kumar Jain and Nirmit Srivastava. All rights reserved.
extends StaticBody3D
## A destructible prop (glass panel or wooden crate stack) that shatters when shot.

const Vfx := preload("res://scripts/vfx.gd")

signal broken(pos: Vector3, kind: String)

var hp := 25.0
var kind := "glass"
var size := Vector3.ONE
var debris_color := Color(0.75, 0.94, 1.0)
var _broken := false


func setup(p_kind: String, p_size: Vector3, p_hp: float, p_color: Color) -> void:
	kind = p_kind
	size = p_size
	hp = p_hp
	debris_color = p_color
	collision_layer = 1
	collision_mask = 0
	var cs := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = size
	cs.shape = box
	add_child(cs)


func break_hit(amount: float, hit_pos: Vector3) -> void:
	if _broken:
		return
	hp -= amount
	if hp > 0.0:
		return
	_broken = true
	Sfx.at("impact_metal" if kind == "glass" else "impact", hit_pos, -2.0, 4.0, 50.0)
	Vfx.shatter(get_parent(), global_position, size, kind, debris_color)
	broken.emit(global_position, kind)
	queue_free()
