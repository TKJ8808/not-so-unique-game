// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-dfa6f1c7b3d10d1a900c
// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain.
shader_type canvas_item;
// Thermal hunter optic: cool deep-navy darkness with bright amber/magenta energy signatures.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;

void fragment() {
	vec3 c = texture(screen_tex, SCREEN_UV).rgb;
	float l = dot(c, vec3(0.299, 0.587, 0.114));
	float warm = clamp((c.r - c.b) * 1.8 + l * 0.5, 0.0, 1.0);

	vec3 cold_bg = vec3(0.02, 0.06, 0.16) + vec3(0.03, 0.12, 0.28) * l;
	vec3 heat = mix(vec3(0.1, 0.65, 0.95), vec3(1.0, 0.72, 0.18), smoothstep(0.35, 0.85, warm));
	vec3 col = mix(cold_bg, heat, smoothstep(0.28, 0.72, max(l, warm)));
	COLOR = vec4(clamp(col, vec3(0.0), vec3(1.0)), 1.0);
}
