class_name OnlineScreens
extends RefCounted
## Shared drawing for the host/join waiting screens.


static func waiting(ci: CanvasItem, title: String, big: String, lines: Array, status: String, error: bool) -> void:
	var cx := GameData.WIN_W / 2.0
	Gfx.text_center(ci, title, cx, 150, Gfx.S_BIG, Gfx.col(GameData.C_YELLOW))
	if big != "":
		var ts := Gfx.text_size(big, Gfx.S_HUGE)
		var box := Rect2(cx - ts.x / 2 - 30, 220, ts.x + 60, ts.y + 30)
		Gfx.rrect(ci, box, Gfx.col([20, 18, 36]), 14)
		Gfx.rrect(ci, box, Gfx.col(GameData.C_YELLOW), 14, 2)
		Gfx.text(ci, big, box.position + Vector2(30, 15), Gfx.S_HUGE, Color.WHITE)
	var dots := "" if error else ".".repeat(int(Time.get_ticks_msec() / 500) % 4)
	Gfx.text_center(ci, status + dots, cx, 380, Gfx.S_HUD, Gfx.col(GameData.C_RED if error else GameData.C_WHITE))
	for i in lines.size():
		Gfx.text_center(ci, lines[i][0], cx, 430 + i * (32 if Gfx.big_ui else 26), Gfx.S_SMALL, Gfx.col(lines[i][1]))
