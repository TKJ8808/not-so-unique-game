extends Control
## The aiming reticle: four short neon ticks around a gap and a centre dot, with a dark edge so it
## shows on bright and dark backgrounds. kick() spreads the ticks for a moment (a shot).

var color := Color(0.0, 0.94, 1.0)
var _spread := 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	custom_minimum_size = Vector2(40, 40)


func kick() -> void:
	_spread = 1.0


func _process(delta: float) -> void:
	if _spread > 0.0:
		_spread = maxf(0.0, _spread - delta * 6.0)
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
	draw_circle(c, 2.4, dark)
	draw_circle(c, 1.4, Color(1.0, 0.25, 0.6))
