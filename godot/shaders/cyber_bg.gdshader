// Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
// Original work of Tarun Kumar Jain. Signature: EM3-ba6627d043e9d02a5617
shader_type canvas_item;
// Obsidian & Forged Gold menu atmosphere: volcanic slate gradient, warm forge horizon mist,
// soft frost depth shimmer, fine perspective grid, and subtle cinematic grain.

uniform float grid_strength = 0.14;
uniform vec4 top_color : source_color = vec4(0.014, 0.017, 0.026, 1.0);
uniform vec4 low_color : source_color = vec4(0.032, 0.028, 0.036, 1.0);
uniform vec4 grid_color : source_color = vec4(0.46, 0.78, 0.96, 1.0);
uniform vec4 horizon_color : source_color = vec4(0.90, 0.68, 0.34, 1.0);
uniform float horizon = 0.68;

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void fragment() {
	vec2 uv = UV;
	float aspect = SCREEN_PIXEL_SIZE.y / SCREEN_PIXEL_SIZE.x;
	vec3 col = mix(top_color.rgb, low_color.rgb, smoothstep(0.0, 1.0, uv.y));
	// warm gold forge glow along the horizon and subtle cold frost haze above it
	float hd = abs(uv.y - horizon);
	col += horizon_color.rgb * 0.12 * exp(-hd * 20.0);
	col += grid_color.rgb * 0.045 * exp(-hd * 6.0);
	// faint obsidian floor lines below the horizon
	if (uv.y > horizon && grid_strength > 0.0) {
		float d = (uv.y - horizon) / (1.0 - horizon);
		float z = 1.0 / max(d, 0.002);
		float x = (uv.x - 0.5) * aspect * z;
		float zz = z * 0.85 + TIME * 0.22;
		vec2 g = abs(fract(vec2(x * 1.1, zz)) - 0.5);
		vec2 w = fwidth(vec2(x * 1.1, zz));
		float line = 1.0 - min(smoothstep(0.0, w.x * 1.5, g.x), smoothstep(0.0, w.y * 1.5, g.y));
		float fade = smoothstep(0.0, 0.38, d) * (1.0 - smoothstep(0.75, 1.0, d) * 0.45);
		col += mix(grid_color.rgb, horizon_color.rgb, 0.35) * line * fade * grid_strength;
	}
	// slow atmospheric mist sweep
	float sweep = exp(-pow((uv.x - fract(TIME * 0.02) * 1.6 + 0.3) * 2.6, 2.0));
	col += horizon_color.rgb * 0.022 * sweep;
	// ultra-subtle grain + deep cinematic vignette
	col += (hash(FRAGCOORD.xy + fract(TIME) * 100.0) - 0.5) * 0.012;
	vec2 c = uv - 0.5;
	col *= 1.0 - dot(c, c) * 1.25;
	COLOR = vec4(max(col, vec3(0.0)), 1.0);
}
