extends RefCounted
## Elder Mind's look for menus and HUD: dark glass panels with cut corners, neon cyan and magenta
## accents, Orbitron titles, Chakra Petch text and Share Tech Mono numbers (all SIL OFL fonts).

const BG := Color(0.012, 0.016, 0.03)
const PANEL := Color(0.025, 0.035, 0.06, 0.84)
const PANEL_HI := Color(0.045, 0.065, 0.1, 0.92)
const EDGE := Color(0.0, 0.85, 1.0, 0.22)
const ACCENT := Color(0.0, 0.94, 1.0)
const PINK := Color(1.0, 0.18, 0.56)
const VIOLET := Color(0.6, 0.42, 1.0)
const TEXT := Color(0.86, 0.91, 0.97)
const MUTED := Color(0.53, 0.59, 0.69)
const DIM := Color(0.33, 0.38, 0.47)
const GOOD := Color(0.22, 1.0, 0.62)
const WARN := Color(1.0, 0.76, 0.2)
const BAD := Color(1.0, 0.28, 0.4)
const KIND := {"none": ["BUILT-IN", MUTED], "gguf": ["ON THIS PC", GOOD], "server": ["LOCAL SERVER", ACCENT],
		"cloud": ["CLOUD", PINK]}

const FONT_DIR := "res://assets/fonts/"
const BG_SHADER := "res://shaders/cyber_bg.gdshader"
const VIGNETTE_SHADER := "res://shaders/vignette.gdshader"
const NeuralNet := preload("res://scripts/neural_net.gd")

static var _fonts := {}
static var _theme: Theme = null


# ---------------------------------------------------------------- fonts
static func font(kind: String) -> Font:
	## "logo" and "display": Orbitron (wide, spaced); "body", "bold": Chakra Petch; "mono": Share Tech Mono.
	if _fonts.has(kind):
		return _fonts[kind]
	var f: Font = null
	match kind:
		"logo", "display", "display_light":
			var base: Font = _load_font("Orbitron.ttf")
			if base != null:
				var v := FontVariation.new()
				v.base_font = base
				var wght := TextServerManager.get_primary_interface().name_to_tag("wght")
				v.variation_opentype = {wght: {"logo": 700, "display": 700, "display_light": 500}[kind]}
				v.spacing_glyph = {"logo": 14, "display": 2, "display_light": 2}[kind]
				f = v
		"body":
			f = _load_font("ChakraPetch-Medium.ttf")
		"bold":
			f = _load_font("ChakraPetch-Bold.ttf")
		"semibold":
			f = _load_font("ChakraPetch-SemiBold.ttf")
		"mono":
			var m: Font = _load_font("ShareTechMono-Regular.ttf")
			if m != null:
				var mv := FontVariation.new()
				mv.base_font = m
				mv.spacing_glyph = 1
				f = mv
	_fonts[kind] = f
	return f


static func _load_font(file: String) -> Font:
	var path := FONT_DIR + file
	return load(path) if ResourceLoader.exists(path) else null


# ---------------------------------------------------------------- boxes
static func box(color: Color, edge: Color, cut := 10, border := 1, pad := 12) -> StyleBoxFlat:
	## A panel with two cut corners (top left, bottom right): the game's panel shape.
	var s := StyleBoxFlat.new()
	s.bg_color = color
	s.border_color = edge
	s.set_border_width_all(border)
	s.corner_detail = 1                               # straight cuts instead of rounded corners
	s.corner_radius_top_left = cut
	s.corner_radius_bottom_right = cut
	s.content_margin_left = pad
	s.content_margin_right = pad
	s.content_margin_top = pad * 0.6
	s.content_margin_bottom = pad * 0.6
	return s


static func glow(s: StyleBoxFlat, color: Color, size := 8) -> StyleBoxFlat:
	s.shadow_color = color
	s.shadow_size = size
	return s


static func plate(alpha := 0.62, edge := Color(0, 0, 0, 0), pad := 10) -> StyleBoxFlat:
	## The dark backing of HUD text, so it reads over any part of the 3D scene.
	var s := box(Color(0.01, 0.015, 0.03, alpha), edge, 6, 1 if edge.a > 0.0 else 0, pad)
	return s


