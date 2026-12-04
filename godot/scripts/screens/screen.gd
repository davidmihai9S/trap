class_name Screen
extends Node2D
## Base for full-screen states (menus, game). Drawn in game coordinates
## (1248 x 1024); main.gd centres them in the window.

signal done(result)

var main: Node                 # main.gd
var uses_menu_bg := true
var finished := false


func finish(result) -> void:
	## Leave this screen with a result (only the first call counts).
	if finished:
		return
	finished = true
	set_process(false)
	set_process_input(false)
	set_process_unhandled_input(false)
	done.emit(result)


func back() -> void:
	## Android Back button / desktop window close request.
	pass


func app_paused() -> void:
	## The app went to the background (phones) or the window is closing.
	pass


func pos_of(event: InputEvent) -> Vector2:
	return make_input_local(event).position


func clicked(event: InputEvent, r: Rect2) -> bool:
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		return r.has_point(pos_of(event))
	return false


func key_pressed(event: InputEvent) -> int:
	## Keycode of a fresh key press, or KEY_NONE.
	if event is InputEventKey and event.pressed and not event.echo:
		return event.keycode
	return KEY_NONE


func make_line_edit(r: Rect2, font_size: int, max_len: int) -> LineEdit:
	var e := LineEdit.new()
	e.position = r.position
	e.size = r.size
	e.max_length = max_len
	e.add_theme_font_override("font", Gfx.font_b)
	e.add_theme_font_size_override("font_size", Gfx.fs(font_size))
	e.add_theme_color_override("font_color", Color.WHITE)
	e.add_theme_color_override("caret_color", Gfx.col(GameData.C_YELLOW))
	var sb := StyleBoxFlat.new()
	sb.bg_color = Gfx.col([22, 20, 40])
	sb.border_color = Gfx.col(GameData.C_YELLOW)
	sb.set_border_width_all(2)
	sb.set_corner_radius_all(10)
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	for st in ["normal", "focus", "read_only"]:
		e.add_theme_stylebox_override(st, sb)
	e.context_menu_enabled = true
	e.virtual_keyboard_enabled = true
	return e
