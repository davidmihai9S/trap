extends Node
## Automated play-through used for testing (not part of the exported game).
## Run:  godot --path godot -- --test=MODE   with TEST_OUT=<folder for screenshots>
## Modes: full (menus + solo bot to house 3), touch (phone controls), host, guest,
## host2 (hosts with TEST_CODE while another host has it: must be refused),
## monkey (random input on every screen for TEST_MAX_SECONDS; look for SCRIPT ERROR),
## unit (online sync and session rules, driven directly with crafted messages).

var mode := ""
var main: Node
var out_dir := ""
var t0 := 0.0
var shots := {}
var frames := {}
var last_stage := ""
var stop_house := 3
var max_seconds := 240.0
var result := "running"
const SETTING_KEYS := ["sound", "vibration", "show_fps", "skip_cutscenes", "fullscreen"]
var saved_settings := {}


func _ready() -> void:
	main = get_parent()
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--test="):
			mode = a.substr(7)
	out_dir = OS.get_environment("TEST_OUT")
	if out_dir == "":
		out_dir = OS.get_user_data_dir().path_join("test")
	DirAccess.make_dir_recursive_absolute(out_dir)
	stop_house = int(OS.get_environment("STOP_HOUSE")) if OS.get_environment("STOP_HOUSE") != "" else 3
	if OS.get_environment("TEST_MAX_SECONDS") != "":
		max_seconds = float(OS.get_environment("TEST_MAX_SECONDS"))
	t0 = Time.get_ticks_msec() / 1000.0
	# fresh profile so the name/character screens show
	Save.data["player_name"] = "" if mode in ["full", "monkey"] else ("HostBot" if mode in ["host", "host2", "mhost"] else ("GuestBot" if mode == "guest" else "Phone"))
	Save.data["last_character"] = null if mode == "full" else ("Woman 2" if mode == "guest" else "Guy 1")
	for k in SETTING_KEYS:   # tests must not leave the player's settings changed
		saved_settings[k] = Save.data.get(k)
	Save.data["room_code"] = ""
	Save.data["solo_house"] = int(OS.get_environment("TEST_SOLO_HOUSE")) if OS.get_environment("TEST_SOLO_HOUSE") != "" else 0
	Save.data["skip_cutscenes"] = mode != "full"
	_run.call_deferred()


func tlog(msg: String) -> void:
	print("[%s %6.1fs] %s" % [mode, Time.get_ticks_msec() / 1000.0 - t0, msg])


func shot(name: String) -> void:
	if shots.has(name):
		return
	shots[name] = true
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	if img != null:
		img.save_png(out_dir.path_join(name + ".png"))


func wait_frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func wait_for(cls, seconds := 30.0) -> Screen:
	var until := Time.get_ticks_msec() / 1000.0 + seconds
	while Time.get_ticks_msec() / 1000.0 < until:
		if main.screen != null and is_instance_of(main.screen, cls) and not main.screen.finished:
			return main.screen
		await get_tree().process_frame
	return null


func to_window(board_pos: Vector2) -> Vector2:
	return get_viewport().get_final_transform() * (main.board.position + board_pos)


func key(code: int, unicode := 0) -> void:
	for pressed in [true, false]:
		var ev := InputEventKey.new()
		ev.keycode = code
		ev.physical_keycode = code
		ev.unicode = unicode
		ev.pressed = pressed
		Input.parse_input_event(ev)


func type_text(s: String) -> void:
	for ch in s:
		key(OS.find_keycode_from_string(ch.to_upper()), ch.unicode_at(0))
		await get_tree().process_frame


func click(board_pos: Vector2) -> void:
	var p := to_window(board_pos)
	for pressed in [true, false]:
		var ev := InputEventMouseButton.new()
		ev.button_index = MOUSE_BUTTON_LEFT
		ev.position = p
		ev.global_position = p
		ev.pressed = pressed
		Input.parse_input_event(ev)


func touch(index: int, screen_pos: Vector2, pressed: bool) -> void:
	var ev := InputEventScreenTouch.new()
	ev.index = index
	ev.position = get_viewport().get_final_transform() * screen_pos
	ev.pressed = pressed
	Input.parse_input_event(ev)


func drag(index: int, screen_pos: Vector2) -> void:
	var ev := InputEventScreenDrag.new()
	ev.index = index
	ev.position = get_viewport().get_final_transform() * screen_pos
	Input.parse_input_event(ev)


func finish(res: String) -> void:
	result = res
	tlog("RESULT " + res)
	main._close_sessions()   # like quitting from the menu: the friend is told we left
	for k in saved_settings:
		Save.data[k] = saved_settings[k]
	Save.write()
	await wait_frames(2)
	get_tree().quit(0 if res.begins_with("ok") else 1)


func _process(_delta: float) -> void:
	if Time.get_ticks_msec() / 1000.0 - t0 > max_seconds and result == "running":
		result = "timeout"
		var g = main.screen
		if g is GameScreen:
			tlog("TIMEOUT stage %s house %d caught %d hp %d down %s lf1 %s remote %s" % [g.stage, g.house, g.caught, g.hp, g.down, g.lf1_hp if g.lf1 != null else "-", g.remote])
		finish("timeout")


# ── scenarios ────────────────────────────────────────────────────────────────
func _run() -> void:
	match mode:
		"full": await _full()
		"touch": await _touch()
		"host": await _host()
		"host2": await _host_taken()
		"monkey": await _monkey()
		"unit": await _unit()
		"continue": await _continue()
		"perf": await _perf()
		"mhost": await _monkey_online(true)
		"mguest": await _monkey_online(false)
		"guest": await _guest()
		_: finish("unknown mode " + mode)


func _full() -> void:
	# numbers from the network are clamped to the map (3.0.0 clamped them to -5..-1)
	if GameData.num(12.5) != 12.5 or GameData.num(-50) != -5.0 or GameData.num("x", 3.0) != 3.0 or GameData.num(7, 0, 0, 5) != 5.0:
		await finish("GameData.num is broken")
		return
	var ne: NameEntryScreen = await wait_for(NameEntryScreen)
	if ne == null:
		await finish("no name screen")
		return
	await wait_frames(5)
	await type_text("Tester")
	await wait_frames(3)
	await shot("01_name")
	key(KEY_ENTER)
	var cs: CharSelectScreen = await wait_for(CharSelectScreen)
	if cs == null:
		await finish("no character screen")
		return
	await wait_frames(5)
	click(cs._card(4).get_center())   # select Woman 2
	await wait_frames(3)
	await shot("02_character")
	click(cs.btns["CONFIRM"].get_center())
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	if mm == null:
		await finish("no main menu")
		return
	tlog("menu: name=%s char=%s" % [Save.data["player_name"], Save.data["last_character"]])
	await wait_frames(5)
	await shot("03_menu")
	click(mm._row(mm.actions.find("solo")).get_center())    # PLAY SOLO
	await _play_bot()