static func theme() -> Theme:
	if _theme != null:
		return _theme
	var t := Theme.new()
	t.default_font = font("body")
	t.default_font_size = 16
	# buttons: dark glass, cyan edge; hover glows; a toggled button (a chosen option) fills with cyan
	var normal := box(Color(0.025, 0.045, 0.075, 0.9), Color(0.0, 0.85, 1.0, 0.32), 8)
	normal.border_width_left = 2
	t.set_stylebox("normal", "Button", normal)
	var hover := glow(box(Color(0.0, 0.17, 0.22, 0.95), ACCENT, 8), Color(0.0, 0.94, 1.0, 0.22), 7)
	hover.border_width_left = 2
	t.set_stylebox("hover", "Button", hover)
	var pressed := glow(box(Color(0.0, 0.4, 0.48, 0.96), ACCENT, 8), Color(0.0, 0.94, 1.0, 0.3), 6)
	pressed.border_width_left = 3
	t.set_stylebox("pressed", "Button", pressed)
	t.set_stylebox("hover_pressed", "Button", glow(pressed.duplicate(), Color(0.0, 0.94, 1.0, 0.4), 9))
	t.set_stylebox("focus", "Button", box(Color(0, 0, 0, 0), Color(0.0, 0.94, 1.0, 0.55), 8))
	t.set_stylebox("disabled", "Button", box(Color(0.02, 0.025, 0.04, 0.7), Color(0.4, 0.45, 0.55, 0.18), 8))
	t.set_color("font_color", "Button", TEXT)
	t.set_color("font_hover_color", "Button", Color(0.85, 1.0, 1.0))
	t.set_color("font_pressed_color", "Button", Color.WHITE)
	t.set_color("font_hover_pressed_color", "Button", Color.WHITE)
	t.set_color("font_focus_color", "Button", TEXT)
	t.set_color("font_disabled_color", "Button", DIM)
	# panels: glass with a faint cyan edge and a soft drop shadow
	var pan := glow(box(PANEL, EDGE, 14, 1, 18), Color(0, 0, 0, 0.45), 14)
	t.set_stylebox("panel", "PanelContainer", pan)
	t.set_stylebox("panel", "Panel", pan)
	# text fields: dark, with an underline that lights up when typing
	var le := box(Color(0.01, 0.015, 0.03, 0.92), Color(0.45, 0.6, 0.75, 0.25), 6)
	le.border_width_bottom = 2
	t.set_stylebox("normal", "LineEdit", le)
	var lef := box(Color(0.01, 0.03, 0.045, 0.95), ACCENT, 6)
	lef.border_width_bottom = 2
	t.set_stylebox("focus", "LineEdit", lef)
	t.set_color("font_color", "LineEdit", TEXT)
	t.set_color("font_placeholder_color", "LineEdit", DIM)
	t.set_color("caret_color", "LineEdit", ACCENT)
	t.set_color("selection_color", "LineEdit", Color(0.0, 0.6, 0.75, 0.45))
	t.set_color("font_color", "Label", TEXT)
	t.set_color("default_color", "RichTextLabel", TEXT)
	# lists: a chosen row gets a cyan strip on the left
	t.set_stylebox("panel", "ItemList", box(Color(0.01, 0.015, 0.03, 0.85), EDGE, 10, 1, 8))
	t.set_stylebox("hovered", "ItemList", box(Color(0.0, 0.6, 0.75, 0.1), Color(0, 0, 0, 0), 4, 0, 6))
	var sel := box(Color(0.0, 0.45, 0.55, 0.32), Color(0.0, 0.94, 1.0, 0.7), 4, 0, 6)
	sel.border_width_left = 3
	t.set_stylebox("selected", "ItemList", sel)
	t.set_stylebox("selected_focus", "ItemList", sel)
	t.set_stylebox("focus", "ItemList", StyleBoxEmpty.new())
	t.set_color("font_color", "ItemList", TEXT)
	t.set_color("font_hovered_color", "ItemList", Color.WHITE)
	t.set_color("font_selected_color", "ItemList", Color.WHITE)
	t.set_constant("v_separation", "ItemList", 10)
	t.set_stylebox("panel", "PopupMenu", box(Color(0.02, 0.03, 0.05, 0.98), EDGE, 6))
	t.set_stylebox("normal", "OptionButton", normal)
	t.set_stylebox("hover", "OptionButton", hover)
	# thin scroll bars
	for bar in ["VScrollBar", "HScrollBar"]:
		t.set_stylebox("scroll", bar, box(Color(1, 1, 1, 0.03), Color(0, 0, 0, 0), 0, 0, 3))
		t.set_stylebox("grabber", bar, box(Color(0.0, 0.85, 1.0, 0.3), Color(0, 0, 0, 0), 0, 0, 3))
		t.set_stylebox("grabber_highlight", bar, box(Color(0.0, 0.94, 1.0, 0.6), Color(0, 0, 0, 0), 0, 0, 3))
		t.set_stylebox("grabber_pressed", bar, box(ACCENT, Color(0, 0, 0, 0), 0, 0, 3))
	# progress bars (downloads, health)
	t.set_stylebox("background", "ProgressBar", box(Color(0.01, 0.015, 0.03, 0.9), EDGE, 4, 1, 0))
	t.set_stylebox("fill", "ProgressBar", glow(box(ACCENT, ACCENT, 4, 0, 0), Color(0.0, 0.94, 1.0, 0.35), 5))
	t.set_color("font_color", "ProgressBar", TEXT)
	t.set_font("font", "ProgressBar", font("mono"))
	t.set_font_size("font_size", "ProgressBar", 12)
	var sep := StyleBoxLine.new()
	sep.color = EDGE
	sep.thickness = 1
	t.set_stylebox("separator", "HSeparator", sep)
	t.set_stylebox("panel", "TooltipPanel", box(Color(0.02, 0.03, 0.05, 0.97), ACCENT, 4, 1, 8))
	t.set_color("font_color", "TooltipLabel", TEXT)
	_theme = t
	return t


