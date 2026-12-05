class_name DrawLayer
extends Node2D
## A node whose drawing is done by a callback (the game draws in a few layers).

var painter: Callable
static var measure := false   # tests: add up the time spent drawing
static var usec := 0
static var logic_usec := 0    # GameScreen adds its update time here while measuring


func _draw() -> void:
	if not painter.is_valid():
		return
	if measure:
		var t := Time.get_ticks_usec()
		painter.call(self)
		usec += Time.get_ticks_usec() - t
	else:
		painter.call(self)
