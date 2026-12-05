class_name Gfx
extends RefCounted
## Drawing helpers (ported from the pygame drawing code). All drawing goes through a
## CanvasItem's draw_* calls, so it is batched and rendered by the GPU.

# Font sizes of the PC version
const S_SMALL := 13
const S_MED := 15
const S_HUD := 17
const S_TITLE := 20
const S_EXCL := 20
const S_POP := 22
const S_INPUT := 26
const S_BIG := 34
const S_HUGE := 64

static var font_r: Font
static var font_b: Font
static var big_ui := false       # phones/tablets: bigger text and touch controls
static var _sb_cache := {}


static func setup(is_big: bool) -> void:
	big_ui = is_big
	var names := PackedStringArray(["Consolas", "DejaVu Sans Mono", "Droid Sans Mono", "Cutive Mono",
		"Liberation Mono", "Courier New", "monospace"])
	var r := SystemFont.new()
	r.font_names = names
	r.font_weight = 400
	var b := SystemFont.new()
	b.font_names = names
	b.font_weight = 700
	font_r = r
	font_b = b


static func fs(size: int) -> int:
	## Font size, bigger on phones.
	return int(round(size * (1.3 if big_ui else 1.0)))


static func font_for(size: int) -> Font:
	return font_r if size == S_SMALL else font_b


static func col(c, a: float = 255.0) -> Color:
	return Color(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0, a / 255.0)


static func text_size(s: String, size: int) -> Vector2:
	var px := fs(size)
	return font_for(size).get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, px)


static func text(ci: CanvasItem, s: String, pos: Vector2, size: int, color: Color) -> Vector2:
	## Draw text with its top-left corner at pos; returns the text size.
	var px := fs(size)
	var f := font_for(size)
	ci.draw_string(f, pos + Vector2(0, f.get_ascent(px)), s, HORIZONTAL_ALIGNMENT_LEFT, -1, px, color)
	return f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, px)


static func fit(s: String, size: int, max_w: float) -> String:
	## s, shortened with "…" so it is at most max_w wide.
	if text_size(s, size).x <= max_w:
		return s
	var lo := 0
	var hi := s.length()
	while lo < hi:   # longest prefix that fits with the ellipsis
		var mid := (lo + hi + 1) / 2
		if text_size(s.substr(0, mid) + "…", size).x <= max_w:
			lo = mid
		else:
			hi = mid - 1
	return s.substr(0, lo).strip_edges() + "…"


static func text_center(ci: CanvasItem, s: String, cx: float, y: float, size: int, color: Color) -> void:
	var w := text_size(s, size).x
	text(ci, s, Vector2(cx - w / 2.0, y), size, color)


static func text_right(ci: CanvasItem, s: String, right: float, y: float, size: int, color: Color) -> float:
	var w := text_size(s, size).x
	text(ci, s, Vector2(right - w, y), size, color)
	return w


static func rrect(ci: CanvasItem, r: Rect2, color: Color, radius: int = 0, border: int = 0) -> void:
	## Filled (border == 0) or outlined rectangle with optional rounded corners.
	if radius <= 0:
		if border <= 0:
			ci.draw_rect(r, color)
		else:
			ci.draw_rect(r.grow(-border / 2.0), color, false, border)
		return
	var key := "%s|%d|%d" % [color.to_html(), radius, border]
	var sb: StyleBoxFlat = _sb_cache.get(key)
	if sb == null:
		if _sb_cache.size() > 400:
			_sb_cache.clear()
		sb = StyleBoxFlat.new()
		sb.set_corner_radius_all(radius)
		sb.anti_aliasing = true
		if border > 0:
			sb.draw_center = false
			sb.set_border_width_all(border)
			sb.border_color = color
		else:
			sb.bg_color = color
		_sb_cache[key] = sb
	sb.draw(ci.get_canvas_item(), r)


static func ellipse(ci: CanvasItem, r: Rect2, color: Color, segments: int = 20) -> void:
	var pts := PackedVector2Array()
	var c := r.get_center()
	var rx := r.size.x / 2.0
	var ry := r.size.y / 2.0
	for i in segments:
		var t := TAU * i / segments
		pts.append(c + Vector2(cos(t) * rx, sin(t) * ry))
	ci.draw_colored_polygon(pts, color)


