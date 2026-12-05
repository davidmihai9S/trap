class_name GameScreen
extends Screen
## The game (port of run_game in the PC version).
## Solo: everything runs locally. Online: the HOST runs the family AI, catches, LF1
## and stage changes and streams a world snapshot ~15x a second; the GUEST moves its
## own character and sends its position plus requests (catch claims, attacks, door,
## next house, restart) that the host checks. Each player keeps their own HP, coins
## and upgrades. Messages are identical to the PC version's.

const D = preload("res://scripts/data.gd")
const T := 48
const HUD := 64

var player_name := ""
var player_char := {}
var online: NetSession = null
var bot: Callable                       # tests: func(game) -> [dx, dy, sprint, actions]

# ── state ──
var is_host := true
var synced := true
var remote = null                        # the other player (Dictionary) when online
var stage := "family"
var house := 1
var banner_alpha := 1.0   # the objective banner fades while a player is under it
var banner_under := false
var solo_run := false     # started as a solo game (not an online game that went solo)
var owns_continue := false   # this run is the one CONTINUE points at
var run_id := ""          # host: random per game; guest: the host's (sent in house messages)
var lf1_coop := false     # LF1 got co-op HP (1.5x)
var house_serial := 0      # +1 for every house the host starts (restarts too); guests track it
var world_mismatch_since := 0.0
var world_seen := false   # guest: had a world update before (sounds only for news)
var members: Array = []
var caught := 0
var progress := 0
var lose := false
var loss_msg := ""
var lf1 = null                           # {"x","y","vis_x","vis_y"}
var lf1_hp := 0
var lf1_max := 1
var outside_timer := 0.0
var in_shop := false
var visited_shop := false
var paused := false
var tick := 0.0                          # animation clock in 60 fps frames
var particles: Array = []
var popup_msg := ""
var popup_timer := 0.0
var stage_msg := ""
var stage_msg_timer := 0.0
var save_msg := ""
var save_msg_timer := 0.0
var shake := Vector2.ZERO
var shake_timer := 0.0
var sprint_shake := 0.0
var autosave_timer := 0.0
var net_state_timer := 0.0
var net_world_timer := 0.0
var claims := {}
var remote_atk_cd := 0.0
var pending_cutscene = null
var cutscene: Node2D = null
var path_key := ""
var path: Array = []
var rects := {}
var upgrades := {}
var currency := 0
var px := 1.0
var py := 1.0
var vx := 1.0
var vy := 1.0
var face := 1
var hp := D.PLAYER_HP_MAX
var down := false
var hurt_cd := 0.0
var atk_cd := 0.0
var moving := false
var sprint_lock := false
var stamina := 0.0
var walk_speed := 0.0
var sprint_speed := 0.0
var stamina_cap := 0.0
var stamina_regen := 0.0
var attack_power := 1
var hint_level := 0
var leg_s := 0.0
var arm_s := 0.0
var bob := 0.0
var actions := {}

var map_layer: DrawLayer
var world: DrawLayer
var fog: ColorRect
var fog_mat: ShaderMaterial
var hud: DrawLayer
var map_drawn_for := ""


func setup(p_name: String, p_char: Dictionary, p_online: NetSession, dev_skip := false, start_house := 1) -> GameScreen:
	player_name = p_name
	player_char = p_char
	online = p_online
	is_host = online == null or online.is_host
	synced = is_host
	members = D.new_family() if is_host else []
	upgrades = Save.data.get("upgrades", {}).duplicate()
	currency = Save.get_int("currency")
	var sp := D.HOST_SPAWN if is_host else D.GUEST_SPAWN
	px = sp.x; py = sp.y; vx = px; vy = py
	_recompute_stats()
	stamina = stamina_cap
	Save.data["player_name"] = player_name
	Save.data["last_character"] = player_char.get("label")
	solo_run = online == null
	if start_house > 1 and solo_run:   # CONTINUE: same run, from the house reached
		house = start_house
		owns_continue = true
	elif is_host:
		# a new run: the saved CONTINUE stays until this one gets past house 1
		# (a guest joining someone's game does not start a run)
		Save.data["runs_played"] = Save.get_int("runs_played") + 1
	if is_host:
		run_id = Crypto.new().generate_random_bytes(4).hex_encode()
	if dev_skip and is_host:
		for m in members:
			m["caught"] = true
	return self


func _ready() -> void:
	uses_menu_bg = false
	main.menu_bg.visible = false
	map_layer = _layer(_draw_map)
	world = _layer(_draw_world)
	fog = ColorRect.new()
	fog.position = Vector2(0, HUD)
	fog.size = Vector2(D.WIN_W, D.WIN_H - HUD)
	fog.mouse_filter = Control.MOUSE_FILTER_IGNORE
	fog_mat = ShaderMaterial.new()
	fog_mat.shader = preload("res://shaders/fog.gdshader")
	fog.material = fog_mat
	add_child(fog)
	hud = _layer(_draw_hud_layer)
	main.touch.reset()
	_recount()
	if members.size() > 0 and caught >= D.TOTAL_MEMBERS:
		_enter_stage("escape")
		_say("Cheat active: family hunt skipped.", 2.4)
	_save_run("start", true)


func _layer(painter: Callable) -> DrawLayer:
	var l := DrawLayer.new()
	l.painter = painter
	add_child(l)
	return l


func _exit_tree() -> void:
	if main != null:
		main.touch.active = false


# ── small helpers ────────────────────────────────────────────────────────────
func partner_name():
	return remote["name"] if remote != null else null


func _say(msg: String, secs := 2.0) -> void:
	stage_msg = msg; stage_msg_timer = secs


func _popup(msg: String, secs := 2.5) -> void:
	popup_msg = msg; popup_timer = secs


func _shake(n: int, frames: float) -> void:
	shake = Vector2(randi_range(-n, n), randi_range(-n, n)); shake_timer = frames


func _net_send(msg: Dictionary, key = null) -> void:
	if online != null and online.connected():
		online.send(msg, key)


func _recount() -> void:
	caught = 0
	for m in members:
		if m["caught"]:
			caught += 1
	progress = 100 if caught >= D.TOTAL_MEMBERS else int(round(caught * 100.0 / D.TOTAL_MEMBERS))


func _recompute_stats() -> void:
	var lvl := func(k): return int(upgrades.get(k, 0))
	walk_speed = D.PLAYER_SPEED + lvl.call("speed") * D.SPEED_PER_LEVEL
	sprint_speed = D.SPRINT_SPEED + lvl.call("speed") * D.SPRINT_PER_LEVEL
	stamina_cap = D.STAMINA_MAX + lvl.call("stamina") * 20
	stamina_regen = D.STAMINA_REGEN + lvl.call("stamina") * 0.06
	attack_power = 1 + lvl.call("attack")
	hint_level = lvl.call("hint")


func _key_hint(keyboard: String, touch: String) -> String:
	return touch if main.touch.enabled else keyboard


func _save_run(source := "manual", quiet := false) -> bool:
	var s: Dictionary = Save.data
	s["player_name"] = player_name
	s["last_character"] = player_char.get("label")
	s["best_caught"] = maxi(Save.get_int("best_caught"), caught)
	s["best_progress"] = maxi(Save.get_int("best_progress"), progress)
	s["best_house"] = maxi(Save.get_int("best_house"), house)
	s["currency"] = currency
	s["upgrades"] = upgrades.duplicate()
	s["current_run"] = {"player_name": player_name, "character": player_char.get("label"), "house": house,
		"caught": caught, "progress": progress, "stage": stage, "lose": lose, "player_hp": hp,
		"boss_hp": lf1_hp, "currency": currency, "online": online != null,
		"timestamp": Time.get_unix_time_from_system(), "source": source}
	var ok := Save.write()
	if not quiet or not ok:
		save_msg = "Saved." if ok else "Save failed."
		save_msg_timer = 1.6
	return ok


func _wall_at(gx: float, gy: float) -> bool:
	var c := int(floor(gx))
	var r := int(floor(gy))
	if c < 0 or c >= D.COLS or r < 0 or r >= D.ROWS:
		return true
	if stage in D.OUTDOOR_STAGES:
		return false
	return D.LEVEL[r][c] == 1


func _can_move(nx: float, ny: float, margin := 0.27) -> bool:
	for o in [Vector2(margin, margin), Vector2(1 - margin, margin), Vector2(margin, 1 - margin), Vector2(1 - margin, 1 - margin)]:
		if _wall_at(nx + o.x, ny + o.y):
			return false
	return true


func _spawn_particles(gx: float, gy: float, c: Array, n := 26) -> void:
	for i in n:
		var ang := randf() * TAU
		var spd := randf_range(0.5, 3.5)
		particles.append({"x": gx * T + T / 2, "y": gy * T + T / 2, "vx": cos(ang) * spd, "vy": sin(ang) * spd - 2.0,
			"life": randf_range(25, 60), "col": c, "r": randi_range(2, 5)})


func _players() -> Array:
	## [x, y, down, who] for everyone in the game; who is "me" or "remote". A friend
	## whose game is not reaching us (app in the background, connection lost) is
	## left out: their position is frozen, so they must not catch the family, scare
	## it or draw LF1 until they are back.
	var out := [[px, py, down, "me"]]
	if _remote_active() and not remote.get("shop", false):
		out.append([remote["x"], remote["y"], remote.get("down", false), "remote"])
	return out


func _remote_active() -> bool:
	return remote != null and remote.get("seen", false) and online != null and online.connected() \
		and online.silent_for() < 4.0


func _alone() -> bool:
	## No friend is playing with us right now: pausing stops the game.
	return online == null or remote == null or not online.connected()


func _reset_player() -> void:
	var sp := D.HOST_SPAWN if is_host else D.GUEST_SPAWN
	px = sp.x; py = sp.y; vx = px; vy = py
	hp = D.PLAYER_HP_MAX; down = false
	hurt_cd = 0.0; atk_cd = 0.0
	stamina = stamina_cap; face = 1
	in_shop = false; visited_shop = false
	lose = false; loss_msg = ""
	particles.clear(); popup_msg = ""; popup_timer = 0.0
	pending_cutscene = null
	shake = Vector2.ZERO; shake_timer = 0.0


