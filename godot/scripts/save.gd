extends Node
## Save data (autoload "Save"). Same fields as the PC version's save.json. On first
## start on Windows it imports the PC version's save, so coins and upgrades carry over.

const SCHEMA_VERSION := 1

var data := {}
var save_path := "user://save.json"   # tests use their own file (see _ready)


func _ready() -> void:
	var testing := " ".join(OS.get_cmdline_user_args()).contains("--test=")
	if OS.get_environment("TRAP_SAVE_FILE") != "":
		save_path = OS.get_environment("TRAP_SAVE_FILE")
	elif testing:
		save_path = "user://test_save.json"   # never touch the player's real save
	data = _defaults()
	# The save, or if a write was cut short: the new copy (.tmp), then the old one (.bak).
	for path in [save_path, save_path + ".tmp", save_path + ".bak"]:
		var loaded := _read_json(path) if FileAccess.file_exists(path) else {}
		if not loaded.is_empty():
			_merge(loaded)
			if path != save_path:
				print("[SAVE] Recovered the save from ", path)
				write()
			break
	if not FileAccess.file_exists(save_path) and not testing:
		var old := _old_pc_save_path()
		if old != "" and FileAccess.file_exists(old):
			_merge(_read_json(old))
			data["current_run"] = null
			print("[SAVE] Imported the PC version's save from ", old)
			write()
	if str(data.get("player_id", "")).length() < 8:
		# one id per install: a friend whose app was closed is recognised when they rejoin
		data["player_id"] = Crypto.new().generate_random_bytes(5).hex_encode()
		write()


func _defaults() -> Dictionary:
	return {
		"schema_version": SCHEMA_VERSION, "player_name": "", "last_character": null,
		"runs_played": 0, "best_caught": 0, "best_progress": 0, "best_house": 0,
		"currency": 0, "upgrades": {}, "current_run": null, "last_saved": null,
		"skip_cutscenes": false, "room_code": "",
		"solo_house": 0,   # house reached in the current solo run, for CONTINUE (0: none)
		"sound": true, "vibration": true, "show_fps": false,
		"last_join_code": "", "fullscreen": false, "player_id": "",
		"sold_key": "", "sold_ids": [],   # guest: what was sold in the host's current house
	}


func _old_pc_save_path() -> String:
	var root := OS.get_environment("LOCALAPPDATA")
	if root == "":
		root = OS.get_environment("HOME")
	if root == "":
		return ""
	return root.path_join("TrapLEGOFANFamily").path_join("save.json")


func _read_json(path: String) -> Dictionary:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return {}
	var parsed = JSON.parse_string(f.get_as_text())
	return parsed if parsed is Dictionary else {}


func _merge(loaded: Dictionary) -> void:
	for k in loaded:
		if not data.has(k):
			continue
		var d = data[k]
		var v = loaded[k]
		# keep the default when a damaged or hand-edited save has the wrong kind of value
		var numbers: bool = (d is int or d is float) and (v is int or v is float)
		if d == null or typeof(v) == typeof(d) or numbers:
			data[k] = v
	if not (data.get("upgrades") is Dictionary):
		data["upgrades"] = {}
	for k in ["runs_played", "best_caught", "best_progress", "best_house", "currency"]:
		data[k] = int(data.get(k, 0)) if (data.get(k) is float or data.get(k) is int) else 0
	var ups := {}
	for k in data["upgrades"]:
		var v = data["upgrades"][k]
		ups[str(k)] = int(v) if (v is float or v is int) else 0
	data["upgrades"] = ups


func write() -> bool:
	## Write the new save next to the old one, then swap them. There is always a
	## complete copy on disk (save, .tmp or .bak) that _ready can load, even if the
	## game is killed half way (Windows cannot rename over a file, so the old one
	## has to move out of the way first).
	data["schema_version"] = SCHEMA_VERSION
	data["last_saved"] = Time.get_unix_time_from_system()
	var tmp := save_path + ".tmp"
	var bak := save_path + ".bak"
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		push_warning("[SAVE] Write failed: %s" % FileAccess.get_open_error())
		return false
	f.store_string(JSON.stringify(data, "  "))
	f.close()
	var dir := DirAccess.open(save_path.get_base_dir())
	if dir == null:
		return false
	if FileAccess.file_exists(save_path):
		if FileAccess.file_exists(bak):
			dir.remove(bak)
		dir.rename(save_path, bak)
	if dir.rename(tmp, save_path) == OK:
		dir.remove(bak)
		return true
	if not FileAccess.file_exists(save_path) and FileAccess.file_exists(bak):
		dir.rename(bak, save_path)   # put the old save back; the new one stays in .tmp
	return false


func get_int(key: String) -> int:
	var v = data.get(key, 0)
	return int(v) if (v is float or v is int) else 0
