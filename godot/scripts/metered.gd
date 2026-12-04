class_name MeteredClient
extends RefCounted
## Minimal Metered Realtime signalling client (the protocol the Python SDK speaks):
## JSON frames over a WebSocket. Connect -> "welcome" (our peer id) -> "subscribe" to
## a channel -> "presence" frames list who is in it; "send" delivers data to one
## peer, which receives it as a "direct" frame. A "ping" every 20 s keeps it alive.

const DEFAULT_URL := "wss://rms.metered.ca"
const HEARTBEAT := 20.0

var peer_id := ""
var events: Array = []    # {"type": "welcome"|"presence"|"direct"|"error"|"closed", ...}
var _ws := WebSocketPeer.new()
var _state := "idle"      # idle, connecting, open, closed
var _pending: Array = []  # frames queued before the socket opened
var _last_ping := 0.0
var _closed_reported := false


func open(api_key: String) -> int:
	var base := OS.get_environment("TRAP_METERED_URL")   # tests: a local relay
	if base == "":
		base = DEFAULT_URL
	var url := "%s/v1?key=%s" % [base, api_key.uri_encode()]
	_ws.inbound_buffer_size = 1 << 20
	_ws.outbound_buffer_size = 1 << 20
	var tls: TLSOptions = null
	var ca_path := OS.get_environment("TRAP_CA_FILE")     # tests behind a TLS proxy
	if ca_path != "":
		var ca := X509Certificate.new()
		if ca.load(ca_path) == OK:
			tls = TLSOptions.client(ca)
	var err := _ws.connect_to_url(url, tls) if tls != null else _ws.connect_to_url(url)
	_state = "connecting" if err == OK else "closed"
	if err != OK:
		events.append({"type": "closed", "code": -1, "reason": "connect failed (%d)" % err})
		_closed_reported = true
	return err


func is_open() -> bool:
	return _state == "open" and peer_id != ""


func subscribe(channel: String) -> void:
	_send_frame({"type": "subscribe", "channel": channel, "requestId": _request_id()})


func send_to(to_peer: String, data) -> void:
	_send_frame({"type": "send", "to": to_peer, "data": data})


func close() -> void:
	if _state in ["connecting", "open"]:
		_ws.close(1000, "game closed")
	_state = "closed"


func poll() -> Array:
	## Pump the socket; returns the events since the last call.
	if _state == "idle":
		return []
	_ws.poll()
	var st := _ws.get_ready_state()
	if st == WebSocketPeer.STATE_OPEN:
		if _state == "connecting":
			_state = "open"
			_last_ping = Time.get_ticks_msec() / 1000.0
			for frame in _pending:
				_ws.send_text(frame)
			_pending.clear()
		while _ws.get_available_packet_count() > 0:
			var pkt := _ws.get_packet()
			if _ws.was_string_packet():
				_handle(pkt.get_string_from_utf8())
		var now := Time.get_ticks_msec() / 1000.0
		if now - _last_ping > HEARTBEAT:
			_last_ping = now
			_ws.send_text(JSON.stringify({"type": "ping"}))
	elif st == WebSocketPeer.STATE_CLOSED and not _closed_reported:
		_closed_reported = true
		_state = "closed"
		events.append({"type": "closed", "code": _ws.get_close_code(), "reason": _ws.get_close_reason()})
	var out := events
	events = []
	return out


func _send_frame(frame: Dictionary) -> void:
	var s := JSON.stringify(frame)
	if _state == "open":
		_ws.send_text(s)
	elif _state == "connecting":
		_pending.append(s)


func _handle(raw: String) -> void:
	var env = JSON.parse_string(raw)
	if not (env is Dictionary):
		return
	match str(env.get("type", "")):
		"welcome":
			peer_id = str(env.get("peerId", ""))
			events.append({"type": "welcome", "peer_id": peer_id})
		"presence":
			events.append({"type": "presence", "channel": str(env.get("channel", "")),
				"joined": _peer_ids(env.get("joined")), "left": _peer_ids(env.get("left"))})
		"direct":
			events.append({"type": "direct", "from": str(env.get("from", "")), "data": env.get("data")})
		"error":
			events.append({"type": "error", "code": str(env.get("code", "")), "message": str(env.get("message", ""))})
		"going_away":
			events.append({"type": "error", "code": "going_away", "message": "server restarting"})
		_:
			pass   # ack, pong, message


func _peer_ids(v) -> Array:
	var out := []
	if v is Array:
		for e in v:
			if e is Dictionary and e.get("peerId") is String:
				out.append(e["peerId"])
	return out


func _request_id() -> String:
	var b := Crypto.new().generate_random_bytes(16)
	return b.hex_encode()