func _play_bot() -> void:
	var g: GameScreen = await wait_for(GameScreen)
	if g == null:
		await finish("no game")
		return
	g.bot = _bot
	while result == "running":
		if g.cutscene != null:
			await wait_frames(90)
			await shot("05_cutscene")
			key(KEY_SPACE)
			await wait_frames(5)
			Save.data["skip_cutscenes"] = true
		await get_tree().process_frame
		if not is_instance_valid(g) or g.finished:
			await finish("game ended unexpectedly")
			return


var _net_seen := ""
var _popup_seen := ""


var bad_pos := ""


func _check_positions(g: GameScreen) -> void:
	## Everything synced over the network has to be on the map.
	var inside := func(x: float, y: float) -> bool:
		return x >= 0.0 and y >= 0.0 and x <= GameData.COLS and y <= GameData.ROWS
	if g.remote != null and g.remote["seen"] and not inside.call(g.remote["x"], g.remote["y"]):
		bad_pos = "remote at (%.1f, %.1f)" % [g.remote["x"], g.remote["y"]]
	for m in g.members:
		if not inside.call(m["x"], m["y"]):
			bad_pos = "%s at (%.1f, %.1f)" % [m["name"], m["x"], m["y"]]
	if g.lf1 != null and not inside.call(g.lf1["x"], g.lf1["y"]):
		bad_pos = "LF1 at (%.1f, %.1f)" % [g.lf1["x"], g.lf1["y"]]


func _bot(g: GameScreen) -> Array:
	var key_ := "h%d_%s" % [g.house, g.stage]
	if bad_pos == "":
		_check_positions(g)
		if bad_pos != "":
			tlog("BAD POSITION " + bad_pos)
	if g.online != null:
		var ns := "offline=%s lost=%s connected=%s" % [g.online.offline, g.online.lost, g.online.connected()]
		if ns != _net_seen:
			_net_seen = ns
			tlog("NET " + ns + " | " + g.online.status)
	if g.popup_msg != _popup_seen:
		_popup_seen = g.popup_msg
		if g.popup_msg != "":
			tlog("POPUP " + g.popup_msg)
	if g.stage != last_stage:
		last_stage = g.stage
		tlog("stage -> %s house %d caught %d fps %d remote %s" % [g.stage, g.house, g.caught, Engine.get_frames_per_second(), g.remote["name"] if g.remote != null else "-"])
	frames[key_] = frames.get(key_, 0) + 1
	if g.stage == "boss" and frames[key_] % 300 == 0:
		tlog("BOSS lf1 %s/%d at %s hp %d down %s me (%.1f,%.1f) remote %s fps %d net [%s] quiet %.1f" % [g.lf1_hp if g.lf1 != null else "-", g.lf1_max,
			"(%.1f,%.1f)" % [g.lf1["x"], g.lf1["y"]] if g.lf1 != null else "-", g.hp, g.down, g.px, g.py,
			"(%.1f,%.1f) down %s" % [g.remote["x"], g.remote["y"], g.remote.get("down")] if g.remote != null else "-",
			Engine.get_frames_per_second(), g.online.status if g.online != null else "solo", g.online.silent_for() if g.online != null else 0.0])
	if frames[key_] == 40 and g.house <= 2:
		shot("%s_%s" % [mode, key_])
	if g.house >= stop_house:
		tlog("REACHED house %d coins %d upgrades %s ping %s" % [g.house, g.currency, g.upgrades, g.online.ping_ms if g.online != null else "-"])
		if result == "running":
			result = "done"
			_pause_and_quit(g)
		return [0, 0, false, []]
	if g.in_shop:
		frames["shop"] = frames.get("shop", 0) + 1
		if frames["shop"] == 3:
			shot("%s_shop" % mode)
		if frames["shop"] > 5:
			g._on_key(KEY_S); g._on_key(KEY_1); g._on_key(KEY_E)
		return [0, 0, false, []]
	var acts := []
	if g.lose:
		tlog("LOSE " + g.loss_msg)
		shot("%s_lose" % mode)
		return [0, 0, false, ["restart"]]
	if not g.synced:
		return [0, 0, false, []]
	var target = null
	var here := Vector2(g.px, g.py)
	match g.stage:
		"family":
			var rem := []
			for m in g.members:
				if not m["caught"]:
					rem.append(m)
			if mode == "guest":
				rem.reverse()
			var best = null
			for m in rem.slice(0, 3):
				if best == null or here.distance_to(Vector2(m["x"], m["y"])) < here.distance_to(Vector2(best["x"], best["y"])):
					best = m
			if best != null:
				target = Vector2(best["x"], best["y"])
		"escape":
			target = GameData.EXIT_CELL
			if here.distance_to(target) < 1.0: acts.append("use")
		"outside":
			target = Vector2(13, 12)
		"boss":
			if g.lf1 != null:
				target = Vector2(g.lf1["x"], g.lf1["y"])
				if here.distance_to(target) < 1.2: acts.append("attack")
		"postboss":
			target = GameData.SHOP_CELL if not g.visited_shop else GameData.NEXT_HOUSE_CELL
			if here.distance_to(target) < 1.0: acts.append("use")
	if target == null or g.down:
		return [0, 0, false, acts]
	var p := g._find_path(Vector2i(roundi(g.px), roundi(g.py)), Vector2i(roundi(target.x), roundi(target.y)))
	var w: Vector2 = Vector2(p[1]) if p.size() > 2 else target
	var d := w - here
	if d.length() < 0.05:
		return [0, 0, false, acts]
	d = d.normalized()
	return [d.x, d.y, true, acts]


func _pause_and_quit(g: GameScreen) -> void:
	g.paused = true
	await wait_frames(5)
	await shot("%s_pause" % mode)
	g.paused = false
	g._request_action("defeat")
	await wait_frames(5)
	await shot("%s_defeated" % mode)
	finish("ok house %d" % g.house if bad_pos == "" else "positions off the map: " + bad_pos)