# ── world sync (host -> guest) ───────────────────────────────────────────────
func _house_msg(reset: bool) -> Dictionary:
	var rows := []
	for m in members:
		rows.append([snappedf(m["x"], 0.01), snappedf(m["y"], 0.01), int(m["caught"])])
	return {"t": "house", "h": house, "n": house_serial, "r": run_id, "reset": reset, "s": stage, "m": rows}


func _world_msg() -> Dictionary:
	var b = null
	if lf1 != null and stage == "boss":
		b = [snappedf(lf1["x"], 0.01), snappedf(lf1["y"], 0.01), lf1_hp, lf1_max]
	var rows := []
	for m in members:
		rows.append([snappedf(m["x"], 0.01), snappedf(m["y"], 0.01), int(m["fleeing"]), int(m["caught"])])
	return {"t": "w", "s": stage, "h": house, "n": house_serial, "l": int(lose), "lm": loss_msg, "m": rows, "b": b}


func _start_house(index: int, announce := "") -> void:
	house = maxi(1, index)
	house_serial += 1
	if solo_run and house >= 2:
		Save.data["solo_house"] = house   # CONTINUE starts here
		owns_continue = true
	members = D.new_family()
	stage = "family"
	lf1 = null; lf1_hp = 0
	outside_timer = 0.0
	path_key = ""
	_reset_player()
	_recount()
	_say(announce if announce != "" else "House %d: trap the family!" % house, 2.5)
	Sfx.play("house")
	_net_send(_house_msg(true))
	_save_run("new_house", true)


func _enter_stage(new_stage: String, broadcast := true, quiet := false) -> void:
	if new_stage == stage:
		return
	var old := stage
	stage = new_stage
	path_key = ""
	if new_stage in D.OUTDOOR_STAGES and not old in D.OUTDOOR_STAGES:
		px = D.EXIT_CELL.x + (0.0 if is_host else 1.0); py = 16.4
		vx = px; vy = py
	match new_stage:
		"escape":
			_say("Run for the front door!", 3.0)
			if not quiet:
				Sfx.play("alert")
		"outside":
			_say("You made it outside!", 2.0)
			outside_timer = 0.0
			if not quiet:
				Sfx.play("door")
		"boss":
			_say("LF1 is coming!", 2.0)
			if not quiet:
				Sfx.play("boss"); Sfx.buzz(80)
		"postboss":
			if not quiet:
				Sfx.play("win"); Sfx.buzz(150)
			lf1 = null
			if down or hp <= 0:
				down = false; hp = 2
				_popup("Back on your feet!", 2.0)
			visited_shop = false
			_say("LF1 is down. Visit the shop, then go to the next house.", 3.0)
	_save_run("stage_" + new_stage, true)
	if broadcast and is_host:
		_net_send({"t": "stage", "s": new_stage})


func _apply_house(msg: Dictionary) -> void:
	var rows = msg.get("m")
	if not (rows is Array) or rows.size() != D.FAMILY.size():
		return
	var new_house := maxi(1, int(D.num(msg.get("h"), 1, 1, 10000)))
	var n = msg.get("n")     # house serial (PC hosts don't send it)
	var new_serial := int(n) if (n is int or n is float) else -1
	# fresh: a new house, a restarted run or our first house. Otherwise this is a
	# resync after a reconnect: keep our position and what we already sold.
	var fresh: bool = msg.get("reset", false) or not synced or new_house != house \
		or (new_serial >= 0 and new_serial != house_serial)
	if new_serial >= 0:
		house_serial = new_serial
	if msg.get("r") is String:
		run_id = str(msg["r"]).substr(0, 16)
	world_mismatch_since = 0.0
	if fresh:
		_reset_player()
	house = new_house
	if fresh or members.size() != D.FAMILY.size():
		var ms := []
		for i in D.FAMILY.size():
			var r = rows[i]
			if r is Array and r.size() >= 2:
				ms.append(D.new_member(D.FAMILY[i], D.num(r[0], 1.0), D.num(r[1], 1.0), bool(r[2]) if r.size() > 2 else false))
		members = ms if ms.size() == D.FAMILY.size() else D.new_family()
		_restore_sold()   # rejoining the same house: what we sold stays sold
	else:
		for i in members.size():
			var r = rows[i]
			if r is Array and r.size() >= 2:
				var m: Dictionary = members[i]
				m["x"] = D.num(r[0], m["x"]); m["y"] = D.num(r[1], m["y"])
				if r.size() > 2:
					m["caught"] = bool(r[2])
	var st = msg.get("s")
	if not (st in ["family", "escape", "outside", "boss", "postboss"]):
		st = "family"
	if fresh:
		lf1 = null
		stage = "family"
	if st != stage:
		_enter_stage(st, false, fresh)   # quiet while catching up (joining mid-game)
	if stage == "family" and down:   # knocked down in a run the host has since restarted
		down = false; hp = D.PLAYER_HP_MAX
	_recount()
	if fresh:
		_say("House %d: trap the family!" % house, 2.5)
		Sfx.play("house")
	synced = true


func _apply_world(msg: Dictionary) -> void:
	if not synced:
		return
	var n = msg.get("n")
	var mismatch: bool = int(D.num(msg.get("h"), 0, 0, 10000)) != house \
		or ((n is int or n is float) and int(n) != house_serial)
	if mismatch:
		# A new house is on its way (it comes in the same batch). If it still has not
		# arrived after a while it was lost during a reconnect: rebuild from this.
		var now := Time.get_ticks_msec() / 1000.0
		if world_mismatch_since == 0.0:
			world_mismatch_since = now
			return
		if now - world_mismatch_since < 1.5:
			return
		var wrows = msg.get("m")
		if not (wrows is Array) or wrows.size() != D.FAMILY.size():
			return
		var rows3 := []
		for r in wrows:
			rows3.append([r[0], r[1], r[3]] if r is Array and r.size() >= 4 else [1.0, 1.0, false])
		_apply_house({"t": "house", "h": msg.get("h"), "n": n, "reset": true, "s": msg.get("s"), "m": rows3})
	world_mismatch_since = 0.0
	var st = msg.get("s")
	if st in ["family", "escape", "outside", "boss", "postboss"] and st != stage:
		_enter_stage(st, false)
	var rows = msg.get("m")
	if rows is Array and rows.size() == members.size():
		for i in members.size():
			var r = rows[i]
			if not (r is Array) or r.size() < 4:
				continue
			var m: Dictionary = members[i]
			m["x"] = D.num(r[0], m["x"]); m["y"] = D.num(r[1], m["y"])
			m["fleeing"] = bool(r[2])
			if r[3] and not m["caught"]:
				m["caught"] = true
		_recount()
	var b = msg.get("b")
	if b is Array and b.size() >= 4 and stage == "boss":
		var bx := D.num(b[0], 10.0)
		var by := D.num(b[1], 3.0)
		if lf1 == null:
			lf1 = {"x": bx, "y": by, "vis_x": bx, "vis_y": by}
		lf1["x"] = bx; lf1["y"] = by
		lf1_hp = int(D.num(b[2], 0, 0, 999)); lf1_max = maxi(1, int(D.num(b[3], 1, 1, 999)))
	elif b == null:
		lf1 = null
	var l := bool(msg.get("l", 0))
	if l and not lose:
		lose = true
		if world_seen:
			Sfx.play("lose"); Sfx.buzz(200)
		loss_msg = str(msg.get("lm", "The trap has failed.")).substr(0, 80)
		in_shop = false
	elif not l and lose:
		lose = false
	world_seen = true


func _lf1_to_solo() -> void:
	## The friend is gone mid-fight: LF1 back to solo strength, same share of HP left.
	if lf1 == null or lf1_hp <= 0 or not lf1_coop:
		return
	var solo_max := 8 + (house - 1) * 2
	lf1_hp = clampi(int(ceil(float(lf1_hp) * solo_max / maxi(1, lf1_max))), 1, solo_max)
	lf1_max = solo_max
	lf1_coop = false


func _become_solo(reason: String) -> void:
	if online != null:
		online.close()
	online = null
	remote = null
	var had_house := synced and members.size() == D.FAMILY.size()
	is_host = true
	synced = true
	if not had_house:   # the host left before sending its house: start one of our own
		_start_house(maxi(1, house))
	elif stage == "boss" and lf1 == null:
		_spawn_lf1()
	elif stage == "boss":
		lf1_coop = lf1_max > 8 + (house - 1) * 2   # the host's LF1 had co-op HP
		_lf1_to_solo()
	_popup(reason + " Continuing solo.", 3.5)


# ── host-side rules ──────────────────────────────────────────────────────────
func _trap_member(m: Dictionary, by_me: bool) -> void:
	m["caught"] = true
	_recount()
	Sfx.play("catch"); Sfx.buzz(30)
	_spawn_particles(m["x"], m["y"], m["col"])
	_shake(3, 8)
	var who = player_name if by_me else (partner_name() if partner_name() != null else "Your friend")
	_net_send({"t": "ev", "k": "caught", "mid": m["id"], "by": who, "g": int(not by_me)})   # g: the guest did it
	if online == null and not Save.data.get("skip_cutscenes", false):
		pending_cutscene = m
	_popup("%s trapped %s!" % [who, m["name"]] if online != null else "%s has been trapped. Sell them later." % m["name"], 3.0)
	_save_run("auto", true)


