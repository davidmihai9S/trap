class_name NetSession
extends Node
## One online room (port of the PC version's P2PSession, relay mode). Both players
## join the Metered channel "trap-game-<code>"; the guest says hello, the host answers
## welcome / room_full / bad_version. Game messages are batched and sent through
## Metered about 8 times a second; messages with the same key replace each other while
## they wait, so only the newest position/world update goes out.
## Wire-compatible with the PC version, so PC and Godot players can play together.
##
## Phones pause the game while it is in the background (e.g. to send the room code in
## a chat app) and the service drops a silent connection after about a minute. So when
## our connection drops we reconnect to the same room, and players are recognised by
## their game id, not their connection: a friend who comes back on a new connection
## picks up where they left off. A friend who disappears without saying bye is "lost"
## for up to LOST_GRACE seconds before they count as gone.

const METERED_API_KEY := "pk_live_89cc9df1d3ec06914ef516c00d16a60eff5c54e8"
const CHANNEL_PREFIX := "trap-game-"
const GAME_ID := "trap-lf1"
const PROTOCOL_VERSION := 2
const ROOM_ALPHABET := "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # random codes: no 0/O or 1/I
const CODE_CHARS := "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"  # codes people make up
const ROOM_CODE_LEN := 6
const CODE_MIN := 4
const CODE_MAX := 12
const FLUSH_INTERVAL := 1.0 / 8.0
const HELLO_RETRY := 1.0
const FIND_HOST_TIMEOUT := 180.0   # guest: stop looking for the host after this
const EMPTY_ROOM_HINT := 12.0      # guest: then say that nobody is in the room yet
const LOST_GRACE := 300.0          # wait this long for a friend whose connection dropped
const TAKEN_CHECK := 2.0           # host: listen this long for a game already using the code
const CONNECT_TIMEOUT := 15.0
const MAX_RETRY_DELAY := 8.0
const MAX_BATCH := 64

var player_name := ""
var character := {}
var is_host := false
var client_id := ""
var room := ""
var status := "Starting..."
var error := ""
var error_kind := ""        # "taken": another game already uses this code
var closed := false
var partner = null          # {"id", "name", "character"} after the handshake
var link := "none"          # "none" | "relay"
var ping_ms := -1
var lost := false           # the partner's connection dropped; waiting for them
var offline := false        # our own connection dropped; reconnecting
var checking := false       # host: making sure nobody else uses the code
var last_heard := 0.0       # when the partner last sent anything

var _client: MeteredClient
var _channel := ""
var _remotes := {}          # metered peer id -> true
var _partner_peer := ""     # the partner's current connection ("" while lost)
var _old_partner_peer := "" # host: their connection before ours dropped
var _out: Array = []
var _out_keys := {}
var _incoming: Array = []
var _ever_online := false
var _subscribed := false
var _looking_since := 0.0   # guest: started looking for the host
var _seen_anyone := false
var _code_checked := false
var _check_until := 0.0
var _reprobe_at := 0.0
var _lost_since := 0.0
var _offline_since := 0.0
var _retry_at := 0.0
var _retry_delay := 1.0
var _welcomed := {}         # peer -> when we last sent them welcome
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
		if CODE_CHARS.contains(ch):
			out += ch
	return out.substr(0, CODE_MAX)


static func player_id() -> String:
	## The same id on every launch (kept in the save): a friend whose app was closed
	## is recognised when they come back, instead of the room looking full.
	var pid := str(Save.data.get("player_id", ""))
	if pid.length() < 8:
		pid = Crypto.new().generate_random_bytes(5).hex_encode()
		Save.data["player_id"] = pid
		Save.write()
	return pid


static func valid_room_code(code: String) -> bool:
	return code.length() >= CODE_MIN and code.length() <= CODE_MAX and normalize_room_code(code) == code


func setup(p_name: String, p_character: Dictionary, host: bool, code := "") -> NetSession:
	player_name = p_name.substr(0, 24)
	character = p_character.duplicate(true)
	is_host = host
	client_id = player_id()
	room = normalize_room_code(code)
	if not valid_room_code(room):
		room = new_room_code()
	_channel = CHANNEL_PREFIX + room.to_lower()
	status = "Connecting to the online service..."
	_connect()
	return self


func can_start() -> bool:
	## Host: the room is open and nobody else turned out to be using the code.
	return error == "" and not closed and _code_checked and not checking


func connected() -> bool:
	## Playing together right now.
	return partner != null and _partner_peer != "" and not closed and error == ""


func has_partner() -> bool:
	## Playing together, or waiting for the friend to come back.
	return partner != null and not closed and error == ""