func _touch() -> void:
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	if mm == null:
		await finish("no main menu")
		return
	await wait_frames(5)
	await shot("t1_menu")
	main.dev_skip_hunt = true
	click(mm._row(mm.actions.find("solo")).get_center())
	var g: GameScreen = await wait_for(GameScreen)
	await wait_frames(10)
	var vs := get_viewport().get_visible_rect().size
	var p0 := Vector2(g.px, g.py)
	tlog("visible %s board %s stage %s buttons %s" % [vs, main.board.position, g.stage, main.touch.buttons.map(func(b): return b["name"])])
	# walk right with the stick
	var base := Vector2(vs.x * 0.12, vs.y * 0.75)
	touch(0, base, true)
	for i in 30:
		drag(0, base + Vector2(60, 0))
		await get_tree().process_frame
	await shot("t2_stick")
	tlog("walked %.2f tiles, sprint=%s stamina=%d" % [g.px - p0.x, main.touch.sprinting(), g.stamina])
	# hold RUN while walking
	var run = main.touch.buttons.filter(func(b): return b["name"] == "run")[0]
	touch(1, run["pos"], true)
	for i in 30:
		drag(0, base + Vector2(400, 0))
		await get_tree().process_frame
	tlog("holding RUN: sprint=%s stamina=%d" % [main.touch.sprinting(), g.stamina])
	touch(1, run["pos"], false)
	touch(0, base, false)
	await wait_frames(3)
	tlog("released: vec=%s sprint=%s" % [main.touch.vec, main.touch.sprinting()])
	# OPEN at the door
	g.px = GameData.EXIT_CELL.x; g.py = GameData.EXIT_CELL.y - 0.5
	await wait_frames(5)
	await shot("t3_open_button")
	var use = main.touch.buttons.filter(func(b): return b["name"] == "use")
	tlog("at door: buttons %s" % [main.touch.buttons.map(func(b): return b["label"])])
	if use.is_empty():
		await finish("no OPEN button")
		return
	touch(2, use[0]["pos"], true); touch(2, use[0]["pos"], false)
	await wait_frames(5)
	tlog("after OPEN: stage %s" % g.stage)
	# boss: HIT
	var until := Time.get_ticks_msec() + 8000
	while g.stage != "boss" or g.lf1 == null:
		if Time.get_ticks_msec() > until:
			await finish("boss never came")
			return
		await get_tree().process_frame
	g.px = g.lf1["x"] + 0.5; g.py = g.lf1["y"]
	await wait_frames(3)
	var hp0: int = g.lf1_hp
	var hit = main.touch.buttons.filter(func(b): return b["name"] == "attack")[0]
	touch(3, hit["pos"], true)
	await wait_frames(2)
	await shot("t4_boss")
	touch(3, hit["pos"], false)
	await wait_frames(3)
	tlog("HIT: lf1 hp %d -> %d" % [hp0, g.lf1_hp])
	click(g.rects["menu"].get_center())
	await wait_frames(5)
	await shot("t5_pause")
	tlog("paused after MENU tap: %s, fps %d" % [g.paused, Engine.get_frames_per_second()])
	main._notification(NOTIFICATION_WM_GO_BACK_REQUEST)   # Android Back
	await wait_frames(3)
	tlog("after Back: paused %s" % g.paused)
	finish("ok touch" if g.lf1_hp < hp0 and not g.paused else "touch checks failed")


func _host() -> void:
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	key(KEY_2)
	var hs: HostScreen = await wait_for(HostScreen)
	await wait_frames(30)
	var code := OS.get_environment("TEST_CODE")
	if code != "":
		await _type_own_code(hs, code)
	var until := Time.get_ticks_msec() + 15000
	while hs.session.status.begins_with("Connecting") or hs.session.checking:
		if Time.get_ticks_msec() > until:
			break
		await wait_frames(5)
	var f := FileAccess.open(OS.get_environment("TEST_ROOM_FILE"), FileAccess.WRITE)
	f.store_string(hs.session.room)
	f.close()
	tlog("room %s status %s" % [hs.session.room, hs.session.status])
	await shot("host_waiting")
	var last := ""
	while main.screen == hs and not hs.finished:
		if hs.session.status != last:
			last = hs.session.status
			tlog("HOST STATUS " + last)
		await wait_frames(10)
	await _play_bot()


func _type_own_code(hs: HostScreen, code: String) -> void:
	click(hs.b_own.get_center())
	await wait_frames(5)
	hs.edit.text = ""
	await type_text(code.to_lower())
	await wait_frames(3)
	await shot("%s_own_code" % mode)
	click(hs.b_use.get_center())
	await wait_frames(5)
	tlog("own code %s -> room %s" % [code, hs.session.room])


func _host_taken() -> void:
	## Hosts with a code another test instance is already hosting: must be refused.
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	key(KEY_2)
	var hs: HostScreen = await wait_for(HostScreen)
	await wait_frames(30)
	await _type_own_code(hs, OS.get_environment("TEST_CODE"))
	var until := Time.get_ticks_msec() + 20000
	while Time.get_ticks_msec() < until:
		if hs.typing and hs.code_error != "":
			await wait_frames(3)
			await shot("host2_taken")
			tlog("refused: %s | new room %s" % [hs.code_error, hs.session.room])
			await finish("ok taken" if hs.session.room != OS.get_environment("TEST_CODE").to_upper() else "taken but kept the code")
			return
		await wait_frames(5)
	finish("code was not refused (status %s)" % hs.session.status)


func _guest() -> void:
	var room := ""
	var until := Time.get_ticks_msec() + 30000
	while room == "" and Time.get_ticks_msec() < until:
		if FileAccess.file_exists(OS.get_environment("TEST_ROOM_FILE")):
			room = FileAccess.get_file_as_string(OS.get_environment("TEST_ROOM_FILE")).strip_edges()
		await wait_frames(10)
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	key(KEY_3)
	var js: JoinScreen = await wait_for(JoinScreen)
	await wait_frames(3)
	await type_text(room.to_lower())
	await wait_frames(3)
	await shot("guest_join")
	click(js.b_join.get_center())
	tlog("joining " + room)
	await wait_frames(5)
	var last := ""
	while main.screen == js and not js.finished and js.session != null:
		if js.session.status != last:
			last = js.session.status
			tlog("GUEST STATUS " + last)
		await wait_frames(10)
	if OS.get_environment("REJOIN_AFTER") != "":
		# play a while, leave to the menu, then join the same room again
		var g: GameScreen = await wait_for(GameScreen)
		if g == null:
			await finish("rejoin test: never got into the game")
			return
		g.bot = _bot
		await get_tree().create_timer(float(OS.get_environment("REJOIN_AFTER"))).timeout
		tlog("REJOIN: leaving at house %d stage %s caught %d" % [g.house, g.stage, g.caught])
		g._leave_to_menu()
		mm = await wait_for(MainMenuScreen)
		await wait_frames(60)
		key(KEY_3)
		js = await wait_for(JoinScreen)
		await wait_frames(5)
		tlog("REJOIN: the join screen offers %s" % js.edit.text)
		if js.edit.text != room.to_upper():
			await finish("join screen did not remember the room (%s)" % js.edit.text)
			return
		click(js.b_join.get_center())
		await wait_frames(5)
		while main.screen == js and not js.finished and js.session != null:
			await wait_frames(10)
		g = await wait_for(GameScreen)
		if g == null:
			await finish("rejoin failed: %s" % [main.screen.message if main.screen is MainMenuScreen else "no game"])
			return
		await wait_frames(30)
		tlog("REJOIN: back in, house %d stage %s caught %d synced %s" % [g.house, g.stage, g.caught, g.synced])
		if not g.synced:
			await finish("rejoin: not synced with the host")
			return
	await _play_bot()


# ── monkey: random input everywhere ──────────────────────────────────────────
var rng := RandomNumberGenerator.new()
const MONKEY_KEYS := [KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_W, KEY_A, KEY_S, KEY_D, KEY_E, KEY_SPACE,
	KEY_ESCAPE, KEY_ENTER, KEY_1, KEY_2, KEY_3, KEY_4, KEY_C, KEY_M, KEY_R, KEY_O, KEY_BACKSPACE, KEY_SHIFT,
	KEY_X, KEY_Z, KEY_H, KEY_J, KEY_TAB, KEY_V]