func _spawn_lf1() -> void:
	var coop := remote != null
	var target = _players()[0]
	for p in _players():
		if p[1] < target[1]:
			target = p   # whoever is furthest north
	var spawn_c := clampi(int(target[0]), 2, D.COLS - 3)
	if absi(spawn_c - int(target[0])) < 3:
		spawn_c = clampi(spawn_c + 6, 2, D.COLS - 3)
	lf1 = {"x": float(spawn_c), "y": 3.0, "vis_x": float(spawn_c), "vis_y": 3.0}
	lf1_max = int((8 + (house - 1) * 2) * (1.5 if coop else 1.0))
	lf1_hp = lf1_max
	lf1_coop = coop
	_say("LF1 spotted you!", 2.2)


func _damage_lf1(amount: int, by_me: bool) -> void:
	if lf1 == null or lf1_hp <= 0:
		return
	lf1_hp = maxi(0, lf1_hp - amount)
	Sfx.play("hit"); Sfx.buzz(25)
	var who = "You" if by_me else (partner_name() if partner_name() != null else "Your friend")
	_say("%s hit LF1 for %d!" % [who, amount], 1.2)
	_shake(3, 6)
	_net_send({"t": "ev", "k": "boss_hit", "by": player_name if by_me else who, "g": int(not by_me), "dmg": amount})
	if lf1_hp <= 0:
		_enter_stage("postboss")
		_save_run("boss_win", true)


func _do_action(action: String, ax: float, ay: float, by_me: bool) -> void:
	## Host/solo: run a player action after checking it is allowed.
	match action:
		"door":
			if stage == "escape" and Vector2(ax, ay).distance_to(D.EXIT_CELL) < 1.6:
				_enter_stage("outside")
		"next":
			if stage == "postboss" and not lose and Vector2(ax, ay).distance_to(D.NEXT_HOUSE_CELL) < 1.7:
				var who: String = "" if by_me else "%s opened the next house. " % (partner_name() if partner_name() != null else "Your friend")
				_start_house(house + 1, "%sHouse %d: trap the family!" % [who, house + 1])
		"restart":
			if lose:
				Save.data["runs_played"] = Save.get_int("runs_played") + 1
				_start_house(1, "New run! House 1: trap the family!")
		"defeat":
			if not lose:
				var who = "You" if by_me else (partner_name() if partner_name() != null else "Your friend")
				_set_lose("%s gave up." % who)


func _request_action(action: String) -> void:
	if is_host:
		_do_action(action, px, py, true)
	else:
		_net_send({"t": "act", "a": action})


func _set_lose(msg: String) -> void:
	if not lose:
		Sfx.play("lose"); Sfx.buzz(200)
	lose = true; loss_msg = msg; in_shop = false
	if solo_run and owns_continue:
		Save.data["solo_house"] = 0   # the run is over: nothing to continue
	_save_run("lose", true)


func _nearest_alive(x: float, y: float):
	var best = null
	var bd := 1e9
	for p in _players():
		if p[2]:
			continue
		var d := Vector2(p[0], p[1]).distance_to(Vector2(x, y))
		if d < bd:
			bd = d; best = p
	return best


func _host_update_members(fs: float) -> void:
	for m in members:
		if m["caught"]:
			continue
		var near = _nearest_alive(m["x"], m["y"])
		var d: float = Vector2(near[0], near[1]).distance_to(Vector2(m["x"], m["y"])) if near != null else 99.0
		var fspd: float = D.FLEE_SPEED * float(m["speed_mult"]) * fs
		if d < D.FLEE_RADIUS:
			m["fleeing"] = true
			var flee_ang: float = atan2(m["y"] - near[1], m["x"] - near[0]) + randf_range(-0.35, 0.35)
			var fdx := cos(flee_ang) * fspd
			var fdy := sin(flee_ang) * fspd
			var moved := false
			if _can_move(m["x"] + fdx, m["y"]):
				m["x"] += fdx; moved = true
			if _can_move(m["x"], m["y"] + fdy):
				m["y"] += fdy; moved = true
			if not moved:
				for alt in [flee_ang + PI / 2, flee_ang - PI / 2, flee_ang + PI, flee_ang + randf_range(-1, 1)]:
					var adx := cos(alt) * fspd
					var ady := sin(alt) * fspd
					if _can_move(m["x"] + adx, m["y"] + ady):
						m["x"] += adx; m["y"] += ady
						break
		else:
			m["fleeing"] = false
			m["move_timer"] -= fs
			if m["move_timer"] <= 0:
				var ang2 := randf() * TAU
				var rspd := randf_range(D.ROAM_MIN, D.ROAM_MAX)
				m["vx2"] = cos(ang2) * rspd; m["vy2"] = sin(ang2) * rspd
				m["move_timer"] = randf_range(60, 220)
			var nx2: float = m["x"] + m["vx2"] * fs
			var ny2: float = m["y"] + m["vy2"] * fs
			if _can_move(nx2, m["y"]):
				m["x"] = nx2
			else:
				m["vx2"] *= -1; m["move_timer"] = 0
			if _can_move(m["x"], ny2):
				m["y"] = ny2
			else:
				m["vy2"] *= -1; m["move_timer"] = 0


func _host_check_catches() -> void:
	if stage != "family":
		return
	for p in _players():
		if p[2]:
			continue
		for m in members:
			if not m["caught"] and Vector2(p[0], p[1]).distance_to(Vector2(m["x"], m["y"])) < D.CATCH_RADIUS:
				_trap_member(m, p[3] == "me")
				break
	if caught >= D.TOTAL_MEMBERS and stage == "family" and pending_cutscene == null:
		_enter_stage("escape")
		_save_run("family_clear", true)


func _host_update_boss(fs: float) -> void:
	if lf1 == null:
		_spawn_lf1()
	if lf1_hp <= 0:
		return
	var t = _nearest_alive(lf1["x"], lf1["y"])
	if t == null:
		return
	var speed: float = (D.LF1_SPEED + minf(D.LF1_SPEED_BONUS_MAX, (house - 1) * D.LF1_SPEED_PER_HOUSE)) * fs
	var ang: float = atan2(t[1] - lf1["y"], t[0] - lf1["x"])
	var sx := cos(ang) * speed
	var sy := sin(ang) * speed
	if _can_move(lf1["x"] + sx, lf1["y"]):
		lf1["x"] += sx
	if _can_move(lf1["x"], lf1["y"] + sy):
		lf1["y"] += sy


func _local_hurt_check(dt: float) -> void:
	hurt_cd = maxf(0.0, hurt_cd - dt)
	if stage != "boss" or lf1 == null or lf1_hp <= 0 or down or lose:
		return
	if Vector2(px, py).distance_to(Vector2(lf1["x"], lf1["y"])) < 0.95 and hurt_cd <= 0:
		hp -= 1
		hurt_cd = 1.15
		_shake(4, 10)
		_say("LF1 hit you!", 1.1)
		if hp > 0:
			Sfx.play("hurt"); Sfx.buzz(120)
		else:
			if online != null or remote != null:   # solo: game over follows, with its own sound
				Sfx.play("down"); Sfx.buzz(350)
		if hp <= 0:
			hp = 0
			if online == null and remote == null:
				_set_lose("LF1 caught you.")
			else:
				down = true
				_say("You're down! Your friend has to beat LF1.", 3.0)


# ── shop ─────────────────────────────────────────────────────────────────────
func _shop_cost(key: String) -> int:
	var lvl := int(upgrades.get(key, 0))
	var bs: Array = {"speed": [18, 10], "stamina": [18, 10], "attack": [24, 14], "hint": [12, 8]}[key]
	return bs[0] + lvl * bs[1]


func _buy_upgrade(key: String, label: String) -> void:
	var cost := _shop_cost(key)
	if currency < cost:
		save_msg = "Not enough coins."; save_msg_timer = 1.5
		return
	currency -= cost
	Sfx.play("buy")
	upgrades[key] = int(upgrades.get(key, 0)) + 1
	_recompute_stats()
	_save_run("buy_" + key, true)
	save_msg = "Bought %s (Lv %d)." % [label, upgrades[key]]; save_msg_timer = 1.5


func _sold_key() -> String:
	## Guest: which host house our "sold" marks belong to.
	return "%s:%d" % [run_id, house_serial] if run_id != "" and not is_host else ""


func _restore_sold() -> void:
	var key := _sold_key()
	if key == "" or str(Save.data.get("sold_key", "")) != key:
		return
	var ids: Array = Save.data.get("sold_ids", [])
	for m in members:
		if str(m["id"]) in ids:
			m["sold"] = true


func _sell_caught_family() -> void:
	var sold := []
	for m in members:
		if m["caught"] and not m.get("sold", false):
			sold.append(m)
	if sold.is_empty():
		save_msg = "Nothing left to sell."; save_msg_timer = 1.5
		return
	var value := 0
	for m in sold:
		value += int(m.get("sell_value", D.PER_CATCH))
		m["sold"] = true
	currency += value
	Sfx.play("coins")
	if _sold_key() != "":   # remembered, so leaving and rejoining cannot sell them again
		Save.data["sold_key"] = _sold_key()
		Save.data["sold_ids"] = members.filter(func(mm): return mm.get("sold", false)).map(func(mm): return str(mm["id"]))
	_save_run("sell_family", true)
	save_msg = "Sold %d family for %d coins." % [sold.size(), value]; save_msg_timer = 2.0


func _leave_shop() -> void:
	in_shop = false
	visited_shop = true
	_say(_key_hint("Walk to the next house and press E.", "Walk to the next house and tap NEXT."), 2.0)
	_save_run("leave_shop", true)


func _leave_to_menu() -> void:
	_save_run("menu", true)
	finish("menu")


func _use_label():
	if lose or down or in_shop or not synced:
		return null
	var p := Vector2(px, py)
	if stage == "escape" and p.distance_to(D.EXIT_CELL) < 1.2:
		return "OPEN"
	if stage == "postboss" and p.distance_to(D.SHOP_CELL) < 1.2:
		return "SHOP"
	if stage == "postboss" and p.distance_to(D.NEXT_HOUSE_CELL) < 1.3:
		return "NEXT"
	return null


