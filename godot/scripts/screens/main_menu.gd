class_name MainMenuScreen
extends Screen
## Returns "continue", "solo", "host", "join", "profile", "settings" or "quit".

var player_name := ""
var ch := {}
var message := ""
var rows := []
var actions := []
var selected := 0
var tick := 0.0


func setup(p_name: String, p_char: Dictionary, p_message: String) -> MainMenuScreen:
	player_name = p_name
	ch = p_char
	message = p_message
	var reached := Save.get_int("solo_house")
	rows = []
	actions = []
	if reached >= 2:
		rows.append(["0", "CONTINUE  -  HOUSE %d" % reached, "Back to where your solo run got to"])
		actions.append("continue")
	rows.append_array([
		["1", "PLAY SOLO", "Start a new run from House 1" if reached >= 2 else "Trap the family on your own"],
		["2", "HOST ONLINE GAME", "Get a room code to send to a friend"],
		["3", "JOIN ONLINE GAME", "Enter the room code your friend sent you"],
		["C", "CHANGE NAME / CHARACTER", "Currently %s as %s" % [player_name, ch["label"]]],
		["4", "SETTINGS", _settings_summary()],
		["ESC", "QUIT", "See you next time"],
	])
	actions.append_array(["solo", "host", "join", "profile", "settings", "quit"])
	return self


func _settings_summary() -> String:
	## The same items as SettingsScreen shows.
	var parts := ["Sound"]
	if OS.has_feature("mobile") or Gfx.big_ui:
		parts.append("vibration")
	parts.append_array(["cutscenes", "FPS counter"])
	if not OS.has_feature("mobile"):
		parts.append("fullscreen")
	return ", ".join(parts)


func _row(i: int) -> Rect2:
	return Rect2(GameData.WIN_W / 2.0 - 300, 330 + i * 78, 600, 66)


var _quit_armed_at := -10000


func back() -> void:
	## Android Back / ESC: quit only when pressed twice, so backing out of other
	## screens with a few quick presses doesn't close the game.
	var now := Time.get_ticks_msec()
	if now - _quit_armed_at < 2000:
		finish("quit")
		return
	_quit_armed_at = now
	message = "Press %s again to quit." % ("Back" if Gfx.big_ui else "ESC")
	queue_redraw()


func _unhandled_input(event: InputEvent) -> void:
	var choice := -1
	match key_pressed(event):
		KEY_0, KEY_KP_0: choice = actions.find("continue")
		KEY_1, KEY_KP_1: choice = actions.find("solo")
		KEY_2, KEY_KP_2, KEY_H: choice = actions.find("host")
		KEY_3, KEY_KP_3, KEY_J: choice = actions.find("join")
		KEY_C: choice = actions.find("profile")
		KEY_4, KEY_KP_4: choice = actions.find("settings")
		KEY_ESCAPE:
			back()
			return
		KEY_DOWN, KEY_S: selected = (selected + 1) % rows.size()
		KEY_UP, KEY_W: selected = (selected - 1 + rows.size()) % rows.size()
		KEY_ENTER, KEY_KP_ENTER, KEY_SPACE: choice = selected
	if event is InputEventMouseMotion:
		for i in rows.size():
			if _row(i).has_point(pos_of(event)):
				selected = i
	for i in rows.size():
		if clicked(event, _row(i)):
			choice = i
	if choice >= 0:
		finish(actions[choice])


func _process(delta: float) -> void:
	tick += delta * 60.0
	if _quit_armed_at > 0 and Time.get_ticks_msec() - _quit_armed_at > 2000 and message.begins_with("Press "):
		message = ""   # the "press again to quit" moment has passed
	queue_redraw()


func _draw() -> void:
	var cx := GameData.WIN_W / 2.0
	Gfx.text_center(self, "Trap LEGO FAN 1's Family", cx, 90 + int(sin(tick * 0.05) * 4), Gfx.S_BIG, Gfx.col(GameData.C_YELLOW))
	Gfx.person(self, cx, 205, ch, 20, int(sin(tick * 0.08) * 2), 1, sin(tick * 0.1) * 0.4, sin(tick * 0.1 + PI) * 0.4, ch["gender"] == "f")
	Gfx.text_center(self, "Playing as %s" % player_name, cx, 262, Gfx.S_HUD, Color.WHITE)
	var stats := "Coins %d   |   Best house %d   |   Runs %d" % [Save.get_int("currency"), Save.get_int("best_house"), Save.get_int("runs_played")]
	Gfx.text_center(self, stats, cx, 290, Gfx.S_SMALL, Gfx.col([150, 170, 200]))
	for i in rows.size():
		var r := _row(i)
		var sel := i == selected
		Gfx.rrect(self, r, Gfx.col([34, 30, 56] if sel else [18, 16, 30]), 12)
		Gfx.rrect(self, r, Gfx.col(GameData.C_YELLOW if sel else [70, 64, 96]), 12, 2)
		Gfx.text(self, "[%s]  %s" % [rows[i][0], rows[i][1]], r.position + Vector2(20, 10), Gfx.S_HUD, Gfx.col(GameData.C_YELLOW if sel else GameData.C_WHITE))
		Gfx.text(self, rows[i][2], r.position + Vector2(20, 38), Gfx.S_SMALL, Gfx.col([150, 150, 175]))
	if message != "":
		Gfx.text_center(self, message, cx, GameData.WIN_H - 90, Gfx.S_SMALL, Gfx.col([255, 140, 120]))
	var hint := "Tap an option" if Gfx.big_ui else "Arrows/mouse + ENTER, or press the key in brackets"
	Gfx.text_center(self, "v%s   %s" % [GameData.APP_VERSION, hint], cx, GameData.WIN_H - 40, Gfx.S_SMALL, Gfx.col([100, 100, 130]))
