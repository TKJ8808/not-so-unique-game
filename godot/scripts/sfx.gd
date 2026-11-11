extends Node
## Autoload "Sfx": every sound in the game.
##   Sfx.ui("click")                         interface sounds (menus, HUD buttons)
##   Sfx.play("kill", -2.0)                  a 2D sound (the player's own cues: hit markers, reloads)
##   Sfx.at("rifle", position, 0.0)          a 3D sound in the world (other fighters' shots, steps, impacts)
##   Sfx.ambience("ambient_city")            one looping background sound ("" stops it)
## Every button in the game clicks and hovers by itself (connected when it enters the tree).
## Sounds: godot/assets/audio/sfx (made by tools/make_sfx.py) and godot/assets/audio/kenney (CC0).

const SFX_DIR := "res://assets/audio/sfx/"
const KENNEY_DIR := "res://assets/audio/kenney/"
# name -> files (one is picked at random each time, so repeats do not sound mechanical)
const BANK := {
	"rifle": ["sfx:rifle_1", "sfx:rifle_2", "sfx:rifle_3"],
	"reload": ["sfx:reload"], "dry_fire": ["sfx:dry_fire"], "hitmarker": ["sfx:hitmarker"], "kill": ["sfx:kill"],
	"hurt": ["sfx:hurt"], "death": ["sfx:death"], "powerup": ["sfx:powerup"], "pickup": ["sfx:pickup"],
	"shield_hit": ["sfx:shield_hit"], "scope_in": ["sfx:scope_in"], "scope_out": ["sfx:scope_out"],
	"beep": ["sfx:beep"], "go": ["sfx:go"], "win": ["sfx:win"], "lose": ["sfx:lose"], "whoosh": ["sfx:whoosh"],
	"comms": ["sfx:comms"], "land": ["sfx:land"], "intro_boom": ["sfx:intro_boom"],
	"ambient_menu": ["sfx:ambient_menu"], "ambient_city": ["sfx:ambient_city"],
	"step_concrete": ["k:footstep_concrete_000", "k:footstep_concrete_001", "k:footstep_concrete_002",
			"k:footstep_concrete_003", "k:footstep_concrete_004"],
	"step_grass": ["k:footstep_grass_000", "k:footstep_grass_001", "k:footstep_grass_002", "k:footstep_grass_003",
			"k:footstep_grass_004"],
	"impact": ["k:impact_generic_light_000", "k:impact_generic_light_001", "k:impact_generic_light_002",
			"k:impact_generic_light_003", "k:impact_generic_light_004"],
	"impact_metal": ["k:impact_metal_light_000", "k:impact_metal_light_001", "k:impact_metal_light_002",
			"k:impact_metal_light_003", "k:impact_metal_light_004"],
	"body_hit": ["k:impact_punch_medium_000", "k:impact_punch_medium_001", "k:impact_punch_medium_002",
			"k:impact_punch_medium_003", "k:impact_punch_medium_004"],
	"parry": ["k:impact_plate_light_000", "k:impact_plate_light_001", "k:impact_plate_light_002"],
	"hover": ["k:select_001"], "click": ["k:click_002"], "back": ["k:back_002"], "error": ["k:error_004"],
	"confirm": ["k:confirmation_002"], "toggle": ["k:toggle_002"], "glitch": ["k:glitch_002"], "tick": ["k:tick_002"],
	"open": ["k:maximize_006"],
}
const POOL_2D := 16
const POOL_3D := 32

var muted := false
var played := {}                  # name -> times started (tests read it: arena.gd's AA_ARENA "sounds")
var _streams := {}
var _pool2: Array[AudioStreamPlayer] = []
var _pool3: Array[AudioStreamPlayer3D] = []
var _amb: AudioStreamPlayer = null
var _amb_name := ""
var _last := {}                   # name -> ticks: the same sound is not stacked within a few ms
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_rng.randomize()
	_buses()
	for i in POOL_2D:
		var p := AudioStreamPlayer.new()
		p.bus = "SFX"
		add_child(p)
		_pool2.append(p)
	_amb = AudioStreamPlayer.new()
	_amb.bus = "Ambience"
	add_child(_amb)
	muted = "--mute" in OS.get_cmdline_user_args() or DisplayServer.get_name() == "headless"
	AudioServer.set_bus_mute(0, muted)
	get_tree().node_added.connect(_on_node_added)


func _buses() -> void:
	# Master <- SFX (gameplay, with a little room reverb on the world sounds), UI, Ambience.
	for spec in [["SFX", -2.0], ["World", 0.0], ["UI", -6.0], ["Ambience", -14.0]]:
		if AudioServer.get_bus_index(spec[0]) < 0:
			AudioServer.add_bus()
			var i := AudioServer.bus_count - 1
			AudioServer.set_bus_name(i, spec[0])
			AudioServer.set_bus_volume_db(i, spec[1])
			AudioServer.set_bus_send(i, "Master")
	var w := AudioServer.get_bus_index("World")
	AudioServer.set_bus_send(w, "SFX")
	if AudioServer.get_bus_effect_count(w) == 0:
		var rv := AudioEffectReverb.new()
		rv.room_size = 0.45
		rv.damping = 0.6
		rv.wet = 0.12
		rv.dry = 1.0
		AudioServer.add_bus_effect(w, rv)
	var m := AudioServer.get_bus_index("Master")
	if AudioServer.get_bus_effect_count(m) == 0:
		var lim := AudioEffectLimiter.new()            # many shots at once must not clip
		lim.ceiling_db = -0.5
		lim.threshold_db = -3.0
		AudioServer.add_bus_effect(m, lim)


