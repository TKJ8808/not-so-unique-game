# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a066cdb41d7809add34c
extends RefCounted
## Elder Mind's look for menus and HUD: dark glass panels with cut corners, neon cyan and magenta
## accents, Orbitron titles, Chakra Petch text and Share Tech Mono numbers (all SIL OFL fonts).

const BG := Color(0.020, 0.023, 0.031)
const PANEL := Color(0.044, 0.049, 0.066, 0.84)
const PANEL_HI := Color(0.070, 0.078, 0.102, 0.93)
const GOLD := Color(0.90, 0.72, 0.38)
const EDGE := Color(0.88, 0.71, 0.38, 0.28)
const ACCENT := Color(0.48, 0.82, 0.98)
const PINK := Color(0.94, 0.66, 0.30)
const VIOLET := Color(0.62, 0.56, 0.92)
const TEXT := Color(0.94, 0.92, 0.88)
const MUTED := Color(0.58, 0.61, 0.66)
const DIM := Color(0.36, 0.39, 0.45)
const GOOD := Color(0.28, 0.92, 0.66)
const WARN := Color(0.98, 0.76, 0.26)
const BAD := Color(0.96, 0.32, 0.38)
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
	# buttons: smoked obsidian glass, antique gold trim; hover glows Frost/Gold; active fill glows Bronze-Gold
	var normal := box(Color(0.042, 0.048, 0.068, 0.92), Color(0.88, 0.71, 0.38, 0.32), 7)
	normal.border_width_left = 2
	t.set_stylebox("normal", "Button", normal)
	var hover := glow(box(Color(0.11, 0.09, 0.05, 0.96), GOLD, 7), Color(0.90, 0.72, 0.38, 0.24), 9)
	hover.border_width_left = 3
	t.set_stylebox("hover", "Button", hover)
	var pressed := glow(box(Color(0.28, 0.20, 0.07, 0.97), GOLD, 7), Color(0.94, 0.76, 0.42, 0.36), 8)
	pressed.border_width_left = 3
	t.set_stylebox("pressed", "Button", pressed)
	t.set_stylebox("hover_pressed", "Button", glow(pressed.duplicate(), Color(0.96, 0.80, 0.46, 0.45), 11))
	t.set_stylebox("focus", "Button", box(Color(0, 0, 0, 0), Color(0.90, 0.72, 0.38, 0.62), 7))
	t.set_stylebox("disabled", "Button", box(Color(0.03, 0.035, 0.045, 0.7), Color(0.4, 0.45, 0.55, 0.16), 7))
	t.set_color("font_color", "Button", TEXT)
	t.set_color("font_hover_color", "Button", Color(1.0, 0.97, 0.90))
	t.set_color("font_pressed_color", "Button", Color.WHITE)
	t.set_color("font_hover_pressed_color", "Button", Color.WHITE)
	t.set_color("font_focus_color", "Button", TEXT)
	t.set_color("font_disabled_color", "Button", DIM)
	# panels: obsidian glass with a subtle antique gold rim and drop shadow
	var pan := glow(box(PANEL, EDGE, 10, 1, 18), Color(0, 0, 0, 0.55), 16)
	t.set_stylebox("panel", "PanelContainer", pan)
	t.set_stylebox("panel", "Panel", pan)
	# text fields: dark obsidian, gold underline when typing
	var le := box(Color(0.02, 0.024, 0.034, 0.92), Color(0.55, 0.58, 0.65, 0.28), 6)
	le.border_width_bottom = 2
	t.set_stylebox("normal", "LineEdit", le)
	var lef := box(Color(0.03, 0.035, 0.05, 0.96), GOLD, 6)
	lef.border_width_bottom = 2
	t.set_stylebox("focus", "LineEdit", lef)
	t.set_color("font_color", "LineEdit", TEXT)
	t.set_color("font_placeholder_color", "LineEdit", DIM)
	t.set_color("caret_color", "LineEdit", GOLD)
	t.set_color("selection_color", "LineEdit", Color(0.75, 0.58, 0.24, 0.42))
	t.set_color("font_color", "Label", TEXT)
	t.set_color("default_color", "RichTextLabel", TEXT)
	# lists: gold accent strip on the left
	t.set_stylebox("panel", "ItemList", box(Color(0.024, 0.028, 0.040, 0.88), EDGE, 8, 1, 8))
	t.set_stylebox("hovered", "ItemList", box(Color(0.88, 0.71, 0.38, 0.08), Color(0, 0, 0, 0), 4, 0, 6))
	var sel := box(Color(0.32, 0.23, 0.08, 0.42), GOLD, 4, 0, 6)
	sel.border_width_left = 3
	t.set_stylebox("selected", "ItemList", sel)
	t.set_stylebox("selected_focus", "ItemList", sel)
	t.set_stylebox("focus", "ItemList", StyleBoxEmpty.new())
	t.set_color("font_color", "ItemList", TEXT)
	t.set_color("font_hovered_color", "ItemList", Color.WHITE)
	t.set_color("font_selected_color", "ItemList", Color.WHITE)
	t.set_constant("v_separation", "ItemList", 10)
	t.set_stylebox("panel", "PopupMenu", box(Color(0.03, 0.035, 0.05, 0.98), EDGE, 6))
	t.set_stylebox("normal", "OptionButton", normal)
	t.set_stylebox("hover", "OptionButton", hover)
	# sliders for settings
	var sl := box(Color(0.08, 0.09, 0.12, 0.9), Color(0.88, 0.71, 0.38, 0.25), 2, 1, 0)
	sl.content_margin_top = 4
	sl.content_margin_bottom = 4
	t.set_stylebox("slider", "HSlider", sl)
	t.set_stylebox("grabber_area", "HSlider", box(Color(0.82, 0.64, 0.30, 0.85), GOLD, 2, 0, 0))
	t.set_stylebox("grabber_area_highlight", "HSlider", box(GOLD, Color(1.0, 0.9, 0.65), 2, 0, 0))
	# thin scroll bars
	for bar in ["VScrollBar", "HScrollBar"]:
		t.set_stylebox("scroll", bar, box(Color(1, 1, 1, 0.03), Color(0, 0, 0, 0), 0, 0, 3))
		t.set_stylebox("grabber", bar, box(Color(0.88, 0.71, 0.38, 0.32), Color(0, 0, 0, 0), 0, 0, 3))
		t.set_stylebox("grabber_highlight", bar, box(Color(0.94, 0.76, 0.42, 0.65), Color(0, 0, 0, 0), 0, 0, 3))
		t.set_stylebox("grabber_pressed", bar, box(GOLD, Color(0, 0, 0, 0), 0, 0, 3))
	# progress bars
	t.set_stylebox("background", "ProgressBar", box(Color(0.02, 0.025, 0.038, 0.92), EDGE, 4, 1, 0))
	t.set_stylebox("fill", "ProgressBar", glow(box(ACCENT, ACCENT, 4, 0, 0), Color(0.48, 0.82, 0.98, 0.35), 5))
	t.set_color("font_color", "ProgressBar", TEXT)
	t.set_font("font", "ProgressBar", font("mono"))
	t.set_font_size("font_size", "ProgressBar", 12)
	var sep := StyleBoxLine.new()
	sep.color = EDGE
	sep.thickness = 1
	t.set_stylebox("separator", "HSeparator", sep)
	t.set_stylebox("panel", "TooltipPanel", box(Color(0.03, 0.035, 0.05, 0.97), GOLD, 4, 1, 8))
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
	var halo := TextureRect.new()
	halo.name = "halo"
	var grad := GradientTexture2D.new()
	grad.gradient = Gradient.new()
	grad.gradient.set_color(0, Color(0.90, 0.72, 0.38, 0.18))
	grad.gradient.set_color(1, Color(0.90, 0.72, 0.38, 0.0))
	grad.fill = GradientTexture2D.FILL_RADIAL
	grad.fill_from = Vector2(0.5, 0.5)
	grad.fill_to = Vector2(0.5, 0.0)
	halo.texture = grad
	halo.stretch_mode = TextureRect.STRETCH_SCALE
	halo.position = Vector2(-w * 0.15, -size * 0.6)
	halo.size = Vector2(w * 1.3 + 12, size * 2.45)
	halo.mouse_filter = Control.MOUSE_FILTER_IGNORE
	holder.add_child(halo)
	for spec in [["pink", PINK, Vector2(2, 0), 0.72], ["cyan", ACCENT, Vector2(-2, 0), 0.58],
			["main", Color(0.97, 0.96, 0.92), Vector2.ZERO, 1.0]]:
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


