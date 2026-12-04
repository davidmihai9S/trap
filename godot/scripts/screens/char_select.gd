class_name CharSelectScreen
extends Screen
## Character picker. Returns the character dictionary, or null when backing out.

const CARD := Vector2(160, 220)
const COLS_N := 3
const PAD_X := 30

var player_name := ""
var allow_back := false
var selected := 0
var tick := 0.0
var start := Vector2.ZERO
var btns := {}


func setup(p_name: String, initial_label: String, p_allow_back: bool) -> CharSelectScreen:
	player_name = p_name
	allow_back = p_allow_back
	for i in GameData.PLAYER_CHARS.size():
		if GameData.PLAYER_CHARS[i]["label"] == initial_label:
			selected = i
	return self


func _ready() -> void:
	var total_w := COLS_N * CARD.x + (COLS_N - 1) * PAD_X
	start = Vector2(GameData.WIN_W / 2.0 - total_w / 2.0, GameData.WIN_H / 2.0 - CARD.y - 20)
	var labels := ["BACK", "CONFIRM"] if allow_back else ["CONFIRM"]
	var rects := Gfx.button_row(labels.size(), start.y + 2 * (CARD.y + 20) + 16)
	for i in labels.size():
		btns[labels[i]] = rects[i]


func _card(i: int) -> Rect2:
	return Rect2(start.x + (i % COLS_N) * (CARD.x + PAD_X), start.y + (i / COLS_N) * (CARD.y + 20), CARD.x, CARD.y)


func back() -> void:
	if allow_back:
		finish(null)
	else:
		main.quit()


func _unhandled_input(event: InputEvent) -> void:
	var n := GameData.PLAYER_CHARS.size()
	match key_pressed(event):
		KEY_ESCAPE: back(); return
		KEY_RIGHT, KEY_D: selected = (selected + 1) % n
		KEY_LEFT, KEY_A: selected = (selected - 1 + n) % n
		KEY_DOWN, KEY_S: selected = (selected + COLS_N) % n
		KEY_UP, KEY_W: selected = (selected - COLS_N + n) % n
		KEY_ENTER, KEY_KP_ENTER, KEY_SPACE: finish(GameData.PLAYER_CHARS[selected]); return
	if clicked(event, btns.get("CONFIRM", Rect2())):
		finish(GameData.PLAYER_CHARS[selected])
		return
	if clicked(event, btns.get("BACK", Rect2())):
		back()
		return
	for i in n:
		if clicked(event, _card(i)):
			if selected == i:
				finish(GameData.PLAYER_CHARS[i])
				return
			selected = i


func _process(delta: float) -> void:
	tick += delta * 60.0
	queue_redraw()


func _draw() -> void:
	var cx := GameData.WIN_W / 2.0
	Gfx.text_center(self, "Choose your character, %s" % player_name, cx, start.y - 80, Gfx.S_BIG, Gfx.col(GameData.C_YELLOW))
	var hint := "Tap a character, then CONFIRM" if Gfx.big_ui else "Arrow keys / click to select  |  ENTER to confirm"
	Gfx.text_center(self, hint, cx, start.y - 44, Gfx.S_SMALL, Gfx.col([130, 130, 160]))
	for i in GameData.PLAYER_CHARS.size():
		var ch: Dictionary = GameData.PLAYER_CHARS[i]
		var r := _card(i)
		var sel := i == selected
		Gfx.rrect(self, r, Gfx.col([30, 28, 50] if sel else [18, 16, 28]), 12)
		Gfx.rrect(self, r, Gfx.col(GameData.C_YELLOW if sel else [60, 55, 80]), 12, 2)
		var bob := sin(tick * 0.05 + i) * 3 if sel else 0.0
		var swing := sin(tick * 0.08 + i) * 0.5 if sel else 0.0
		Gfx.person(self, r.get_center().x, r.position.y + CARD.y / 2 - 10, ch, 18, int(bob), 1, swing, swing, ch["gender"] == "f")
		Gfx.text_center(self, ch["label"], r.get_center().x, r.end.y - 28, Gfx.S_MED, Gfx.col(GameData.C_YELLOW if sel else GameData.C_WHITE))
	for label in btns:
		Gfx.button(self, btns[label], label, label == "CONFIRM")
