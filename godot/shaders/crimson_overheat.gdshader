// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-c877a938147765aaec0c
// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain.
shader_type canvas_item;
// Scorched overheat shader: high-contrast obsidian shadows with ember vignette & heat shimmer.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float heat_pulse = 0.6;

void fragment() {
	vec2 uv = SCREEN_UV;
	uv.x += sin(uv.y * 55.0 + TIME * 6.5) * 0.0012 * heat_pulse;
	vec3 c = texture(screen_tex, uv).rgb;
	float l = dot(c, vec3(0.299, 0.587, 0.114));
	vec3 scorched = mix(vec3(l * 0.85), c * vec3(1.22, 0.84, 0.76), 0.78);

	vec2 d = SCREEN_UV - 0.5;
	float vig = smoothstep(0.25, 0.85, length(d));
	scorched = mix(scorched, vec3(0.65, 0.08, 0.05), vig * 0.42 * (0.75 + 0.25 * sin(TIME * 3.5)));
	COLOR = vec4(clamp(scorched, vec3(0.0), vec3(1.0)), 1.0);
}
