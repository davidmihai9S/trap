class_name DrawLayer
extends Node2D
## A node whose drawing is done by a callback (the game draws in a few layers).

var painter: Callable


func _draw() -> void:
	if painter.is_valid():
		painter.call(self)