func key_event(code: int, pressed: bool, unicode := 0, ctrl := false) -> void:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.unicode = unicode
	ev.pressed = pressed
	ev.ctrl_pressed = ctrl
	Input.parse_input_event(ev)


func _monkey_targets(s) -> Array:
	## Rects worth clicking on the current screen (buttons), minus the ones that quit.
	var out := []
	if s is MainMenuScreen:
		for i in s.rows.size():
			if s.actions[i] != "quit":
				out.append(s._row(i))
		return out
	for prop in s.get_property_list():
		var v = s.get(prop["name"])
		if v is Rect2 and v.size.x > 0:
			out.append(v)
		elif v is Dictionary and prop["name"] in ["btns", "rects"]:
			for k in v:
				if v[k] is Rect2 and not str(k) in ["quit", "p_quit"]:
					out.append(v[k])
	return out


func _monkey_blocked(s, pos: Vector2) -> bool:
	if s is MainMenuScreen and s._row(s.actions.find("quit")).has_point(pos):
		return true
	if s is GameScreen:
		for k in ["quit", "p_quit"]:
			if s.rects.has(k) and s.rects[k].has_point(pos):
				return true
	return false


func _monkey() -> void:
	rng.seed = int(OS.get_environment("TEST_SEED")) if OS.get_environment("TEST_SEED") != "" else 1
	stop_house = 99
	var touch_mode: bool = main.touch.enabled
	var end := Time.get_ticks_msec() + int((max_seconds - 8.0) * 1000)
	var held := {}          # keycode -> frames left
	var touches := {}       # index -> frames left
	var bot_frames := 0
	var events := 0
	var screens_seen := {}
	var next_log := 0
	tlog("monkey start seed %d touch %s until %.0fs" % [rng.seed, touch_mode, max_seconds - 8.0])
	while Time.get_ticks_msec() < end:
		var s = main.screen
		if Time.get_ticks_msec() > next_log:
			next_log = Time.get_ticks_msec() + 10000
			var where := "?" if s == null or not is_instance_valid(s) else str(s.get_script().get_global_name())
			if s is GameScreen:
				where += " house %d stage %s paused %s shop %s lose %s down %s" % [s.house, s.stage, s.paused, s.in_shop, s.lose, s.down]
			tlog("monkey %d events, on %s, fps %d" % [events, where, Engine.get_frames_per_second()])
		if s == null or not is_instance_valid(s):
			await get_tree().process_frame
			continue
		screens_seen[s.get_class() if s.get_script() == null else s.get_script().get_global_name()] = true
		# release held keys / touches
		for k in held.keys():
			held[k] -= 1
			if held[k] <= 0:
				key_event(k, false); held.erase(k)
		for i in touches.keys():
			touches[i] -= 1
			if touches[i] <= 0:
				touch(i, Vector2(rng.randf() * get_viewport().get_visible_rect().size.x, rng.randf() * get_viewport().get_visible_rect().size.y), false)
				touches.erase(i)
			elif rng.randf() < 0.5:
				drag(i, Vector2(rng.randf() * get_viewport().get_visible_rect().size.x, rng.randf() * get_viewport().get_visible_rect().size.y))
		# a bot sometimes plays for a while so later stages (boss, shop, lose) get visited
		if s is GameScreen:
			if bot_frames > 0:
				bot_frames -= 1
				if bot_frames == 0:
					s.bot = Callable()
			elif rng.randf() < 0.01:
				bot_frames = rng.randi_range(200, 900)
				s.bot = _bot
				s.paused = false
		elif s is MainMenuScreen:
			main.dev_skip_hunt = rng.randf() < 0.5   # half the solo games skip to the escape
		if bot_frames > 0 and rng.randf() < 0.7:
			events += 1
			await wait_frames(rng.randi_range(1, 5))
			continue   # let the bot play, with fewer random inputs in between
		var r := rng.randf()
		# screens where Back / ESC closes the app
		var in_main: bool = s is MainMenuScreen or (s is NameEntryScreen and not s.allow_back) \
			or (s is CharSelectScreen and not s.allow_back)
		if r < 0.30:
			var k: int = MONKEY_KEYS[rng.randi() % MONKEY_KEYS.size()]
			var on_quit_row: bool = s is MainMenuScreen and s.actions[s.selected] == "quit" and k in [KEY_ENTER, KEY_SPACE]
			if not (in_main and k == KEY_ESCAPE) and not on_quit_row and not (bot_frames > 0 and k in [KEY_ESCAPE, KEY_M]) and not held.has(k):
				if k in [KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_W, KEY_A, KEY_S, KEY_D, KEY_SHIFT] and rng.randf() < 0.6:
					key_event(k, true); held[k] = rng.randi_range(5, 60)
				else:
					var uni := 0
					var name := OS.get_keycode_string(k)
					if name.length() == 1:
						uni = name.to_lower().unicode_at(0)
					key_event(k, true, uni, k == KEY_V and rng.randf() < 0.5); key_event(k, false, uni)
		elif r < 0.40:
			var letter := "abcdefghijklmnoprstuvwxyz0123456789"[rng.randi() % 35]   # no q: quits from the pause menu
			key_event(OS.find_keycode_from_string(letter.to_upper()), true, letter.unicode_at(0))
			key_event(OS.find_keycode_from_string(letter.to_upper()), false, letter.unicode_at(0))
		elif r < 0.62:
			var targets := _monkey_targets(s)
			var pos: Vector2
			if not targets.is_empty() and rng.randf() < 0.7:
				pos = targets[rng.randi() % targets.size()].get_center()
			else:
				pos = Vector2(rng.randf() * GameData.WIN_W, rng.randf() * GameData.WIN_H)
			if not _monkey_blocked(s, pos):
				click(pos)
		elif r < 0.80 and touch_mode:
			var i := rng.randi_range(0, 2)
			if not touches.has(i):
				var vs := get_viewport().get_visible_rect().size
				var tp := Vector2(rng.randf() * vs.x, rng.randf() * vs.y)
				# taps on the on-screen buttons most of the time
				if not main.touch.buttons.is_empty() and rng.randf() < 0.5:
					tp = main.touch.buttons[rng.randi() % main.touch.buttons.size()]["pos"]
				var board_pos: Vector2 = tp - main.board.position
				if not _monkey_blocked(s, board_pos):
					touch(i, tp, true); touches[i] = rng.randi_range(1, 40)
		elif r < 0.81 and not in_main:
			main._notification(NOTIFICATION_WM_GO_BACK_REQUEST)
		elif r < 0.815:
			main._notification([NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_APPLICATION_FOCUS_OUT,
				NOTIFICATION_APPLICATION_RESUMED, NOTIFICATION_APPLICATION_FOCUS_IN][rng.randi() % 4])
		elif r < 0.817:
			DisplayServer.window_set_size(Vector2i(rng.randi_range(640, 2400), rng.randi_range(400, 1200)))
		events += 1
		await wait_frames(rng.randi_range(1, 5))
	for k in held.keys():
		key_event(k, false)
	tlog("monkey: %d events, screens %s" % [events, screens_seen.keys()])
	if main.screen is GameScreen:
		tlog("monkey ended in house %d stage %s" % [main.screen.house, main.screen.stage])
	await finish("ok monkey")