# ── input ────────────────────────────────────────────────────────────────────
func back() -> void:
	if finished:
		return
	if paused:
		paused = false
	elif in_shop:
		_leave_shop()
	elif lose:
		_leave_to_menu()
	else:
		paused = true


func app_paused() -> void:
	if finished:
		return
	_save_run("background", true)
	if _alone():
		paused = true
	main.touch.reset()


func _unhandled_input(event: InputEvent) -> void:
	if cutscene != null:
		return
	var k := key_pressed(event)
	if k != KEY_NONE:
		_on_key(k)
		return
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		var pos := pos_of(event)
		var hit := ""
		for name in rects:
			if rects[name].has_point(pos):
				hit = name
		if hit != "":
			_on_click(hit)


func _on_key(k: int) -> void:
	if paused:
		match k:
			KEY_ESCAPE: paused = false
			KEY_M: _leave_to_menu()
			KEY_Q:
				_save_run("exit", true); main.quit()
			KEY_C:
				Save.data["skip_cutscenes"] = not Save.data.get("skip_cutscenes", false); Save.write()
		return
	if in_shop:
		match k:
			KEY_ESCAPE, KEY_E: _leave_shop()
			KEY_S: _sell_caught_family()
			KEY_1, KEY_KP_1: _buy_upgrade("speed", "Speed")
			KEY_2, KEY_KP_2: _buy_upgrade("stamina", "Stamina")
			KEY_3, KEY_KP_3: _buy_upgrade("attack", "Attack")
			KEY_4, KEY_KP_4: _buy_upgrade("hint", "Hint")
		return
	if lose:
		if k == KEY_R:
			actions["restart"] = true
		elif k == KEY_ESCAPE:
			_leave_to_menu()
		return
	match k:
		KEY_ESCAPE: paused = true
		KEY_E: actions["use"] = true
		KEY_SPACE: actions["attack"] = true


func _on_click(hit: String) -> void:
	if paused:
		match hit:
			"p_resume": paused = false
			"p_save":
				_save_run("manual"); _popup("Game saved.", 1.5)
			"p_cut":
				Save.data["skip_cutscenes"] = not Save.data.get("skip_cutscenes", false); Save.write()
			"p_sound":
				Save.data["sound"] = not Save.data.get("sound", true); Save.write()
			"p_defeat":
				if not lose:
					paused = false
					actions["defeat"] = true
			"p_menu": _leave_to_menu()
			"p_quit":
				_save_run("exit", true); main.quit()
		return
	if lose and not in_shop and hit in ["l_restart", "l_menu"]:
		if hit == "l_restart":
			actions["restart"] = true
		else:
			_leave_to_menu()
		return
	if in_shop:
		if hit == "sell":
			_sell_caught_family()
		elif hit == "leave_shop":
			_leave_shop()
		elif hit.begins_with("buy_"):
			_buy_upgrade(hit.substr(4), hit.substr(4).capitalize())
		return
	match hit:
		"save":
			_save_run("manual"); _popup("Game saved.", 1.5)
		"menu": paused = true
		"quit":
			_save_run("exit", true); main.quit()
		"defeat":
			if not lose:
				actions["defeat"] = true


# ── main loop ────────────────────────────────────────────────────────────────
func _process(delta: float) -> void:
	if DrawLayer.measure:   # tests: time the game logic
		var t := Time.get_ticks_usec()
		_tick(delta)
		DrawLayer.logic_usec += Time.get_ticks_usec() - t
	else:
		_tick(delta)


func _tick(delta: float) -> void:
	if online != null and not is_instance_valid(online):   # closed while quitting
		online = null
	var dt := minf(0.1, delta)
	# the objective banner fades (about 0.3 s) while a player is under it, at any frame rate
	banner_alpha = lerpf(banner_alpha, 0.22 if banner_under else 1.0, 1.0 - exp(-8.0 * dt))
	var fs := dt * 60.0     # the PC version's speeds are per 60 fps frame
	tick += fs
	var simulate := not (paused and _alone())

	_network_in()
	if finished:
		return

	# capture cutscene (solo only): the game waits while it plays
	if cutscene != null:
		hud.queue_redraw()
		return
	if pending_cutscene != null:
		var m = pending_cutscene
		pending_cutscene = null
		cutscene = preload("res://scripts/cutscene.gd").new().setup(player_char, m)
		cutscene.finished_playing.connect(_on_cutscene_done)
		add_child(cutscene)
		main.touch.active = false
		return

	# touch controls
	var touch: TouchControls = main.touch
	var touch_live := not (paused or in_shop or lose)
	if not touch_live:
		touch.reset()
	touch.active = touch_live
	for a in touch.take_actions():
		actions[a] = true

	var dx := 0.0
	var dy := 0.0
	var sprint := false
	if bot.is_valid():
		var r: Array = bot.call(self)
		dx = r[0]; dy = r[1]; sprint = r[2]
		for a in r[3]:
			actions[a] = true
	elif not paused:
		if Input.is_physical_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT): dx -= 1
		if Input.is_physical_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT): dx += 1
		if Input.is_physical_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP): dy -= 1
		if Input.is_physical_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN): dy += 1
		sprint = Input.is_key_pressed(KEY_SHIFT)
		if dx == 0 and dy == 0 and touch.vec != Vector2.ZERO:
			dx = touch.vec.x; dy = touch.vec.y
		if touch.sprinting():
			# Holding RUN sprints; after running dry, rest until a third of the
			# stamina is back instead of stuttering.
			if stamina <= 0.5:
				sprint_lock = true
			elif stamina >= stamina_cap * 0.33:
				sprint_lock = false
			sprint = not sprint_lock

	# actions
	if actions.has("restart") and lose:
		_request_action("restart")
	if actions.has("defeat") and not lose:
		_request_action("defeat")
	if actions.has("use") and not lose and not down and synced:
		var p := Vector2(px, py)
		if stage == "escape" and p.distance_to(D.EXIT_CELL) < 1.2:
			_request_action("door")
		elif stage == "postboss" and p.distance_to(D.SHOP_CELL) < 1.2:
			in_shop = true
			_say("Welcome to the shop.", 1.5)
		elif stage == "postboss" and p.distance_to(D.NEXT_HOUSE_CELL) < 1.3:
			_request_action("next")
			if not is_host:
				_say("Opening the next house...", 1.5)
	if actions.has("attack") and stage == "boss" and not lose and not down and lf1 != null and lf1_hp > 0:
		if atk_cd <= 0 and Vector2(px, py).distance_to(Vector2(lf1["x"], lf1["y"])) < 1.35:
			atk_cd = 0.45
			if is_host:
				_damage_lf1(attack_power, true)
			else:
				_net_send({"t": "atk", "p": attack_power})
				_shake(2, 4)
	actions.clear()

	# simulation
	leg_s = 0.0; arm_s = 0.0; bob = 0.0
	moving = false
	if simulate:
		atk_cd = maxf(0.0, atk_cd - dt)
		remote_atk_cd = maxf(0.0, remote_atk_cd - dt)
		if not in_shop and not lose and not down:
			var len := Vector2(dx, dy).length()
			if len > 0:
				dx /= len; dy /= len
				if dx != 0:
					face = 1 if dx > 0 else -1
			var is_moving := len > 0
			var sprinting := sprint and is_moving and stamina > 0
			var spd: float
			if sprinting:
				stamina = maxf(0.0, stamina - D.STAMINA_DRAIN * fs); spd = sprint_speed
			else:
				stamina = minf(stamina_cap, stamina + stamina_regen * fs); spd = walk_speed
				if stamina < 10:
					spd *= 0.7
			if is_moving:
				# in steps of at most 0.3 tiles: one long frame (a hitch) while sprinting
				# with speed upgrades must not jump over a wall
				var step := spd * fs
				var n := maxi(1, ceili(step / 0.3))
				var sub := step / n
				for i in n:
					if _can_move(px + dx * sub, py): px += dx * sub
					if _can_move(px, py + dy * sub): py += dy * sub
				moving = true
				var frac := spd / maxf(0.001, sprint_speed)
				leg_s = sin(tick * 0.5) * frac * 1.8
				arm_s = sin(tick * 0.5 + PI) * frac * 1.4
				bob = int(absf(sin(tick * 0.5)) * 3 * frac)
				if sprinting:
					sprint_shake += fs
					if sprint_shake >= 6:
						sprint_shake = 0
						_shake(1, 3)
		vx = D.lerp_frames(vx, px, D.LERP_SPEED, fs); vy = D.lerp_frames(vy, py, D.LERP_SPEED, fs)

		if is_host and synced:
			if not lose:
				if stage == "family":
					_host_update_members(fs)
					_host_check_catches()
				elif stage == "outside":
					outside_timer += dt
					if outside_timer >= 1.1:
						_enter_stage("boss")
						_spawn_lf1()
				elif stage == "boss":
					_host_update_boss(fs)
				if stage == "boss" and online != null and remote != null:
					if down and remote.get("down", false):
						_set_lose("LF1 got both of you.")
				elif stage == "boss" and down and remote == null:
					_set_lose("LF1 caught you.")
		elif not is_host and synced and stage == "family" and not down and not lose:
			# Guest: claim catches we can see; the host confirms them.
			var now := Time.get_ticks_msec() / 1000.0
			for m in members:
				if not m["caught"] and Vector2(px, py).distance_to(Vector2(m["x"], m["y"])) < D.CATCH_RADIUS:
					if now - float(claims.get(m["id"], 0.0)) > 0.3:
						claims[m["id"]] = now
						_net_send({"t": "claim", "mid": m["id"]})
					break
		_local_hurt_check(dt)

		for m in members:
			if not m["caught"]:
				m["alert_anim"] = minf(30, m["alert_anim"] + 3 * fs) if m["fleeing"] else maxf(0, m["alert_anim"] - 2 * fs)
			var k := D.LERP_SPEED if is_host else 0.25
			m["vis_x"] = D.lerp_frames(m["vis_x"], m["x"], k, fs)
			m["vis_y"] = D.lerp_frames(m["vis_y"], m["y"], k, fs)
		if lf1 != null:
			var k := 0.18 if is_host else 0.25
			lf1["vis_x"] = D.lerp_frames(lf1["vis_x"], lf1["x"], k, fs)
			lf1["vis_y"] = D.lerp_frames(lf1["vis_y"], lf1["y"], k, fs)
		if remote != null and remote["seen"]:
			remote["vx"] = D.lerp_frames(remote["vx"], remote["x"], 0.3, fs)
			remote["vy"] = D.lerp_frames(remote["vy"], remote["y"], 0.3, fs)
		if shake_timer > 0:
			shake_timer -= fs
		else:
			shake = Vector2.ZERO
		var alive := []
		for p in particles:
			p["x"] += p["vx"] * fs; p["y"] += p["vy"] * fs; p["vy"] += 0.14 * fs; p["life"] -= fs
			if p["life"] > 0:
				alive.append(p)
		particles = alive

	popup_timer = maxf(0.0, popup_timer - dt)
	save_msg_timer = maxf(0.0, save_msg_timer - dt)
	stage_msg_timer = maxf(0.0, stage_msg_timer - dt)
	var here := Vector2(px, py)
	if stage == "escape" and stage_msg_timer <= 0 and here.distance_to(D.EXIT_CELL) < 1.2:
		_say(_key_hint("Press E to open the door.", "Tap OPEN to open the door."), 0.4)
	elif stage == "postboss" and stage_msg_timer <= 0 and not in_shop:
		if here.distance_to(D.SHOP_CELL) < 1.2:
			_say(_key_hint("Press E to open the shop.", "Tap SHOP to open the shop."), 0.4)
		elif here.distance_to(D.NEXT_HOUSE_CELL) < 1.3:
			_say(_key_hint("Press E to start the next house.", "Tap NEXT to start the next house."), 0.4)

	# network out
	if online != null and online.connected():
		net_state_timer += dt
		if net_state_timer >= D.NET_STATE_INTERVAL:
			net_state_timer = 0.0
			_net_send({"t": "st", "x": snappedf(px, 0.01), "y": snappedf(py, 0.01), "f": face, "mv": int(moving),
				"hp": hp, "dn": int(down), "shop": int(in_shop)}, "st")
		if is_host:
			net_world_timer += dt
			if net_world_timer >= D.NET_WORLD_INTERVAL:
				net_world_timer = 0.0
				_net_send(_world_msg(), "w")

	autosave_timer += dt
	if autosave_timer >= 30.0:
		_save_run("autosave", true); autosave_timer = 0.0

	# touch buttons for this frame
	var items := []
	if not (paused or in_shop or lose or down):
		items.append(["run", "RUN"])
		if stage == "boss" and lf1 != null and lf1_hp > 0:
			items.append(["attack", "HIT"])
		var label = _use_label()
		if label != null:
			items.append(["use", label])
	touch.set_buttons(items)

	# drawing
	var map_key := ("yard" if stage in D.OUTDOOR_STAGES else "house") + ("_next" if stage == "postboss" else "") + ("_door" if stage == "escape" else "")
	if map_key != map_drawn_for:
		map_drawn_for = map_key
		map_layer.queue_redraw()
	map_layer.position = shake
	world.position = shake
	world.queue_redraw()
	hud.queue_redraw()
	fog.visible = not in_shop and not lose
	if fog.visible:
		var viewers := [Vector2(vx, vy)]
		if remote != null and remote["seen"] and not remote.get("shop", false):
			viewers.append(Vector2(remote["vx"], remote["vy"]))
		fog_mat.set_shader_parameter("light0", viewers[0] * T + Vector2(T / 2, T / 2))
		fog_mat.set_shader_parameter("light1", viewers[-1] * T + Vector2(T / 2, T / 2))
		fog_mat.set_shader_parameter("lights", viewers.size())