static func tab_button(text: String, active: bool, cb: Callable, min_h := 36) -> Button:
	## Sculpted top-bar navigation tab with active antique-gold underline.
	var b := button(text.to_upper(), cb, 0, min_h)
	b.custom_minimum_size.x = 0
	if font("display") != null:
		b.add_theme_font_override("font", font("display"))
	b.add_theme_font_size_override("font_size", 12)
	var base := box(Color(0.20, 0.15, 0.05, 0.55) if active else Color(0, 0, 0, 0), GOLD if active else Color(0, 0, 0, 0), 4, 0, 10)
	if active:
		base.border_width_bottom = 2
	var hov := box(Color(0.88, 0.71, 0.38, 0.12), GOLD, 4, 0, 10)
	hov.border_width_bottom = 2
	b.add_theme_stylebox_override("normal", base)
	b.add_theme_stylebox_override("hover", hov)
	b.add_theme_stylebox_override("pressed", base)
	b.add_theme_color_override("font_color", GOLD if active else MUTED)
	b.add_theme_color_override("font_hover_color", Color(1.0, 0.95, 0.82))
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
	b.add_theme_stylebox_override("normal", box(Color(0.14, 0.02, 0.04, 0.92), Color(0.96, 0.32, 0.38, 0.55), 7))
	b.add_theme_stylebox_override("hover", glow(box(Color(0.28, 0.03, 0.07, 0.96), BAD, 7), Color(0.96, 0.32, 0.38, 0.3), 7))
	b.add_theme_stylebox_override("pressed", box(Color(0.42, 0.04, 0.10, 0.98), BAD, 7))
	return b


static func primary(b: Button) -> Button:
	## The primary forged-gold CTA button.
	b.add_theme_stylebox_override("normal", glow(box(Color(0.32, 0.21, 0.06, 0.96), GOLD, 8), Color(0.90, 0.72, 0.38, 0.25), 9))
	b.add_theme_stylebox_override("hover", glow(box(Color(0.46, 0.30, 0.08, 0.98), Color(1.0, 0.86, 0.52), 8), Color(0.95, 0.78, 0.44, 0.45), 13))
	b.add_theme_stylebox_override("pressed", box(Color(0.58, 0.39, 0.11), Color(1.0, 0.90, 0.65), 8))
	b.add_theme_stylebox_override("disabled", box(Color(0.08, 0.06, 0.04, 0.7), Color(0.75, 0.60, 0.30, 0.22), 8))
	if font("display") != null:
		b.add_theme_font_override("font", font("display"))
	b.add_theme_font_size_override("font_size", 15)
	b.add_theme_color_override("font_color", Color(1.0, 0.97, 0.90))
	b.text = b.text.to_upper()
	return b


