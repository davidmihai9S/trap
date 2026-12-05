extends Node
## Entry point: window setup and the flow between screens
## (name -> character -> main menu -> solo / host / join -> game).

var board: Node2D           # the 1248 x 1024 game picture, centred in the window
var menu_bg: Node2D
var touch: TouchControls
var screen: Screen
var dev_skip_hunt := false


func _ready() -> void:
	randomize()
	var mobile := OS.has_feature("mobile") or OS.get_environment("TRAP_TOUCH") == "1"
	Gfx.setup(mobile)
	if not OS.has_feature("mobile") and not "--test" in " ".join(OS.get_cmdline_user_args()):
		_size_desktop_window()
		if Save.data.get("fullscreen", false):
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)
	Engine.max_fps = 0       # as fast as the display refreshes (vsync)
	board = Node2D.new()
	add_child(board)
	menu_bg = preload("res://scripts/menu_bg.gd").new()
	board.add_child(menu_bg)
	var layer := CanvasLayer.new()
	layer.layer = 10
	add_child(layer)
	touch = TouchControls.new()
	touch.enabled = mobile
	layer.add_child(touch)
	get_viewport().size_changed.connect(_layout)
	_layout()
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--test=") and ResourceLoader.exists("res://tests/driver.gd"):
			add_child(load("res://tests/driver.gd").new())   # automated tests only
	_run.call_deferred()


func _size_desktop_window() -> void:
	var usable := DisplayServer.screen_get_usable_rect()
	var k := minf(1.0, minf((usable.size.x - 60.0) / GameData.WIN_W, (usable.size.y - 90.0) / GameData.WIN_H))
	var size := Vector2i(int(GameData.WIN_W * k), int(GameData.WIN_H * k))
	DisplayServer.window_set_size(size)
	DisplayServer.window_set_position(usable.position + (usable.size - size) / 2)
	DisplayServer.window_set_title("Trap LEGO FAN 1's Family v" + GameData.APP_VERSION)


func set_fullscreen(on: bool) -> void:
	## PC: F11 / Alt+Enter or the switch in SETTINGS. Remembered for next time.
	Save.data["fullscreen"] = on
	Save.write()
	if on:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)
	else:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
		_size_desktop_window()


func _input(event: InputEvent) -> void:
	if OS.has_feature("mobile") or not (event is InputEventKey) or not event.pressed or event.echo:
		return
	if event.keycode == KEY_F11 or (event.keycode in [KEY_ENTER, KEY_KP_ENTER] and event.alt_pressed):
		set_fullscreen(DisplayServer.window_get_mode() != DisplayServer.WINDOW_MODE_FULLSCREEN)
		get_viewport().set_input_as_handled()


func _layout() -> void:
	var vs := get_viewport().get_visible_rect().size
	board.position = ((vs - Vector2(GameData.WIN_W, GameData.WIN_H)) / 2.0).floor()
	touch.hud_bottom = board.position.y + GameData.HUD_H


func _notification(what: int) -> void:
	if screen == null:
		return
	if what == NOTIFICATION_WM_GO_BACK_REQUEST:
		screen.back()
	elif what in [NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_APPLICATION_FOCUS_OUT, NOTIFICATION_WM_CLOSE_REQUEST]:
		screen.app_paused()
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		_close_sessions()


func _close_sessions() -> void:
	## Quitting: tell the friend we left (otherwise they wait for us to come back).
	for c in get_children():
		if c is NetSession:
			c.close()


func show_screen(s: Screen) -> Screen:
	if screen != null and is_instance_valid(screen):
		screen.queue_free()
	screen = s
	s.main = self
	board.add_child(s)
	menu_bg.visible = s.uses_menu_bg
	return s


func quit() -> void:
	if screen != null:
		screen.app_paused()
	_close_sessions()
	get_tree().quit()


func _run() -> void:
	var player_name := str(Save.data.get("player_name", "")).strip_edges().substr(0, 20)
	var ch := GameData.find_char(Save.data.get("last_character"))
	if player_name.length() < 2 or ch.is_empty():
		# first start: name, then character; BACK on the character screen returns
		# to the name (Back on the name screen closes the app)
		while true:
			player_name = await show_screen(NameEntryScreen.new().setup(player_name, false)).done
			var picked = await show_screen(CharSelectScreen.new().setup(player_name, ch.get("label", ""), true)).done
			if picked != null:
				ch = picked
				break
	Save.data["player_name"] = player_name
	Save.data["last_character"] = ch["label"]
	Save.write()
	var message := ""
	while true:
		var choice = await show_screen(MainMenuScreen.new().setup(player_name, ch, message)).done
		message = ""
		if choice == "quit":
			quit()
			return
		if choice == "settings":
			await show_screen(SettingsScreen.new()).done
			continue
		if choice == "profile":
			var new_name = await show_screen(NameEntryScreen.new().setup(player_name, true)).done
			if new_name == null:
				continue
			var new_ch = await show_screen(CharSelectScreen.new().setup(new_name, ch["label"], true)).done
			if new_ch == null:
				continue
			player_name = new_name
			ch = new_ch
			Save.data["player_name"] = player_name
			Save.data["last_character"] = ch["label"]
			Save.write()
			continue
		var session: NetSession = null
		var start_house := 1
		if choice == "continue":
			start_house = maxi(1, Save.get_int("solo_house"))
		elif choice == "host":
			var r = await show_screen(HostScreen.new().setup(player_name, ch)).done
			session = r[0]
			message = r[1]
			if session == null:
				continue
		elif choice == "join":
			var r = await show_screen(JoinScreen.new().setup(player_name, ch)).done
			session = r[0]
			message = r[1]
			if session == null:
				continue
		await show_screen(GameScreen.new().setup(player_name, ch, session, dev_skip_hunt, start_house)).done
		dev_skip_hunt = false
		if session != null and is_instance_valid(session):
			session.close()
