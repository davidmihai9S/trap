"""Online co-op transport for Trap LEGO FAN 1's Family.

How it works
------------
* Both players join the same Metered Realtime channel (``trap-game-<room code>``).
* The guest says hello to the host through Metered (server-routed messages). The
  host answers with ``welcome`` (or ``room_full`` when it already has a partner).
* As soon as the handshake is done the session is "connected" and game messages
  can flow. They go over Metered relay first, and switch to a direct WebRTC data
  channel once it opens. If WebRTC can never connect (strict NAT / firewall) the
  game simply keeps using the relay, at a lower send rate.
* Where the WebRTC library (aiortc) is not installed - the Android build - the
  session runs in relay-only mode on the plain signalling client. The handshake
  tells the other side, so a PC playing with a phone does not try WebRTC either.

The game thread only ever touches ``send()``, ``poll()``, ``close()`` and a few
read-only attributes; all networking runs on a private asyncio thread.
"""
import asyncio
import importlib.util
import json
import os
import queue
import secrets
import threading
import time
import uuid

METERED_API_KEY = "pk_live_89cc9df1d3ec06914ef516c00d16a60eff5c54e8"
CHANNEL_PREFIX = "trap-game-"
GAME_ID = "trap-lf1"
PROTOCOL_VERSION = 2
ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # random codes: no 0/O or 1/I
ROOM_CODE_LEN = 6
CODE_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"  # codes hosts make up (Godot version)
CODE_MIN, CODE_MAX = 4, 12

# Send pacing. Direct WebRTC is cheap; the Metered relay is rate limited, so batch
# harder while we are on it.
DIRECT_FLUSH_INTERVAL = 1 / 30
RELAY_FLUSH_INTERVAL = 1 / 8
HELLO_RETRY_INTERVAL = 1.0
GUEST_FIND_HOST_TIMEOUT = 20.0
MAX_BATCH = 64

try:
    from metered_realtime import (
        MeteredPeer, PeerJoined, PeerLeft, StateChange, Data, FatalError,
        DataChannel, DataChannelOpened, DCOpen, DCClose, DCMessage,
        SignallingClient, SubscribeOptions, Connected, Presence, Direct,
        Disconnected, ServerError,
    )
    SDK_ERROR = ""
except Exception as exc:  # pragma: no cover - depends on the install
    MeteredPeer = None
    SDK_ERROR = f"Online play needs the Metered SDK ({exc.__class__.__name__}). Run: py -m pip install -r requirements.txt"


def _webrtc_available():
    if os.environ.get("TRAP_NO_WEBRTC") == "1":
        return False
    try:
        return importlib.util.find_spec("aiortc") is not None
    except Exception:
        return False


# Direct WebRTC links need aiortc (desktop). Without it the game plays over the relay.
WEBRTC_AVAILABLE = MeteredPeer is not None and _webrtc_available()

_FATAL_SERVER_CODES = {
    "account_suspended", "channel_not_authorized", "action_not_permitted",
    "invalid_token", "token_expired",
}


def online_available():
    return MeteredPeer is not None


class _RelayRemote:
    """Stand-in for ``RemotePeer`` in relay-only mode: just server-routed sends."""
    polite = True   # never opens a WebRTC data channel

    def __init__(self, client, peer_id):
        self._client = client
        self.id = peer_id

    async def send(self, data):
        await self._client.send(self.id, data)


def new_room_code():
    return "".join(secrets.choice(ROOM_ALPHABET) for _ in range(ROOM_CODE_LEN))


def normalize_room_code(text):
    return "".join(ch for ch in str(text or "").upper() if ch in CODE_CHARS)[:CODE_MAX]


def valid_room_code(code):
    return CODE_MIN <= len(code) <= CODE_MAX and normalize_room_code(code) == code


def _scrap_ready():
    import pygame
    if not pygame.scrap.get_init():
        pygame.scrap.init()
    return pygame