# ---------------------------------------------------------------- text
static func label(text: String, size := 16, color := TEXT, bold := false, wrap := true) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	if bold and font("bold") != null:
		l.add_theme_font_override("font", font("bold"))
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART if wrap else TextServer.AUTOWRAP_OFF
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	return l


static func heading(text: String, size := 28, color := TEXT, kind := "display") -> Label:
	## A title in Orbitron capitals.
	var l := label(text.to_upper(), size, color, false, false)
	if font(kind) != null:
		l.add_theme_font_override("font", font(kind))
	return l


static func mono(text: String, size := 14, color := MUTED) -> Label:
	var l := label(text, size, color, false, false)
	if font("mono") != null:
		l.add_theme_font_override("font", font("mono"))
	return l


static func caption(text: String, color := ACCENT, size := 12) -> Label:
	## A small spaced label in capitals: "// RULES", "THIS PC".
	return mono(text.to_upper(), size, color)


static func section(text: String, color := ACCENT) -> HBoxContainer:
	## A section title: a short neon bar, then the title.
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	var bar := ColorRect.new()
	bar.color = color
	bar.custom_minimum_size = Vector2(3, 18)
	bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	row.add_child(bar)
	row.add_child(heading(text, 15, TEXT))
	return row


static func chip(text: String, color: Color, size := 11) -> Label:
	## A small badge with a coloured edge: "ON THIS PC", "RECOMMENDED".
	var l := mono(text.to_upper(), size, color)
	var s := box(Color(color.r, color.g, color.b, 0.08), Color(color.r, color.g, color.b, 0.55), 4, 1, 7)
	s.content_margin_top = 2
	s.content_margin_bottom = 2
	l.add_theme_stylebox_override("normal", s)
	l.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	l.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	return l


static func logo(size := 56) -> Control:
	## ELDER MIND in Orbitron with split cyan and magenta edges (a chromatic aberration look).
	var holder := Control.new()
	holder.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var f := font("logo")
	var text := "ELDER MIND"
	var w := f.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x if f != null else size * 6.5
	holder.custom_minimum_size = Vector2(w + 12, size * 1.25)
	# a soft cyan glow behind the letters (labels cannot blur, a radial gradient can)
	var halo := TextureRect.new()
	halo.name = "halo"
	var grad := GradientTexture2D.new()
	grad.gradient = Gradient.new()
	grad.gradient.set_color(0, Color(0.0, 0.85, 1.0, 0.16))
	grad.gradient.set_color(1, Color(0.0, 0.85, 1.0, 0.0))
	grad.fill = GradientTexture2D.FILL_RADIAL
	grad.fill_from = Vector2(0.5, 0.5)
	grad.fill_to = Vector2(0.5, 0.0)
	halo.texture = grad
	halo.stretch_mode = TextureRect.STRETCH_SCALE
	halo.position = Vector2(-w * 0.15, -size * 0.6)
	halo.size = Vector2(w * 1.3 + 12, size * 2.45)
	halo.mouse_filter = Control.MOUSE_FILTER_IGNORE
	holder.add_child(halo)
	for spec in [["pink", PINK, Vector2(3, 0), 0.7], ["cyan", ACCENT, Vector2(-3, 0), 0.7],
			["main", Color(0.94, 0.98, 1.0), Vector2.ZERO, 1.0]]:
		var l := Label.new()
		l.name = spec[0]
		l.text = text
		if f != null:
			l.add_theme_font_override("font", f)
		l.add_theme_font_size_override("font_size", size)
		var c: Color = spec[1]
		l.add_theme_color_override("font_color", Color(c.r, c.g, c.b, spec[3]))
		l.position = spec[2] + Vector2(6, 0)
		l.mouse_filter = Control.MOUSE_FILTER_IGNORE
		holder.add_child(l)
	return holder


