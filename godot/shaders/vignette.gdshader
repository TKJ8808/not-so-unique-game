// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-4decf9f368bdc66fa7ca
shader_type canvas_item;
// In-game screen edge: darkens the corners and adds a faint cool tint, so the HUD reads clearly.

uniform float strength = 0.55;
uniform vec4 tint : source_color = vec4(0.0, 0.05, 0.1, 1.0);

void fragment() {
	vec2 c = UV - 0.5;
	float v = smoothstep(0.32, 0.85, length(c * vec2(1.0, 0.8)));
	COLOR = vec4(tint.rgb * v, v * strength);
}
