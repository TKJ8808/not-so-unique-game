# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0223044ebd0d6c0cbb6b
extends MeshInstance3D
## A bullet tracer: a glowing streak from the muzzle to where the round stopped, fading out in an
## eighth of a second. It is a flat strip turned to face the camera, about PIXELS wide on screen at
## both ends (a plain line is 1 px and vanishes when it points into the view, as through the scope).

const LIFE := 0.13
const PIXELS := 3.0

var _life := LIFE
var _mat: StandardMaterial3D
var _base := Color.WHITE


static func spawn(parent: Node, from: Vector3, to: Vector3, color: Color) -> void:
	if parent == null or not parent.is_inside_tree() or from.distance_to(to) < 0.05:
		return
	var t = load("res://scripts/tracer.gd").new()
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA   # (additive blending makes thin strips vanish under glow)
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.vertex_color_use_as_albedo = true
	t._base = Color(color.r * 3.0, color.g * 3.0, color.b * 3.0, 1.0)   # above 1: the scene's glow makes it bloom
	mat.albedo_color = t._base
	t._mat = mat
	var mesh := ImmediateMesh.new()
	var cam := parent.get_viewport().get_camera_3d() if parent.get_viewport() != null else null
	if cam == null:
		mesh.surface_begin(Mesh.PRIMITIVE_LINES, mat)
		mesh.surface_add_vertex(from)
		mesh.surface_add_vertex(to)
		mesh.surface_end()
	else:
		var eye := cam.global_position
		var px := 2.0 * tan(deg_to_rad(cam.fov) / 2.0) / maxf(1.0, parent.get_viewport().get_visible_rect().size.y)
		var along := (to - from).normalized()
		var side := along.cross(eye - from.lerp(to, 0.5)).normalized()
		if side.length() < 0.5:
			side = along.cross(Vector3.UP).normalized()
		var wf := maxf(0.0004, from.distance_to(eye) * px * PIXELS) * 0.5
		var wt := maxf(0.0004, to.distance_to(eye) * px * PIXELS) * 0.5
		mesh.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP, mat)
		mesh.surface_set_color(Color(1, 1, 1, 0.35))         # faint at the muzzle, bright toward the target
		mesh.surface_add_vertex(from - side * wf)
		mesh.surface_add_vertex(from + side * wf)
		mesh.surface_set_color(Color(1, 1, 1, 1))
		mesh.surface_add_vertex(to - side * wt)
		mesh.surface_add_vertex(to + side * wt)
		mesh.surface_end()
	t.mesh = mesh
	t.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(t)


func _process(delta: float) -> void:
	_life -= delta
	if _life <= 0.0:
		queue_free()
		return
	var k := _life / LIFE
	_mat.albedo_color = Color(_base.r, _base.g, _base.b, k * k)
