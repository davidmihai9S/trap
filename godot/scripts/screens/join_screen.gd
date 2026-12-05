class_name JoinScreen
extends Screen
## Asks for a room code and connects. Returns [session, ""] or [null, message].

var player_name := ""
var ch := {}
var session: NetSession = null
var edit: LineEdit
var error_msg := ""
var box: Rect2
var b_back: Rect2
var b_paste: Rect2
var b_join: Rect2
var b_cancel: Rect2


func setup(p_name: String, p_char: Dictionary) -> JoinScreen:
	player_name = p_name
	ch = p_char
	return self


func _top() -> float:
	return 40.0 if Gfx.big_ui else 150.0


func _ready() -> void:
	var w := 640.0
	box = Rect2(GameData.WIN_W / 2.0 - w / 2, _top() + 110, w, Gfx.fs(Gfx.S_HUGE) + 26)
	var r := Gfx.button_row(3, box.end.y + 70)
	b_back = r[0]; b_paste = r[1]; b_join = r[2]
	b_cancel = Gfx.button_row(1, 560)[0]
	edit = make_line_edit(box, Gfx.S_HUGE, NetSession.CODE_MAX)
	edit.alignment = HORIZONTAL_ALIGNMENT_CENTER
	edit.placeholder_text = "CODE"
	edit.text_changed.connect(_on_text)
	edit.text_submitted.connect(func(_t): _join())
	add_child(edit)
	edit.text = NetSession.normalize_room_code(str(Save.data.get("last_join_code", "")))
	edit.grab_focus()
	edit.select_all()       # the last room joined: JOIN to go back in, or just type over it


func _on_text(t: String) -> void:
	var norm := NetSession.normalize_room_code(t)
	if norm != t:
		edit.text = norm
		edit.caret_column = norm.length()
	error_msg = ""
	queue_redraw()


func _join() -> void:
	var code := NetSession.normalize_room_code(edit.text)
	if not NetSession.valid_room_code(code):
		error_msg = "Room codes have %d to %d letters or numbers." % [NetSession.CODE_MIN, NetSession.CODE_MAX]
		queue_redraw()
		return
	DisplayServer.virtual_keyboard_hide()
	edit.queue_free()
	Save.data["last_join_code"] = code
	Save.write()
	session = NetSession.new().setup(player_name, ch, false, code)
	main.add_child(session)


func back() -> void:
	if session != null:
		session.close()
	DisplayServer.virtual_keyboard_hide()
	finish([null, ""])


func _input(event: InputEvent) -> void:
	if key_pressed(event) == KEY_ESCAPE:
		get_viewport().set_input_as_handled()
		back()


func _unhandled_input(event: InputEvent) -> void:
	if session == null:
		if clicked(event, b_back):
			back()
		elif clicked(event, b_join):
			_join()
		elif clicked(event, b_paste):
			edit.text = NetSession.normalize_room_code(DisplayServer.clipboard_get())
			edit.caret_column = edit.text.length()
			error_msg = ""
	elif clicked(event, b_cancel):
		back()


func _process(_delta: float) -> void:
	if session != null and not is_instance_valid(session):   # closed while quitting
		return
	if session != null:
		if session.error != "":
			var msg := session.error
			session.close()
			set_process(false)
			finish([null, msg])
			return
		if session.connected():
			set_process(false)
			finish([session, ""])
			return
	queue_redraw()


func _draw() -> void:
	var cx := GameData.WIN_W / 2.0
	if session != null and not is_instance_valid(session):
		return
	if session != null:
		var lines := [["If your friend switched apps to send the code, the game connects when they come back.", [150, 150, 175]]]
		OnlineScreens.waiting(self, "JOINING ROOM", session.room, lines, session.status, false)
		Gfx.button(self, b_cancel, "CANCEL")
		return
	Gfx.text_center(self, "JOIN ONLINE GAME", cx, _top(), Gfx.S_BIG, Gfx.col(GameData.C_YELLOW))
	Gfx.text_center(self, "Type the room code your friend sent you:", cx, _top() + 62, Gfx.S_HUD, Color.WHITE)
	var hint := "Tap the box to type" if Gfx.big_ui else "CTRL+V paste    ENTER join    ESC back"
	Gfx.text_center(self, hint, cx, box.end.y + 12, Gfx.S_SMALL, Gfx.col([150, 150, 175]))
	if error_msg != "":
		Gfx.text_center(self, error_msg, cx, box.end.y + 36, Gfx.S_SMALL, Gfx.col(GameData.C_RED))
	Gfx.button(self, b_back, "BACK")
	Gfx.button(self, b_paste, "PASTE")
	Gfx.button(self, b_join, "JOIN", true)