func silent_for() -> float:
	## Seconds since the friend last sent anything (their app may be in the background).
	return _now() - last_heard if connected() else 0.0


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


# ── connection to the service ────────────────────────────────────────────────
func _connect() -> void:
	if _client != null:
		_client.close()
	_client = MeteredClient.new()
	_client.open(METERED_API_KEY)
	_retry_at = _now() + CONNECT_TIMEOUT    # try again if this attempt hangs


func _went_offline() -> void:
	var now := _now()
	if not offline:
		offline = true
		_offline_since = now
		_retry_delay = 0.25     # first retry right away, then back off
		_incoming.append({"t": "_offline"})
	_subscribed = false
	_remotes.clear()
	if _partner_peer != "":
		_old_partner_peer = _partner_peer
		_lose_partner("Connection lost.")
	_retry_at = now + _retry_delay
	_retry_delay = minf(_retry_delay * 2.0, MAX_RETRY_DELAY)
	_update_status()


func _process(_delta: float) -> void:
	if closed:
		return
	for ev in _client.poll():
		match ev["type"]:
			"welcome":
				_ever_online = true
				_client.subscribe(_channel)
				_subscribed = true
				_retry_at = 0.0
				if _looking_since == 0.0:
					_looking_since = _now()
				if offline:
					offline = false
					_incoming.append({"t": "_online"})
				_update_status()
			"presence":
				if ev["channel"] == _channel:
					_on_presence(ev["joined"], ev["left"])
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
				elif not _ever_online and not offline:
					_fail("Could not reach the online service. Check your internet connection.")
				else:
					_went_offline()
		if closed or error != "":
			return
	if closed or error != "":
		return
	var now := _now()
	if _retry_at > 0.0 and now >= _retry_at:
		if not offline:          # the first attempt hung
			_fail("Could not reach the online service. Check your internet connection.")
			return
		_connect()
	if lost and now - _lost_since > LOST_GRACE:
		var who: String = partner["name"]
		if is_host:
			_drop_partner("%s didn't come back." % who)
		else:
			_fail("Lost the connection to %s." % who)
			return
	if _reprobe_at > 0.0 and now >= _reprobe_at:
		_reprobe_at = 0.0
		if checking and partner == null:
			_probe_hosts(_remotes.keys())
	if checking and now > _check_until:
		checking = false
		_update_status()
	if _subscribed and not is_host and _partner_peer == "":
		if partner == null:
			if now - _looking_since > FIND_HOST_TIMEOUT:
				if _seen_anyone:
					_fail("The host of room %s didn't answer. Ask them to open the game again." % room)
				else:
					_fail("No game found with code %s. Check the code and that your friend is hosting." % room)
				return
			_update_status()
		if now - _last_hello > HELLO_RETRY:
			_last_hello = now
			for pid in _remotes:
				_client.send_to(pid, _hello("hello"))
	_flush(false)


func _update_status() -> void:
	if offline:
		status = "No connection. Reconnecting to room %s..." % room
	elif not _subscribed:
		status = "Connecting to the online service..."
	elif lost:
		status = "Waiting for %s to come back..." % partner["name"]
	elif partner != null:
		status = "Connected to %s" % partner["name"]
	elif is_host:
		status = "Checking the code..." if checking else "Waiting for a friend to join..."
	elif not _remotes.is_empty():
		status = "Found the room. Waiting for the host to answer (they may have switched apps)..."
	elif _now() - _looking_since > EMPTY_ROOM_HINT:
		status = "Nobody is in room %s yet. Waiting for the host..." % room
	else:
		status = "Looking for the host..."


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


func _send_welcome(pid: String) -> void:
	## Once per burst: a guest retries hello every second, and a phone coming back
	## from the background gets all of those at once.
	var now := _now()
	if now - float(_welcomed.get(pid, -10.0)) < 0.5:
		return
	_welcomed[pid] = now
	_client.send_to(pid, _hello("welcome"))


# ── who is in the room ───────────────────────────────────────────────────────
func _on_presence(joined: Array, left: Array) -> void:
	var others := []
	for pid in joined:
		if pid != _client.peer_id and not _remotes.has(pid):
			others.append(pid)
	if is_host and not _code_checked:
		# First look at the room: is anyone already here hosting it? We send a hello
		# with version 0: every host (any version, PC or phone) answers bad_version,
		# guests ignore hellos. Then, a second time in case they had not seen us yet.
		_code_checked = true
		if not others.is_empty():
			checking = true
			_check_until = _now() + TAKEN_CHECK
			_probe_hosts(others)
			_reprobe_at = _now() + 0.8
	for pid in others:
		_remote_joined(pid)
	for pid in left:
		if _remotes.has(pid):
			_remote_left(pid)
	_update_status()


