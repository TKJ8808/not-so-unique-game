// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-4943d9cac9aecb8a50d0
// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain.
shader_type canvas_item;
// Reality tear shader triggered by Architect instability, EMPs, or Anomaly Artifacts.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float intensity = 0.7;

float rand1(float y) {
	return fract(sin(y * 91.345 + floor(TIME * 14.0) * 17.13) * 43758.5453);
}

void fragment() {
	vec2 uv = SCREEN_UV;
	float band = step(0.84, rand1(floor(uv.y * 42.0)));
	float shift = (rand1(floor(uv.y * 24.0)) - 0.5) * 0.025 * intensity * band;
	float chroma = (0.0025 + 0.005 * band) * intensity;

	float r = texture(screen_tex, uv + vec2(shift + chroma, 0.0)).r;
	float g = texture(screen_tex, uv + vec2(shift, 0.0)).g;
	float b = texture(screen_tex, uv + vec2(shift - chroma, 0.0)).b;
	vec3 col = vec3(r, g, b);

	float scan = sin(uv.y * 540.0 + TIME * 8.0) * 0.03 * intensity;
	col += vec3(0.0, 0.14, 0.18) * band * 0.35 * intensity - scan;
	COLOR = vec4(clamp(col, vec3(0.0), vec3(1.0)), 1.0);
}
