class_name HostScreen
extends Screen
## Creates a room and waits for a friend. Returns [session, ""] to play or [null, message].

var player_name := ""
var ch := {}
var session: NetSession
var copied := false
var b_cancel: Rect2
var b_copy: Rect2
var b_start: Rect2


func setup(p_name: String, p_char: Dictionary) -> HostScreen:
	player_name = p_name
	ch = p_char
	return self


func _ready() -> void:
	session = NetSession.new().setup(player_name, ch, true)
	main.add_child(session)
	DisplayServer.clipboard_set(session.room)
	copied = true
	var r := Gfx.button_row(3, 560)
	b_cancel = r[0]; b_copy = r[1]; b_start = r[2]


func _finish(play: bool, message := "") -> void:
	if play:
		finish([session, ""])
	else:
		session.close()
		finish([null, message])


func back() -> void:
	_finish(false)


func _unhandled_input(event: InputEvent) -> void:
	var k := key_pressed(event)
	if k == KEY_ESCAPE or clicked(event, b_cancel):
		_finish(false)
	elif (k in [KEY_ENTER, KEY_KP_ENTER] or clicked(event, b_start)) and session.error == "":
		_finish(true)     # start now; the friend can join mid-game
	elif clicked(event, b_copy) or (k == KEY_C and event.ctrl_pressed):
		DisplayServer.clipboard_set(session.room)
		copied = true


func _process(_delta: float) -> void:
	if session.error != "":
		_finish(false, session.error)
		set_process(false)
		return
	if session.connected():
		_finish(true)
		set_process(false)
		return
	queue_redraw()


func _draw() -> void:
	var lines := [
		["Send this code to your friend. They choose JOIN ONLINE GAME and type it in.", [190, 190, 215]],
		["Copied to your clipboard." if copied else "Tap COPY CODE (or CTRL+C) to copy it.", [130, 200, 150] if copied else [150, 150, 175]],
		["START NOW: play right away, your friend can still join while you play.", [150, 150, 175]],
	]
	OnlineScreens.waiting(self, "YOUR ROOM CODE", session.room, lines, session.status, false)
	Gfx.button(self, b_cancel, "CANCEL")
	Gfx.button(self, b_copy, "COPY CODE")
	Gfx.button(self, b_start, "START NOW", true)
