// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-c2e44de8f6c7353a347f
// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain.
shader_type canvas_item;
// Memory flashback noir: stark monochrome rain slate preserving glowing cyan & crimson highlights.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float contrast = 1.28;

float hash2(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void fragment() {
	vec3 c = texture(screen_tex, SCREEN_UV).rgb;
	float l = dot(c, vec3(0.299, 0.587, 0.114));
	float mono = clamp((l - 0.5) * contrast + 0.48, 0.0, 1.0);

	// Preserve red danger highlights and cyan memory/runes
	float red_mask = smoothstep(0.18, 0.45, c.r - max(c.g, c.b));
	float cyan_mask = smoothstep(0.14, 0.42, min(c.g, c.b) - c.r);
	vec3 out_col = mix(vec3(mono * 0.92, mono * 0.96, mono * 1.04), c * 1.15, clamp(red_mask + cyan_mask, 0.0, 1.0));

	// Vertical memory rain streaks
	float rain = smoothstep(0.965, 1.0, hash2(vec2(floor(SCREEN_UV.x * 260.0), floor(SCREEN_UV.y * 18.0 + TIME * 12.0))));
	out_col += vec3(0.18, 0.28, 0.34) * rain;
	COLOR = vec4(clamp(out_col, vec3(0.0), vec3(1.0)), 1.0);
}
