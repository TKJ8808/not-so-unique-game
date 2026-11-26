// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-9eedaf97180c083bd8c2
// The wilds ground: grass, worn dirt trails and patches, and rock on the steeper slopes.
// Textures are CC0 from Poly Haven (assets/wilds/CREDITS.md). Mapped in world XZ (the hills are
// gentle, so a top projection does not stretch), with a second grass scale and a low-frequency
// noise to break up the tiling. The trail math matches wilds_look.gd::dirt_distance().
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D grass_alb : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D grass_nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D grass_arm : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D trail_alb : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D trail_nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D trail_arm : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_alb : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_arm : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D macro : hint_default_white, filter_linear, repeat_enable;

uniform float grass_scale = 0.3;      // texture repeats per meter
uniform float trail_scale = 0.28;
uniform float rock_scale = 0.16;
uniform float trail_half = 1.2;       // half width of a trail (meters)
uniform vec4 trails[12];              // (a.x, a.z, b.x, b.z)
uniform int trail_count = 0;
uniform vec4 patches[8];              // (x, z, radius, 0): worn ground
uniform int patch_count = 0;

varying vec3 w_pos;
varying vec3 w_nrm;

float dirt_distance(vec2 p) {
	float d = 1e5;
	for (int i = 0; i < trail_count; i++) {
		vec2 a = trails[i].xy;
		vec2 ab = trails[i].zw - a;
		float len = max(length(ab), 0.01);
		float t = clamp(dot(p - a, ab) / (len * len), 0.0, 1.0);
		vec2 n = vec2(-ab.y, ab.x) / len;
		float along = t * len;
		float k = float(i);
		float wob = (sin(along * 0.13 + k * 1.7) * 1.6 + sin(along * 0.31 + k * 0.9) * 0.6) * sin(t * PI);
		d = min(d, length(p - (a + ab * t + n * wob)));
	}
	for (int i = 0; i < patch_count; i++) {
		d = min(d, length(p - patches[i].xy) - patches[i].z + trail_half);
	}
	return d;
}

void vertex() {
	w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	w_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 p = w_pos.xz;
	float m = texture(macro, p * 0.006).r;
	float m2 = texture(macro, p * 0.045 + vec2(0.37, 0.11)).r;

	vec2 ug = p * grass_scale;
	vec2 ug2 = p * grass_scale * 0.31 + vec2(0.13, 0.71);
	float gmix = 0.25 + 0.4 * m2;
	vec3 g_alb = mix(texture(grass_alb, ug).rgb, texture(grass_alb, ug2).rgb, gmix);
	g_alb *= mix(vec3(0.34, 0.58, 0.24), vec3(0.6, 0.7, 0.36), m);   // lush and dry patches
	vec3 g_nor = mix(texture(grass_nor, ug).rgb, texture(grass_nor, ug2).rgb, gmix);
	vec3 g_arm = texture(grass_arm, ug).rgb;

	vec2 ut = p * trail_scale;
	vec3 t_alb = texture(trail_alb, ut).rgb * vec3(0.95, 0.9, 0.85);
	vec3 t_nor = texture(trail_nor, ut).rgb;
	vec3 t_arm = texture(trail_arm, ut).rgb;

	vec2 ur = p * rock_scale;
	vec3 r_alb = texture(rock_alb, ur).rgb;
	vec3 r_nor = texture(rock_nor, ur).rgb;
	vec3 r_arm = texture(rock_arm, ur).rgb;

	// dirt: the trail's edge is broken up by noise so grass grows into it
	float d = dirt_distance(p) + (m2 - 0.5) * 1.4;
	float wd = 1.0 - smoothstep(trail_half * 0.55, trail_half * 1.25, d);
	// rock where the hill is steeper
	float slope = 1.0 - w_nrm.y;
	float wr = smoothstep(0.045, 0.1, slope + (m2 - 0.5) * 0.05);

	vec3 alb = mix(mix(g_alb, t_alb, wd), r_alb, wr);
	vec3 nor = mix(mix(g_nor, t_nor, wd), r_nor, wr);
	vec3 arm = mix(mix(g_arm, t_arm, wd), r_arm, wr);
	ALBEDO = alb;
	NORMAL_MAP = nor;
	NORMAL_MAP_DEPTH = 1.0;
	AO = arm.r;
	AO_LIGHT_AFFECT = 0.4;
	ROUGHNESS = clamp(arm.g, 0.6, 1.0);
	METALLIC = 0.0;
}
