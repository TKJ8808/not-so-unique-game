shader_type canvas_item;
// Menu background: a deep blue-black gradient, a neon horizon, a perspective grid floor that scrolls
// toward the viewer, faint scan lines, film grain and a vignette.

uniform float grid_strength = 0.32;
uniform vec4 top_color : source_color = vec4(0.012, 0.016, 0.035, 1.0);
uniform vec4 low_color : source_color = vec4(0.03, 0.012, 0.05, 1.0);
uniform vec4 grid_color : source_color = vec4(0.0, 0.85, 1.0, 1.0);
uniform vec4 horizon_color : source_color = vec4(1.0, 0.16, 0.55, 1.0);
uniform float horizon = 0.66;

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void fragment() {
	vec2 uv = UV;
	float aspect = SCREEN_PIXEL_SIZE.y / SCREEN_PIXEL_SIZE.x;
	vec3 col = mix(top_color.rgb, low_color.rgb, smoothstep(0.0, 1.0, uv.y));
	// glow along the horizon
	float hd = abs(uv.y - horizon);
	col += horizon_color.rgb * 0.16 * exp(-hd * 26.0);
	col += grid_color.rgb * 0.05 * exp(-hd * 7.0);
	// perspective grid below the horizon
	if (uv.y > horizon && grid_strength > 0.0) {
		float d = (uv.y - horizon) / (1.0 - horizon);           // 0 at the horizon, 1 at the bottom
		float z = 1.0 / max(d, 0.002);
		float x = (uv.x - 0.5) * aspect * z;
		float zz = z * 0.9 + TIME * 0.35;
		vec2 g = abs(fract(vec2(x * 1.2, zz)) - 0.5);
		vec2 w = fwidth(vec2(x * 1.2, zz));
		float line = 1.0 - min(smoothstep(0.0, w.x * 1.5, g.x), smoothstep(0.0, w.y * 1.5, g.y));
		float fade = smoothstep(0.0, 0.35, d) * (1.0 - smoothstep(0.75, 1.0, d) * 0.4);
		col += grid_color.rgb * line * fade * grid_strength;
	}
	// a slow light sweep
	float sweep = exp(-pow((uv.x - fract(TIME * 0.025) * 1.6 + 0.3) * 3.0, 2.0));
	col += grid_color.rgb * 0.018 * sweep;
	// scan lines and grain
	float scan = 0.94 + 0.06 * sin(FRAGCOORD.y * 3.14159);
	col *= scan;
	col += (hash(FRAGCOORD.xy + fract(TIME) * 100.0) - 0.5) * 0.018;
	// vignette
	vec2 c = uv - 0.5;
	col *= 1.0 - dot(c, c) * 1.1;
	COLOR = vec4(max(col, vec3(0.0)), 1.0);
}
