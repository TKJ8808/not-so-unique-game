# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5063547c44be32839fbd
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends CanvasLayer
## Manages biome atmospheres (sky, lighting, volumetric fog, particles) and swaps
## real-time screen-space shaders altered dynamically by the Elder Mind Architect.

const SHADERS := {
	"cel_graphic": preload("res://shaders/cel_graphic.gdshader"),
	"glitch_corrupt": preload("res://shaders/glitch_corrupt.gdshader"),
	"stylized_noir": preload("res://shaders/stylized_noir.gdshader"),
	"thermal_hunter": preload("res://shaders/thermal_hunter.gdshader"),
	"crimson_overheat": preload("res://shaders/crimson_overheat.gdshader"),
}

const BIOME_LOOK := {
	"obsidian_sanctum": {
		"sky_top": Color(0.03, 0.05, 0.12), "sky_hor": Color(0.12, 0.25, 0.38),
		"amb": Color(0.28, 0.45, 0.65), "amb_e": 0.9, "sun": Color(0.75, 0.88, 1.0), "sun_e": 1.8,
		"fog_d": 0.004, "fog_c": Color(0.14, 0.28, 0.42), "accent": Color(0.15, 0.9, 1.0),
	},
	"clockwork_factory": {
		"sky_top": Color(0.14, 0.09, 0.05), "sky_hor": Color(0.55, 0.36, 0.16),
		"amb": Color(0.68, 0.48, 0.28), "amb_e": 1.15, "sun": Color(1.0, 0.82, 0.55), "sun_e": 2.3,
		"fog_d": 0.003, "fog_c": Color(0.55, 0.4, 0.22), "accent": Color(1.0, 0.68, 0.18),
	},
	"glitched_eden": {
		"sky_top": Color(0.12, 0.36, 0.48), "sky_hor": Color(0.58, 0.86, 0.78),
		"amb": Color(0.52, 0.82, 0.74), "amb_e": 1.3, "sun": Color(0.95, 1.0, 0.88), "sun_e": 2.5,
		"fog_d": 0.0022, "fog_c": Color(0.62, 0.92, 0.85), "accent": Color(0.2, 1.0, 0.68),
	},
	"sunken_archive": {
		"sky_top": Color(0.02, 0.04, 0.08), "sky_hor": Color(0.12, 0.2, 0.28),
		"amb": Color(0.24, 0.36, 0.48), "amb_e": 0.78, "sun": Color(0.68, 0.8, 0.95), "sun_e": 1.25,
		"fog_d": 0.006, "fog_c": Color(0.16, 0.24, 0.32), "accent": Color(0.32, 0.85, 1.0),
	},
	"scorched_core": {
		"sky_top": Color(0.18, 0.02, 0.03), "sky_hor": Color(0.65, 0.14, 0.08),
		"amb": Color(0.72, 0.24, 0.18), "amb_e": 1.05, "sun": Color(1.0, 0.48, 0.32), "sun_e": 2.1,
		"fog_d": 0.0055, "fog_c": Color(0.68, 0.18, 0.12), "accent": Color(1.0, 0.25, 0.18),
	},
	"white_paradox": {
		"sky_top": Color(0.86, 0.91, 0.98), "sky_hor": Color(0.96, 0.98, 1.0),
		"amb": Color(0.9, 0.94, 1.0), "amb_e": 1.45, "sun": Color(1.0, 0.98, 0.95), "sun_e": 2.2,
		"fog_d": 0.0012, "fog_c": Color(0.92, 0.96, 1.0), "accent": Color(0.15, 0.65, 1.0),
	},
}

var _fx_rect: ColorRect
var _current_shader := "pbr_cinematic"
var _world_ref = null


func _ready() -> void:
	layer = 2                                          # Stylizes the 3D scene while HUD (layer 5/8) stays crisp
	process_mode = Node.PROCESS_MODE_ALWAYS
	_fx_rect = ColorRect.new()
	_fx_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fx_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fx_rect.color = Color(1, 1, 1, 0)
	_fx_rect.visible = false
	add_child(_fx_rect)


func apply_look(world, biome: String, shader_mode: String, lighting_override := "") -> void:
	_world_ref = world
	_apply_biome_atmosphere(world, biome, lighting_override)
	set_shader(shader_mode)


func set_shader(shader_mode: String) -> void:
	_current_shader = shader_mode
	if _fx_rect == null or DisplayServer.get_name() == "headless":
		return
	if SHADERS.has(shader_mode):
		var mat := ShaderMaterial.new()
		mat.shader = SHADERS[shader_mode]
		_fx_rect.material = mat
		_fx_rect.color = Color.WHITE
		_fx_rect.visible = true
	else:
		_fx_rect.material = null
		_fx_rect.visible = false


func _apply_biome_atmosphere(world, biome: String, lighting_override: String) -> void:
	if world == null or world._env_node == null or world._env_node.environment == null:
		return
	var env: Environment = world._env_node.environment
	var sun: DirectionalLight3D = world._sun
	var look: Dictionary = BIOME_LOOK.get(biome, BIOME_LOOK["obsidian_sanctum"])
	var sky_mat := env.sky.sky_material as ProceduralSkyMaterial if env.sky != null else null
	if sky_mat != null:
		sky_mat.sky_top_color = look["sky_top"]
		sky_mat.sky_horizon_color = look["sky_hor"]
		sky_mat.ground_horizon_color = look["sky_hor"]
		sky_mat.ground_bottom_color = (look["sky_top"] as Color) * 0.5
		sky_mat.energy_multiplier = 1.25
	env.ambient_light_color = look["amb"]
	env.ambient_light_energy = float(look["amb_e"])
	env.volumetric_fog_density = float(look["fog_d"])
	env.volumetric_fog_albedo = look["fog_c"]
	env.glow_enabled = true
	env.glow_intensity = 0.65
	if sun != null:
		sun.light_color = look["sun"]
		sun.light_energy = float(look["sun_e"])

	# Optional dynamic weather / lighting override on top of biome look
	if lighting_override == "blackout":
		env.ambient_light_energy *= 0.35
		env.volumetric_fog_density = 0.011
		if sun != null:
			sun.light_energy *= 0.2
	elif lighting_override == "eclipse":
		env.ambient_light_energy *= 0.65
		if sky_mat != null:
			sky_mat.sky_horizon_color = Color(0.45, 0.25, 0.58)
	elif lighting_override == "crimson_storm":
		env.ambient_light_color = Color(0.88, 0.28, 0.24)
		env.volumetric_fog_albedo = Color(0.85, 0.22, 0.18)
		if sun != null:
			sun.light_color = Color(1.0, 0.4, 0.32)
