"""Metered-signalled WebRTC P2P transport for Trap LEGO FAN.

Metered is used only for room discovery/signalling. Game messages travel over a
WebRTC data channel between players.
"""
import asyncio
import json
import queue
import secrets
import string
import threading
import time
import uuid

METERED_API_KEY = "pk_live_89cc9df1d3ec06914ef516c00d16a60eff5c54e8"
CHANNEL_PREFIX = "trap-game-"

try:
    from metered_realtime import (
        MeteredPeer, PeerJoined, PeerLeft, StateChange,
        DataChannel, DataChannelOpened, DCOpen, DCClose, DCMessage,
    )
except Exception:
    MeteredPeer = PeerJoined = PeerLeft = StateChange = None
    DataChannel = DataChannelOpened = DCOpen = DCClose = DCMessage = None


def new_room_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def clipboard_copy(text):
    try:
        import pygame
        pygame.scrap.init()
        pygame.scrap.put(pygame.SCRAP_TEXT, text.encode("utf-8"))
        return True
    except Exception:
        return False


def clipboard_paste():
    try:
        import pygame
        pygame.scrap.init()
        data = pygame.scrap.get(pygame.SCRAP_TEXT)
        if data:
            return data.decode("utf-8", "ignore").split("\x00", 1)[0]
    except Exception:
        pass
    return ""


class P2PSession:
    def __init__(self, name, character, host=False, room=None, offer_code=""):
        self.name = name
        self.character = character
        self.is_host = host
        self.client_id = uuid.uuid4().hex[:10]
        self.room = (room or new_room_code()).strip().upper()
        self.incoming = queue.Queue()
        self.commands = queue.Queue()
        self.connected = False
        self.closed = False
        self.error = ""
        self.status = "Connecting to matchmaking..."
        self.initial_players = []
        self._peer = None
        self._loop = None
        self._channels = {}
        self._remote_ids = {}
        self._remote_player_ids = {}
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()

    def _thread_main(self):
        if MeteredPeer is None:
            self.error = "Metered SDK missing. Run: py -m pip install -r requirements.txt"
            self.status = self.error
            return
        try:
            asyncio.run(self._run())
        except Exception as exc:
            self.error = f"Multiplayer error: {exc}"
            self.status = self.error
            self.connected = False

    async def _run(self):
        self._loop = asyncio.get_running_loop()
        peer = MeteredPeer(api_key=METERED_API_KEY)
        self._peer = peer

        def on_join(event):
            remote = event.peer
            self._remote_ids[remote.id] = remote
            remote.on(DataChannelOpened, lambda ev, r=remote: self._wire_channel(r, ev.channel))
            # Metered's perfect-negotiation tie-breaker ensures only one side opens it.
            if not remote.polite:
                self._wire_channel(remote, remote.create_data_channel("trap-game", ordered=True))
            self.status = "Found peer — establishing direct P2P..."

        def on_left(event):
            remote_id = event.peer.id
            dc = self._channels.pop(remote_id, None)
            if dc is not None:
                try:
                    dc.close()
                except Exception:
                    pass
            self._remote_ids.pop(remote_id, None)
            player_id = self._remote_player_ids.pop(remote_id, remote_id)
            self.connected = bool(self._channels)
            self.incoming.put({"type": "player_left", "id": player_id})
            if not self.closed:
                self.status = "Friend disconnected."

        def on_state(event):
            if event.from_ == "reconnecting" and event.to == "joined":
                for remote in peer.remote_peers:
                    if not remote.polite:
                        self._wire_channel(remote, remote.create_data_channel("trap-game", ordered=True))

        peer.on(PeerJoined, on_join)
        peer.on(PeerLeft, on_left)
        peer.on(StateChange, on_state)

        self.status = f"Joining room {self.room}..."
        await peer.join(CHANNEL_PREFIX + self.room.lower())
        self.status = f"Room {self.room} — waiting for friend..."
        while not self.closed:
            await self._drain_commands()
            await asyncio.sleep(0.01)
        await peer.close("game closed")

    def _wire_channel(self, remote, raw_channel):
        old = self._channels.pop(remote.id, None)
        if old is not None:
            try:
                old.close()
            except Exception:
                pass
        dc = DataChannel(raw_channel, max_buffered_amount=262144, max_queued_sends=512)
        self._channels[remote.id] = dc

        def opened(_event=None):
            self.connected = True
            self.status = "Connected directly to friend"
            self._send_hello()

        def closed(_event=None):
            if self._channels.get(remote.id) is dc:
                self._channels.pop(remote.id, None)
            self.connected = bool(self._channels)
            if not self.closed:
                self.status = "P2P connection closed"

        def message(event):
            try:
                data = event.data
                if isinstance(data, bytes):
                    data = data.decode("utf-8")
                msg = json.loads(data)
                if msg.get("type") == "hello":
                    rid = str(msg.get("id") or remote.id)
                    self._remote_ids[rid] = remote
                    self._remote_player_ids[remote.id] = rid
                    player = {
                        "id": rid, "name": msg.get("name", "Player"),
                        "character": msg.get("character", {}),
                        "x": msg.get("x", 1.0), "y": msg.get("y", 1.0),
                    }
                    self.initial_players = [player]
                    self.incoming.put({"type": "player_joined", **player})
                    self.incoming.put({"type": "p2p_snapshot", "stage": msg.get("stage", "family"), "caught": msg.get("caught", [])})
                else:
                    msg.setdefault("id", next((rid for rid, r in self._remote_ids.items() if r is remote), remote.id))
                    self.incoming.put(msg)
            except Exception as exc:
                self.incoming.put({"type": "error", "message": str(exc)})

        dc.on(DCOpen, opened)
        dc.on(DCClose, closed)
        dc.on(DCMessage, message)
        if dc.ready_state == "open":
            opened()

    def _send_hello(self):
        self.send({
            "type": "hello", "id": self.client_id, "name": self.name,
            "character": self.character, "stage": "family", "caught": [],
        })

    def send(self, msg):
        if not self.closed:
            payload = dict(msg)
            payload.setdefault("id", self.client_id)
            self.commands.put(payload)

    async def _drain_commands(self):
        if not self._channels:
            return
        # Drain from the oldest usable channel. There should be only one remote peer.
        dc = next(iter(self._channels.values()))
        if dc.ready_state != "open":
            return
        for _ in range(100):
            try:
                msg = self.commands.get_nowait()
            except queue.Empty:
                break
            try:
                await dc.send(json.dumps(msg, separators=(",", ":")))
            except Exception as exc:
                self.error = f"Send failed: {exc}"
                self.status = self.error
                break

    def poll(self):
        out = []
        while True:
            try:
                out.append(self.incoming.get_nowait())
            except queue.Empty:
                break
        return out

    def close(self):
        self.closed = True
        self.connected = False

    def wait_for_connection(self, timeout=30):
        deadline = time.time() + timeout
        while time.time() < deadline and not self.connected and not self.error:
            time.sleep(0.05)
        return self.connected, self.error
