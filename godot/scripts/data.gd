class_name GameData
extends RefCounted
## Constants and static data shared by every part of the game.
## Ported from the Python version (trap_legofan_family.py); online messages use the
## same tile units so both versions can play together.

const APP_VERSION := "3.1.0"

const TILE := 48
const COLS := 26
const ROWS := 20
const HUD_H := 64
const WIN_W := COLS * TILE            # 1248: the game picture, letterboxed in the window
const WIN_H := ROWS * TILE + HUD_H    # 1024

# Movement. Values are per 60 fps frame like the PC version (the game scales them
# by frame time), and everything moves at 75 % of the PC version's speed.
const SPEED_SCALE := 0.75
const FLEE_RADIUS := 5.0
const FLEE_SPEED := 0.13 * SPEED_SCALE
const ROAM_MIN := 0.015 * SPEED_SCALE
const ROAM_MAX := 0.030 * SPEED_SCALE
const PLAYER_SPEED := 0.17 * SPEED_SCALE
const SPRINT_SPEED := 0.26 * SPEED_SCALE
const SPEED_PER_LEVEL := 0.012 * SPEED_SCALE
const SPRINT_PER_LEVEL := 0.018 * SPEED_SCALE
const LF1_SPEED := 0.085 * SPEED_SCALE
const LF1_SPEED_PER_HOUSE := 0.004 * SPEED_SCALE
const LF1_SPEED_BONUS_MAX := 0.035 * SPEED_SCALE

const STAMINA_MAX := 180.0
const STAMINA_DRAIN := 1.0
const STAMINA_REGEN := 0.55
const TOTAL_MEMBERS := 8
const PER_CATCH := 11
const CATCH_RADIUS := 0.82
const LERP_SPEED := 0.35
const PLAYER_HP_MAX := 5
const DEV_SKIP_HUNT_SUFFIX := "#LF1TEST"
const OUTDOOR_STAGES := ["outside", "boss", "postboss"]
const EXIT_CELL := Vector2(13, 18)        # front door (inside the house)
const SHOP_CELL := Vector2(23, 17)        # shop (in the yard)
const NEXT_HOUSE_CELL := Vector2(20, 14)  # marker for the next house

# Online tuning (same as the PC version)
const NET_STATE_INTERVAL := 0.05
const NET_WORLD_INTERVAL := 1.0 / 15.0
const CLAIM_SLACK := 1.8
const ATTACK_SLACK := 2.0
const HOST_SPAWN := Vector2(1.0, 1.0)
const GUEST_SPAWN := Vector2(2.0, 1.0)

# Colours (0-255 like the PC version; Gfx.col() turns them into Color)
const C_BG := [12, 10, 16]
const C_WALL := [50, 45, 65]
const C_WALL_T := [70, 65, 90]
const C_WALL_S := [35, 30, 48]
const C_CARPET := [38, 28, 42]
const C_CARPET2 := [44, 32, 48]
const C_WOOD := [42, 32, 22]
const C_WOOD2 := [48, 36, 24]
const C_KITCHEN := [45, 40, 25]
const C_KITCHEN2 := [50, 45, 30]
const C_TILE := [35, 35, 45]
const C_TILE2 := [40, 40, 50]
const C_HUD_BG := [8, 6, 12]
const C_BAR_BG := [35, 30, 50]
const C_BAR_FG := [60, 200, 100]
const C_BAR_DONE := [255, 210, 0]
const C_WHITE := [255, 255, 255]
const C_YELLOW := [255, 210, 40]
const C_RED := [255, 70, 70]
const C_STAM_HI := [80, 220, 120]
const C_STAM_LO := [220, 80, 80]
const C_CAGE := [180, 160, 80]
const C_CAGE2 := [120, 100, 40]
const C_ROPE := [200, 160, 60]

const FAMILY := [
	{"id": "mum", "name": "Mum", "col": [215, 170, 120], "gender": "f", "speed_mult": 1.05},
	{"id": "dad", "name": "Dad", "col": [120, 145, 170], "gender": "m", "speed_mult": 1.10},
	{"id": "carina", "name": "Carina", "col": [190, 125, 165], "gender": "f", "speed_mult": 1.20},
	{"id": "mumsbrother", "name": "Mum's Brother", "col": [120, 165, 130], "gender": "m", "speed_mult": 0.95},
	{"id": "dadsaunt", "name": "Dad's Grandma's Sister", "col": [165, 150, 190], "gender": "f", "speed_mult": 0.75},
	{"id": "dadsuncle", "name": "Her Husband", "col": [185, 155, 95], "gender": "m", "speed_mult": 0.80},
	{"id": "exwife", "name": "Mum's Bro's Ex-Wife", "col": [170, 110, 110], "gender": "f", "speed_mult": 1.15},
	{"id": "niece", "name": "Mum's Bro's Daughter", "col": [110, 175, 170], "gender": "f", "speed_mult": 1.25},
]