# ── unit: online rules without a network ─────────────────────────────────────
var unit_fail := []


func check(ok: bool, what: String) -> void:
	tlog(("ok    " if ok else "FAIL  ") + what)
	if not ok:
		unit_fail.append(what)


func _fake_session(host: bool) -> NetSession:
	## A session that is "connected" to a partner but has no network (not in the tree).
	var ns := NetSession.new()
	ns.is_host = host
	ns.room = "UNIT"
	ns.client_id = "me"
	ns.partner = {"id": "friend", "name": "Friend", "character": {}}
	ns._partner_peer = "peer1"
	ns.link = "relay"
	ns.last_heard = Time.get_ticks_msec() / 1000.0
	return ns


func _house_rows(g: GameScreen) -> Array:
	var rows := []
	for m in g.members:
		rows.append([m["x"], m["y"], int(m["caught"])])
	return rows


func _unit() -> void:
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	# --- sounds: built in the background at start ---
	var until := Time.get_ticks_msec() + 8000
	while Sfx.streams.size() < 13 and Time.get_ticks_msec() < until:
		await get_tree().process_frame
	check(Sfx.streams.size() == 13, "all 13 sounds are built (%d)" % Sfx.streams.size())
	var peak_ok := true
	for name in Sfx.streams:
		var w: AudioStreamWAV = Sfx.streams[name]
		var peak := 0
		for i in range(0, w.data.size(), 2):
			peak = maxi(peak, absi(w.data.decode_s16(i)))
		if w.data.size() < 1000 or peak < 2000 or peak > 32000:
			peak_ok = false
			tlog("sound %s: %d bytes, peak %d" % [name, w.data.size(), peak])
		w.save_to_wav(out_dir.path_join("sfx_" + name + ".wav"))
		Sfx.play(name)
	check(peak_ok, "every sound has a sensible length and loudness, without clipping")
	# --- Back on the main menu quits only when pressed twice ---
	var m2: MainMenuScreen = MainMenuScreen.new().setup("Tester", GameData.PLAYER_CHARS[0], "")
	var quit_choice = [null]
	m2.done.connect(func(r): quit_choice[0] = r)
	m2.back()
	check(not m2.finished and m2.message.begins_with("Press"), "one Back on the main menu asks to press again (%s)" % m2.message)
	m2.back()
	check(m2.finished and quit_choice[0] == "quit", "a second Back quits")
	m2.free()
	# --- settings screen ---
	var was_sound: bool = Save.data.get("sound", true)
	key(KEY_4)
	var st: SettingsScreen = await wait_for(SettingsScreen)
	await wait_frames(3)
	click(st._row(0).get_center())
	await wait_frames(3)
	check(Save.data.get("sound", true) != was_sound, "tapping SOUND EFFECTS switches it")
	await shot("settings")
	click(st._row(0).get_center())
	await wait_frames(2)
	check(Save.data.get("sound", true) == was_sound, "tapping again switches it back")
	var fs_was: bool = Save.data.get("fullscreen", false)
	main.set_fullscreen(true)
	await wait_frames(3)
	check(Save.data.get("fullscreen", false) and DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN,
		"fullscreen switches on (mode %d)" % DisplayServer.window_get_mode())
	main.set_fullscreen(false)
	await wait_frames(3)
	check(not Save.data.get("fullscreen", true) and DisplayServer.window_get_mode() != DisplayServer.WINDOW_MODE_FULLSCREEN,
		"and off again")
	Save.data["fullscreen"] = fs_was
	key(KEY_ESCAPE)
	mm = await wait_for(MainMenuScreen)
	check(mm != null, "BACK returns to the main menu")
	await wait_frames(3)
	check(mm._quit_armed_at < 0 and mm.message == "", "the ESC that left SETTINGS does not also arm quitting on the menu (%s)" % mm.message)
	await wait_frames(3)
	click(mm._row(mm.actions.find("solo")).get_center())          # solo game to get a GameScreen
	var g: GameScreen = await wait_for(GameScreen)
	await wait_frames(5)
	# --- a long frame while sprinting fast must not pass through a wall ---
	var wall := Vector2i(-1, -1)
	for r in range(1, GameData.ROWS - 1):
		for c in range(2, GameData.COLS - 2):
			if GameData.LEVEL[r][c] == 1 and GameData.LEVEL[r][c - 1] == 0 and GameData.LEVEL[r][c + 1] == 0 \
					and GameData.LEVEL[r][c - 2] == 0 and wall.x < 0:
				wall = Vector2i(c, r)
	g.upgrades["speed"] = 40
	g._recompute_stats()
	g.stamina = g.stamina_cap
	g.px = wall.x - 1.5; g.py = wall.y; g.vx = g.px; g.vy = g.py
	g.bot = func(_g): return [1.0, 0.0, true, []]
	g._process(0.1)    # one 100 ms frame
	g.bot = Callable()
	check(g.px + 0.73 <= wall.x + 0.01, "a 100 ms frame at top speed stops at the wall (x %.2f, wall at %d)" % [g.px, wall.x])
	g.upgrades["speed"] = 0
	g._recompute_stats()
	# --- guest side: house / world sync ---
	g.is_host = false
	g.synced = true
	for i in 4:
		g.members[i]["caught"] = true; g.members[i]["sold"] = true
	var serial: int = g.house_serial
	g._apply_house({"t": "house", "h": g.house, "n": serial, "reset": false, "s": "family", "m": _house_rows(g)})
	check(g.members[0]["sold"] and g.members[3]["sold"] and g.members[3]["caught"], "resync keeps what the guest already sold")
	g.down = true; g.hp = 0
	g._apply_house({"t": "house", "h": g.house, "n": serial, "reset": false, "s": "family", "m": _house_rows(g)})
	check(not g.down and g.hp == GameData.PLAYER_HP_MAX, "a guest still down when the house is back in the family stage gets up")
	g.down = true; g.hp = 0
	g._apply_house({"t": "house", "h": g.house, "n": serial + 1, "reset": false, "s": "family", "m": _house_rows(g)})
	check(not g.members[0]["sold"] and not g.down and g.house_serial == serial + 1, "a new serial (restarted run, same house number) is a fresh house")
	g._apply_house({"t": "house", "h": g.house, "reset": false, "s": "family", "m": _house_rows(g)})
	check(g.house_serial == serial + 1, "a house message without a serial (PC host) keeps the serial")
	var h0: int = g.house
	var wrows := []
	for m in g.members:
		wrows.append([5.0, 6.0, 0, 1])
	var w := {"t": "w", "h": h0 + 1, "n": serial + 7, "s": "escape", "l": 0, "lm": "", "m": wrows, "b": null}
	g._apply_world(w)
	check(g.house == h0, "a world update for another house waits for the house message first")
	g.world_mismatch_since = Time.get_ticks_msec() / 1000.0 - 2.0
	g._apply_world(w)
	check(g.house == h0 + 1 and g.house_serial == serial + 7 and g.stage == "escape" and g.caught == GameData.TOTAL_MEMBERS,
		"a lost house message is rebuilt from world updates")
	g._apply_world({"t": "w", "h": g.house, "n": g.house_serial, "s": "escape", "l": 0, "lm": "", "m": wrows, "b": null})
	check(is_equal_approx(g.members[0]["x"], 5.0), "world updates for the current house apply (positions on the map)")
	# --- a joining guest catching up hears nothing; a stage change it sees is heard ---
	var snd_was: bool = Save.data.get("sound", true)
	Save.data["sound"] = true
	Sfx.recent.clear()
	g.synced = false
	g._apply_house({"t": "house", "h": g.house + 1, "n": g.house_serial + 1, "reset": true, "s": "boss", "m": _house_rows(g)})
	check(not "boss" in Sfx.recent and g.stage == "boss", "catching up on a game in the boss stage plays no boss sound (%s)" % [Sfx.recent])
	Sfx.recent.clear()
	g._apply_house({"t": "house", "h": g.house, "n": g.house_serial, "reset": false, "s": "postboss", "m": _house_rows(g)})
	check("win" in Sfx.recent, "a stage change while playing is heard (%s)" % [Sfx.recent])
	Save.data["sound"] = snd_was
	# --- host side: a friend who is not reaching us is not a player ---
	g.is_host = true
	var ns := _fake_session(true)
	g.online = ns
	g.remote = {"id": "friend", "name": "Friend", "character": {}, "x": 3.0, "y": 3.0, "vx": 3.0, "vy": 3.0, "face": 1,
		"moving": false, "hp": 5, "down": false, "shop": false, "seen": true}
	check(g._players().size() == 2, "a connected friend counts as a player")
	ns.lost = true; ns._partner_peer = ""
	check(g._players().size() == 1, "a friend whose connection is lost does not count")
	ns.lost = false; ns._partner_peer = "peer1"; ns.last_heard = Time.get_ticks_msec() / 1000.0 - 10.0
	check(g._players().size() == 1, "a friend silent for 10 s (app in the background) does not count")
	g.down = true
	check(g._nearest_alive(3.0, 3.0) == null, "LF1 has nobody to chase while I am down and the friend is away")
	g.down = false
	g.online = null; g.remote = null
	ns.free()
	# --- guest: who did it, when both players have the same name ---
	var gs := _fake_session(false)
	g.is_host = false
	g.online = gs
	var mem: Dictionary = g.members[5]
	mem["caught"] = false
	gs._incoming = [{"t": "ev", "k": "caught", "mid": mem["id"], "by": g.player_name, "g": 0}]
	g._network_in()
	check(g.popup_msg.begins_with(g.player_name + " trapped"), "the host's catch shows the host's name even when it matches ours (%s)" % g.popup_msg)
	mem["caught"] = false
	gs._incoming = [{"t": "ev", "k": "caught", "mid": mem["id"], "by": g.player_name, "g": 1}]
	g._network_in()
	check(g.popup_msg.begins_with("You trapped"), "our own catch shows You")
	mem["caught"] = false
	gs._incoming = [{"t": "ev", "k": "caught", "mid": mem["id"], "by": "Someone"}]
	g._network_in()
	check(g.popup_msg.begins_with("Someone trapped"), "a PC host's event without g still works")
	g.online = null
	g.is_host = true
	gs.free()
	var long_name := "W".repeat(60)
	var fitted := Gfx.fit(long_name, Gfx.S_SMALL, 200)
	check(fitted.ends_with("…") and Gfx.text_size(fitted, Gfx.S_SMALL).x <= 200 and Gfx.fit("Bob", Gfx.S_SMALL, 200) == "Bob",
		"long text is shortened to fit")
	# --- an online game that drops to solo leaves the solo CONTINUE alone ---
	Save.data["solo_house"] = 5
	var on := _fake_session(true)
	g.online = on
	g.solo_run = false
	g.owns_continue = false
	g.online = null           # what _become_solo does (without closing a real session)
	g._start_house(3)
	check(Save.get_int("solo_house") == 5, "a former online game reaching a new house keeps the solo CONTINUE")
	g._set_lose("test")
	check(Save.get_int("solo_house") == 5, "and losing it does not erase the solo CONTINUE")
	g.lose = false
	on.free()
	Save.data["solo_house"] = 0
	# --- bug hunt 6 ---
	# a guest whose host leaves before the first house still gets a family
	var g6 := GameScreen.new().setup("Solo6", GameData.PLAYER_CHARS[0], _fake_session(false))
	check(g6.members.is_empty() and not g6.synced, "a fresh guest waits for the host's house")
	var fs6: NetSession = g6.online
	g6.online = null
	g6.remote = {"name": "x"}
	g6._become_solo("Host left.")
	check(g6.members.size() == GameData.FAMILY.size() and g6.is_host and g6.stage == "family",
		"going solo before the first house starts a house with a family (%d members)" % g6.members.size())
	g6.free(); fs6.free()
	# pausing stops the game when no friend is playing
	var ns6 := _fake_session(true)
	g.online = ns6
	g.remote = null
	check(g._alone(), "an online room with nobody in it counts as alone (pause works)")
	g.remote = {"id": "friend", "name": "Friend", "character": {}, "x": 3.0, "y": 3.0, "vx": 3.0, "vy": 3.0, "face": 1,
		"moving": false, "hp": 5, "down": false, "shop": false, "seen": false}
	check(not g._alone(), "with a friend playing the game keeps running in the menu")
	check(g._players().size() == 1, "a friend who just joined (position not seen yet) is not a player yet")
	g.remote["seen"] = true
	check(g._players().size() == 2, "once their position arrives they are")
	ns6.lost = true; ns6._partner_peer = ""
	check(g._alone(), "a friend whose connection dropped: alone again")
	g.online = null; g.remote = null
	ns6.free()
	# a guest that sold the family keeps it sold after leaving and rejoining the same house
	g.is_host = false
	g.run_id = "run1"
	g.house_serial = 4
	for m in g.members:
		m["caught"] = true; m["sold"] = false
	g.currency = 0
	g._sell_caught_family()
	var earned: int = g.currency
	var rows6 := _house_rows(g)
	g.synced = false   # like a new GameScreen after rejoining
	g._apply_house({"t": "house", "h": g.house, "n": 4, "r": "run1", "reset": false, "s": "postboss", "m": rows6})
	g.currency = 0
	g._sell_caught_family()
	check(earned > 0 and g.currency == 0, "rejoining the same house cannot sell the family again (%d, then %d)" % [earned, g.currency])
	g._apply_house({"t": "house", "h": g.house + 1, "n": 5, "r": "run1", "reset": true, "s": "postboss", "m": rows6})
	for m in g.members:
		m["caught"] = true
	g._sell_caught_family()
	check(g.currency > 0, "the next house's family can be sold")
	g.is_host = true
	g.run_id = ""
	# a friend leaving mid-fight: LF1 drops to solo strength (same share of HP)
	var ns8 := _fake_session(true)
	g.online = ns8
	g.remote = {"id": "friend", "name": "Friend", "character": {}, "x": 3.0, "y": 3.0, "vx": 3.0, "vy": 3.0, "face": 1,
		"moving": false, "hp": 5, "down": false, "shop": false, "seen": true}
	var house_was: int = g.house
	g.house = 2
	g.stage = "boss"
	g.lf1 = {"x": 10.0, "y": 3.0, "vis_x": 10.0, "vis_y": 3.0}
	g.lf1_max = 15; g.lf1_hp = 10; g.lf1_coop = true
	ns8._incoming = [{"t": "_left", "reason": "Friend left the game."}]
	g._network_in()
	check(g.remote == null and g.lf1_max == 10 and g.lf1_hp == 7, "LF1 goes from 10/15 (co-op) to %d/%d when the friend leaves" % [g.lf1_hp, g.lf1_max])
	g.online = null; g.lf1 = null; g.lf1_hp = 0; g.stage = "family"; g.house = house_was
	ns8.free()
	# runs: a guest joining does not count as a run
	var runs0 := Save.get_int("runs_played")
	var g7 := GameScreen.new().setup("Guest7", GameData.PLAYER_CHARS[0], _fake_session(false))
	check(Save.get_int("runs_played") == runs0, "joining a friend's game does not count a run")
	var fs7: NetSession = g7.online
	g7.free(); fs7.free()
	# the same player id on every launch (kept in the save)
	var id1 := NetSession.player_id()
	check(id1.length() >= 8 and NetSession.player_id() == id1 and str(Save.data.get("player_id")) == id1,
		"every session uses the install's saved player id")
	# the save survives a write that was cut short
	var tpath := "user://recovery_test.json"
	for ext in ["", ".tmp", ".bak"]:
		if FileAccess.file_exists(tpath + ext):
			DirAccess.remove_absolute(tpath + ext)
	var wf := FileAccess.open(tpath + ".tmp", FileAccess.WRITE)
	wf.store_string(JSON.stringify({"currency": 123, "player_name": "Rec"})); wf.close()
	var env_was := OS.get_environment("TRAP_SAVE_FILE")
	OS.set_environment("TRAP_SAVE_FILE", tpath)
	var sv = load("res://scripts/save.gd").new()
	sv._ready()
	check(sv.get_int("currency") == 123 and FileAccess.file_exists(tpath) and not FileAccess.file_exists(tpath + ".tmp"),
		"a save left only as .tmp is recovered (coins %d)" % sv.get_int("currency"))
	var bf := FileAccess.open(tpath, FileAccess.WRITE)
	bf.store_string("{ broken"); bf.close()
	var kf := FileAccess.open(tpath + ".bak", FileAccess.WRITE)
	kf.store_string(JSON.stringify({"currency": 77})); kf.close()
	var sv2 = load("res://scripts/save.gd").new()
	sv2._ready()
	check(sv2.get_int("currency") == 77, "a broken save falls back to the previous copy (coins %d)" % sv2.get_int("currency"))
	var tf := FileAccess.open(tpath, FileAccess.WRITE)
	tf.store_string(JSON.stringify({"currency": 5, "sound": "no", "sold_ids": "abc", "upgrades": [1, 2], "solo_house": "x", "player_name": 7}))
	tf.close()
	var sv3 = load("res://scripts/save.gd").new()
	sv3._ready()
	check(sv3.get_int("currency") == 5 and sv3.data["sound"] is bool and sv3.data["sold_ids"] is Array
		and sv3.data["upgrades"] is Dictionary and sv3.get_int("solo_house") == 0 and sv3.data["player_name"] is String,
		"wrong kinds of values in a save fall back to the defaults")
	sv3.free()
	sv2.data["currency"] = 88
	check(sv2.write() and not FileAccess.file_exists(tpath + ".tmp") and not FileAccess.file_exists(tpath + ".bak"),
		"a normal write leaves just the save")
	OS.set_environment("TRAP_SAVE_FILE", env_was)
	for ext in ["", ".tmp", ".bak"]:
		if FileAccess.file_exists(tpath + ext):
			DirAccess.remove_absolute(tpath + ext)
	sv.free(); sv2.free()
	# --- session rules ---
	var s2 := _fake_session(true)
	s2._resume("peer2")
	check(s2._incoming.any(func(e): return e.get("t") == "_resumed"), "a friend back on a new connection triggers a resync")
	s2._incoming.clear()
	s2._resume("peer2")
	check(s2._incoming.is_empty(), "no resync when nothing changed")
	s2.partner = null
	check(not s2.can_start(), "START NOW waits for the code check")
	s2._code_checked = true; s2.checking = true
	check(not s2.can_start(), "START NOW waits while the check runs")
	s2.checking = false
	check(s2.can_start(), "START NOW once the room is open")
	s2._check_until = Time.get_ticks_msec() / 1000.0 + 2.0
	s2._handshake("peerX", {"t": "bad_version", "v": 2})
	check(s2.error_kind == "taken", "a host answering the probe (any version) means the code is taken")
	s2.free()
	var s3 := NetSession.new()
	check(NetSession.valid_room_code("DAVID7") and not NetSession.valid_room_code("ABC") and NetSession.normalize_room_code("da vid-7") == "DAVID7",
		"room code rules")
	s3.free()
	g.is_host = true
	# the objective banner fades while the player stands under it
	g.px = 13.0; g.py = 1.0; g.vx = g.px; g.vy = g.py
	await wait_frames(40)
	check(g.banner_alpha < 0.4, "the banner fades while the player is under it (alpha %.2f)" % g.banner_alpha)
	await shot("unit_banner_fade")
	g.px = 13.0; g.py = 12.0; g.vx = g.px; g.vy = g.py
	await wait_frames(40)
	check(g.banner_alpha > 0.9, "the banner comes back when the player leaves (alpha %.2f)" % g.banner_alpha)
	await finish("ok unit" if unit_fail.is_empty() else "unit failed: " + ", ".join(unit_fail))


