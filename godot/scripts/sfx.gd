extends Node
## Sound effects and vibration (autoload "Sfx").
## The sounds are small retro blips built from simple waveforms when the game
## starts (on a background thread), so the game ships no audio files.
## Settings: Save.data "sound" and "vibration".

const RATE := 22050
const VOICES := 8
enum { SQUARE, TRIANGLE, SINE, NOISE }

var streams := {}            # name -> AudioStreamWAV
var recent: Array = []       # the last sounds played (tests look at it)
var _players: Array[AudioStreamPlayer] = []
var _next := 0
var _thread: Thread


func _ready() -> void:
	for i in VOICES:
		var p := AudioStreamPlayer.new()
		p.bus = "Master"
		add_child(p)
		_players.append(p)
	_thread = Thread.new()
	_thread.start(_build_all)


func _exit_tree() -> void:
	if _thread != null and _thread.is_started():
		_thread.wait_to_finish()


func play(name: String, volume_db := 0.0, pitch := 1.0) -> void:
	if not Save.data.get("sound", true) or not streams.has(name):
		return
	recent.append(name)
	if recent.size() > 20:
		recent.pop_front()
	var p := _players[_next]
	_next = (_next + 1) % _players.size()
	p.stream = streams[name]
	p.volume_db = volume_db
	p.pitch_scale = pitch
	p.play()


func buzz(ms: int) -> void:
	## Short vibration on phones (when allowed in the settings).
	if Save.data.get("vibration", true) and OS.has_feature("mobile"):
		Input.vibrate_handheld(ms)


# ── the sounds ───────────────────────────────────────────────────────────────
func _build_all() -> void:
	var made := {}
	# [start s, length s, from Hz, to Hz, wave, volume]
	made["catch"] = _make([[0.0, 0.06, 523, 659, SQUARE, 0.22], [0.06, 0.10, 784, 1046, SQUARE, 0.22],
		[0.10, 0.12, 1568, 1568, TRIANGLE, 0.18]])
	made["hit"] = _make([[0.0, 0.07, 0, 0, NOISE, 0.32], [0.0, 0.12, 170, 70, SQUARE, 0.3]])
	made["hurt"] = _make([[0.0, 0.22, 320, 120, SQUARE, 0.28]])
	made["down"] = _make([[0.0, 0.55, 280, 55, SQUARE, 0.3], [0.0, 0.2, 0, 0, NOISE, 0.15]])
	made["alert"] = _make([[0.0, 0.09, 660, 660, TRIANGLE, 0.22], [0.1, 0.09, 880, 880, TRIANGLE, 0.22],
		[0.2, 0.09, 660, 660, TRIANGLE, 0.22], [0.3, 0.12, 880, 880, TRIANGLE, 0.22]])
	made["door"] = _make([[0.0, 0.12, 220, 440, TRIANGLE, 0.3], [0.05, 0.25, 0, 0, NOISE, 0.12]])
	made["boss"] = _make([[0.0, 0.28, 110, 110, SQUARE, 0.22], [0.3, 0.45, 92, 82, SQUARE, 0.24],
		[0.0, 0.75, 55, 55, TRIANGLE, 0.3]])
	made["win"] = _make([[0.0, 0.09, 523, 523, SQUARE, 0.2], [0.09, 0.09, 659, 659, SQUARE, 0.2],
		[0.18, 0.09, 784, 784, SQUARE, 0.2], [0.27, 0.3, 1046, 1046, SQUARE, 0.2], [0.27, 0.3, 523, 523, TRIANGLE, 0.2]])
	made["coins"] = _make([[0.0, 0.07, 1318, 1318, TRIANGLE, 0.28], [0.07, 0.16, 1760, 1760, TRIANGLE, 0.28]])
	made["buy"] = _make([[0.0, 0.25, 300, 1200, SQUARE, 0.16], [0.0, 0.25, 600, 2400, TRIANGLE, 0.1]])
	made["lose"] = _make([[0.0, 0.18, 392, 392, SQUARE, 0.22], [0.2, 0.18, 330, 330, SQUARE, 0.22],
		[0.4, 0.45, 262, 247, SQUARE, 0.22]])
	made["house"] = _make([[0.0, 0.08, 392, 392, TRIANGLE, 0.26], [0.08, 0.08, 523, 523, TRIANGLE, 0.26],
		[0.16, 0.18, 659, 659, TRIANGLE, 0.26]])
	made["join"] = _make([[0.0, 0.08, 659, 659, TRIANGLE, 0.24], [0.08, 0.16, 988, 988, TRIANGLE, 0.24]])
	_publish.call_deferred(made)


func _publish(made: Dictionary) -> void:
	streams = made


func _make(parts: Array) -> AudioStreamWAV:
	var total := 0.0
	for p in parts:
		total = maxf(total, p[0] + p[1])
	var buf := PackedFloat32Array()
	buf.resize(int(total * RATE) + 1)
	buf.fill(0.0)
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	for p in parts:
		var s0 := int(p[0] * RATE)
		var n := int(p[1] * RATE)
		var f0: float = p[2]
		var f1: float = p[3]
		var wave: int = p[4]
		var vol: float = p[5]
		var phase := 0.0
		var attack := 0.004 * RATE
		for i in n:
			var t := float(i) / n
			phase += lerpf(f0, f1, t) / RATE
			var x: float
			if wave == SQUARE:
				x = 1.0 if fmod(phase, 1.0) < 0.5 else -1.0
			elif wave == TRIANGLE:
				x = 4.0 * absf(fmod(phase, 1.0) - 0.5) - 1.0
			elif wave == SINE:
				x = sin(TAU * phase)
			else:
				x = rng.randf_range(-1.0, 1.0)
			var env := minf(1.0, i / attack) * pow(1.0 - t, 1.6)   # quick attack, smooth fade
			buf[s0 + i] += x * vol * env
	var bytes := PackedByteArray()
	bytes.resize(buf.size() * 2)
	for i in buf.size():
		bytes.encode_s16(i * 2, int(clampf(buf[i], -1.0, 1.0) * 32000.0))
	var w := AudioStreamWAV.new()
	w.format = AudioStreamWAV.FORMAT_16_BITS
	w.mix_rate = RATE
	w.stereo = false
	w.data = bytes
	return w