func _probe_hosts(pids: Array) -> void:
	var probe := _hello("hello")
	probe["v"] = 0          # never a real version: hosts answer bad_version
	probe["role"] = "guest"
	for pid in pids:
		_client.send_to(pid, probe)


func _remote_joined(pid: String) -> void:
	_remotes[pid] = true
	_seen_anyone = true
	if is_host and lost and pid == _old_partner_peer:
		# we reconnected and our friend is still on the same connection
		_resume(pid)
		_send_welcome(pid)
	elif not is_host and _partner_peer == "":
		_client.send_to(pid, _hello("hello"))


func _remote_left(pid: String) -> void:
	_remotes.erase(pid)
	_welcomed.erase(pid)
	if pid == _partner_peer:
		_lose_partner("%s lost the connection." % partner["name"])


func _lose_partner(reason: String) -> void:
	if partner == null:
		return
	if not lost:
		lost = true
		_lost_since = _now()
		_incoming.append({"t": "_lost", "reason": reason})
	_partner_peer = ""
	link = "none"
	_out.clear(); _out_keys.clear()
	_update_status()


func _resume(pid: String) -> void:
	## The partner is reachable again, possibly on a new connection. Anything sent to
	## the old one may be lost, so the game resyncs (host: house + world).
	var changed := pid != _partner_peer
	_partner_peer = pid
	_old_partner_peer = ""
	link = "relay"
	last_heard = _now()
	if lost or changed:
		lost = false
		_out.clear(); _out_keys.clear()
		_incoming.append({"t": "_resumed"})
	_update_status()


func _drop_partner(reason: String) -> void:
	_partner_peer = ""
	_old_partner_peer = ""
	partner = null
	lost = false
	link = "none"
	_out.clear(); _out_keys.clear()
	_incoming.append({"t": "_left", "reason": reason})
	if is_host:
		status = "%s Room %s is still open." % [reason, room]
	else:
		_fail(reason)


# ── messages ─────────────────────────────────────────────────────────────────
func _on_data(from: String, data: Dictionary) -> void:
	var kind := str(data.get("t", ""))
	if kind in ["hello", "welcome", "room_full", "bad_version", "host_check", "room_taken"]:
		if _remotes.has(from):
			_handshake(from, data)
		return
	if from != _partner_peer or _partner_peer == "":
		return
	last_heard = _now()
	if kind == "b":
		_deliver_batch(data.get("m"))


func _handshake(from: String, data: Dictionary) -> void:
	var kind := str(data.get("t"))
	if data.get("game") != null and data.get("game") != GAME_ID:
		return
	var gid := str(data.get("id", ""))
	if kind == "host_check":
		if is_host and gid != client_id:
			_client.send_to(from, {"t": "room_taken", "game": GAME_ID, "id": client_id})
	elif kind in ["room_taken", "bad_version"] and is_host:
		# a host answered our probe (room_taken: 3.1 hosts answering host_check)
		if partner == null and gid != client_id and _now() < _check_until + 10.0:
			error_kind = "taken"
			_fail("Someone else is already using the code %s. Pick a different one." % room)
	elif kind == "hello" and is_host:
		if data.get("role") != "guest":
			return
		if data.get("v") != PROTOCOL_VERSION:
			_client.send_to(from, {"t": "bad_version", "v": PROTOCOL_VERSION})
			return
		if partner != null and gid == partner["id"]:
			# our friend again; after a reconnect it can be a new connection
			if from != _partner_peer:
				_resume(from)
			_send_welcome(from)
			return
		if partner != null and lost:
			# Our friend dropped and someone else joins (or they came back on a
			# reinstalled app or the PC version): let them in instead of "room full".
			_drop_partner("%s didn't come back." % partner["name"])
		if partner != null:
			_client.send_to(from, {"t": "room_full"})
			return
		_accept(from, data)
		var ev := {"t": "_joined"}
		ev.merge(partner)
		_incoming.append(ev)
		_send_welcome(from)
	elif kind == "welcome" and not is_host:
		if data.get("role") != "host":
			return
		if partner == null:
			_accept(from, data)
			var ev := {"t": "_joined"}
			ev.merge(partner)
			_incoming.append(ev)
		elif gid == partner["id"] and from != _partner_peer:
			_resume(from)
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
	lost = false
	checking = false
	last_heard = _now()
	_update_status()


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
				_drop_partner("%s left the game." % partner["name"])
			return
		if kind == "ping":
			send({"t": "pong", "ts": msg.get("ts")}, "pong")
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
		send({"t": "ping", "ts": Time.get_unix_time_from_system()}, "ping")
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