static func choice(options: Array, selected: int, cb: Callable) -> HBoxContainer:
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


static func reveal(node: Control, _offset_y := 0.0, dur := 0.16) -> void:
	if node == null or not node.is_inside_tree() or DisplayServer.get_name() == "headless":
		return
	node.modulate.a = 0.0
	var tw := node.create_tween()
	tw.set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
	tw.tween_property(node, "modulate:a", 1.0, dur).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)


# ---------------------------------------------------------------- backgrounds
static func backdrop(parent: Control, grid := true, net := true, stage := false) -> void:
	## Animated menu backdrop: direct 3D Obsidian Sanctuary diorama (when stage=true) or cyber shader backdrop.
	var args := OS.get_cmdline_user_args()
	if stage and DisplayServer.get_name() != "headless" and not ("--splash-still" in args):
		var st := _Stage3D.new()
		st.name = "MenuStage3D"
		parent.add_child(st)
	else:
		var bg := ColorRect.new()
		bg.color = BG
		bg.set_anchors_preset(Control.PRESET_FULL_RECT)
		bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
		if ResourceLoader.exists(BG_SHADER):
			var m := ShaderMaterial.new()
			m.shader = load(BG_SHADER)
			m.set_shader_parameter("grid_strength", 0.14 if grid else 0.0)
			bg.material = m
		parent.add_child(bg)
	if net:
		var n = NeuralNet.new()
		n.set_anchors_preset(Control.PRESET_FULL_RECT)
		n.mouse_filter = Control.MOUSE_FILTER_IGNORE
		parent.add_child(n)


static func vignette(parent: Node, strength := 0.55) -> ColorRect:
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


static func build_settings_view(host: Control, hw := {}, on_close := Callable()) -> void:
	var pane := _SettingsPane.new()
	pane.setup(hw, on_close)
	host.add_child(pane)
	reveal(pane, 8.0, 0.15)


static func open_settings_modal(parent: Node, hw := {}, on_done := Callable()) -> Control:
	var wrap := CenterContainer.new()
	wrap.process_mode = Node.PROCESS_MODE_ALWAYS
	wrap.set_anchors_preset(Control.PRESET_FULL_RECT)
	wrap.draw.connect(func(): wrap.draw_rect(Rect2(Vector2.ZERO, wrap.size), Color(0.0, 0.008, 0.015, 0.72)))
	parent.add_child(wrap)
	var pan := PanelContainer.new()
	pan.custom_minimum_size = Vector2(960, 560)
	var box_style := glow(box(Color(0.032, 0.036, 0.048, 0.96), GOLD, 12, 1, 22), Color(0.90, 0.72, 0.38, 0.16), 20)
	box_style.border_width_top = 2
	pan.add_theme_stylebox_override("panel", box_style)
	wrap.add_child(pan)
	var holder := VBoxContainer.new()
	holder.add_theme_constant_override("separation", 10)
	pan.add_child(holder)
	holder.add_child(caption("ELDER MIND  //  SETTINGS", GOLD, 11))
	holder.add_child(heading("System & Visual Settings", 26, TEXT))
	var close_cb := func() -> void:
		wrap.queue_free()
		if on_done.is_valid():
			on_done.call()
	build_settings_view(holder, hw, close_cb)
	return wrap


const AI_HINTS := [
	"I predicted you would rush left three rounds in a row. Please change your strategy, you are ruining my loss curve.",
	"Press K to parry. Nothing humbles a billion-parameter AI faster than catching its bullet with good timing.",
	"Pre-warming the KNN cache — so if a cloud API hits a 429 rate limit, I improvise instead of staring at a wall.",
	"Fun fact: in 'Keys' benchmark mode, every AI bot literally types WASD and Shoot using an LLM in real time.",
	"Baking navigation mesh... Even superintelligent bots need guardrails so they do not sprint straight into walls.",
	"Right-click toggles your 4x scope. Yes, enemy bots will still try to flank you while you admire the view.",
	"Crouch with C behind low cover. Half of us lose line-of-sight and briefly assume you vanished into thin air.",
	"The Playbook AI requires 0 GB VRAM — just pure, unfiltered, hardcoded audacity.",
	"Reminder: your AI Coach remembers every death between rounds. Try not to make it repeat the same roast.",
	"Capping FPS to 60 in Settings leaves extra GPU headroom so local Vulkan AI thinks faster mid-fight.",
	"Health and ammo pickups respawn every 15 seconds. Fighting over them counts as aggressive diplomacy.",
	"Press V anytime to switch between tactical Third-Person and immersive First-Person view.",
	"Loading local weights... Think of this as stretching before someone 360-scopes you across the plaza.",
	"Commander bots adapt every window via LinUCB. Mixing stealth with sudden pushes gives the bandit a headache.",
	"Cloud AI vs Local AI: one waits on servers across an ocean, the other lives rent-free in your RAM.",
]


static func show_loading(parent: Node, title := "PREPARING ARENA", sub := "Synchronizing battlefield...", progress := 0.15) -> Node:
	var ov := _LoadingOverlay.new()
	parent.add_child(ov)
	ov.set_state(title, sub, progress)
	return ov


