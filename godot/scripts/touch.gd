class_name TouchControls
extends Node2D
## On-screen controls for phones/tablets, in screen space (they sit in the side bars on
## wide phones): a floating joystick on the left half, a RUN button to hold and one
## context button (HIT / OPEN / SHOP / NEXT) on the right.

const DEADZONE := 0.18

var enabled := false
var active := false          # set by the game: controls are live this frame
var vec := Vector2.ZERO      # joystick direction, length 0..1
var buttons: Array = []      # [{name, label, pos, r}]
var _stick_index := -1
var _base := Vector2.ZERO
var _knob := Vector2.ZERO
var _held := {}              # touch index -> button name
var _actions: Array = []     # pressed since the last take_actions()
var hud_bottom := 0.0        # screen y below which the joystick may start


func _unit() -> float:
	var s := get_viewport_rect().size
	return maxf(40.0, minf(s.y, s.x * 0.6) / 10.0)


func sprinting() -> bool:
	return "run" in _held.values()


func take_actions() -> Array:
	var out := _actions
	_actions = []
	return out


func reset() -> void:
	_stick_index = -1
	vec = Vector2.ZERO
	_held.clear()
	_actions.clear()


func set_buttons(items: Array) -> void:
	## items: [[name, label]]. RUN sits in the corner, the action button left of it.
	var s := get_viewport_rect().size
	var u := _unit()
	buttons = []
	for it in items:
		if it[0] == "run":
			buttons.append({"name": "run", "label": it[1], "pos": Vector2(s.x - u * 1.5, s.y - u * 1.5), "r": u * 0.95})
		else:
			buttons.append({"name": it[0], "label": it[1], "pos": Vector2(s.x - u * 3.95, s.y - u * 1.35), "r": u * 1.0})


func _input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		enabled = true
		if not active:
			if not event.pressed:
				_release(event.index)
			return
		if event.pressed:
			for b in buttons:
				if event.position.distance_to(b["pos"]) <= b["r"] * 1.2:
					_held[event.index] = b["name"]
					if b["name"] != "run":
						_actions.append(b["name"])
					get_viewport().set_input_as_handled()
					return
			if _stick_index == -1 and event.position.x < get_viewport_rect().size.x * 0.5 and event.position.y > hud_bottom:
				_stick_index = event.index
				_base = event.position
				_knob = event.position
				vec = Vector2.ZERO
		else:
			_release(event.index)
	elif event is InputEventScreenDrag and active and event.index == _stick_index:
		var R := _unit() * 1.25
		var d: Vector2 = event.position - _base
		if d.length() > R:   # drag the ring along so the knob never leaves it
			_base += d - d.normalized() * R
			d = event.position - _base
		_knob = event.position
		vec = d / R if d.length() / R >= DEADZONE else Vector2.ZERO


func _release(index: int) -> void:
	_held.erase(index)
	if index == _stick_index:
		_stick_index = -1
		vec = Vector2.ZERO


func _process(_delta: float) -> void:
	visible = enabled and active
	if visible:
		queue_redraw()


func _draw() -> void:
	var u := _unit()
	var R := u * 1.25
	var f := Gfx.font_b
	var px := int(u * 0.42)
	if _stick_index != -1:
		draw_circle(_base, R, Color(1, 1, 1, 0.16))
		draw_arc(_base, R, 0, TAU, 48, Color(1, 1, 1, 0.43), 3)
		draw_circle(_knob, u * 0.55, Color(1, 1, 1, 0.6))
	else:
		var c := Vector2(u * 2.0, get_viewport_rect().size.y - u * 2.0)
		draw_arc(c, R, 0, TAU, 48, Color(1, 1, 1, 0.24), 2)
		var ts := f.get_string_size("MOVE", HORIZONTAL_ALIGNMENT_LEFT, -1, px)
		draw_string(f, c + Vector2(-ts.x / 2, ts.y / 4), "MOVE", HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color(0.8, 0.8, 0.86))
	for b in buttons:
		var down: bool = b["name"] in _held.values()
		var fill: Color = Color(1, 0.82, 0.16, 0.47) if down else \
			{"attack": Color(0.78, 0.27, 0.27, 0.4), "run": Color(0.27, 0.63, 0.35, 0.4)}.get(b["name"], Color(0.27, 0.47, 0.78, 0.4))
		draw_circle(b["pos"], b["r"], fill)
		draw_arc(b["pos"], b["r"], 0, TAU, 48, Color(1, 1, 1, 0.67), 3)
		var ts := f.get_string_size(b["label"], HORIZONTAL_ALIGNMENT_LEFT, -1, px)
		draw_string(f, b["pos"] + Vector2(-ts.x / 2, ts.y / 4), b["label"], HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color.WHITE)
