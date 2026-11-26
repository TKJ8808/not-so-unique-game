# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5aec325e10a5eba72911
extends Control
## The aiming reticle: four short neon ticks around a gap and a centre dot, with a dark edge so it
## shows on bright and dark backgrounds. kick() spreads the ticks for a moment (a shot).

var color := Color(0.0, 0.94, 1.0)
var _spread := 0.0
var _hit := 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	custom_minimum_size = Vector2(40, 40)


func kick() -> void:
	_spread = 1.0


func hit() -> void:
	_hit = 1.0
	queue_redraw()


func _process(delta: float) -> void:
	if _spread > 0.0 or _hit > 0.0:
		_spread = maxf(0.0, _spread - delta * 6.0)
		_hit = maxf(0.0, _hit - delta * 5.5)
		queue_redraw()


func _draw() -> void:
	var c := size / 2.0
	var gap := 5.0 + 5.0 * _spread
	var tick := 7.0
	var dark := Color(0, 0, 0, 0.6)
	for d in [Vector2.UP, Vector2.DOWN, Vector2.LEFT, Vector2.RIGHT]:
		var a: Vector2 = c + d * gap
		var b: Vector2 = c + d * (gap + tick)
		draw_line(a, b, dark, 4.0)
		draw_line(a, b, color, 2.0)
	if _hit > 0.0:
		var hc := Color(1.0, 0.82, 0.25, _hit)
		for d in [Vector2(1, 1), Vector2(-1, 1), Vector2(1, -1), Vector2(-1, -1)]:
			var u: Vector2 = d.normalized()
			draw_line(c + u * 4.5, c + u * 10.5, hc, 2.2)
	draw_circle(c, 2.4, dark)
	draw_circle(c, 1.4, Color(1.0, 0.25, 0.6))
