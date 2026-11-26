# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-10505bfb782e84b7d822
extends CanvasLayer
## What you see through the rifle's 4x scope: a round view with a black surround, a duplex
## reticle (thick posts at the edge, a thin cross in the middle, a centre dot), mil marks, and a
## slight lens tint and edge shadow. Shown while the right mouse button is held.

var _view: Control
var amount := 0.0                 # 0 hidden .. 1 fully in the scope (fades in as the zoom settles)


func _ready() -> void:
	layer = 4                     # under the HUD (5), over the world
	_view = Control.new()
	_view.set_anchors_preset(Control.PRESET_FULL_RECT)
	_view.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_view.draw.connect(_draw_scope)
	add_child(_view)
	visible = false


func set_amount(a: float) -> void:
	amount = clampf(a, 0.0, 1.0)
	visible = amount > 0.02
	if visible:
		_view.modulate.a = amount
		_view.queue_redraw()


func _draw_scope() -> void:
	var size := _view.size
	var c := size / 2.0
	var r := minf(size.x, size.y) * 0.44
	var big := size.length()
	var black := Color(0, 0, 0, 1)
	# the surround: a ring thick enough to cover the whole screen outside the lens
	_view.draw_arc(c, r + big / 2.0, 0.0, TAU, 160, black, big, true)
	# lens: faint blue tint and a soft dark edge
	_view.draw_circle(c, r, Color(0.35, 0.55, 0.75, 0.06))
	var steps := 40                                # thin rings, darker toward the edge: a smooth shadow
	var w := r * 0.12 / steps
	for i in steps:
		var f := 1.0 - float(i) / steps
		_view.draw_arc(c, r - w * (i + 0.5), 0.0, TAU, 160, Color(0, 0, 0, 0.55 * f * f * f), w + 0.5, true)
	_view.draw_arc(c, r, 0.0, TAU, 160, Color(0.1, 0.1, 0.1, 1), 3.0, true)
	_view.draw_arc(c, r - 3.0, 0.0, TAU, 160, Color(0.0, 0.85, 1.0, 0.35), 1.5, true)     # the theme's neon rim
	# duplex reticle: thick posts from the edge to 0.35 r, thin cross in the middle
	var ink := Color(0.02, 0.02, 0.02, 0.95)
	var gap := r * 0.35
	var thick := maxf(3.0, r * 0.018)
	var thin := maxf(1.0, r * 0.004)
	_view.draw_line(c + Vector2(-r, 0), c + Vector2(-gap, 0), ink, thick)
	_view.draw_line(c + Vector2(gap, 0), c + Vector2(r, 0), ink, thick)
	_view.draw_line(c + Vector2(0, gap), c + Vector2(0, r), ink, thick)
	_view.draw_line(c + Vector2(0, -r), c + Vector2(0, -gap), ink, thick)
	_view.draw_line(c + Vector2(-gap, 0), c + Vector2(gap, 0), ink, thin)
	_view.draw_line(c + Vector2(0, -gap), c + Vector2(0, gap), ink, thin)
	# mil marks on the thin cross (holdover and range estimation)
	for k in [1, 2, 3, 4]:
		var d: float = gap * k / 4.5
		var tick := r * (0.025 if k % 2 == 0 else 0.015)
		for s in [-1.0, 1.0]:
			_view.draw_line(c + Vector2(s * d, -tick), c + Vector2(s * d, tick), ink, thin)
			_view.draw_line(c + Vector2(-tick, s * d), c + Vector2(tick, s * d), ink, thin)
	_view.draw_circle(c, maxf(1.5, r * 0.006), Color(1.0, 0.18, 0.56, 0.95))     # lit centre dot
