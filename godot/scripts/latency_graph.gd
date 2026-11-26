# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-451833fa8dd5fdac040f
extends Control
## A small bar graph of a model's recent answer times (newest on the right) for the AI cards:
## green under FAST_S, yellow under SLOW_S, red above. Bars are scaled to the slowest one shown
## (at least SCALE_MIN_S), so a fast model's bars stay short.

const FAST_S := 1.0
const SLOW_S := 3.0
const SCALE_MIN_S := 2.0

var values: Array = []


static func speed_color(s: float) -> Color:
	# the theme's GOOD / WARN / BAD (scripts/ui_style.gd)
	if s < FAST_S:
		return Color(0.22, 1.0, 0.62)
	if s < SLOW_S:
		return Color(1.0, 0.76, 0.2)
	return Color(1.0, 0.28, 0.4)


func set_values(v: Array) -> void:
	values = v
	queue_redraw()


func _draw() -> void:
	var w := size.x
	var h := size.y
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.0, 0.05, 0.08, 0.45))
	if values.is_empty():
		return
	var top := SCALE_MIN_S
	for v in values:
		top = maxf(top, float(v))
	var n := 24
	var bw := minf(w / n, 10.0)                       # bars at most 10 px wide, newest at the right
	var x0 := w - bw * n
	var start := n - values.size()
	for i in values.size():
		var v := float(values[i])
		var bh := maxf(2.0, (h - 2.0) * clampf(v / top, 0.0, 1.0))
		draw_rect(Rect2(Vector2(x0 + (start + i) * bw + 1.0, h - bh), Vector2(maxf(1.0, bw - 2.0), bh)), speed_color(v))
	# a faint line at FAST_S (1 s), so "under the line" reads as fast
	var y := h - (h - 2.0) * clampf(FAST_S / top, 0.0, 1.0)
	draw_line(Vector2(0, y), Vector2(w, y), Color(0.0, 0.94, 1.0, 0.35), 1.0)