class _RuneSpinner extends Control:
	var _t := 0.0

	func _ready() -> void:
		custom_minimum_size = Vector2(96, 96)
		mouse_filter = Control.MOUSE_FILTER_IGNORE

	func _process(delta: float) -> void:
		_t += delta
		queue_redraw()

	func _draw() -> void:
		var c := size * 0.5
		var gold := Color(0.90, 0.72, 0.38)
		var frost := Color(0.48, 0.82, 0.98)
		draw_circle(c, 42.0, Color(0.03, 0.035, 0.05, 0.85))
		draw_arc(c, 42.0, 0.0, TAU, 48, Color(gold.r, gold.g, gold.b, 0.16), 1.5, true)
		for i in 3:
			var a := _t * 1.45 + i * (TAU / 3.0)
			draw_arc(c, 38.0, a, a + 1.15, 24, gold, 3.0, true)
		for i in 2:
			var a := -_t * 2.15 + i * PI
			draw_arc(c, 26.0, a, a + 1.75, 24, frost, 2.2, true)
		var pulse := 0.65 + 0.35 * sin(_t * 4.2)
		var r := 9.0 + 2.0 * pulse
		var pts := PackedVector2Array([
			c + Vector2(0, -r), c + Vector2(r, 0), c + Vector2(0, r), c + Vector2(-r, 0), c + Vector2(0, -r),
		])
		draw_polyline(pts, Color(gold.r, gold.g, gold.b, 0.9), 2.0, true)
		draw_circle(c, 3.5, Color(1.0, 0.92, 0.68, pulse))


class _LoadingOverlay extends CanvasLayer:
	var _ui
	var _wrap: Control
	var _hints: Array = []
	var _hint_i := 0
	var _hint_t := 0.0
	var _target_p := 0.15
	var _shown_p := 0.05
	var _title_l: Label
	var _sub_l: Label
	var _pct_l: Label
	var _hint_l: Label
	var _bar: ProgressBar
	var _closing := false

	func _ready() -> void:
		_ui = load("res://scripts/ui_style.gd")
		process_mode = Node.PROCESS_MODE_ALWAYS
		layer = 80
		_wrap = Control.new()
		_wrap.set_anchors_preset(Control.PRESET_FULL_RECT)
		_wrap.mouse_filter = Control.MOUSE_FILTER_STOP
		add_child(_wrap)
		var bg := ColorRect.new()
		bg.color = Color(0.015, 0.018, 0.026, 1.0)
		bg.set_anchors_preset(Control.PRESET_FULL_RECT)
		bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_wrap.add_child(bg)
		if ResourceLoader.exists(_ui.BG_SHADER):
			var sh := ColorRect.new()
			sh.set_anchors_preset(Control.PRESET_FULL_RECT)
			sh.mouse_filter = Control.MOUSE_FILTER_IGNORE
			var m := ShaderMaterial.new()
			m.shader = load(_ui.BG_SHADER)
			m.set_shader_parameter("grid_strength", 0.10)
			sh.material = m
			_wrap.add_child(sh)
		var net = _ui.NeuralNet.new()
		net.set_anchors_preset(Control.PRESET_FULL_RECT)
		net.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_wrap.add_child(net)
		var center := CenterContainer.new()
		center.set_anchors_preset(Control.PRESET_FULL_RECT)
		center.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_wrap.add_child(center)
		var col := VBoxContainer.new()
		col.custom_minimum_size = Vector2(720, 0)
		col.add_theme_constant_override("separation", 14)
		col.alignment = BoxContainer.ALIGNMENT_CENTER
		center.add_child(col)
		var top_cc := CenterContainer.new()
		col.add_child(top_cc)
		var spin_box := HBoxContainer.new()
		spin_box.add_theme_constant_override("separation", 20)
		top_cc.add_child(spin_box)
		spin_box.add_child(_RuneSpinner.new())
		var txt := VBoxContainer.new()
		txt.alignment = BoxContainer.ALIGNMENT_CENTER
		txt.add_theme_constant_override("separation", 4)
		spin_box.add_child(txt)
		txt.add_child(_ui.caption("ELDER MIND  //  PRELOADING COMBAT SYSTEMS", _ui.GOLD, 11))
		_title_l = _ui.heading("PREPARING ARENA", 26, _ui.TEXT)
		txt.add_child(_title_l)
		_sub_l = _ui.label("Synchronizing battlefield...", 14, _ui.MUTED)
		_sub_l.custom_minimum_size.x = 460
		txt.add_child(_sub_l)
		var prow := HBoxContainer.new()
		prow.add_theme_constant_override("separation", 12)
		col.add_child(prow)
		_bar = ProgressBar.new()
		_bar.min_value = 0.0
		_bar.max_value = 100.0
		_bar.value = 10.0
		_bar.show_percentage = false
		_bar.custom_minimum_size = Vector2(0, 10)
		_bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		_bar.add_theme_stylebox_override("background", _ui.box(Color(0.03, 0.035, 0.05, 0.95), _ui.EDGE, 4, 1, 0))
		_bar.add_theme_stylebox_override("fill", _ui.glow(_ui.box(_ui.GOLD, Color(1.0, 0.85, 0.5), 4, 0, 0), Color(0.90, 0.72, 0.38, 0.4), 6))
		prow.add_child(_bar)
		_pct_l = _ui.mono("15%", 13, _ui.GOLD)
		_pct_l.custom_minimum_size.x = 42
		_pct_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		prow.add_child(_pct_l)
		var card := PanelContainer.new()
		var cs: StyleBoxFlat = _ui.glow(_ui.box(Color(0.04, 0.045, 0.064, 0.92), Color(0.90, 0.72, 0.38, 0.34), 10, 1, 18), Color(0, 0, 0, 0.5), 14)
		cs.border_width_left = 3
		cs.border_color = _ui.GOLD
		card.add_theme_stylebox_override("panel", cs)
		col.add_child(card)
		var cv := VBoxContainer.new()
		cv.add_theme_constant_override("separation", 6)
		card.add_child(cv)
		var chdr := HBoxContainer.new()
		cv.add_child(chdr)
		var badge: Label = _ui.caption("AI TRANSMISSION  //  TACTICAL WISDOM", _ui.ACCENT, 11)
		badge.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		chdr.add_child(badge)
		chdr.add_child(_ui.mono("SPACE OR CLICK · NEXT", 10, _ui.DIM))
		_hint_l = _ui.label("", 16, _ui.TEXT)
		_hint_l.custom_minimum_size.x = 640
		cv.add_child(_hint_l)
		_hints = _ui.AI_HINTS.duplicate()
		_hints.shuffle()
		_show_hint(0)

	func _show_hint(step: int) -> void:
		if _hints.is_empty() or _hint_l == null:
			return
		_hint_i = (_hint_i + step) % _hints.size()
		_hint_l.text = "“%s”" % _hints[_hint_i]
		_hint_t = 0.0

	func set_state(title: String, sub := "", progress := -1.0) -> void:
		if _title_l != null and title != "":
			_title_l.text = title.to_upper()
		if _sub_l != null and sub != "":
			_sub_l.text = sub
		if progress >= 0.0:
			_target_p = clampf(progress, 0.0, 1.0)

	func dismiss(instant := false) -> void:
		if _closing:
			return
		_closing = true
		if instant or DisplayServer.get_name() == "headless":
			queue_free()
			return
		set_state("", "Ready.", 1.0)
		var tw := create_tween()
		tw.set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
		tw.tween_property(_wrap, "modulate:a", 0.0, 0.22).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
		tw.tween_callback(queue_free)

	func _input(event: InputEvent) -> void:
		if _closing:
			return
		if (event is InputEventKey and event.pressed and not event.echo and event.physical_keycode == KEY_SPACE) \
				or (event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT):
			_show_hint(1)
			Sfx.ui("click", -12.0)

	func _process(delta: float) -> void:
		_hint_t += delta
		if _hint_t >= 4.2:
			_show_hint(1)
		_shown_p = lerpf(_shown_p, _target_p, clampf(delta * 8.0, 0.0, 1.0))
		if _bar != null:
			_bar.value = _shown_p * 100.0
		if _pct_l != null:
			_pct_l.text = "%d%%" % int(round(_shown_p * 100.0))