const PLAYER_CHARS := [
	{"label": "Guy 1", "gender": "m", "body": [228, 190, 160], "hair": [58, 40, 24], "shirt": [74, 110, 152], "pants": [50, 56, 72]},
	{"label": "Guy 2", "gender": "m", "body": [204, 166, 128], "hair": [132, 86, 42], "shirt": [162, 88, 72], "pants": [62, 66, 82]},
	{"label": "Guy 3", "gender": "m", "body": [170, 124, 92], "hair": [28, 22, 16], "shirt": [72, 132, 96], "pants": [48, 54, 56]},
	{"label": "Woman 1", "gender": "f", "body": [238, 202, 176], "hair": [88, 60, 34], "shirt": [168, 102, 152], "pants": [72, 58, 92]},
	{"label": "Woman 2", "gender": "f", "body": [214, 174, 140], "hair": [48, 32, 22], "shirt": [84, 146, 166], "pants": [62, 52, 76]},
	{"label": "Woman 3", "gender": "f", "body": [242, 208, 186], "hair": [172, 136, 78], "shirt": [188, 124, 72], "pants": [60, 64, 92]},
]

const RAW_MAP := [
	"11111111111111111111111111",
	"10000000001111110000000001",
	"10000000001000010000000001",
	"10000111111000010000011101",
	"10000100000000010000010001",
	"10000100011111111111010001",
	"10000000000000010001010001",
	"10000100010000010001010001",
	"10000100010000010001011101",
	"10000100010000010000000001",
	"10000100011111111111111101",
	"10000100000000010000000001",
	"10000111111100010001111001",
	"10000000000100010001001001",
	"10111110000100011111001001",
	"10000010000100010000000001",
	"10000010000111110011111001",
	"10000010000000000000001001",
	"10000000000000000000000001",
	"11111111111111111111111111",
]

const SPAWN_ZONES := [
	[1, 1, 8, 4], [9, 1, 16, 4], [17, 1, 24, 4],
	[1, 5, 8, 9], [9, 5, 16, 9], [17, 5, 24, 9],
	[1, 10, 8, 16], [9, 10, 16, 16], [17, 10, 24, 16],
	[1, 17, 24, 18],
]

static var LEVEL: Array = []        # LEVEL[row][col] -> 0 floor / 1 wall
static var FLOOR_CELLS: Array = []  # [Vector2i]


static func _static_init() -> void:
	for r in ROWS:
		var row := []
		for c in COLS:
			var v := int(RAW_MAP[r][c])
			row.append(v)
			if v == 0:
				FLOOR_CELLS.append(Vector2i(c, r))
		LEVEL.append(row)


static func is_wall(c: int, r: int) -> bool:
	return c < 0 or c >= COLS or r < 0 or r >= ROWS or LEVEL[r][c] == 1


static func floor_shade(c: int, r: int) -> Array:
	if c >= 16 and r < 10:
		return [C_KITCHEN, C_KITCHEN2]
	if c >= 8 and c < 16 and r > 1 and r < 10:
		return [C_WOOD, C_WOOD2]
	if c < 9 and r > 4 and r < 17:
		return [C_CARPET, C_CARPET2]
	return [C_TILE, C_TILE2]


static func find_char(label) -> Dictionary:
	for ch in PLAYER_CHARS:
		if ch["label"] == label:
			return ch
	return {}


static func darker(c: Array, k: int = 55) -> Array:
	return [maxi(0, c[0] - k), maxi(0, c[1] - k), maxi(0, c[2] - k)]


static func rand_floor_in_zone(zone: Array, used: Dictionary) -> Vector2i:
	var cands := []
	for c in range(zone[0], zone[2] + 1):
		for r in range(zone[1], zone[3] + 1):
			var cell := Vector2i(c, r)
			if not is_wall(c, r) and not used.has(cell):
				cands.append(cell)
	if cands.is_empty():
		for cell in FLOOR_CELLS:
			if not used.has(cell):
				cands.append(cell)
	if cands.is_empty():
		cands = FLOOR_CELLS
	return cands[randi() % cands.size()]


static func new_member(fam: Dictionary, x: float, y: float, caught := false) -> Dictionary:
	var ang := randf() * TAU
	var col: Array = fam["col"]
	var m := fam.duplicate(true)
	m.merge({
		"x": x, "y": y, "vx2": cos(ang) * ROAM_MAX * 0.7, "vy2": sin(ang) * ROAM_MAX * 0.7,
		"vis_x": x, "vis_y": y, "move_timer": randf_range(80, 200),
		"alert_anim": 0.0, "fleeing": false, "caught": caught, "sold": false,
		"sell_value": maxi(8, int(round(12 + (1.3 - float(fam.get("speed_mult", 1.0))) * 14))),
		"is_f": fam.get("gender") == "f",
		"look": {"body": col, "hair": darker(col), "shirt": darker(col), "pants": [40, 40, 60]},
	}, true)
	return m


static func new_family() -> Array:
	var zones := SPAWN_ZONES.duplicate()
	zones.shuffle()
	var used := {}
	var members := []
	for i in FAMILY.size():
		var cell := rand_floor_in_zone(zones[i], used)
		used[cell] = true
		members.append(new_member(FAMILY[i], cell.x, cell.y))
	return members


static func num(v, default_value: float = 0.0, lo: float = -5.0, hi: float = NAN) -> float:
	## Parse a number from the network, rejecting junk and clamping it to lo..hi
	## (by default to a little around the map).
	if not (v is float or v is int):
		return default_value
	var f := float(v)
	if is_nan(f) or is_inf(f):
		return default_value
	if is_nan(hi):
		hi = maxf(COLS, ROWS) + 5.0
	return clampf(f, lo, hi)


static func lerp_frames(a: float, b: float, k: float, fs: float) -> float:
	## Frame-rate independent version of the PC version's per-frame lerp.
	return b + (a - b) * pow(1.0 - k, fs)