static func arc_top(ci: CanvasItem, r: Rect2, color: Color, width: float) -> void:
	## Upper half of the ellipse in r (pygame.draw.arc from 0 to pi).
	var pts := PackedVector2Array()
	var c := r.get_center()
	var rx := maxf(1.0, r.size.x / 2.0 - width / 2.0)
	var ry := maxf(1.0, r.size.y / 2.0 - width / 2.0)
	for i in 13:
		var t := PI * i / 12.0
		pts.append(c + Vector2(cos(t) * rx, -sin(t) * ry))
	ci.draw_polyline(pts, color, width)


static func person(ci: CanvasItem, px: float, py: float, look: Dictionary, size: int = 14, bob: float = 0.0,
		face_dir: int = 1, leg_swing: float = 0.0, arm_swing: float = 0.0, is_female: bool = false,
		alpha: float = 255.0) -> void:
	## A character centred on (px, py), same shapes as the PC version.
	py += bob
	var a := clampf(alpha, 0, 255)
	var skin := col(look.get("body", [240, 200, 170]), a)
	var hair := col(look.get("hair", [60, 40, 20]), a)
	var shirt := col(look.get("shirt", [80, 120, 180]), a)
	var pants := col(look.get("pants", [40, 40, 60]), a)
	var s := float(size)
	var h := size / 2
	var cx := px
	var cy := py
	# shadow
	ellipse(ci, Rect2(px - s * 2, py + s + 2, s * 4, h + 4), Color(0, 0, 0, 70.0 / 255.0 * a / 255.0), 16)
	# legs + shoes
	var lleg_y := cy + s + int(sin(leg_swing) * s * 0.5)
	var rleg_y := cy + s - int(sin(leg_swing) * s * 0.5)
	ci.draw_line(Vector2(cx - 4, cy + h), Vector2(cx - 5, lleg_y + h), pants, 5)
	ci.draw_line(Vector2(cx + 4, cy + h), Vector2(cx + 5, rleg_y + h), pants, 5)
	var shoe := Color(30 / 255.0, 25 / 255.0, 20 / 255.0, a / 255.0)
	ellipse(ci, Rect2(cx - 8, lleg_y + h - 2, 8, 5), shoe, 10)
	ellipse(ci, Rect2(cx + 1, rleg_y + h - 2, 8, 5), shoe, 10)
	# torso
	if is_female:
		ci.draw_colored_polygon(PackedVector2Array([
			Vector2(cx - h, cy - size / 3), Vector2(cx + h, cy - size / 3),
			Vector2(cx + h + 2, cy + h), Vector2(cx - h - 2, cy + h)]), shirt)
	else:
		rrect(ci, Rect2(cx - h, cy - size / 3, s, s), shirt, 3)
	# arms + hands
	var la_y := cy - size / 4 + int(sin(arm_swing) * s * 0.4)
	var ra_y := cy - size / 4 - int(sin(arm_swing) * s * 0.4)
	ci.draw_line(Vector2(cx - h, cy - size / 4), Vector2(cx - s - 2, la_y + h), shirt, 4)
	ci.draw_line(Vector2(cx + h, cy - size / 4), Vector2(cx + s + 2, ra_y + h), shirt, 4)
	ci.draw_circle(Vector2(cx - s - 2, la_y + h), 3, skin)
	ci.draw_circle(Vector2(cx + s + 2, ra_y + h), 3, skin)
	# head + hair
	ci.draw_circle(Vector2(cx, cy - h), h + 2, skin)
	if is_female:
		arc_top(ci, Rect2(cx - h - 1, cy - s - 3, s + 2, h + 4), hair, 5)
		ci.draw_line(Vector2(cx - h, cy - h), Vector2(cx - h - 1, cy + 2), hair, 3)
		ci.draw_line(Vector2(cx + h, cy - h), Vector2(cx + h + 1, cy + 2), hair, 3)
	else:
		arc_top(ci, Rect2(cx - h, cy - s - 2, s, h + 2), hair, 5)
	# eyes
	var ex := 3 * face_dir
	var white := Color(1, 1, 1, a / 255.0)
	var pupil := Color(20 / 255.0, 15 / 255.0, 30 / 255.0, a / 255.0)
	ci.draw_circle(Vector2(cx + ex - 3, cy - h), 2, white)
	ci.draw_circle(Vector2(cx + ex + 3, cy - h), 2, white)
	ci.draw_circle(Vector2(cx + ex - 2, cy - h), 1, pupil)
	ci.draw_circle(Vector2(cx + ex + 4, cy - h), 1, pupil)


