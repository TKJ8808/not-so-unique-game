// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-8868cdc43a5dfc789eff
// Grass tufts on the wilds map (a MultiMesh, visual only). UV.y runs 0 at the root to 1 at the tip;
// the instance colour tints each tuft. The blades sway in the wind and shrink away before the chunk's
// visibility range ends, so they do not pop.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_disabled;

uniform vec3 root_col : source_color = vec3(0.07, 0.11, 0.04);
uniform vec3 tip_col : source_color = vec3(0.3, 0.4, 0.15);
uniform float sway = 0.09;
uniform float fade_start = 38.0;
uniform float fade_end = 52.0;

varying float tip;

void vertex() {
	tip = UV.y;
	vec3 wp = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float cam = distance(wp, INV_VIEW_MATRIX[3].xyz);
	float keep = 1.0 - smoothstep(fade_start, fade_end, cam);
	float s = sin(TIME * 1.6 + wp.x * 0.35 + wp.z * 0.27) + 0.5 * sin(TIME * 2.7 + wp.x * 0.8 - wp.z * 0.4);
	VERTEX.y *= keep;
	VERTEX.x += s * sway * tip * tip * keep;
	VERTEX.z += s * sway * 0.6 * tip * tip * keep;
}

void fragment() {
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);   // lit like the ground, both sides
	ALBEDO = mix(root_col, tip_col, tip) * COLOR.rgb;
	ROUGHNESS = 0.9;
	BACKLIGHT = vec3(0.35, 0.4, 0.2) * tip;
}
