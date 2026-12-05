class_name SettingsScreen
extends Screen
## Sound, vibration (phones), cutscenes, the FPS counter and fullscreen (PC).
## Saved right away.
## Returns null.

var items := []          # [save key, label, inverted]
var b_back: Rect2


func _ready() -> void:
	items = [["sound", "SOUND EFFECTS", false]]
	if OS.has_feature("mobile") or Gfx.big_ui:
		items.append(["vibration", "VIBRATION", false])
	items.append_array([["skip_cutscenes", "CATCH CUTSCENES (SOLO)", true], ["show_fps", "SHOW FPS COUNTER", false]])
	if not OS.has_feature("mobile"):
		items.append(["fullscreen", "FULLSCREEN (F11)", false])
	b_back = Gfx.button_row(1, _row(items.size()).position.y + 30)[0]


func _row(i: int) -> Rect2:
	return Rect2(GameData.WIN_W / 2.0 - 300, 250 + i * 86, 600, 70)


func _on(i: int) -> bool:
	if items[i][0] == "fullscreen":   # the real window mode (it can also change by F11 or the OS)
		return DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN
	var v := bool(Save.data.get(items[i][0], false))
	return not v if items[i][2] else v


func _toggle(i: int) -> void:
	if items[i][0] == "fullscreen":
		main.set_fullscreen(not _on(i))
		queue_redraw()
		return
	Save.data[items[i][0]] = not bool(Save.data.get(items[i][0], false))
	Save.write()
	if items[i][0] == "sound" and _on(i):
		Sfx.play("coins")      # a sample of what you turned on
	elif items[i][0] == "vibration" and _on(i):
		Sfx.buzz(60)
	queue_redraw()


func back() -> void:
	finish(null)


func _unhandled_input(event: InputEvent) -> void:
	var k := key_pressed(event)
	if k == KEY_ESCAPE or clicked(event, b_back):
		back()
		return
	for base in [KEY_1, KEY_KP_1]:
		if k >= base and k < base + items.size():
			_toggle(k - base)
			return
	for i in items.size():
		if clicked(event, _row(i)):
			_toggle(i)
			return


func _process(_delta: float) -> void:
	queue_redraw()


func _draw() -> void:
	var cx := GameData.WIN_W / 2.0
	Gfx.text_center(self, "SETTINGS", cx, 140, Gfx.S_BIG, Gfx.col(GameData.C_YELLOW))
	for i in items.size():
		var r := _row(i)
		var on := _on(i)
		Gfx.rrect(self, r, Gfx.col([18, 16, 30]), 12)
		Gfx.rrect(self, r, Gfx.col([70, 64, 96]), 12, 2)
		var label: String = items[i][1] if Gfx.big_ui else "[%d]  %s" % [i + 1, items[i][1]]
		Gfx.text(self, label, r.position + Vector2(20, r.size.y / 2 - Gfx.text_size(label, Gfx.S_HUD).y / 2), Gfx.S_HUD, Color.WHITE)
		var sw := Rect2(r.end.x - 110, r.position.y + 15, 90, r.size.y - 30)    # the switch
		Gfx.rrect(self, sw, Gfx.col([60, 160, 90] if on else [70, 64, 96]), int(sw.size.y / 2))
		var knob := sw.size.y - 8
		var kx := sw.end.x - knob - 4 if on else sw.position.x + 4
		Gfx.rrect(self, Rect2(kx, sw.position.y + 4, knob, knob), Color.WHITE, int(knob / 2))
		Gfx.text_center(self, "ON" if on else "OFF", sw.position.x - 34, sw.position.y + sw.size.y / 2 - 10, Gfx.S_SMALL,
			Gfx.col([140, 230, 140] if on else [150, 150, 175]))
	Gfx.button(self, b_back, "BACK", true)
	var hint := "Tap a setting to switch it" if Gfx.big_ui else "Click or press the number to switch, ESC to go back"
	Gfx.text_center(self, hint, cx, b_back.end.y + 24, Gfx.S_SMALL, Gfx.col([120, 120, 150]))