static func cage(ci: CanvasItem, cx: float, cy: float, w: int = 40, h: int = 36) -> void:
	var c1 := col(GameData.C_CAGE)
	var c2 := col(GameData.C_CAGE2)
	ci.draw_line(Vector2(cx - w / 2, cy - h / 2), Vector2(cx + w / 2, cy - h / 2), c1, 3)
	ci.draw_line(Vector2(cx - w / 2, cy + h / 2), Vector2(cx + w / 2, cy + h / 2), c1, 3)
	ci.draw_line(Vector2(cx - w / 2, cy - h / 2 - 2), Vector2(cx - w / 2, cy + h / 2 + 2), c2, 4)
	ci.draw_line(Vector2(cx + w / 2, cy - h / 2 - 2), Vector2(cx + w / 2, cy + h / 2 + 2), c2, 4)
	for i in 5:
		var bx := cx - w / 2 + (w * i) / 4
		ci.draw_line(Vector2(bx, cy - h / 2), Vector2(bx, cy + h / 2), c1, 2)


static func button(ci: CanvasItem, r: Rect2, label: String, primary := false, enabled := true,
		size: int = S_HUD) -> Rect2:
	var fill: Array
	var edge: Array
	var tc: Array
	if not enabled:
		fill = [22, 20, 30]; edge = [60, 56, 70]; tc = [110, 105, 125]
	elif primary:
		fill = [58, 50, 96]; edge = GameData.C_YELLOW; tc = GameData.C_WHITE
	else:
		fill = [28, 26, 46]; edge = [110, 104, 140]; tc = GameData.C_WHITE
	rrect(ci, r, col(fill), 12)
	rrect(ci, r, col(edge), 12, 2)
	var ts := text_size(label, size)
	text(ci, label, r.get_center() - ts / 2.0, size, col(tc))
	return r


static func button_row(count: int, y: float, w: float = -1, h: float = -1, gap: float = 18) -> Array:
	## Rects for a centred row of buttons.
	if h < 0:
		h = 64 if big_ui else 52
	if w < 0:
		w = 230 if big_ui else 200
	var total := count * w + (count - 1) * gap
	var x0 := GameData.WIN_W / 2.0 - total / 2.0
	var out := []
	for i in count:
		out.append(Rect2(x0 + i * (w + gap), y, w, h))
	return out


static func dim(ci: CanvasItem, alpha: float = 185) -> void:
	ci.draw_rect(Rect2(0, 0, GameData.WIN_W, GameData.WIN_H), Color(0, 0, 0, alpha / 255.0))


static func grid_line(c: Array) -> Array:
	return [int(c[0] * 0.8), int(c[1] * 0.8), int(c[2] * 0.8)]


