extends Node
## Automated play-through used for testing (not part of the exported game).
## Run:  godot --path godot -- --test=MODE   with TEST_OUT=<folder for screenshots>
## Modes: full (menus + solo bot to house 3), touch (phone controls), host, guest,
## host2 (hosts with TEST_CODE while another host has it: must be refused).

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
	Save.data["player_name"] = "" if mode == "full" else ("HostBot" if mode in ["host", "host2"] else ("GuestBot" if mode == "guest" else "Phone"))
	Save.data["last_character"] = null if mode == "full" else ("Woman 2" if mode == "guest" else "Guy 1")
	Save.data["room_code"] = ""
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
	click(mm._row(0).get_center())    # PLAY SOLO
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
	click(mm._row(0).get_center())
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
	await _play_bot()