# ---------------------------------------------------------------- buttons
static func button(text: String, cb: Callable, min_w := 0, min_h := 44) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(min_w, min_h)
	b.pressed.connect(cb)
	return b


static func nav_button(text: String, cb: Callable, min_h := 54) -> Button:
	## A menu entry: Orbitron capitals, left aligned.
	var b := button(text.to_upper(), cb, 0, min_h)
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	if font("display") != null:
		b.add_theme_font_override("font", font("display"))
	b.add_theme_font_size_override("font_size", 14)
	return b


static func danger(b: Button) -> Button:
	## Restyle a button for an action that deletes something.
	b.add_theme_stylebox_override("normal", box(Color(0.12, 0.01, 0.04, 0.9), Color(1.0, 0.28, 0.4, 0.5), 8))
	b.add_theme_stylebox_override("hover", glow(box(Color(0.25, 0.02, 0.08, 0.95), BAD, 8), Color(1.0, 0.28, 0.4, 0.3), 7))
	b.add_theme_stylebox_override("pressed", box(Color(0.4, 0.03, 0.12, 0.95), BAD, 8))
	return b


static func primary(b: Button) -> Button:
	## The main action of a screen (Start match): filled magenta.
	b.add_theme_stylebox_override("normal", glow(box(Color(0.42, 0.02, 0.2, 0.95), PINK, 10), Color(1.0, 0.18, 0.56, 0.25), 8))
	b.add_theme_stylebox_override("hover", glow(box(Color(0.6, 0.04, 0.3, 0.98), Color(1.0, 0.5, 0.75), 10), Color(1.0, 0.18, 0.56, 0.45), 12))
	b.add_theme_stylebox_override("pressed", box(Color(0.75, 0.08, 0.38), Color(1.0, 0.6, 0.8), 10))
	b.add_theme_stylebox_override("disabled", box(Color(0.1, 0.03, 0.07, 0.7), Color(1.0, 0.18, 0.56, 0.2), 10))
	if font("display") != null:
		b.add_theme_font_override("font", font("display"))
	b.add_theme_font_size_override("font_size", 15)
	b.add_theme_color_override("font_color", Color.WHITE)
	b.text = b.text.to_upper()
	return b


static func choice(options: Array, selected: int, cb: Callable) -> HBoxContainer:
	# A row of toggle buttons (one selected), like the Pygame menu's segmented controls.
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	var group := ButtonGroup.new()
	for i in options.size():
		var b := Button.new()
		b.text = str(options[i])
		b.toggle_mode = true
		b.button_group = group
		b.button_pressed = i == selected
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.custom_minimum_size.y = 32
		b.add_theme_font_size_override("font_size", 15)
		b.pressed.connect(cb.bind(i))
		row.add_child(b)
	return row


static func panel() -> PanelContainer:
	return PanelContainer.new()


# ---------------------------------------------------------------- backgrounds
static func backdrop(parent: Control, grid := true, net := true) -> void:
	## The animated background behind menus: dark gradient, a perspective grid, scan lines,
	## a vignette, and a slowly drifting neural network.
	var bg := ColorRect.new()
	bg.color = BG
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if ResourceLoader.exists(BG_SHADER):
		var m := ShaderMaterial.new()
		m.shader = load(BG_SHADER)
		m.set_shader_parameter("grid_strength", 0.32 if grid else 0.0)
		bg.material = m
	parent.add_child(bg)
	if net:
		var n = NeuralNet.new()
		n.set_anchors_preset(Control.PRESET_FULL_RECT)
		n.mouse_filter = Control.MOUSE_FILTER_IGNORE
		parent.add_child(n)


static func vignette(parent: Node, strength := 0.55) -> ColorRect:
	## A dark edge around the screen (in-game HUD).
	var v := ColorRect.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if ResourceLoader.exists(VIGNETTE_SHADER):
		var m := ShaderMaterial.new()
		m.shader = load(VIGNETTE_SHADER)
		m.set_shader_parameter("strength", strength)
		v.material = m
	else:
		v.color = Color(0, 0, 0, 0)
	parent.add_child(v)
	return v