class _Stage3D extends Node3D:
	var _t := 0.0
	var _cam: Camera3D
	var _hero: Node3D
	var _visual
	var _alien
	var _hands := false
	var _alien_hands := false

	func _spawn_fighter(vis_script, gun_script, kind: String, col: Color, anims_from: String,
			sc: float, pos: Vector3, yaw: float) -> Array:
		var rig := Node3D.new()
		rig.position = pos
		rig.rotation.y = yaw
		add_child(rig)
		var v = vis_script.new()
		rig.add_child(v)
		v.setup(kind, col, anims_from, sc)
		v.play("idle")
		var piv := Node3D.new()
		piv.position.y = 1.45 * sc
		rig.add_child(piv)
		var g = gun_script.new()
		piv.add_child(g)
		g.build(true)
		var in_hands: bool = v.attach_gun(g, piv)
		return [rig, v, in_hands]

	func _ready() -> void:
		var env_node := WorldEnvironment.new()
		var env := Environment.new()
		var sky := Sky.new()
		var sky_mat := ProceduralSkyMaterial.new()
		sky_mat.sky_top_color = Color(0.012, 0.015, 0.025)
		sky_mat.sky_horizon_color = Color(0.11, 0.068, 0.036)
		sky_mat.sky_curve = 0.42
		sky_mat.ground_horizon_color = Color(0.04, 0.03, 0.025)
		sky_mat.ground_bottom_color = Color(0.01, 0.012, 0.018)
		sky_mat.energy_multiplier = 0.55
		sky.sky_material = sky_mat
		env.background_mode = Environment.BG_SKY
		env.sky = sky
		env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		env.ambient_light_color = Color(0.16, 0.18, 0.24)
		env.ambient_light_energy = 0.85
		env.tonemap_mode = Environment.TONE_MAPPER_AGX
		env.tonemap_exposure = 1.08
		env.glow_enabled = true
		env.glow_intensity = 0.55
		env.glow_bloom = 0.08
		env_node.environment = env
		add_child(env_node)
		var floor_mat := StandardMaterial3D.new()
		floor_mat.albedo_color = Color(0.022, 0.025, 0.034)
		floor_mat.roughness = 0.45
		floor_mat.metallic = 0.32
		var ground := MeshInstance3D.new()
		var pl := PlaneMesh.new()
		pl.size = Vector2(36, 36)
		ground.mesh = pl
		ground.material_override = floor_mat
		ground.position.y = -0.22
		add_child(ground)
		var stone_mat := StandardMaterial3D.new()
		stone_mat.albedo_color = Color(0.06, 0.065, 0.082)
		stone_mat.roughness = 0.52
		stone_mat.metallic = 0.28
		var ring_mat := StandardMaterial3D.new()
		ring_mat.albedo_color = Color(0.95, 0.76, 0.40)
		ring_mat.emission_enabled = true
		ring_mat.emission = Color(0.98, 0.68, 0.24)
		ring_mat.emission_energy_multiplier = 2.8
		var dais := MeshInstance3D.new()
		var cyl := CylinderMesh.new()
		cyl.top_radius = 1.35
		cyl.bottom_radius = 1.65
		cyl.height = 0.22
		dais.mesh = cyl
		dais.material_override = stone_mat
		dais.position.y = -0.11
		add_child(dais)
		var ring := MeshInstance3D.new()
		var tor := TorusMesh.new()
		tor.inner_radius = 1.25
		tor.outer_radius = 1.32
		ring.mesh = tor
		ring.material_override = ring_mat
		ring.position.y = 0.005
		add_child(ring)
		for pspec in [[Vector3(1.85, 1.8, -2.4), Vector3(0.7, 4.6, 0.7), 0.25],
				[Vector3(-0.35, 1.5, -3.4), Vector3(0.95, 5.2, 0.95), -0.35],
				[Vector3(2.65, 1.4, -1.1), Vector3(0.6, 4.0, 0.6), 0.5]]:
			var pil := MeshInstance3D.new()
			var bx := BoxMesh.new()
			bx.size = pspec[1]
			pil.mesh = bx
			pil.material_override = stone_mat
			pil.position = pspec[0]
			pil.rotation = Vector3(0.04, pspec[2], 0.03)
			add_child(pil)
		var VisScript = load("res://scripts/character_visual.gd")
		var GunScript = load("res://scripts/gun.gd")
		var s := _spawn_fighter(VisScript, GunScript, "soldier", Color(0.45, 0.78, 0.98), "", 1.0, Vector3.ZERO, PI * 1.14)
		_hero = s[0]
		_visual = s[1]
		_hands = s[2]
		var a := _spawn_fighter(VisScript, GunScript, "alien", Color(0.94, 0.56, 0.26), "soldier", 1.08, Vector3(1.25, -0.22, -1.45), PI * 1.10)
		_alien = a[1]
		_alien_hands = a[2]
		var key := DirectionalLight3D.new()
		key.rotation_degrees = Vector3(-34, -36, 0)
		key.light_color = Color(1.0, 0.82, 0.56)
		key.light_energy = 1.6
		add_child(key)
		var rim := OmniLight3D.new()
		rim.position = Vector3(-1.35, 2.2, -1.65)
		rim.light_color = Color(0.42, 0.82, 1.0)
		rim.light_energy = 3.2
		rim.omni_range = 7.5
		add_child(rim)
		var ember := OmniLight3D.new()
		ember.position = Vector3(0.7, 0.55, 1.35)
		ember.light_color = Color(1.0, 0.68, 0.28)
		ember.light_energy = 2.6
		ember.omni_range = 5.5
		add_child(ember)
		var pts := CPUParticles3D.new()
		var orb := SphereMesh.new()
		orb.radius = 0.014
		orb.height = 0.028
		orb.radial_segments = 6
		orb.rings = 3
		orb.material = ring_mat
		pts.mesh = orb
		pts.amount = 28
		pts.lifetime = 3.8
		pts.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
		pts.emission_box_extents = Vector3(1.8, 0.25, 1.8)
		pts.direction = Vector3(0.08, 1.0, 0.0)
		pts.spread = 22.0
		pts.initial_velocity_min = 0.15
		pts.initial_velocity_max = 0.48
		pts.gravity = Vector3.ZERO
		add_child(pts)
		_cam = Camera3D.new()
		_cam.fov = 39.0
		_cam.position = Vector3(-1.25, 1.25, 3.65)
		add_child(_cam)
		_cam.current = true
		_cam.look_at_from_position(_cam.position, Vector3(-1.05, 0.96, 0.0))

	func _process(delta: float) -> void:
		_t += delta
		if _visual != null:
			_visual.set_aim(0.0, _hands)
			_visual.animate(delta, 0.0, false, false)
		if _alien != null:
			_alien.set_aim(0.0, _alien_hands)
			_alien.animate(delta, 0.0, false, false)
		if _hero != null:
			_hero.rotation.y = PI * 1.14 + sin(_t * 0.35) * 0.05
		if _cam != null:
			_cam.position.x = -1.25 + sin(_t * 0.24) * 0.07
			_cam.position.y = 1.25 + cos(_t * 0.19) * 0.04
			_cam.look_at_from_position(_cam.position, Vector3(-1.05, 0.96, 0.0))