# ── continue: the main menu offers the house a solo run reached ──────────────
func _continue() -> void:
	## Run with TEST_SOLO_HOUSE=3: CONTINUE must be offered and start House 3;
	## losing must take it away again.
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	await wait_frames(5)
	key(KEY_1)                                   # PLAY SOLO: a new run...
	var g0: GameScreen = await wait_for(GameScreen)
	await wait_frames(5)
	check(Save.get_int("solo_house") == 3, "starting a new run keeps CONTINUE until it gets past house 1")
	g0._set_lose("test loss")
	check(Save.get_int("solo_house") == 3, "losing that new run in house 1 keeps the old CONTINUE")
	g0._leave_to_menu()
	mm = await wait_for(MainMenuScreen)
	await wait_frames(5)
	await shot("continue_menu")
	var idx := mm.actions.find("continue")
	check(idx == 0 and "HOUSE 3" in mm.rows[0][1], "CONTINUE is offered for House 3 (%s)" % [mm.rows[0][1] if idx == 0 else "missing"])
	key(KEY_0)
	var g: GameScreen = await wait_for(GameScreen)
	await wait_frames(10)
	check(g != null and g.house == 3 and g.online == null, "CONTINUE starts at House 3 (house %s)" % [g.house if g else "-"])
	check(Save.get_int("solo_house") == 3, "progress stays saved while playing")
	g._set_lose("test loss")
	check(Save.get_int("solo_house") == 0, "losing the run clears CONTINUE")
	g._leave_to_menu()
	mm = await wait_for(MainMenuScreen)
	await wait_frames(3)
	check(mm.actions.find("continue") == -1 and mm.actions[0] == "solo", "the menu no longer offers CONTINUE")
	await finish("ok continue" if unit_fail.is_empty() else "continue failed: " + ", ".join(unit_fail))