func _on_cutscene_done() -> void:
	cutscene.queue_free()
	cutscene = null
	if caught >= D.TOTAL_MEMBERS and stage == "family":
		_enter_stage("escape")


func _network_in() -> void:
	if online == null:
		return
	if stage_msg_timer <= 0 and (online.offline or (online.lost and not is_host)):
		_say("No connection. Reconnecting..." if online.offline else "Waiting for %s to come back..." % (partner_name() if partner_name() != null else "the host"), 0.5)
	for msg in online.poll():
		var t = msg.get("t")
		if t == "_joined":
			remote = {"id": msg.get("id"), "name": str(msg.get("name", "Friend")).substr(0, 24),
				"character": msg.get("character") if msg.get("character") is Dictionary else {},
				"x": -5.0, "y": -5.0, "vx": -5.0, "vy": -5.0, "face": 1, "moving": false,
				"hp": D.PLAYER_HP_MAX, "down": false, "shop": false, "seen": false}
			_popup("%s joined!" % remote["name"], 2.5)
			Sfx.play("join")
			if is_host:
				_net_send(_house_msg(false))
				_net_send(_world_msg(), "w")
		elif t == "_left":
			if is_host:
				remote = null
				_lf1_to_solo()
				_popup("%s Room %s stays open." % [msg.get("reason", "Your friend left."), online.room], 3.5)
			else:
				_become_solo(str(msg.get("reason", "The host left.")))
				return
		elif t == "_offline":
			_popup("Connection lost. Reconnecting...", 2.5)
		elif t == "_lost":
			if remote != null and not online.offline:
				_popup("%s Waiting for them to come back." % msg.get("reason", "Your friend lost the connection."), 3.0)
		elif t == "_resumed":
			Sfx.play("join")
			if remote != null:
				_popup("%s is back!" % remote["name"] if is_host else "Reconnected to %s!" % remote["name"], 2.5)
			if is_host:   # they may have missed a stage or a new house
				_net_send(_house_msg(false))
				_net_send(_world_msg(), "w")
		elif t == "_error":
			_become_solo(str(msg.get("message", "Connection lost.")))
			return
		elif t == "st" and remote != null:
			var r: Dictionary = remote
			r["x"] = D.num(msg.get("x"), r["x"]); r["y"] = D.num(msg.get("y"), r["y"])
			if not r["seen"]:
				r["vx"] = r["x"]; r["vy"] = r["y"]; r["seen"] = true
			r["face"] = -1 if msg.get("f") == -1 else 1
			r["moving"] = bool(msg.get("mv", 0)); r["down"] = bool(msg.get("dn", 0)); r["shop"] = bool(msg.get("shop", 0))
			r["hp"] = int(D.num(msg.get("hp"), D.PLAYER_HP_MAX, 0, 99))
		elif t == "house" and not is_host:
			_apply_house(msg)
		elif t == "w" and not is_host:
			_apply_world(msg)
		elif t == "stage" and not is_host and synced:
			if msg.get("s") in ["family", "escape", "outside", "boss", "postboss"]:
				_enter_stage(msg["s"], false)
		elif t == "ev" and not is_host:
			var k = msg.get("k")
			var by := str(msg.get("by", "Your friend")).substr(0, 24)
			# "g" says whether we (the guest) did it; PC hosts don't send it, so fall back
			# to the name (wrong only when both players have the same name)
			var g = msg.get("g")
			var mine: bool = (int(g) == 1) if (g is int or g is float) else (by == player_name)
			if mine:
				by = "You"
			if k == "caught":
				for m in members:
					if m["id"] == msg.get("mid"):
						m["caught"] = true
						_recount()
						Sfx.play("catch"); Sfx.buzz(30)
						_spawn_particles(m["x"], m["y"], m["col"]); _shake(3, 8)
						_popup("%s trapped %s!" % [by, m["name"]], 3.0)
						break
			elif k == "boss_hit":
				_say("%s hit LF1 for %d!" % [by, int(D.num(msg.get("dmg"), 1, 0, 99))], 1.2)
				Sfx.play("hit"); Sfx.buzz(25)
				_shake(3, 6)
		elif is_host and remote != null:
			if t == "claim":
				for m in members:
					if m["id"] == msg.get("mid"):
						if not m["caught"] and stage == "family" and not remote["down"] \
								and Vector2(remote["x"], remote["y"]).distance_to(Vector2(m["x"], m["y"])) < D.CLAIM_SLACK:
							_trap_member(m, false)
						break
			elif t == "atk":
				if stage == "boss" and lf1 != null and remote_atk_cd <= 0 and not remote["down"] \
						and Vector2(remote["x"], remote["y"]).distance_to(Vector2(lf1["x"], lf1["y"])) < D.ATTACK_SLACK:
					remote_atk_cd = 0.4
					_damage_lf1(int(D.num(msg.get("p"), 1, 1, 30)), false)
			elif t == "act" and msg.get("a") in ["door", "next", "restart", "defeat"]:
				_do_action(msg["a"], remote["x"], remote["y"], false)


# ── drawing ──────────────────────────────────────────────────────────────────
func _draw_map(ci: CanvasItem) -> void:
	ci.draw_rect(Rect2(-20, -20, D.WIN_W + 40, D.WIN_H + 40), Gfx.col(D.C_BG))
	if stage in D.OUTDOOR_STAGES:
		Gfx.draw_yard(ci, HUD)
		_draw_marker(ci, D.SHOP_CELL, "shop")
		if stage == "postboss":
			_draw_marker(ci, D.NEXT_HOUSE_CELL, "next")
	else:
		Gfx.draw_house(ci, HUD)
		if stage == "escape":
			_draw_marker(ci, D.EXIT_CELL, "door")