class _SettingsPane extends VBoxContainer:
	const TABS := [["graphics", "Graphics"], ["display", "Display"], ["audio", "Audio"], ["controls", "Controls & Camera"]]

	var _ui
	var _tab := "graphics"
	var _hw := {}
	var _on_close := Callable()
	var _note := ""
	var _insp_title: Label
	var _insp_impact: Label
	var _insp_body: Label

	func setup(hw: Dictionary, on_close: Callable) -> void:
		_ui = load("res://scripts/ui_style.gd")
		_hw = hw
		_on_close = on_close
		size_flags_vertical = Control.SIZE_EXPAND_FILL
		size_flags_horizontal = Control.SIZE_EXPAND_FILL
		add_theme_constant_override("separation", 10)
		_rebuild()

	func _rebuild() -> void:
		for c in get_children():
			c.queue_free()
		var tabs := HBoxContainer.new()
		tabs.add_theme_constant_override("separation", 6)
		for spec in TABS:
			var id: String = spec[0]
			tabs.add_child(_ui.tab_button(spec[1], _tab == id, func():
				_tab = id
				Sfx.ui("click", -8.0)
				_rebuild()))
		add_child(tabs)
		var sep := HSeparator.new()
		add_child(sep)
		var split := HBoxContainer.new()
		split.size_flags_vertical = Control.SIZE_EXPAND_FILL
		split.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		split.add_theme_constant_override("separation", 14)
		add_child(split)
		var sc := ScrollContainer.new()
		sc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sc.size_flags_stretch_ratio = 2.0
		sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
		split.add_child(sc)
		var list := VBoxContainer.new()
		list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		list.add_theme_constant_override("separation", 8)
		sc.add_child(list)
		var insp = _ui.panel()
		insp.custom_minimum_size.x = 220
		insp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		insp.size_flags_stretch_ratio = 0.95
		split.add_child(insp)
		var iv := VBoxContainer.new()
		iv.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		iv.add_theme_constant_override("separation", 10)
		insp.add_child(iv)
		iv.add_child(_ui.caption("SETTING DETAILS", GOLD, 11))
		_insp_title = _ui.heading("Select an option", 17, TEXT)
		_insp_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		_insp_title.custom_minimum_size.x = 120
		_insp_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		iv.add_child(_insp_title)
		_insp_impact = _ui.chip("GPU IMPACT: LOW", ACCENT, 11)
		iv.add_child(_insp_impact)
		_insp_body = _ui.label("Hover any setting on the left to inspect visual benefits and GPU impact on your system.", 14, MUTED)
		_insp_body.custom_minimum_size.x = 120
		_insp_body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_insp_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
		iv.add_child(_insp_body)
		if _note != "":
			iv.add_child(_ui.chip(_note, GOOD, 11))
		var st: Dictionary = Session.settings()
		match _tab:
			"graphics":
				var presets := ["low", "medium", "high", "ultra", "custom"]
				var qi := presets.find(str(st.get("quality", "high")))
				_add_choices(list, "Quality Preset", ["Low", "Medium", "High", "Ultra", "Custom"], maxi(0, qi),
						"Master visual quality tier. 'High' disables heavy SDFGI & SSR for smoother frames and extra Vulkan AI headroom.", "HIGH", func(idx: int):
							if idx < 4:
								Session.apply_quality_preset(presets[idx])
								_note = "Applied %s preset" % presets[idx].to_upper()
								_rebuild())
				_add_bool(list, "Global Illumination (SDFGI)", bool(st["gi"]),
						"Real-time bounce sunlight across terrain & city buildings. Very demanding on integrated GPUs.", "HIGH", func(v: bool):
							Session.set_setting("gi", v); _rebuild())
				_add_bool(list, "Ambient Occlusion (SSAO)", bool(st["ssao"]),
						"Adds soft contact shadows in corners, alleys, and beneath props.", "LOW", func(v: bool):
							Session.set_setting("ssao", v); _rebuild())
				_add_bool(list, "Indirect Lighting (SSIL)", bool(st["ssil"]),
						"Screen-space skylight bounce between nearby surfaces.", "MEDIUM", func(v: bool):
							Session.set_setting("ssil", v); _rebuild())
				_add_bool(list, "Screen Reflections (SSR)", bool(st["ssr"]),
						"Reflects sky and street highlights on wet asphalt and metallic surfaces.", "HIGH", func(v: bool):
							Session.set_setting("ssr", v); _rebuild())
				_add_bool(list, "Volumetric Fog", bool(st["fog"]),
						"Soft aerial atmospheric depth haze across longer sightlines.", "MEDIUM", func(v: bool):
							Session.set_setting("fog", v); _rebuild())
				_add_bool(list, "Bloom & Glow", bool(st["glow"]),
						"Luminous halo on tracers, scopes, shields, and emissive trim.", "LOW", func(v: bool):
							Session.set_setting("glow", v); _rebuild())
				_add_choices(list, "Shadow Quality", ["Off", "Standard", "Ultra"], clampi(int(st["shadows"]), 0, 2),
						"Controls directional sun shadows and cascade split distance.", "MEDIUM", func(idx: int):
							Session.set_setting("shadows", idx); _rebuild())
				_add_choices(list, "Anti-Aliasing (MSAA)", ["Off", "2x", "4x"], clampi(int(st["msaa"]), 0, 2),
						"Smooths jagged geometry edges. 2x is much lighter than 4x when sharing an APU.", "HIGH", func(idx: int):
							Session.set_setting("msaa", idx); _rebuild())
				var scales := [0.65, 0.75, 0.85, 1.0]
				var si := 3
				for i in scales.size():
					if absf(float(st["render_scale"]) - scales[i]) < 0.04:
						si = i
				_add_choices(list, "3D Render Scale", ["65%", "75%", "85%", "100%"], si,
						"Renders the 3D arena at lower internal resolution while keeping crisp 2D UI text.", "HIGH", func(idx: int):
							Session.set_setting("render_scale", scales[idx]); _rebuild())
			"display":
				_add_choices(list, "Display Mode", ["Fullscreen", "Exclusive", "Windowed"], clampi(int(st["window_mode"]), 0, 2),
						"Fullscreen borderless gives instant Alt-Tab; Exclusive minimizes OS compositor overhead.", "NONE", func(idx: int):
							Session.set_setting("window_mode", idx); _rebuild())
				_add_bool(list, "V-Sync", bool(st["vsync"]),
						"Synchronizes frames to your display refresh rate to eliminate tearing.", "LOW", func(v: bool):
							Session.set_setting("vsync", v); _rebuild())
				var caps := [0, 30, 60, 120, 144]
				var ci := maxi(0, caps.find(int(st["fps_cap"])))
				_add_choices(list, "Frame Rate Limit", ["Unlimited", "30 FPS", "60 FPS", "120 FPS", "144 FPS"], ci,
						"Capping FPS at 60 saves GPU power and leaves steady compute headroom for local Vulkan AI.", "MEDIUM", func(idx: int):
							Session.set_setting("fps_cap", caps[idx]); _rebuild())
			"audio":
				_add_slider(list, "Master Volume", 0.0, 1.0, 0.05, float(st["vol_master"]), func(v): return "%d%%" % int(round(v * 100.0)),
						"Overall volume across weapons, footsteps, ambience, and menus.", "NONE", func(v: float):
							Session.set_setting("vol_master", v))
				_add_slider(list, "SFX & Weapons", 0.0, 1.0, 0.05, float(st["vol_sfx"]), func(v): return "%d%%" % int(round(v * 100.0)),
						"Gunfire, hits, parries, footsteps, and 3D world acoustics.", "NONE", func(v: float):
							Session.set_setting("vol_sfx", v))
				_add_slider(list, "Ambience", 0.0, 1.0, 0.05, float(st["vol_ambience"]), func(v): return "%d%%" % int(round(v * 100.0)),
						"Atmospheric wind, city hum, and menu soundscape.", "NONE", func(v: float):
							Session.set_setting("vol_ambience", v))
				_add_slider(list, "Menu & UI", 0.0, 1.0, 0.05, float(st["vol_ui"]), func(v): return "%d%%" % int(round(v * 100.0)),
						"Button clicks, navigation chimes, and tactical notifications.", "NONE", func(v: float):
							Session.set_setting("vol_ui", v))
			"controls":
				_add_slider(list, "Field of View (FOV)", 60.0, 95.0, 1.0, float(st["fov"]), func(v): return "%d°" % int(round(v)),
						"Wider FOV improves peripheral awareness around corners.", "LOW", func(v: float):
							Session.set_setting("fov", v))
				_add_slider(list, "Mouse Sensitivity", 0.4, 2.5, 0.05, float(st["mouse_sens"]), func(v): return "%.2fx" % v,
						"Aim sensitivity multiplier (automatically scales down when scoping 4x).", "NONE", func(v: float):
							Session.set_setting("mouse_sens", v))
				_add_bool(list, "Invert Y-Axis", bool(st["invert_y"]),
						"Flips vertical mouse look direction.", "NONE", func(v: bool):
							Session.set_setting("invert_y", v); _rebuild())
				_add_bool(list, "Compact Match HUD", bool(st["hud_compact"]),
						"Hides side AI telemetry cards during combat for a minimal cinematic HUD.", "NONE", func(v: bool):
							Session.set_setting("hud_compact", v); _rebuild())
		var bottom := HBoxContainer.new()
		bottom.add_theme_constant_override("separation", 12)
		add_child(bottom)
		bottom.add_child(_ui.button("Auto-Recommend for PC", func():
			var rec := Session.apply_recommended_settings(_hw)
			_note = "Recommended: " + rec.to_upper()
			Sfx.ui("confirm", -4.0)
			_rebuild(), 210, 42))
		bottom.add_child(_ui.button("Reset Defaults", func():
			Session.prefs.erase("settings")
			Session.apply_quality_preset("high")
			_note = "Defaults restored"
			_rebuild(), 160, 42))
		var sp := Control.new()
		sp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		bottom.add_child(sp)
		if _on_close.is_valid():
			bottom.add_child(_ui.primary(_ui.button("Done", _on_close, 160, 44)))

	func _inspect(title: String, desc: String, impact: String) -> void:
		if _insp_title == null:
			return
		_insp_title.text = title
		_insp_body.text = desc
		var col: Color = {"HIGH": WARN, "MEDIUM": GOLD, "LOW": ACCENT, "NONE": GOOD}.get(impact, MUTED)
		_insp_impact.text = "GPU IMPACT: " + impact
		_insp_impact.add_theme_color_override("font_color", col)

	func _bind_hover(ctrl: Control, title: String, desc: String, impact: String) -> void:
		ctrl.mouse_entered.connect(func(): _inspect(title, desc, impact))
		ctrl.focus_entered.connect(func(): _inspect(title, desc, impact))

	func _row_shell(parent: VBoxContainer, title: String, desc: String, impact: String) -> HBoxContainer:
		var pan := PanelContainer.new()
		pan.add_theme_stylebox_override("panel", _ui.box(Color(0.032, 0.036, 0.050, 0.85), Color(0.88, 0.71, 0.38, 0.16), 6, 1, 10))
		pan.mouse_entered.connect(func(): _inspect(title, desc, impact))
		parent.add_child(pan)
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 12)
		pan.add_child(row)
		var lbl: Label = _ui.label(title, 15, TEXT, false, false)
		lbl.custom_minimum_size.x = 185
		row.add_child(lbl)
		return row

	func _add_bool(parent: VBoxContainer, title: String, on: bool, desc: String, impact: String, cb: Callable) -> void:
		_add_choices(parent, title, ["Off", "On"], 1 if on else 0, desc, impact, func(idx: int):
			Sfx.ui("click", -10.0)
			cb.call(idx == 1))

	func _add_choices(parent: VBoxContainer, title: String, opts: Array, sel: int, desc: String, impact: String, cb: Callable) -> void:
		var row := _row_shell(parent, title, desc, impact)
		var ch: HBoxContainer = _ui.choice(opts, sel, cb)
		ch.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		for b in ch.get_children():
			var btn := b as Button
			btn.custom_minimum_size.x = 0
			btn.add_theme_font_size_override("font_size", 14)
			_bind_hover(btn, title, desc, impact)
		row.add_child(ch)

	func _add_slider(parent: VBoxContainer, title: String, mn: float, mx: float, step_v: float, val: float,
			fmt: Callable, desc: String, impact: String, cb: Callable) -> void:
		var row := _row_shell(parent, title, desc, impact)
		var sl := HSlider.new()
		sl.min_value = mn
		sl.max_value = mx
		sl.step = step_v
		sl.value = clampf(val, mn, mx)
		sl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sl.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		var val_l: Label = _ui.mono(str(fmt.call(sl.value)), 14, GOLD)
		val_l.custom_minimum_size.x = 58
		val_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		sl.value_changed.connect(func(v: float):
			val_l.text = str(fmt.call(v))
			cb.call(v))
		_bind_hover(sl, title, desc, impact)
		row.add_child(sl)
		row.add_child(val_l)
