// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-d5214aabbf3706802f80
// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain.
shader_type canvas_item;
// Stylized comic / It Takes Two vibrant cel look: posterized tone ramp + crisp Sobel ink edges.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float edge_strength = 0.65;
uniform float levels = 6.0;

float lum(vec3 c) {
	return dot(c, vec3(0.299, 0.587, 0.114));
}

void fragment() {
	vec2 px = SCREEN_PIXEL_SIZE * 1.25;
	vec3 c = texture(screen_tex, SCREEN_UV).rgb;
	float tl = lum(texture(screen_tex, SCREEN_UV + vec2(-px.x, -px.y)).rgb);
	float tr = lum(texture(screen_tex, SCREEN_UV + vec2( px.x, -px.y)).rgb);
	float bl = lum(texture(screen_tex, SCREEN_UV + vec2(-px.x,  px.y)).rgb);
	float br = lum(texture(screen_tex, SCREEN_UV + vec2( px.x,  px.y)).rgb);
	float edge = clamp(abs(tl - br) + abs(tr - bl), 0.0, 1.0);
	float ink = smoothstep(0.14, 0.35, edge) * edge_strength;

	float l = max(lum(c), 0.001);
	float q = floor(l * levels + 0.35) / levels;
	vec3 boosted = clamp(c * (q / l) * 1.12, vec3(0.0), vec3(1.0));
	// punch saturation slightly for storybook vibrancy
	vec3 sat = mix(vec3(lum(boosted)), boosted, 1.22);
	COLOR = vec4(mix(sat, vec3(0.03, 0.04, 0.07), ink), 1.0);
}