# ── perf: time spent in game code per frame ──────────────────────────────────
func _perf() -> void:
	## The bot plays solo; per frame we record the time of all _process code and of
	## the drawing callbacks. The rendering itself (GPU) is not included.
	stop_house = 99
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	click(mm._row(mm.actions.find("solo")).get_center())
	var g: GameScreen = await wait_for(GameScreen)
	g.bot = _bot
	DrawLayer.measure = true
	var proc := []
	var draw := []
	var stages := {}
	var secs := float(OS.get_environment("PERF_SECONDS")) if OS.get_environment("PERF_SECONDS") != "" else 40.0
	var end := Time.get_ticks_msec() + int(secs * 1000)
	await wait_frames(30)
	DrawLayer.usec = 0
	DrawLayer.logic_usec = 0
	while Time.get_ticks_msec() < end and is_instance_valid(g) and not g.finished:
		await get_tree().process_frame
		proc.append(DrawLayer.logic_usec / 1000.0)
		draw.append(DrawLayer.usec / 1000.0)
		stages[g.stage] = stages.get(g.stage, 0) + 1
		DrawLayer.usec = 0
		DrawLayer.logic_usec = 0
	var pct := func(a: Array, q: float) -> float:
		var b := a.duplicate(); b.sort()
		return b[mini(b.size() - 1, int(q * b.size()))]
	var avg := func(a: Array) -> float:
		var t := 0.0
		for x in a: t += x
		return t / maxi(1, a.size())
	tlog("PERF frames %d, stages %s, house %d" % [proc.size(), stages, g.house])
	tlog("PERF game logic ms: avg %.2f  p95 %.2f  p99 %.2f  max %.2f" % [avg.call(proc), pct.call(proc, 0.95), pct.call(proc, 0.99), pct.call(proc, 1.0)])
	tlog("PERF drawing ms: avg %.2f  p95 %.2f  p99 %.2f  max %.2f" % [avg.call(draw), pct.call(draw, 0.95), pct.call(draw, 0.99), pct.call(draw, 1.0)])
	await finish("ok perf")