func _draw_marker(ci: CanvasItem, cell: Vector2, kind: String) -> void:
	var x := cell.x * T
	var y := cell.y * T + HUD
	var c := func(a): return Gfx.col(a)
	match kind:
		"door":
			Gfx.ellipse(ci, Rect2(x - 12, y - 12, T + 24, T + 24), Gfx.col([255, 220, 90], 80))
			Gfx.rrect(ci, Rect2(x + 10, y + 6, T - 20, T - 8), c.call([88, 46, 28]), 5)
			Gfx.rrect(ci, Rect2(x + 14, y + 10, T - 28, T - 16), c.call([190, 150, 70]), 4, 2)
			ci.draw_circle(Vector2(x + T - 18, y + T / 2), 3, c.call([235, 200, 100]))
		"shop":
			Gfx.ellipse(ci, Rect2(x - 15, y - 15, T + 30, T + 30), Gfx.col([180, 220, 255], 55))
			Gfx.rrect(ci, Rect2(x + 4, y + 4, T - 8, T - 8), c.call([34, 42, 58]), 6)
			Gfx.rrect(ci, Rect2(x + 8, y + 8, T - 16, 12), c.call([80, 120, 170]), 4)
			Gfx.rrect(ci, Rect2(x + 10, y + 12, T - 20, 8), c.call([190, 220, 255]), 3)
			Gfx.rrect(ci, Rect2(x + 14, y + 20, T - 28, T - 24), c.call([74, 52, 30]), 4)
			Gfx.rrect(ci, Rect2(x + 18, y + 24, T - 36, T - 32), c.call([220, 210, 160]), 4, 2)
			Gfx.text_center(ci, "BUY / SELL", x + T / 2, y - 18, Gfx.S_SMALL, c.call([255, 235, 160]))
		"next":
			Gfx.ellipse(ci, Rect2(x - 19, y - 19, T + 38, T + 38), Gfx.col([255, 220, 120], 70))
			Gfx.rrect(ci, Rect2(x + 8, y + 10, T - 16, T - 12), c.call([72, 58, 46]), 6)
			Gfx.rrect(ci, Rect2(x + 12, y + 14, T - 24, T - 20), c.call([205, 180, 110]), 5, 2)
			var door := Rect2(x + 18, y + 20, T - 36, T - 24)
			Gfx.rrect(ci, door, c.call([120, 86, 54]), 4)
			ci.draw_circle(Vector2(door.end.x - 4, door.get_center().y), 3, c.call([240, 215, 120]))
			Gfx.text_center(ci, "NEXT HOUSE", x + T / 2, y - 20, Gfx.S_SMALL, c.call([255, 230, 140]))


func _find_path(start: Vector2i, goal: Vector2i) -> Array:
	if start == goal:
		return [start]
	var q := [start]
	var prev := {start: null}
	var head := 0
	var outdoor: bool = stage in D.OUTDOOR_STAGES
	while head < q.size():
		var cur: Vector2i = q[head]
		head += 1
		if cur == goal:
			break
		for d in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var n: Vector2i = cur + d
			if n.x < 0 or n.x >= D.COLS or n.y < 0 or n.y >= D.ROWS or prev.has(n):
				continue
			if not outdoor and D.LEVEL[n.y][n.x] == 1:
				continue
			prev[n] = cur
			q.append(n)
	if not prev.has(goal):
		return []
	var out := []
	var c = goal
	while c != null:
		out.append(c)
		c = prev[c]
	out.reverse()
	return out


func _draw_objective_path(ci: CanvasItem) -> void:
	var target: Vector2
	var color: Color
	if stage == "escape":
		target = D.EXIT_CELL; color = Gfx.col([255, 220, 120], 80)
	elif stage == "postboss" and not visited_shop:
		target = D.SHOP_CELL; color = Gfx.col([180, 220, 255], 70)
	elif stage == "postboss":
		target = D.NEXT_HOUSE_CELL; color = Gfx.col([255, 220, 120], 75)
	else:
		return
	var start := Vector2i(int(px + 0.5), int(py + 0.5))
	var key := "%s|%s|%s" % [start, target, stage]
	if key != path_key:
		path_key = key
		path = _find_path(start, Vector2i(target))
	if path.size() < 2:
		return
	for i in range(1, path.size()):
		var a := Vector2(path[i - 1]) * T + Vector2(T / 2, T / 2 + HUD)
		var b := Vector2(path[i]) * T + Vector2(T / 2, T / 2 + HUD)
		ci.draw_line(a, b, color, 3)
		if i % 2 == 1:
			var ang := (b - a).angle()
			ci.draw_colored_polygon(PackedVector2Array([b, b - Vector2(cos(ang - 0.45), sin(ang - 0.45)) * 8,
				b - Vector2(cos(ang + 0.45), sin(ang + 0.45)) * 8]), color)


func _person_at(ci: CanvasItem, x: float, y: float, look: Dictionary, size: int, f: int, leg: float, arm: float,
		female: bool, alpha := 255.0, b := 0.0) -> void:
	Gfx.person(ci, x * T + T / 2, y * T + T / 2 + HUD, look, size, b, f, leg, arm, female, alpha)


func _label_at(ci: CanvasItem, x: float, y: float, msg: String, c: Array, dy := -44.0) -> void:
	Gfx.text_center(ci, msg, x * T + T / 2, y * T + T / 2 + HUD + dy, Gfx.S_SMALL, Gfx.col(c))


func _draw_world(ci: CanvasItem) -> void:
	_draw_objective_path(ci)
	for m in members:
		if m["caught"]:
			continue
		var h := float(hash(m["id"]) % 1000)
		var f_leg: float = sin(tick * 0.06 + h) * 0.4 if m["fleeing"] else sin(tick * 0.04 + h) * 0.2
		_person_at(ci, m["vis_x"], m["vis_y"], m["look"], 14, -1, f_leg, f_leg, m["is_f"])
		if m["alert_anim"] > 0:
			var ex := Vector2(m["vis_x"] * T + T / 2, m["vis_y"] * T + T / 2 + HUD - 44)
			Gfx.text_center(ci, "!", ex.x, ex.y, Gfx.S_EXCL, Gfx.col(D.C_RED, minf(255, m["alert_anim"] * 8)))
		_label_at(ci, m["vis_x"], m["vis_y"], m["name"], m["col"], -38)
	if remote != null and remote["seen"] and not remote.get("shop", false):
		var rc: Dictionary = remote["character"] if (remote["character"] is Dictionary and not remote["character"].is_empty()) else D.PLAYER_CHARS[0]
		var swing := sin(tick * 0.5) * 1.2 if remote["moving"] else 0.0
		_person_at(ci, remote["vx"], remote["vy"], rc, 16, remote["face"], swing, -swing, rc.get("gender") == "f", 110.0 if remote["down"] else 255.0)
		_label_at(ci, remote["vx"], remote["vy"], remote["name"] + (" (DOWN)" if remote["down"] else ""), [120, 210, 255])
	_person_at(ci, vx, vy, player_char, 16, face, leg_s, arm_s, player_char["gender"] == "f", 110.0 if down else 255.0, bob)
	# rope coil
	var ppx := vx * T + T / 2
	var ppy := vy * T + T / 2 + HUD + bob
	var coil := Vector2(ppx + 14 * face, ppy - 8)
	ci.draw_arc(coil, 5, 0, TAU, 16, Gfx.col(D.C_ROPE), 2)
	ci.draw_arc(coil + Vector2(face * 2, 1), 4, 0, TAU, 16, Gfx.col(D.C_ROPE), 2)
	ci.draw_circle(coil, 3, Gfx.col([220, 180, 80]))
	_label_at(ci, vx, vy, player_name + (" (DOWN)" if down else ""), D.C_YELLOW)
	if stage == "boss" and lf1 != null and lf1_hp > 0:
		var look := {"body": [205, 145, 135], "hair": [40, 24, 18], "shirt": [132, 58, 58], "pants": [52, 48, 56]}
		_person_at(ci, lf1["vis_x"], lf1["vis_y"], look, 18, 1 if lf1["x"] >= lf1["vis_x"] else -1,
			sin(tick * 0.35) * 0.4, sin(tick * 0.35 + PI) * 0.3, false)
		_label_at(ci, lf1["vis_x"], lf1["vis_y"], "LF1", [255, 150, 150], -48)
	for p in particles:
		ci.draw_circle(Vector2(p["x"], p["y"] + HUD), p["r"], Gfx.col(p["col"], clampf(255 * p["life"] / 55.0, 0, 255)))


func _draw_hud_layer(ci: CanvasItem) -> void:
	rects = {}
	if cutscene != null:
		return
	_draw_hud(ci)
	_draw_stage_banner(ci)
	if stage == "family" and not lose and not in_shop:
		_draw_final_hint(ci)
	if popup_msg != "" and popup_timer > 0:
		_draw_popup(ci, popup_msg, minf(1.0, popup_timer / 0.5))
	_draw_online_badge(ci)
	if Save.data.get("show_fps", false):
		Gfx.text_right(ci, "%d FPS" % Engine.get_frames_per_second(), D.WIN_W - 12, HUD + 8, Gfx.S_SMALL, Gfx.col([140, 230, 140]))
	if not synced:
		_center_overlay(ci, [[Gfx.S_BIG, "Syncing with the host...", D.C_YELLOW, 40]], 120)
	if in_shop:
		_draw_shop(ci)
	elif lose:
		_draw_lose(ci)
	if paused:
		_draw_pause(ci)


func _hud_button(ci: CanvasItem, key: String, r: Rect2, label: String, fill: Array, edge: Array) -> void:
	rects[key] = r
	Gfx.rrect(ci, r, Gfx.col(fill), 5)
	Gfx.rrect(ci, r, Gfx.col(edge), 5, 1)
	var ts := Gfx.text_size(label, Gfx.S_SMALL)
	Gfx.text(ci, label, r.get_center() - ts / 2, Gfx.S_SMALL, Color.WHITE)


func _bar(ci: CanvasItem, r: Rect2, frac: float, fill: Array, edge: Array, radius: int) -> void:
	Gfx.rrect(ci, r, Gfx.col(D.C_BAR_BG), radius)
	if frac > 0:
		Gfx.rrect(ci, Rect2(r.position, Vector2(r.size.x * clampf(frac, 0, 1), r.size.y)), Gfx.col(fill), radius)
	Gfx.rrect(ci, r, Gfx.col(edge), radius, 1)