static func draw_house(ci: CanvasItem, oy: float) -> void:
	var T := GameData.TILE
	for r in GameData.ROWS:
		for c in GameData.COLS:
			var x := c * T
			var y := r * T + oy
			if GameData.LEVEL[r][c] == 1:
				ci.draw_rect(Rect2(x + 2, y + 2, T, T), col(GameData.C_WALL_S))
				ci.draw_rect(Rect2(x, y, T, T), col(GameData.C_WALL))
				ci.draw_rect(Rect2(x, y, T, 5), col(GameData.C_WALL_T))
				ci.draw_rect(Rect2(x, y, 5, T), col(GameData.C_WALL_T))
			else:
				var shades := GameData.floor_shade(c, r)
				var fc: Array = shades[0] if (c + r) % 2 == 0 else shades[1]
				ci.draw_rect(Rect2(x, y, T, T), col(fc))
				ci.draw_rect(Rect2(x, y, T, 1), col(grid_line(fc)))
				ci.draw_rect(Rect2(x, y, 1, T), col(grid_line(fc)))
	var f := func(cx, cy, w, h, c, rad): rrect(ci, Rect2(cx, cy + oy, w, h), col(c), rad)
	# kitchen
	f.call(16 * T + 4, 1 * T + 8, 6 * T - 8, 16, [76, 58, 34], 3)
	f.call(17 * T + 4, 2 * T + 2, 5 * T - 8, 12, [98, 84, 60], 3)
	f.call(22 * T + 8, 1 * T + 6, T - 16, 2 * T - 12, [160, 168, 176], 4)
	f.call(22 * T + 12, 1 * T + 10, T - 24, 12, [210, 210, 220], 3)
	f.call(22 * T + 17, 1 * T + 25, 14, 18, [60, 60, 70], 2)
	# living room
	f.call(10 * T + 10, 5 * T + 10, 4 * T - 20, 2 * T - 20, [62, 74, 88], 10)
	f.call(11 * T + 6, 6 * T + 6, 3 * T - 12, T - 18, [86, 96, 108], 8)
	f.call(12 * T + 14, 6 * T + 10, T - 28, 16, [92, 72, 48], 4)
	f.call(12 * T + 2, 4 * T + 12, 3 * T - 4, 14, [138, 118, 84], 3)
	f.call(12 * T + 10, 4 * T + 8, T - 20, 10, [112, 92, 68], 3)
	# bedroom / office
	f.call(2 * T + 6, 11 * T + 8, 4 * T - 12, 2 * T - 16, [132, 96, 74], 8)
	f.call(2 * T + 12, 11 * T + 12, 3 * T - 24, 12, [220, 212, 206], 3)
	f.call(5 * T + 10, 13 * T + 8, T + 4, T - 10, [180, 170, 160], 4)
	f.call(5 * T + 20, 13 * T + 16, 18, 18, [96, 72, 52], 2)
	f.call(6 * T + 8, 14 * T + 14, 18, 18, [72, 78, 92], 3)
	# dining / hall
	ellipse(ci, Rect2(10 * T + 16, 10 * T + 10 + oy, 3 * T - 32, 2 * T - 20), col([96, 82, 60]), 24)
	f.call(13 * T + 12, 11 * T + 14, T - 24, T - 28, [126, 110, 84], 5)
	f.call(14 * T + 8, 12 * T + 4, T - 16, 12, [70, 64, 82], 3)


static func draw_yard(ci: CanvasItem, oy: float) -> void:
	var T := GameData.TILE
	for r in GameData.ROWS:
		for c in GameData.COLS:
			var x := c * T
			var y := r * T + oy
			var grass: Array = [34, 52, 36] if (c + r) % 2 == 0 else [28, 46, 32]
			ci.draw_rect(Rect2(x, y, T, T), col(grass))
			ci.draw_rect(Rect2(x, y, T, 1), col(grid_line(grass)))
			ci.draw_rect(Rect2(x, y, 1, T), col(grid_line(grass)))
	var f := func(cx, cy, w, h, c, rad): rrect(ci, Rect2(cx, cy + oy, w, h), col(c), rad)
	f.call(4 * T, 2 * T, 18 * T, 8 * T, [64, 54, 46], 18)
	f.call(6 * T, 4 * T, 14 * T, 5 * T, [92, 78, 64], 12)
	f.call(11 * T, 7 * T, 4 * T, 3 * T, [42, 38, 44], 8)
	f.call(12 * T + 10, 7 * T + 8, T - 20, T + 18, [170, 140, 82], 5)
	rrect(ci, Rect2(12 * T + 16, 7 * T + 14 + oy, T - 32, T + 6), col([240, 220, 160]), 4, 2)
	f.call(12 * T + 18, 8 * T + 18, T - 36, 10, [130, 110, 72], 3)
	ci.draw_circle(Vector2(13 * T + T / 2 + 6, 8 * T + T / 2 + 6 + oy), 3, col([235, 200, 100]))
	f.call(6 * T + 10, 3 * T + 10, 3 * T, 2 * T - 18, [86, 84, 104], 8)
	f.call(16 * T + 6, 3 * T + 10, 3 * T, 2 * T - 18, [86, 84, 104], 8)
	for rr in range(12, 18):
		for cc in range(10, 16):
			ci.draw_rect(Rect2(cc * T, rr * T + oy, T, T), col([88, 84, 70]))
			ci.draw_rect(Rect2(cc * T, rr * T + oy, T, 1), col([74, 70, 58]))


static func draw_menu_bg(ci: CanvasItem) -> void:
	var T := GameData.TILE
	ci.draw_rect(Rect2(0, 0, GameData.WIN_W, GameData.WIN_H), col(GameData.C_BG))
	for r in GameData.ROWS:
		for c in GameData.COLS:
			var shades := GameData.floor_shade(c, r)
			ci.draw_rect(Rect2(c * T, r * T, T, T), col(shades[0] if (c + r) % 2 == 0 else shades[1]))
	dim(ci, 185)
