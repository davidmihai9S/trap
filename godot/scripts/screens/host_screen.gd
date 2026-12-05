class_name HostScreen
extends Screen
## Creates a room and waits for a friend. Returns [session, ""] to play or [null, message].
## The room gets a random code; OWN CODE lets the host type one instead (remembered for
## next time). Leaving the app to send the code is fine: the session reconnects.

var player_name := ""
var ch := {}
var session: NetSession
var copied := false
var typing := false          # the "type your own code" box is open
var edit: LineEdit = null
var code_error := ""
var b_cancel: Rect2
var b_own: Rect2
var b_copy: Rect2
var b_start: Rect2
var box: Rect2               # code entry box
var b_back: Rect2
var b_use: Rect2


func setup(p_name: String, p_char: Dictionary) -> HostScreen:
	player_name = p_name
	ch = p_char
	return self


func _top() -> float:
	return 40.0 if Gfx.big_ui else 150.0   # phone keyboard covers the bottom


func _ready() -> void:
	var r := Gfx.button_row(4, 560)
	b_cancel = r[0]; b_own = r[1]; b_copy = r[2]; b_start = r[3]
	var w := 640.0
	box = Rect2(GameData.WIN_W / 2.0 - w / 2, _top() + 110, w, Gfx.fs(Gfx.S_HUGE) + 26)
	var r2 := Gfx.button_row(2, box.end.y + 70)
	b_back = r2[0]; b_use = r2[1]
	_open_room("")


func _open_room(code: String) -> void:
	if session != null:
		session.close()
	session = NetSession.new().setup(player_name, ch, true, code)
	main.add_child(session)
	DisplayServer.clipboard_set(session.room)
	copied = true


func _finish(play: bool, message := "") -> void:
	_close_entry()
	if play:
		finish([session, ""])
	else:
		session.close()
		finish([null, message])


func back() -> void:
	if typing:
		_close_entry()
	else:
		_finish(false)


# ── typing your own code ─────────────────────────────────────────────────────
func _open_entry(message := "") -> void:
	typing = true
	code_error = message
	edit = make_line_edit(box, Gfx.S_HUGE, NetSession.CODE_MAX)
	edit.alignment = HORIZONTAL_ALIGNMENT_CENTER
	edit.placeholder_text = "CODE"
	edit.text = NetSession.normalize_room_code(str(Save.data.get("room_code", "")))
	edit.text_changed.connect(_on_text)
	edit.text_submitted.connect(func(_t): _use_code())
	add_child(edit)
	edit.grab_focus()
	edit.caret_column = edit.text.length()
	queue_redraw()


func _close_entry() -> void:
	if edit != null:
		DisplayServer.virtual_keyboard_hide()
		edit.queue_free()
		edit = null
	typing = false
	queue_redraw()


func _on_text(t: String) -> void:
	var norm := NetSession.normalize_room_code(t)
	if norm != t:
		edit.text = norm
		edit.caret_column = norm.length()
	code_error = ""
	queue_redraw()


func _use_code() -> void:
	var code := NetSession.normalize_room_code(edit.text)
	if not NetSession.valid_room_code(code):
		code_error = "Use %d to %d letters or numbers." % [NetSession.CODE_MIN, NetSession.CODE_MAX]
		queue_redraw()
		return
	Save.data["room_code"] = code
	Save.write()
	_close_entry()
	if code != session.room or session.error != "":
		_open_room(code)


# ── input / update ───────────────────────────────────────────────────────────
func _input(event: InputEvent) -> void:
	if typing and key_pressed(event) == KEY_ESCAPE:
		get_viewport().set_input_as_handled()
		_close_entry()


func _unhandled_input(event: InputEvent) -> void:
	if typing:
		if clicked(event, b_back):
			_close_entry()
		elif clicked(event, b_use):
			_use_code()
		return
	var k := key_pressed(event)
	if k == KEY_ESCAPE or clicked(event, b_cancel):
		_finish(false)
	elif (k in [KEY_ENTER, KEY_KP_ENTER] or clicked(event, b_start)) and session.can_start():
		_finish(true)     # start now; the friend can join mid-game
	elif clicked(event, b_own) or k == KEY_O:
		_open_entry()
	elif clicked(event, b_copy) or (k == KEY_C and event.ctrl_pressed):
		DisplayServer.clipboard_set(session.room)
		copied = true


func _process(_delta: float) -> void:
	if not is_instance_valid(session):   # closed while quitting
		return
	if session.error != "":
		if session.error_kind == "taken":
			# someone else is hosting with this code: a new random one, or ask again
			var custom := session.room == NetSession.normalize_room_code(str(Save.data.get("room_code", "")))
			var msg := session.error
			_open_room("")
			if custom and not typing:
				_open_entry(msg)
			return
		if not typing:
			_finish(false, session.error)
			set_process(false)
		return
	if session.connected():
		_finish(true)
		set_process(false)
		return
	queue_redraw()


func _draw() -> void:
	if not is_instance_valid(session):
		return
	var cx := GameData.WIN_W / 2.0
	if typing:
		Gfx.text_center(self, "TYPE YOUR OWN CODE", cx, _top(), Gfx.S_BIG, Gfx.col(GameData.C_YELLOW))
		Gfx.text_center(self, "Your friend types the same code in JOIN ONLINE GAME.", cx, _top() + 62, Gfx.S_HUD, Color.WHITE)
		Gfx.text_center(self, "%d to %d letters or numbers, like DAVID7. The game remembers it." % [NetSession.CODE_MIN, NetSession.CODE_MAX],
			cx, box.end.y + 12, Gfx.S_SMALL, Gfx.col([150, 150, 175]))
		if code_error != "":
			Gfx.text_center(self, code_error, cx, box.end.y + 36, Gfx.S_SMALL, Gfx.col(GameData.C_RED))
		Gfx.button(self, b_back, "BACK")
		Gfx.button(self, b_use, "USE CODE", true)
		return
	var lines := [
		["Send this code to your friend. They choose JOIN ONLINE GAME and type it in.", [190, 190, 215]],
		["Copied to your clipboard. You can switch apps to send it; the room stays open." if copied \
			else "Tap COPY CODE (or CTRL+C) to copy it.", [130, 200, 150] if copied else [150, 150, 175]],
		["OWN CODE: pick the code yourself.   START NOW: play now, your friend can join later.", [150, 150, 175]],
	]
	OnlineScreens.waiting(self, "YOUR ROOM CODE", session.room, lines, session.status, false)
	Gfx.button(self, b_cancel, "CANCEL")
	Gfx.button(self, b_own, "OWN CODE")
	Gfx.button(self, b_copy, "COPY CODE")
	Gfx.button(self, b_start, "START NOW", session.can_start())   # lit once the room is open