func _draw_hud(ci: CanvasItem) -> void:
	var big := Gfx.big_ui
	var touch_on: bool = main.touch.enabled
	ci.draw_rect(Rect2(0, 0, D.WIN_W, HUD), Gfx.col(D.C_HUD_BG))
	ci.draw_line(Vector2(0, HUD), Vector2(D.WIN_W, HUD), Gfx.col(D.C_WALL_T), 2)
	var tsz := Gfx.text(ci, "House %d" % house, Vector2(10, 4 if big else 6), Gfx.S_TITLE, Gfx.col(D.C_YELLOW))
	var who: String = "Trapper: " + player_name + ("  +  " + str(partner_name()) if remote != null else "")
	var who_pos := Vector2(24 + tsz.x, 10) if big else Vector2(10, 30)
	who = Gfx.fit(who, Gfx.S_SMALL, D.WIN_W / 2 - 150 - who_pos.x)   # long names: stop before the progress bar
	Gfx.text(ci, who, who_pos, Gfx.S_SMALL, Gfx.col([160, 200, 255]))
	_bar(ci, Rect2(12, 48, 120, 8), float(hp) / D.PLAYER_HP_MAX, [255, 110, 110], D.C_WHITE, 4)
	Gfx.text(ci, "DOWN" if down else "HP %d/%d" % [hp, D.PLAYER_HP_MAX], Vector2(138, 43), Gfx.S_SMALL, Gfx.col([255, 185, 185]))
	var bh := 26 if big else 18
	var pb := Rect2(D.WIN_W / 2 - 140, 6, 280, bh)
	_bar(ci, pb, progress / 100.0, D.C_BAR_DONE if progress >= 100 else D.C_BAR_FG, D.C_WHITE, 9)
	var pt := "Progress: %d%%" % progress
	var pts := Gfx.text_size(pt, Gfx.S_HUD)
	Gfx.text(ci, pt, pb.get_center() - pts / 2, Gfx.S_HUD, Color.WHITE)
	var sb := Rect2(D.WIN_W / 2 - 140, 37 if big else 30, 280, 10)
	_bar(ci, sb, stamina / maxf(1, stamina_cap), D.C_STAM_LO if stamina < stamina_cap * 0.3 else D.C_STAM_HI, [100, 100, 130], 5)
	Gfx.text(ci, "SPRINT", Vector2(sb.end.x + 6, sb.position.y - 3), Gfx.S_SMALL, Gfx.col([100, 100, 130]))
	if stage == "boss" and lf1 != null and lf1_hp > 0:
		var bb := Rect2(D.WIN_W / 2 - 110, 52 if big else 50, 220, 8)
		_bar(ci, bb, float(lf1_hp) / maxi(1, lf1_max), [255, 110, 110], D.C_WHITE, 4)
		var lt := "LF1 %d/%d" % [lf1_hp, lf1_max]
		var lts := Gfx.text_size(lt, Gfx.S_SMALL)
		Gfx.text(ci, lt, Vector2(bb.position.x - lts.x - 8 if big else bb.end.x + 8, bb.get_center().y - lts.y / 2), Gfx.S_SMALL, Gfx.col([255, 150, 150]))
	var right := D.WIN_W - 12.0
	if touch_on:   # one big button; save / give up / quit live in its menu
		var mr := Rect2(D.WIN_W - 150, 7, 140, HUD - 14)
		rects["menu"] = mr
		Gfx.rrect(ci, mr, Gfx.col([54, 60, 92]), 10)
		Gfx.rrect(ci, mr, Gfx.col([150, 160, 200]), 10, 2)
		var mts := Gfx.text_size("II  MENU", Gfx.S_HUD)
		Gfx.text(ci, "II  MENU", mr.get_center() - mts / 2, Gfx.S_HUD, Color.WHITE)
		right = mr.position.x - 14
	Gfx.text_right(ci, "Caught: %d/%d" % [caught, D.TOTAL_MEMBERS], right, 6, Gfx.S_HUD, Color.WHITE)
	Gfx.text_right(ci, "Coins: %d" % currency, right, 34 if big else 28, Gfx.S_SMALL, Gfx.col([240, 210, 120]))
	if not touch_on:
		_hud_button(ci, "save", Rect2(D.WIN_W - 290, 44, 60, 17), "SAVE", [60, 88, 64], [110, 150, 118])
		_hud_button(ci, "defeat", Rect2(D.WIN_W - 224, 44, 64, 17), "GIVE UP", [88, 52, 52], [150, 80, 80])
		_hud_button(ci, "menu", Rect2(D.WIN_W - 154, 44, 60, 17), "MENU", [54, 60, 82], [120, 130, 165])
		_hud_button(ci, "quit", Rect2(D.WIN_W - 88, 44, 60, 17), "QUIT", [54, 60, 82], [120, 130, 165])
	if save_msg_timer > 0 and save_msg != "" and not in_shop:
		Gfx.text_right(ci, save_msg, D.WIN_W - 12, HUD + 8, Gfx.S_SMALL, Gfx.col([170, 220, 170]))
	if touch_on:
		return
	var tips := {
		"family": "WASD/Arrows move   SHIFT sprint   ESC pause",
		"escape": "WASD/Arrows move   SHIFT sprint   E open the door",
		"outside": "WASD/Arrows move   SHIFT sprint   SPACE attack LF1",
		"boss": "WASD/Arrows move   SHIFT sprint   SPACE attack LF1",
		"postboss": "WASD/Arrows move   SHIFT sprint   E shop / next house",
	}
	var tip: String = tips.get(stage, "")
	var ts := Gfx.text_size(tip, Gfx.S_SMALL)
	ci.draw_rect(Rect2(D.WIN_W - ts.x - 22, D.WIN_H - ts.y - 14, ts.x + 16, ts.y + 8), Color(0, 0, 0, 150 / 255.0))
	Gfx.text(ci, tip, Vector2(D.WIN_W - ts.x - 14, D.WIN_H - ts.y - 10), Gfx.S_SMALL, Gfx.col([150, 150, 180]))


func _draw_stage_banner(ci: CanvasItem) -> void:
	if lose or in_shop:
		return
	var titles := {
		"family": ["TRAP THE FAMILY", "Find everyone in the house"],
		"escape": ["ESCAPE THE HOUSE", _key_hint("Press E at the front door", "Tap OPEN at the front door")],
		"outside": ["YOU'RE OUTSIDE", "Keep running"],
		"boss": ["LF1 IS COMING", _key_hint("Press SPACE to strike when close", "Tap HIT to strike when close")],
		"postboss": ["SHOP, THEN NEXT HOUSE", "Follow the arrows" if not visited_shop else _key_hint("Go to NEXT HOUSE and press E", "Go to NEXT HOUSE and tap NEXT")],
	}
	if not titles.has(stage):
		return
	var bw := minf(D.WIN_W - 120, 720)
	var bh := 68.0 if Gfx.big_ui else 54.0
	var box := Rect2(D.WIN_W / 2 - bw / 2, HUD + 6, bw, bh)
	# The banner covers the top rows of the map, where everyone starts: fade it out
	# while a player is underneath so they stay visible.
	banner_under = _under_banner(box)   # banner_alpha follows it in _tick
	var a := banner_alpha
	var pulse := 170 + int(50 * (0.5 + 0.5 * sin(tick * 0.12)))
	Gfx.rrect(ci, box, Color(12 / 255.0, 10 / 255.0, 18 / 255.0, 170 / 255.0 * a), 12)
	Gfx.rrect(ci, box, Gfx.col([255, 220, 120], pulse * a), 12, 2)
	Gfx.text_center(ci, titles[stage][0], D.WIN_W / 2, box.position.y + 6, Gfx.S_TITLE, Gfx.col([255, 230, 140], 255 * a))
	Gfx.text_center(ci, titles[stage][1], D.WIN_W / 2, box.position.y + (38 if Gfx.big_ui else 30), Gfx.S_SMALL, Gfx.col([210, 210, 230], 255 * a))
	if stage_msg_timer > 0 and stage_msg != "":
		var ms := Gfx.text_size(stage_msg, Gfx.S_MED)
		var y := box.end.y + 6
		var ma := maxf(a, 0.55)   # messages ("LF1 hit you!") matter more: fade less
		ci.draw_rect(Rect2(D.WIN_W / 2 - ms.x / 2 - 12, y, ms.x + 24, ms.y + 10), Color(10 / 255.0, 8 / 255.0, 16 / 255.0, 190 / 255.0 * ma))
		Gfx.text_center(ci, stage_msg, D.WIN_W / 2, y + 5, Gfx.S_MED, Gfx.col([255, 230, 160], 255 * ma))


func _under_banner(box: Rect2) -> bool:
	var area := Rect2(box.position.x - 24, box.position.y - 24, box.size.x + 48, box.size.y + 90)
	if area.has_point(Vector2(vx * T + T / 2, vy * T + HUD + T / 2)):
		return true
	return remote != null and remote["seen"] and area.has_point(Vector2(remote["vx"] * T + T / 2, remote["vy"] * T + HUD + T / 2))


