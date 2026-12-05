extends Node
## Save data (autoload "Save"). Same fields as the PC version's save.json. On first
## start on Windows it imports the PC version's save, so coins and upgrades carry over.

const SAVE_PATH := "user://save.json"
const SCHEMA_VERSION := 1

var data := {}


func _ready() -> void:
	data = _defaults()
	if FileAccess.file_exists(SAVE_PATH):
		_merge(_read_json(SAVE_PATH))
	else:
		var old := _old_pc_save_path()
		if old != "" and FileAccess.file_exists(old):
			_merge(_read_json(old))
			data["current_run"] = null
			print("[SAVE] Imported the PC version's save from ", old)
			write()


func _defaults() -> Dictionary:
	return {
		"schema_version": SCHEMA_VERSION, "player_name": "", "last_character": null,
		"runs_played": 0, "best_caught": 0, "best_progress": 0, "best_house": 0,
		"currency": 0, "upgrades": {}, "current_run": null, "last_saved": null,
		"skip_cutscenes": false, "room_code": "",
		"solo_house": 0,   # house reached in the current solo run, for CONTINUE (0: none)
		"sound": true, "vibration": true, "show_fps": false,
		"last_join_code": "", "fullscreen": false,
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
		if data.has(k):
			data[k] = loaded[k]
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
	data["schema_version"] = SCHEMA_VERSION
	data["last_saved"] = Time.get_unix_time_from_system()
	var tmp := SAVE_PATH + ".tmp"
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		push_warning("[SAVE] Write failed: %s" % FileAccess.get_open_error())
		return false
	f.store_string(JSON.stringify(data, "  "))
	f.close()
	var dir := DirAccess.open("user://")
	if dir == null:
		return false
	# Write-then-rename so a crash never leaves a half-written save behind.
	var src := tmp.trim_prefix("user://")
	var dst := SAVE_PATH.trim_prefix("user://")
	if dir.rename(src, dst) == OK:
		return true
	dir.remove(dst)   # some platforms refuse to rename over an existing file
	return dir.rename(src, dst) == OK


func get_int(key: String) -> int:
	var v = data.get(key, 0)
	return int(v) if (v is float or v is int) else 0
