class_name NetSession
extends Node
## One online room (port of the PC version's P2PSession, relay mode). Both players
## join the Metered channel "trap-game-<code>"; the guest says hello, the host answers
## welcome / room_full / bad_version. Game messages are batched and sent through
## Metered about 8 times a second; messages with the same key replace each other while
## they wait, so only the newest position/world update goes out.
## Wire-compatible with the PC version, so PC and Godot players can play together.

const METERED_API_KEY := "pk_live_89cc9df1d3ec06914ef516c00d16a60eff5c54e8"
const CHANNEL_PREFIX := "trap-game-"
const GAME_ID := "trap-lf1"
const PROTOCOL_VERSION := 2
const ROOM_ALPHABET := "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
const ROOM_CODE_LEN := 6
const FLUSH_INTERVAL := 1.0 / 8.0
const HELLO_RETRY := 1.0
const FIND_HOST_TIMEOUT := 20.0
const MAX_BATCH := 64

var player_name := ""
var character := {}
var is_host := false
var client_id := ""
var room := ""
var status := "Starting..."
var error := ""
var closed := false
var partner = null          # {"id", "name", "character"} after the handshake
var link := "none"          # "none" | "relay"
var ping_ms := -1

var _client := MeteredClient.new()
var _channel := ""
var _remotes := {}          # metered peer id -> true
var _partner_peer := ""
var _out: Array = []
var _out_keys := {}
var _incoming: Array = []
var _joined_at := 0.0
var _subscribed := false
var _last_hello := 0.0
var _last_flush := 0.0
var _last_ping := 0.0


static func new_room_code() -> String:
	var s := ""
	for i in ROOM_CODE_LEN:
		s += ROOM_ALPHABET[randi() % ROOM_ALPHABET.length()]
	return s


static func normalize_room_code(text: String) -> String:
	var out := ""
	for ch in text.to_upper():
		if ROOM_ALPHABET.contains(ch):
			out += ch
	return out.substr(0, ROOM_CODE_LEN)


func setup(p_name: String, p_character: Dictionary, host: bool, code := "") -> NetSession:
	player_name = p_name.substr(0, 24)
	character = p_character.duplicate(true)
	is_host = host
	client_id = Crypto.new().generate_random_bytes(5).hex_encode()
	room = normalize_room_code(code)
	if room.length() != ROOM_CODE_LEN:
		room = new_room_code()
	_channel = CHANNEL_PREFIX + room.to_lower()
	status = "Connecting to the online service..."
	_client.open(METERED_API_KEY)
	return self


func connected() -> bool:
	return partner != null and not closed and error == ""


func send(msg: Dictionary, key = null) -> void:
	if closed or partner == null:
		return
	if key != null and _out_keys.has(key):
		_out[_out_keys[key]] = msg
		return
	if _out.size() >= 512:
		_out.clear(); _out_keys.clear()
	if key != null:
		_out_keys[key] = _out.size()
	_out.append(msg)


func poll() -> Array:
	var out := _incoming
	_incoming = []
	return out


func close() -> void:
	if closed:
		return
	if partner != null and _partner_peer != "":
		_out.append({"t": "bye"})
		_flush(true)
	closed = true
	_client.close()
	queue_free()


func _process(_delta: float) -> void:
	if closed:
		return
	for ev in _client.poll():
		match ev["type"]:
			"welcome":
				_client.subscribe(_channel)
				_subscribed = true
				_joined_at = _now()
				status = "Waiting for a friend to join..." if is_host else "Looking for the host..."
			"presence":
				if ev["channel"] == _channel:
					for pid in ev["joined"]:
						if pid != _client.peer_id and not _remotes.has(pid):
							_remote_joined(pid)
					for pid in ev["left"]:
						if _remotes.has(pid):
							_remote_left(pid)
			"direct":
				var data = ev["data"]
				if data is Dictionary and data.has("t"):
					_on_data(ev["from"], data)
			"error":
				var code: String = ev["code"]
				if code in ["channel_not_authorized", "action_not_permitted"]:
					_fail("The online service refused this room (check the Metered key permissions).")
				elif code in ["invalid_token", "token_expired", "account_suspended"]:
					_fail("The online service rejected the game's key.")
				elif "quota" in code or "rate" in code:
					status = "The online service is busy (message limit)..."
			"closed":
				if ev["code"] == 4011:
					_fail("The online service is busy (message limit reached). Try again later.")
				elif _client.peer_id == "":
					_fail("Could not reach the online service. Check your internet connection.")
				else:
					_fail("Lost the connection to the online service.")
	if closed or error != "":
		return
	var now := _now()
	if _subscribed and not is_host and partner == null:
		if now - _joined_at > FIND_HOST_TIMEOUT:
			_fail("No game found with code %s. Check the code and that your friend is hosting." % room)
			return
		if now - _last_hello > HELLO_RETRY:
			_last_hello = now
			for pid in _remotes:
				_client.send_to(pid, _hello("hello"))
	_flush(false)


