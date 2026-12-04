extends Node2D
## Capture cutscene (solo): run in, throw the rope, drag to the cage, lock it.
## Same timeline as the PC version (220 frames at 60 fps). Tap / any key skips.

signal finished_playing

const DURATION := 220.0

var player_char := {}
var member := {}
var frame := 0.0
var waiting := false
var _done := false


func setup(p_char: Dictionary, p_member: Dictionary) -> Node2D:
	player_char = p_char
	member = p_member
	return self


func _end() -> void:
	if not _done:
		_done = true
		finished_playing.emit()


func _input(event: InputEvent) -> void:
	var pressed: bool = (event is InputEventKey and event.pressed and not event.echo) \
		or (event is InputEventMouseButton and event.pressed) or (event is InputEventScreenTouch and event.pressed)
	if pressed:
		get_viewport().set_input_as_handled()
		_end()


func _process(delta: float) -> void:
	if not waiting:
		frame += delta * 60.0
		if frame >= DURATION:
			frame = DURATION
			waiting = true
	queue_redraw()


func _draw() -> void:
	var W := GameData.WIN_W
	var cx := W / 2.0
	var cy := GameData.WIN_H / 2.0 + 30
	draw_rect(Rect2(0, 0, W, GameData.WIN_H), Gfx.col([5, 4, 8]))
	Gfx.rrect(self, Rect2(cx - 260, cy - 160, 520, 230), Gfx.col([15, 12, 22]), 18)
	Gfx.rrect(self, Rect2(cx - 260, cy - 160, 520, 230), Gfx.col([30, 25, 45]), 18, 2)
	var p_start := cx - 180
	var p_end := cx - 60
	var m_x := cx + 60
	var cage_x := cx + 200
	var is_f: bool = player_char.get("gender") == "f"
	var m_col: Array = member["col"]
	var m_dark := GameData.darker(m_col)
	var m_look := {"body": m_col, "hair": m_dark, "shirt": m_dark, "pants": [40, 40, 60]}
	var m_f: bool = member.get("is_f", false)
	var rope := Gfx.col(GameData.C_ROPE)
	var f := frame
	if f < 40:
		var pf := f / 40.0
		var px := lerpf(p_start, p_end, pf)
		Gfx.person(self, px, cy, player_char, 20, 0, 1, sin(f * 0.4) * 0.8, sin(f * 0.4 + PI) * 0.8, is_f)
		Gfx.person(self, m_x, cy, m_look, 18, int(sin(f * 0.3)), -1, 0, 0, m_f)
		draw_arc(Vector2(px + 18, cy - 10), 6, 0, TAU, 16, rope, 2)
		draw_arc(Vector2(px + 18, cy - 10), 4, 0, TAU, 16, rope, 2)
	elif f < 80:
		var pf := (f - 40) / 40.0
		var rx := lerpf(p_end + 20, m_x, pf)
		var ry := cy - sin(pf * PI) * 60
		Gfx.person(self, p_end, cy, player_char, 20, 0, 1, 0, PI * 0.5, is_f)
		var sh := int(sin(f * 1.2) * 3) if pf > 0.7 else 0
		Gfx.person(self, m_x + sh, cy, m_look, 18, 0, -1, 0, 0, m_f)
		draw_line(Vector2(p_end + 18, cy - 10), Vector2(rx, ry), rope, 2)
		draw_circle(Vector2(rx, ry), 5, rope)
		if pf > 0.8:
			Gfx.text_center(self, "!", m_x, cy - 70, Gfx.S_BIG, Gfx.col(GameData.C_RED, (pf - 0.8) / 0.2 * 255))
	elif f < 130:
		var pf := (f - 80) / 50.0
		var dx := lerpf(m_x, cage_x - 40, pf)
		var dy := cy + sin(pf * PI) * 10
		var pxx := lerpf(p_end, cage_x - 80, pf)
		Gfx.person(self, pxx, cy, player_char, 20, 0, 1, sin(f * 0.35) * 0.6, 0, is_f)
		Gfx.person(self, dx + int(sin(f * 2) * 4), dy, m_look, 16, 0, -1, 0, 0, m_f)
		draw_line(Vector2(pxx + 18, cy - 5), Vector2(dx, dy - 5), rope, 2)
		Gfx.cage(self, cage_x + 20, cy, 50, 44)
	elif f < 180:
		var pf := (f - 130) / 50.0
		var tx := lerpf(cage_x - 40, cage_x + 10, pf)
		var ty := cy - sin(pf * PI) * 50
		Gfx.person(self, cage_x - 80, cy, player_char, 20, 0, 1, 0, sin(f * 0.2) * 1.2 if pf > 0.5 else 0.5, is_f)
		Gfx.person(self, tx, ty, m_look, maxi(8, int(16 * (1 - pf * 0.5))), 0, -1, 0, 0, m_f)
		Gfx.cage(self, cage_x + 20, cy, 50, 44)
		if pf > 0.8:
			for s in 6:
				var a := s * (PI / 3) + f * 0.2
				draw_circle(Vector2(tx + cos(a) * 20 * pf, ty + sin(a) * 20 * pf), 3, Gfx.col(GameData.C_YELLOW))
	else:
		var pf := (f - 180) / 40.0
		Gfx.person(self, cage_x - 80, cy, player_char, 20, 0, 1, 0, 0.4, is_f)
		Gfx.cage(self, cage_x + 20, cy, 50, 44)
		Gfx.person(self, cage_x + 20, cy + 8, m_look, 8, 0, -1, 0, 0, m_f)
		var a2 := minf(1.0, pf * 2) * 255
		Gfx.text_center(self, "%s has been trapped!" % member["name"], cx, cy + 110, Gfx.S_POP, Gfx.col(GameData.C_YELLOW, a2))
		Gfx.text_center(self, "(Tap or press any key to continue)", cx, cy + 140, Gfx.S_SMALL, Gfx.col([140, 140, 160], a2))
	draw_rect(Rect2(0, 0, W, 36), Gfx.col(GameData.C_HUD_BG))
	var skip := "tap to skip" if Gfx.big_ui else "skip: any key"
	Gfx.text(self, "CAUGHT!  %s  -  %s" % [member["name"], skip], Vector2(10, 10), Gfx.S_MED, Gfx.col([140, 140, 160]))