def clipboard_copy(text):
    try:
        pygame = _scrap_ready()
        if hasattr(pygame.scrap, "put_text"):
            pygame.scrap.put_text(text)
        else:
            pygame.scrap.put(pygame.SCRAP_TEXT, text.encode("utf-8"))
        return True
    except Exception:
        pass
    try:  # Fallback that works on every desktop with Tk installed.
        import tkinter
        root = tkinter.Tk(); root.withdraw()
        root.clipboard_clear(); root.clipboard_append(text); root.update()
        root.destroy()
        return True
    except Exception:
        return False


def clipboard_paste():
    try:
        pygame = _scrap_ready()
        if hasattr(pygame.scrap, "get_text"):
            data = pygame.scrap.get_text()
            if data:
                return str(data).split("\x00", 1)[0]
        else:
            data = pygame.scrap.get(pygame.SCRAP_TEXT)
            if data:
                return data.decode("utf-8", "ignore").split("\x00", 1)[0]
    except Exception:
        pass
    try:
        import tkinter
        root = tkinter.Tk(); root.withdraw()
        text = root.clipboard_get()
        root.destroy()
        return str(text)
    except Exception:
        return ""


class P2PSession:
    """One online room. ``host=True`` creates the room, otherwise joins ``room``."""

    def __init__(self, name, character, host=False, room=None):
        self.name = str(name)[:24]
        self.character = dict(character or {})
        self.is_host = bool(host)
        self.client_id = uuid.uuid4().hex[:10]
        code = normalize_room_code(room)
        self.room = code if valid_room_code(code) else new_room_code()
        self.status = "Starting..."
        self.error = ""
        self.closed = False
        self.partner = None          # {"id", "name", "character"} after the handshake
        self.link = "none"           # "none" | "relay" | "direct"
        self.ping_ms = None
        self.rtc = WEBRTC_AVAILABLE  # False: relay-only (no aiortc, e.g. Android)

        self._incoming = queue.Queue()
        self._out_lock = threading.Lock()
        self._out = []               # pending messages, in order
        self._out_keys = {}          # coalescing key -> index into _out
        self._peer = None
        self._remotes = {}           # metered peer id -> RemotePeer
        self._partner_peer = None    # RemotePeer of the accepted partner
        self._partner_rtc = False    # partner can do WebRTC too
        self._own_id = None          # our Metered peer id (relay-only mode)
        self._channel = None
        self._dc = None              # DataChannel wrapper to the partner
        self._pending_raw = {}       # data channels that arrived before the handshake
        self._last_ping = 0.0
        self._last_flush = 0.0
        self._last_rx = 0.0
        self._thread = threading.Thread(target=self._thread_main, name="trap-p2p", daemon=True)
        self._thread.start()

    # ── public API (game thread) ─────────────────────────────────────────────
    @property
    def connected(self):
        return self.partner is not None and not self.closed and not self.error

    def send(self, msg, key=None):
        """Queue ``msg`` for the partner. Messages that share ``key`` replace each
        other while waiting, so only the newest position/world update is sent."""
        if self.closed or self.partner is None:
            return
        with self._out_lock:
            if key is not None and key in self._out_keys:
                self._out[self._out_keys[key]] = msg
                return
            if len(self._out) >= 512:  # partner unreachable for a long time
                self._out.clear(); self._out_keys.clear()
            if key is not None:
                self._out_keys[key] = len(self._out)
            self._out.append(msg)

    def poll(self):
        out = []
        while True:
            try:
                out.append(self._incoming.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        if self.closed:
            return
        if self.partner is not None:
            # Best effort goodbye (flushed by the network thread on its way out)
            # so the other side does not have to wait for a timeout.
            with self._out_lock:
                self._out.append({"t": "bye"})
        self.closed = True
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=1.0)

    # ── networking thread ────────────────────────────────────────────────────
    def _thread_main(self):
        if MeteredPeer is None:
            self._fail(SDK_ERROR)
            return
        try:
            asyncio.run(self._run() if self.rtc else self._run_relay_only())
        except Exception as exc:
            self._fail(f"Online error: {exc}")

    def _fail(self, text):
        if not self.error:
            self.error = text
            self.status = text
            self._incoming.put({"t": "_error", "message": text})

    async def _run(self):
        peer = MeteredPeer(api_key=METERED_API_KEY)
        self._peer = peer
        peer.on(PeerJoined, self._on_peer_joined)
        peer.on(PeerLeft, self._on_peer_left)
        peer.on(Data, self._on_relay_data)
        peer.on(FatalError, lambda ev: self._fail(self._friendly_error(ev.err)))

        self.status = "Connecting to the online service..."
        try:
            await peer.join(CHANNEL_PREFIX + self.room.lower())
        except Exception as exc:
            self._fail(self._friendly_error(exc))
            await self._safe_close(peer)
            return
        await self._main_loop()
        await self._safe_close(peer)

    async def _run_relay_only(self):
        client = SignallingClient(api_key=METERED_API_KEY)
        self._peer = client
        self._channel = CHANNEL_PREFIX + self.room.lower()
        client.on(Connected, self._on_connected_relay)
        client.on(Presence, self._on_presence_relay)
        client.on(Direct, self._on_direct_relay)
        client.on(ServerError, self._on_server_error_relay)
        client.on(Disconnected, self._on_disconnected_relay)

        self.status = "Connecting to the online service..."
        try:
            await client.connect()
            await client.subscribe(self._channel, SubscribeOptions())
        except Exception as exc:
            self._fail(self._friendly_error(exc))
            await self._safe_close(client)
            return
        await self._main_loop()
        await self._safe_close(client)

    async def _main_loop(self):
        joined_at = time.time()
        if self.partner is None:
            self.status = "Waiting for a friend to join..." if self.is_host else "Looking for the host..."

        last_hello = 0.0
        while not self.closed and not self.error:
            now = time.time()
            if not self.is_host and self.partner is None:
                if now - joined_at > GUEST_FIND_HOST_TIMEOUT:
                    self._fail(f"No game found with code {self.room}. Check the code and that your friend is hosting.")
                    break
                if now - last_hello > HELLO_RETRY_INTERVAL:
                    last_hello = now
                    for remote in list(self._remotes.values()):
                        await self._relay_send(remote, self._hello("hello"))
            await self._flush(now)
            await asyncio.sleep(0.01)
        await self._flush(time.time(), force=True)

    @staticmethod
    async def _safe_close(peer):
        try:
            if isinstance(peer, SignallingClient):
                await asyncio.wait_for(peer.close(1000, "game closed"), timeout=3)
            else:
                await asyncio.wait_for(peer.close("game closed"), timeout=3)
        except Exception:
            pass

    # ── relay-only mode (plain signalling client) ────────────────────────────
    def _on_connected_relay(self, ev):
        self._own_id = ev.peer_id

    def _on_presence_relay(self, ev):
        if ev.channel != self._channel:
            return
        for p in ev.joined:
            if p.peer_id != self._own_id and p.peer_id not in self._remotes:
                self._remote_joined(_RelayRemote(self._peer, p.peer_id))
        for p in ev.left:
            remote = self._remotes.get(p.peer_id)
            if remote is not None:
                self._remote_left(remote)

    def _on_direct_relay(self, ev):
        data = ev.data
        # Only our own game messages ("t" key); WebRTC signals and SDK metadata
        # from a desktop peer are ignored.
        if not isinstance(data, dict) or "t" not in data:
            return
        self._on_relay_data(ev)

    def _on_server_error_relay(self, ev):
        if ev.code in _FATAL_SERVER_CODES:
            self._fail(self._friendly_error(ev.code))

    def _on_disconnected_relay(self, ev):
        if not ev.will_reconnect and not self.closed:
            self._fail("Lost the connection to the online service.")

    @staticmethod
    def _friendly_error(err):
        text = str(err)
        low = text.lower()
        if "channel_not_authorized" in low or "action_not_permitted" in low:
            return "The online service refused this room (check the Metered key permissions)."
        if "invalid_token" in low or "token_expired" in low or "account_suspended" in low:
            return "The online service rejected the game's key."
        if "quota" in low or "rate" in low:
            return "The online service is busy (message limit reached). Try again later."
        if "connect" in low or "timeout" in low or "getaddrinfo" in low:
            return "Could not reach the online service. Check your internet connection."
        return f"Online error: {text}"

    def _hello(self, kind):
        return {
            "t": kind, "game": GAME_ID, "v": PROTOCOL_VERSION,
            "id": self.client_id, "role": "host" if self.is_host else "guest",
            "name": self.name, "character": self.character, "rtc": self.rtc,
        }

    # ── presence ─────────────────────────────────────────────────────────────
    def _on_peer_joined(self, ev):
        remote = ev.peer
        remote.on(DataChannelOpened, lambda e, r=remote: self._on_remote_channel(r, e.channel))
        remote.on(StateChange, lambda e, r=remote: self._on_remote_state(r, e))
        self._remote_joined(remote)

    def _remote_joined(self, remote):
        self._remotes[remote.id] = remote
        if not self.is_host and self.partner is None:
            self.status = "Found a player, saying hello..."
            asyncio.ensure_future(self._relay_send(remote, self._hello("hello")))

    def _on_peer_left(self, ev):
        self._remote_left(ev.peer)

    def _remote_left(self, remote):
        self._remotes.pop(remote.id, None)
        if remote is self._partner_peer:
            self._drop_partner("Your friend left the game.")

    def _drop_partner(self, reason):
        if self._dc is not None:
            try:
                self._dc.close()
            except Exception:
                pass
        self._dc = None
        self._partner_peer = None
        self.partner = None
        self.link = "none"
        with self._out_lock:
            self._out.clear(); self._out_keys.clear()
        self._incoming.put({"t": "_left", "reason": reason})
        if self.is_host:
            self.status = f"{reason} Room {self.room} is still open."
        else:
            self._fail(reason)

    def _on_remote_state(self, remote, ev):
        # After a network hiccup the old data channel is dead: the side that
        # created it opens a fresh one.
        if remote is self._partner_peer and ev.to == "connected" and self._direct_possible():
            if self._dc is None or self._dc.ready_state != "open":
                self._open_channel(remote)

    # ── handshake (server-routed) ────────────────────────────────────────────
    def _on_relay_data(self, ev):
        data = ev.data
        if not isinstance(data, dict):
            return
        remote = self._remotes.get(ev.sender_peer_id)
        kind = data.get("t")
        if kind in ("hello", "welcome", "room_full", "bad_version"):
            if remote is not None:
                self._handle_handshake(remote, data)
            return
        if remote is None or remote is not self._partner_peer:
            return
        if kind == "b":
            self._deliver_batch(data.get("m"))

    def _handle_handshake(self, remote, data):
        kind = data.get("t")
        if data.get("game") not in (None, GAME_ID):
            return
        if kind == "hello" and self.is_host:
            if data.get("role") != "guest":
                return
            if data.get("v") != PROTOCOL_VERSION:
                asyncio.ensure_future(self._relay_send(remote, {"t": "bad_version", "v": PROTOCOL_VERSION}))
                return
            if self._partner_peer is not None and remote is not self._partner_peer:
                asyncio.ensure_future(self._relay_send(remote, {"t": "room_full"}))
                return
            if self._partner_peer is None:
                self._accept(remote, data)
                self._incoming.put({"t": "_joined", **self.partner})
            # (Re)send the welcome: the guest retries hello until it gets one.
            asyncio.ensure_future(self._relay_send(remote, self._hello("welcome")))
        elif kind == "welcome" and not self.is_host:
            if data.get("role") != "host" or self.partner is not None:
                return
            self._accept(remote, data)
            self._incoming.put({"t": "_joined", **self.partner})
        elif kind == "room_full" and not self.is_host and self.partner is None:
            self._fail("That room is full (two players max).")
        elif kind == "bad_version" and not self.is_host and self.partner is None:
            self._fail("Your friend has a different version of the game. Both players need the same version.")

    def _accept(self, remote, data):
        self._partner_peer = remote
        self.partner = {
            "id": str(data.get("id") or remote.id)[:32],
            "name": str(data.get("name") or "Friend")[:24],
            "character": data.get("character") if isinstance(data.get("character"), dict) else {},
        }
        self._partner_rtc = data.get("rtc", True) is not False
        self.link = "relay"
        self._last_rx = time.time()
        self.status = f"Connected to {self.partner['name']}"
        raw = self._pending_raw.pop(remote.id, None)
        self._pending_raw.clear()
        if not self._direct_possible():
            return
        if raw is not None:
            self._wire_channel(remote, raw)
        else:
            self._open_channel(remote)

    # ── direct WebRTC channel ────────────────────────────────────────────────
    def _direct_possible(self):
        return self.rtc and self._partner_rtc

    def _open_channel(self, remote):
        # Perfect negotiation: exactly one side (the impolite one) creates it.
        if remote.polite:
            return
        try:
            self._wire_channel(remote, remote.create_data_channel("trap-game", ordered=True))
        except Exception as exc:
            print(f"[P2P] Could not open data channel: {exc}")

    def _on_remote_channel(self, remote, raw):
        if self._partner_peer is None:
            # The channel can beat the welcome message; keep it for _accept().
            self._pending_raw[remote.id] = raw
            return
        if remote is not self._partner_peer:
            try:
                raw.close()
            except Exception:
                pass
            return
        self._wire_channel(remote, raw)

    def _wire_channel(self, remote, raw):
        old = self._dc
        dc = DataChannel(raw, max_buffered_amount=262144, max_queued_sends=512)
        self._dc = dc
        if old is not None and old is not dc:
            try:
                old.close()
            except Exception:
                pass

        def opened(_ev=None):
            if self._dc is dc and self.partner is not None:
                self.link = "direct"
                self._incoming.put({"t": "_link", "link": "direct"})

        def closed(_ev=None):
            if self._dc is dc:
                self._dc = None
                if self.partner is not None:
                    self.link = "relay"
                    self._incoming.put({"t": "_link", "link": "relay"})

        def message(ev):
            try:
                data = ev.data.decode("utf-8") if isinstance(ev.data, bytes) else ev.data
                msg = json.loads(data)
            except Exception:
                return
            if isinstance(msg, dict) and msg.get("t") == "b":
                self._deliver_batch(msg.get("m"))

        dc.on(DCOpen, opened)
        dc.on(DCClose, closed)
        dc.on(DCMessage, message)
        if dc.ready_state == "open":
            opened()

    # ── message pump ─────────────────────────────────────────────────────────
    def _deliver_batch(self, msgs):
        if not isinstance(msgs, list):
            return
        self._last_rx = time.time()
        for msg in msgs[:MAX_BATCH]:
            if not isinstance(msg, dict):
                continue
            kind = msg.get("t")
            if kind == "bye":
                if self._partner_peer is not None:
                    self._drop_partner("Your friend left the game.")
                return
            if kind == "ping":
                self.send({"t": "pong", "ts": msg.get("ts")})
                continue
            if kind == "pong":
                try:
                    self.ping_ms = max(0, int((time.time() - float(msg.get("ts"))) * 1000))
                except Exception:
                    pass
                continue
            if isinstance(kind, str) and not kind.startswith("_"):
                self._incoming.put(msg)

    async def _flush(self, now, force=False):
        remote = self._partner_peer
        if remote is None:
            return
        direct = self._dc is not None and self._dc.ready_state == "open"
        interval = DIRECT_FLUSH_INTERVAL if direct else RELAY_FLUSH_INTERVAL
        if not force and now - self._last_flush < interval:
            return
        if not force and now - self._last_ping > 2.5:
            self._last_ping = now
            self.send({"t": "ping", "ts": now})
        with self._out_lock:
            if not self._out:
                return
            batch = self._out[:MAX_BATCH]
            del self._out[:MAX_BATCH]
            self._out_keys = {k: i - len(batch) for k, i in self._out_keys.items() if i >= len(batch)}
        self._last_flush = now
        packet = {"t": "b", "m": batch}
        if direct:
            try:
                await self._dc.send(json.dumps(packet, separators=(",", ":")))
                return
            except Exception as exc:
                print(f"[P2P] Direct send failed, using relay: {exc}")
        await self._relay_send(remote, packet)

    async def _relay_send(self, remote, data):
        try:
            await remote.send(data)
        except Exception as exc:
            text = str(exc).lower()
            if "quota" in text or "rate" in text:
                self.status = "Online service is rate limiting us..."
            print(f"[P2P] Relay send failed: {exc}")