# ── online monkey: two random players in one room ────────────────────────────
func _monkey_online(hosting: bool) -> void:
	rng.seed = int(OS.get_environment("TEST_SEED")) if OS.get_environment("TEST_SEED") != "" else (1 if hosting else 2)
	stop_house = 99
	var mm: MainMenuScreen = await wait_for(MainMenuScreen)
	if hosting:
		key(KEY_2)
		var hs: HostScreen = await wait_for(HostScreen)
		await wait_frames(20)
		await _type_own_code(hs, OS.get_environment("TEST_CODE"))
		while not hs.session.can_start():
			await wait_frames(5)
		var f := FileAccess.open(OS.get_environment("TEST_ROOM_FILE"), FileAccess.WRITE)
		f.store_string(hs.session.room); f.close()
	else:
		var room := ""
		while room == "":
			if FileAccess.file_exists(OS.get_environment("TEST_ROOM_FILE")):
				room = FileAccess.get_file_as_string(OS.get_environment("TEST_ROOM_FILE")).strip_edges()
			await wait_frames(10)
		key(KEY_3)
		var js: JoinScreen = await wait_for(JoinScreen)
		await wait_frames(3)
		await type_text(room.to_lower())
		click(js.b_join.get_center())
	var g: GameScreen = await wait_for(GameScreen, 60.0)
	if g == null:
		await finish("never got into the game")
		return
	tlog("in game, online %s" % [g.online != null])
	var end := Time.get_ticks_msec() + int((max_seconds - 15.0) * 1000)
	var held := {}
	var bot_frames := 0
	var events := 0
	var next_log := 0
	var keys := [KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_W, KEY_A, KEY_S, KEY_D, KEY_E, KEY_SPACE, KEY_ESCAPE,
		KEY_1, KEY_2, KEY_3, KEY_4, KEY_R, KEY_C, KEY_SHIFT]
	while Time.get_ticks_msec() < end:
		if not is_instance_valid(g) or g.finished:
			await finish("left the game unexpectedly")
			return
		if Time.get_ticks_msec() > next_log:
			next_log = Time.get_ticks_msec() + 15000
			tlog("mon %d events | house %d stage %s paused %s shop %s lose %s down %s | net %s" % [events, g.house, g.stage,
				g.paused, g.in_shop, g.lose, g.down, g.online.status if g.online != null else "solo"])
		if bad_pos == "":
			_check_positions(g)
			if bad_pos != "":
				tlog("BAD POSITION " + bad_pos)
		for k in held.keys():
			held[k] -= 1
			if held[k] <= 0:
				key_event(k, false); held.erase(k)
		if bot_frames > 0:
			bot_frames -= 1
			if bot_frames == 0:
				g.bot = Callable()
		elif rng.randf() < 0.01:
			bot_frames = rng.randi_range(200, 900)
			g.paused = false
			g.bot = _bot
		var r := rng.randf()
		if bot_frames > 0 and r < 0.7:
			pass
		elif r < 0.45:
			var k: int = keys[rng.randi() % keys.size()]
			if not held.has(k) and not (k == KEY_ESCAPE and g.lose):   # ESC on game over = back to the menu
				if k in [KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_W, KEY_A, KEY_S, KEY_D, KEY_SHIFT] and rng.randf() < 0.6:
					key_event(k, true); held[k] = rng.randi_range(5, 60)
				else:
					key_event(k, true); key_event(k, false)
		elif r < 0.75:
			var targets := []
			for k in g.rects:
				if not str(k) in ["quit", "p_quit", "p_menu", "l_menu"]:
					targets.append(g.rects[k])
			if not targets.is_empty():
				click(targets[rng.randi() % targets.size()].get_center())
		elif r < 0.77 and not g.lose:
			main._notification(NOTIFICATION_WM_GO_BACK_REQUEST)
		elif r < 0.78:
			main._notification([NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_APPLICATION_FOCUS_OUT,
				NOTIFICATION_APPLICATION_RESUMED, NOTIFICATION_APPLICATION_FOCUS_IN][rng.randi() % 4])
		events += 1
		await wait_frames(rng.randi_range(1, 5))
	for k in held.keys():
		key_event(k, false)
	g.bot = Callable()
	var ok: bool = bad_pos == "" and g.online != null and g.online.has_partner()
	tlog("monkey online done: %d events, house %d, partner %s, bad %s" % [events, g.house, g.online.has_partner() if g.online else false, bad_pos])
	await finish("ok monkey online" if ok else "monkey online problem: partner %s bad %s" % [g.online != null and g.online.has_partner(), bad_pos])
