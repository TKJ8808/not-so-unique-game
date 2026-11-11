extends Control
## Menu background layer: points of light drifting slowly, joined by faint lines when they are close,
## like a neural network thinking. A pulse runs along a random link now and then.

const N := 46
const LINK := 190.0                     # pixels: points closer than this are joined

var _p: Array[Vector2] = []
var _v: Array[Vector2] = []
var _rng := RandomNumberGenerator.new()
var _pulses: Array = []                 # [from index, to index, 0..1]
var _next_pulse := 0.0


func _ready() -> void:
	_rng.seed = 7
	resized.connect(_seed)
	_seed()


func _seed() -> void:
	_p.clear()
	_v.clear()
	var s := size if size.x > 10 else Vector2(1280, 720)
	for i in N:
		_p.append(Vector2(_rng.randf() * s.x, _rng.randf() * s.y))
		_v.append(Vector2.from_angle(_rng.randf() * TAU) * _rng.randf_range(4.0, 14.0))


func _process(delta: float) -> void:
	var s := size
	for i in _p.size():
		_p[i] += _v[i] * delta
		if _p[i].x < -20 or _p[i].x > s.x + 20:
			_v[i].x = -_v[i].x
		if _p[i].y < -20 or _p[i].y > s.y + 20:
			_v[i].y = -_v[i].y
	_next_pulse -= delta
	if _next_pulse <= 0.0 and _p.size() > 1:
		_next_pulse = _rng.randf_range(0.25, 0.9)
		var a := _rng.randi() % _p.size()
		var best := -1
		var bd := LINK
		for j in _p.size():
			var d := _p[a].distance_to(_p[j])
			if j != a and d < bd:
				bd = d
				best = j
		if best >= 0:
			_pulses.append([a, best, 0.0])
	for p in _pulses:
		p[2] += delta * 0.9
	_pulses = _pulses.filter(func(p): return p[2] < 1.0)
	queue_redraw()


func _draw() -> void:
	var cyan := Color(0.0, 0.85, 1.0)
	for i in _p.size():
		for j in range(i + 1, _p.size()):
			var d := _p[i].distance_to(_p[j])
			if d < LINK:
				var a := (1.0 - d / LINK) * 0.16
				draw_line(_p[i], _p[j], Color(cyan.r, cyan.g, cyan.b, a), 1.0, true)
	for i in _p.size():
		var big := i % 7 == 0
		draw_circle(_p[i], 2.2 if big else 1.4, Color(0.6, 0.95, 1.0, 0.55 if big else 0.35))
		if big:
			draw_circle(_p[i], 7.0, Color(0.0, 0.85, 1.0, 0.06))
	for p in _pulses:
		var at: Vector2 = _p[p[0]].lerp(_p[p[1]], p[2])
		var fade := sin(p[2] * PI)
		draw_circle(at, 2.6, Color(1.0, 0.3, 0.65, 0.8 * fade))
		draw_circle(at, 8.0, Color(1.0, 0.18, 0.56, 0.12 * fade))