func _stream(name: String) -> AudioStream:
	var files: Array = BANK.get(name, [])
	if files.is_empty():
		return null
	var f: String = files[_rng.randi() % files.size()]
	if not _streams.has(f):
		var path: String = (SFX_DIR + f.substr(4) + ".wav") if f.begins_with("sfx:") else (KENNEY_DIR + f.substr(2) + (".wav" if ResourceLoader.exists(KENNEY_DIR + f.substr(2) + ".wav") else ".ogg"))
		_streams[f] = load(path) if ResourceLoader.exists(path) else null
	return _streams[f]


func _too_soon(name: String, ms: int) -> bool:
	var now := Time.get_ticks_msec()
	if now - int(_last.get(name, -10000)) < ms:
		return true
	_last[name] = now
	return false


# ---------------------------------------------------------------- playing
func play(name: String, volume_db := 0.0, pitch_jitter := 0.04, bus := "SFX") -> void:
	if muted or _too_soon(name + bus, 25):
		return
	var s := _stream(name)
	if s == null:
		return
	played[name] = int(played.get(name, 0)) + 1
	var p := _free_2d()
	p.stream = s
	p.bus = bus
	p.volume_db = volume_db
	p.pitch_scale = 1.0 + _rng.randf_range(-pitch_jitter, pitch_jitter)
	p.play()


func ui(name: String, volume_db := 0.0) -> void:
	play(name, volume_db, 0.02, "UI")


func at(name: String, pos: Vector3, volume_db := 0.0, unit := 4.0, max_dist := 90.0, pitch_jitter := 0.05) -> void:
	## A sound at a place in the world (heard from the current camera, quieter and duller far away).
	if muted:
		return
	var scene := get_tree().current_scene
	if scene == null or not (scene is Node3D):
		return
	var s := _stream(name)
	if s == null:
		return
	var p := _free_3d(scene)
	if p == null:
		return
	played[name + "@3d"] = int(played.get(name + "@3d", 0)) + 1
	p.stream = s
	p.global_position = pos
	p.volume_db = volume_db
	p.unit_size = unit
	p.max_distance = max_dist
	p.pitch_scale = 1.0 + _rng.randf_range(-pitch_jitter, pitch_jitter)
	p.play()


func ambience(name: String, volume_db := 0.0) -> void:
	if name == _amb_name:
		return
	_amb_name = name
	if name == "" or muted:
		_amb.stop()
		return
	var s := _stream(name)
	if s is AudioStreamWAV:
		var w := (s as AudioStreamWAV).duplicate() as AudioStreamWAV
		w.loop_mode = AudioStreamWAV.LOOP_FORWARD
		w.loop_begin = 0
		w.loop_end = int(w.get_length() * w.mix_rate)
		s = w
	_amb.stream = s
	_amb.volume_db = volume_db
	_amb.play()


func _free_2d() -> AudioStreamPlayer:
	for p in _pool2:
		if not p.playing:
			return p
	return _pool2[_rng.randi() % _pool2.size()]          # all busy: cut one short


func _free_3d(scene: Node) -> AudioStreamPlayer3D:
	_pool3 = _pool3.filter(func(p): return is_instance_valid(p))
	for p in _pool3:
		if not p.playing and p.get_parent() == scene:
			return p
	if _pool3.size() >= POOL_3D:
		return null                                    # enough at once: the loudest are already playing
	var p := AudioStreamPlayer3D.new()
	p.bus = "World"
	p.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
	p.attenuation_filter_cutoff_hz = 6000.0          # far sounds lose their top end
	p.attenuation_filter_db = -18.0
	p.doppler_tracking = AudioStreamPlayer3D.DOPPLER_TRACKING_DISABLED
	scene.add_child(p)
	_pool3.append(p)
	return p


# ---------------------------------------------------------------- buttons
func _on_node_added(n: Node) -> void:
	if n is BaseButton:
		var b := n as BaseButton
		if not b.mouse_entered.is_connected(_hover.bind(b)):
			b.mouse_entered.connect(_hover.bind(b))
			b.pressed.connect(_press.bind(b))


func _hover(b: BaseButton) -> void:
	if not b.disabled and b.is_visible_in_tree():
		ui("hover", -10.0)


func _press(b: BaseButton) -> void:
	var t: String = (b as Button).text.to_lower() if b is Button else ""
	if t.begins_with("back") or t == "leave" or t == "cancel":
		ui("back", -4.0)
	elif b.toggle_mode:
		ui("toggle", -4.0)
	else:
		ui("click", -3.0)