func _draw_final_hint(ci: CanvasItem) -> void:
	var remaining := []
	for m in members:
		if not m["caught"]:
			remaining.append(m)
	if remaining.is_empty() or remaining.size() > 2 + hint_level:
		return
	var target = remaining[0]
	for m in remaining:
		if Vector2(m["x"], m["y"]).distance_to(Vector2(px, py)) < Vector2(target["x"], target["y"]).distance_to(Vector2(px, py)):
			target = m
	var ang := atan2(target["y"] - py, target["x"] - px)
	var msg := "You hear movement nearby..."
	var ms := Gfx.text_size(msg, Gfx.S_SMALL)
	var strip := Rect2(D.WIN_W / 2 - (110 + ms.x) / 2, HUD + 100, 110 + ms.x, 56)
	ci.draw_rect(strip, Color(10 / 255.0, 8 / 255.0, 16 / 255.0, 150 / 255.0))
	var c := strip.position + Vector2(50, 28)
	var pulse := 160 + int(60 * (0.5 + 0.5 * sin(tick * 0.2)))
	ci.draw_colored_polygon(PackedVector2Array([c + Vector2(cos(ang), sin(ang)) * 20,
		c + Vector2(cos(ang + 2.6), sin(ang + 2.6)) * 12, c + Vector2(cos(ang - 2.6), sin(ang - 2.6)) * 12]),
		Gfx.col([255, 220, 80], pulse))
	Gfx.text(ci, msg, strip.position + Vector2(90, 28 - ms.y / 2), Gfx.S_SMALL, Gfx.col([220, 210, 170]))


func _draw_popup(ci: CanvasItem, msg: String, a: float) -> void:
	var ts := Gfx.text_size(msg, Gfx.S_POP)
	var r := Rect2(D.WIN_W / 2 - (ts.x + 44) / 2, D.WIN_H / 2 - (ts.y + 22) / 2 + 40, ts.x + 44, ts.y + 22)
	Gfx.rrect(ci, r, Color(18 / 255.0, 18 / 255.0, 36 / 255.0, 215 / 255.0 * a), 10)
	Gfx.rrect(ci, r, Gfx.col(D.C_YELLOW, 255 * a), 10, 2)
	Gfx.text(ci, msg, r.position + Vector2(22, 11), Gfx.S_POP, Gfx.col(D.C_YELLOW, 255 * a))


func _draw_online_badge(ci: CanvasItem) -> void:
	if online == null:
		return
	var label: String
	var c: Array
	if online.offline:
		label = "NO CONNECTION  |  reconnecting to room %s..." % online.room
		c = D.C_RED
	elif remote != null and online.lost:
		label = "%s lost the connection  |  waiting for them to come back..." % partner_name()
		c = D.C_RED
	elif remote != null and online.silent_for() > 3.0:
		label = "ONLINE  %s  |  no signal for %ds (app in the background?)" % [partner_name(), int(online.silent_for())]
		c = [230, 160, 100]
	elif remote != null:
		var ping := " %dms" % online.ping_ms if online.ping_ms >= 0 else ""
		label = "ONLINE  %s  |  Relay%s" % [partner_name(), ping]
		c = [230, 200, 120]
	else:
		label = "ROOM %s  |  waiting for a friend to join" % online.room
		c = D.C_YELLOW
	var ts := Gfx.text_size(label, Gfx.S_SMALL)
	ci.draw_rect(Rect2(6, D.WIN_H - ts.y - 14, ts.x + 16, ts.y + 8), Color(10 / 255.0, 10 / 255.0, 24 / 255.0, 200 / 255.0))
	Gfx.text(ci, label, Vector2(14, D.WIN_H - ts.y - 10), Gfx.S_SMALL, Gfx.col(c))


func _center_overlay(ci: CanvasItem, lines: Array, alpha := 185) -> void:
	Gfx.dim(ci, alpha)
	var b := int(sin(tick * 0.08) * 5)
	var y := D.WIN_H / 2 - 80
	for l in lines:
		Gfx.text_center(ci, l[1], D.WIN_W / 2, y + b, l[0], Gfx.col(l[2]))
		y += l[3]


func _draw_shop(ci: CanvasItem) -> void:
	Gfx.dim(ci, 185)
	var big := Gfx.big_ui
	var b := int(sin(tick * 0.08) * 8)
	var pending := 0
	for m in members:
		if m["caught"] and not m.get("sold", false):
			pending += int(m.get("sell_value", D.PER_CATCH))
	var top := D.WIN_H / 2 - (230 if big else 170)
	Gfx.text_center(ci, "BUY / SELL", D.WIN_W / 2, top + b, Gfx.S_BIG, Gfx.col(D.C_YELLOW))
	Gfx.text_center(ci, "Sell the trapped family, then buy upgrades.", D.WIN_W / 2, top + 48 + b, Gfx.S_HUD, Gfx.col(D.C_BAR_FG))
	Gfx.text_center(ci, "Coins: %d" % currency, D.WIN_W / 2, top + 80 + b, Gfx.S_HUD, Gfx.col([240, 210, 120]))
	var bw := 480.0 if big else 400.0
	var bh := 52.0 if big else 38.0
	var gap := 10.0 if big else 8.0
	var x := D.WIN_W / 2 - bw / 2
	var r := Rect2(x, D.WIN_H / 2 - 60, bw, bh)
	rects["sell"] = r
	Gfx.rrect(ci, r, Gfx.col([78, 62, 42] if pending > 0 else [58, 52, 46]), 8)
	Gfx.rrect(ci, r, Gfx.col([220, 180, 100] if pending > 0 else [140, 130, 120]), 8, 1)
	var sl := "%sSell trapped family  +%d coins" % ["" if main.touch.enabled else "[S] ", pending]
	var sls := Gfx.text_size(sl, Gfx.S_SMALL)
	Gfx.text(ci, sl, r.get_center() - sls / 2, Gfx.S_SMALL, Color.WHITE)
	var rows := [["speed", "Speed", "Faster walking/sprinting"], ["stamina", "Stamina", "Bigger stamina bar"],
		["attack", "Attack", "More damage vs LF1"], ["hint", "Hint", "Earlier hint arrows"]]
	var y0 := D.WIN_H / 2 - 60 + bh + 14
	for i in rows.size():
		var key: String = rows[i][0]
		var rr := Rect2(x, y0 + i * (bh + gap), bw, bh)
		rects["buy_" + key] = rr
		var cost := _shop_cost(key)
		var ok := currency >= cost
		Gfx.rrect(ci, rr, Gfx.col([48, 62, 78] if ok else [58, 46, 46]), 8)
		Gfx.rrect(ci, rr, Gfx.col([120, 170, 220] if ok else [170, 110, 110]), 8, 1)
		Gfx.text(ci, "[%d] %s +1  -  %d coins" % [i + 1, rows[i][1], cost], rr.position + Vector2(12, 4), Gfx.S_SMALL, Color.WHITE)
		Gfx.text(ci, "Lv %d  |  %s" % [int(upgrades.get(key, 0)), rows[i][2]], rr.position + Vector2(12, 27 if big else 20), Gfx.S_SMALL, Gfx.col([190, 200, 220]))
	var lr := Rect2(x, y0 + 4 * (bh + gap) + 8, bw, 52 if big else 40)
	rects["leave_shop"] = lr
	Gfx.rrect(ci, lr, Gfx.col([62, 84, 62]), 8)
	Gfx.rrect(ci, lr, Gfx.col([140, 190, 140]), 8, 1)
	var ll := "Leave the shop" if main.touch.enabled else "[E] Leave the shop"
	var lls := Gfx.text_size(ll, Gfx.S_MED)
	Gfx.text(ci, ll, lr.get_center() - lls / 2, Gfx.S_MED, Color.WHITE)
	if save_msg_timer > 0 and save_msg != "":
		Gfx.text_center(ci, save_msg, D.WIN_W / 2, lr.end.y + 14, Gfx.S_SMALL, Gfx.col([170, 220, 170]))


func _draw_lose(ci: CanvasItem) -> void:
	_center_overlay(ci, [
		[Gfx.S_BIG, "DEFEATED", [255, 120, 120], 60],
		[Gfx.S_HUD, loss_msg if loss_msg != "" else "The trap has failed.", D.C_WHITE, 34],
		[Gfx.S_SMALL, "Reached house %d.  Your coins and upgrades are kept." % house, [190, 190, 210], 34],
	])
	var labels := ["NEW RUN (R)" if is_host else "ASK FOR NEW RUN (R)", "MAIN MENU (ESC)"]
	var r := Gfx.button_row(2, D.WIN_H / 2 + 50, 300 if Gfx.big_ui else 270)
	rects["l_restart"] = Gfx.button(ci, r[0], labels[0], true)
	rects["l_menu"] = Gfx.button(ci, r[1], labels[1])


func _draw_pause(ci: CanvasItem) -> void:
	Gfx.dim(ci, 200)
	var kb: bool = not main.touch.enabled
	var items := [
		["p_resume", "RESUME" + (" (ESC)" if kb else ""), true],
		["p_save", "SAVE NOW", false],
		["p_cut", "CUTSCENES: " + ("OFF" if Save.data.get("skip_cutscenes", false) else "ON") + (" (C)" if kb else ""), false],
		["p_sound", "SOUND: " + ("ON" if Save.data.get("sound", true) else "OFF"), false],
	]
	if not lose:
		items.append(["p_defeat", "GIVE UP THIS RUN", false])
	items.append(["p_menu", "SAVE & MAIN MENU" + (" (M)" if kb else ""), false])
	items.append(["p_quit", "SAVE & QUIT" + (" (Q)" if kb else ""), false])
	var bh := 62.0 if Gfx.big_ui else 50.0
	var gap := 12.0 if Gfx.big_ui else 10.0
	var y := D.WIN_H / 2 - items.size() * (bh + gap) / 2 + 30
	Gfx.text_center(ci, "PAUSED" if _alone() else "MENU", D.WIN_W / 2, y - 70, Gfx.S_BIG, Gfx.col(D.C_YELLOW))
	for it in items:
		rects[it[0]] = Gfx.button(ci, Rect2(D.WIN_W / 2 - 220, y, 440, bh), it[1], it[2])
		y += bh + gap
	if not _alone():
		Gfx.text_center(ci, "The game keeps running while a friend is online.", D.WIN_W / 2, y + 6, Gfx.S_SMALL, Gfx.col([160, 160, 190]))
		y += 26
	Gfx.text_center(ci, "Running at %d FPS" % Engine.get_frames_per_second(), D.WIN_W / 2, y + 6, Gfx.S_SMALL, Gfx.col([130, 130, 160]))