func _now() -> float:
	return Time.get_ticks_msec() / 1000.0


func _fail(text: String) -> void:
	if error == "":
		error = text
		status = text
		_incoming.append({"t": "_error", "message": text})


func _hello(kind: String) -> Dictionary:
	return {"t": kind, "game": GAME_ID, "v": PROTOCOL_VERSION, "id": client_id,
		"role": "host" if is_host else "guest", "name": player_name, "character": character, "rtc": false}


func _remote_joined(pid: String) -> void:
	_remotes[pid] = true
	if not is_host and partner == null:
		status = "Found a player, saying hello..."
		_client.send_to(pid, _hello("hello"))


func _remote_left(pid: String) -> void:
	_remotes.erase(pid)
	if pid == _partner_peer:
		_drop_partner("Your friend left the game.")


func _drop_partner(reason: String) -> void:
	_partner_peer = ""
	partner = null
	link = "none"
	_out.clear(); _out_keys.clear()
	_incoming.append({"t": "_left", "reason": reason})
	if is_host:
		status = "%s Room %s is still open." % [reason, room]
	else:
		_fail(reason)


func _on_data(from: String, data: Dictionary) -> void:
	var kind := str(data.get("t", ""))
	if kind in ["hello", "welcome", "room_full", "bad_version"]:
		if _remotes.has(from):
			_handshake(from, data)
		return
	if from != _partner_peer or _partner_peer == "":
		return
	if kind == "b":
		_deliver_batch(data.get("m"))


func _handshake(from: String, data: Dictionary) -> void:
	var kind := str(data.get("t"))
	if data.get("game") != null and data.get("game") != GAME_ID:
		return
	if kind == "hello" and is_host:
		if data.get("role") != "guest":
			return
		if data.get("v") != PROTOCOL_VERSION:
			_client.send_to(from, {"t": "bad_version", "v": PROTOCOL_VERSION})
			return
		if _partner_peer != "" and from != _partner_peer:
			_client.send_to(from, {"t": "room_full"})
			return
		if _partner_peer == "":
			_accept(from, data)
			var ev := {"t": "_joined"}
			ev.merge(partner)
			_incoming.append(ev)
		_client.send_to(from, _hello("welcome"))   # (re)send: the guest retries hello
	elif kind == "welcome" and not is_host:
		if data.get("role") != "host" or partner != null:
			return
		_accept(from, data)
		var ev := {"t": "_joined"}
		ev.merge(partner)
		_incoming.append(ev)
	elif kind == "room_full" and not is_host and partner == null:
		_fail("That room is full (two players max).")
	elif kind == "bad_version" and not is_host and partner == null:
		_fail("Your friend has a different version of the game. Both players need the same version.")


func _accept(from: String, data: Dictionary) -> void:
	_partner_peer = from
	var ch = data.get("character")
	partner = {
		"id": str(data.get("id", from)).substr(0, 32),
		"name": str(data.get("name", "Friend")).substr(0, 24),
		"character": ch if ch is Dictionary else {},
	}
	link = "relay"
	status = "Connected to %s" % partner["name"]


func _deliver_batch(msgs) -> void:
	if not (msgs is Array):
		return
	for i in mini(msgs.size(), MAX_BATCH):
		var msg = msgs[i]
		if not (msg is Dictionary):
			continue
		var kind = msg.get("t")
		if kind == "bye":
			if _partner_peer != "":
				_drop_partner("Your friend left the game.")
			return
		if kind == "ping":
			send({"t": "pong", "ts": msg.get("ts")})
			continue
		if kind == "pong":
			var ts = msg.get("ts")
			if ts is float or ts is int:
				ping_ms = maxi(0, int((Time.get_unix_time_from_system() - float(ts)) * 1000))
			continue
		if kind is String and not kind.begins_with("_"):
			_incoming.append(msg)


func _flush(force: bool) -> void:
	if _partner_peer == "":
		return
	var now := _now()
	if not force and now - _last_flush < FLUSH_INTERVAL:
		return
	if not force and now - _last_ping > 2.5:
		_last_ping = now
		send({"t": "ping", "ts": Time.get_unix_time_from_system()})
	if _out.is_empty():
		return
	var n := mini(_out.size(), MAX_BATCH)
	var batch := _out.slice(0, n)
	_out = _out.slice(n)
	var keys := {}
	for k in _out_keys:
		if _out_keys[k] >= n:
			keys[k] = _out_keys[k] - n
	_out_keys = keys
	_last_flush = now
	_client.send_to(_partner_peer, {"t": "b", "m": batch})
	if force:
		_client.poll()
