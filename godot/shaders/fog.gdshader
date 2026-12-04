shader_type canvas_item;
// Darkness everywhere except a soft light around each viewer (same falloff as the
// PC version's fog). Coordinates are pixels inside the map area.

uniform vec2 area_size = vec2(1248.0, 960.0);
uniform vec2 light0 = vec2(0.0);
uniform vec2 light1 = vec2(0.0);
uniform int lights = 1;
uniform float radius = 172.8;
uniform float fade_start = 0.6;

float fog_at(vec2 p, vec2 l) {
	float d = length(p - l) / radius;
	if (d <= fade_start) {
		return 0.0;
	}
	return pow(clamp((d - fade_start) / (1.0 - fade_start), 0.0, 1.0), 1.3);
}

void fragment() {
	vec2 p = UV * area_size;
	float a = fog_at(p, light0);
	if (lights > 1) {
		a = min(a, fog_at(p, light1));
	}
	COLOR = vec4(0.0, 0.0, 0.0, a);
}
