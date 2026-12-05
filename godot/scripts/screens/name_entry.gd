class_name NameEntryScreen
extends Screen
## "Enter your name". Returns the name, or null when backing out.

var allow_back := false
var initial := ""
var edit: LineEdit
var error_msg := ""
var box: Rect2
var btns := {}


func setup(p_initial: String, p_allow_back: bool) -> NameEntryScreen:
	initial = p_initial.substr(0, 20)
	allow_back = p_allow_back
	return self


func _top() -> float:
	return 40.0 if Gfx.big_ui else GameData.WIN_H / 2.0 - 180   # phone keyboard covers the bottom


func _ready() -> void:
	var w := 460 if Gfx.big_ui else 380
	var h := 64 if Gfx.big_ui else 52
	box = Rect2(GameData.WIN_W / 2.0 - w / 2.0, _top() + 120, w, h)
	var labels := ["BACK", "OK"] if allow_back else ["OK"]
	var rects := Gfx.button_row(labels.size(), box.end.y + 52)
	for i in labels.size():
		btns[labels[i]] = rects[i]
	edit = make_line_edit(box, Gfx.S_INPUT, 20)
	edit.text = initial
	edit.placeholder_text = "Your name"
	edit.text_submitted.connect(func(_t): _submit())
	edit.text_changed.connect(func(_t): error_msg = ""; queue_redraw())
	add_child(edit)
	edit.grab_focus()
	edit.caret_column = edit.text.length()


func _submit() -> void:
	var raw := edit.text.strip_edges()
	if raw.to_upper().ends_with(GameData.DEV_SKIP_HUNT_SUFFIX):
		main.dev_skip_hunt = true
		raw = raw.substr(0, raw.length() - GameData.DEV_SKIP_HUNT_SUFFIX.length()).strip_edges()
		if raw == "":
			raw = "Tester"
	if raw.length() < 2:
		error_msg = "Name must be at least 2 characters!"
		queue_redraw()
		return
	DisplayServer.virtual_keyboard_hide()
	finish(raw)


var _quit_armed_at := -10000


func back() -> void:
	if allow_back:
		DisplayServer.virtual_keyboard_hide()
		finish(null)
		return
	# first start: Back closes the game, but only when pressed twice
	var now := Time.get_ticks_msec()
	if now - _quit_armed_at < 2000:
		main.quit()
		return
	_quit_armed_at = now
	error_msg = "Press %s again to quit." % ("Back" if Gfx.big_ui else "ESC")
	queue_redraw()


func _input(event: InputEvent) -> void:
	if key_pressed(event) == KEY_ESCAPE:
		get_viewport().set_input_as_handled()
		back()


func _unhandled_input(event: InputEvent) -> void:
	if clicked(event, btns.get("OK", Rect2())):
		_submit()
	elif allow_back and clicked(event, btns.get("BACK", Rect2())):
		back()


func _draw() -> void:
	var cx := GameData.WIN_W / 2.0
	Gfx.text_center(self, "Trap LEGO FAN 1's Family", cx, _top(), Gfx.S_BIG, Gfx.col(GameData.C_YELLOW))
	Gfx.text_center(self, "Enter your name:", cx, _top() + 70, Gfx.S_HUD, Gfx.col([180, 180, 210]))
	var hint := "Tap the box to type" if Gfx.big_ui else ("ENTER continue   ESC back" if allow_back else "Press ENTER to continue")
	Gfx.text_center(self, hint, cx, box.end.y + 10, Gfx.S_SMALL, Gfx.col([120, 120, 150]))
	if error_msg != "":
		Gfx.text_center(self, error_msg, cx, box.end.y + 30, Gfx.S_SMALL, Gfx.col([255, 80, 80]))
	for label in btns:
		Gfx.button(self, btns[label], label, label == "OK")
