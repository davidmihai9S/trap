# Trap LEGO FAN 1's Family — online co-op

(Applies to both the Godot version and the Python version; they use the same
messages and can play together. The Godot version always plays over the Metered
relay; the Python version on a PC switches to a direct WebRTC link when it can.)

Two players hunt the family in the **same house**, escape together, fight LF1
together, and move on to the next house together.

## How to play online

1. Both players start the game and pick a name and character (remembered next time).
2. One player chooses **HOST ONLINE GAME**. A random six-character room code appears
   and is copied to the clipboard. To pick the code yourself, press **OWN CODE** and
   type 4 to 12 letters or numbers (for example `DAVID7`); the game remembers it for
   next time. If someone else is already hosting with that code, the game says so and
   asks for another one.
3. Send that code to your friend. They choose **JOIN ONLINE GAME** and type (or
   CTRL+V / PASTE) the code. On a phone it is fine to switch to a chat app to send or
   copy the code: the room stays open and the game reconnects when you come back.
4. The game starts for both as soon as you're connected. The host can also press
   **START NOW** (or ENTER) to start right away; the friend can join the running game
   later with the same code (it stays in the bottom-left corner of the host's screen).

Phones and PCs can play together: an Android player can host or join a PC player's
room and the other way round.

What is shared and what is yours:

| Shared by both players | Your own |
|---|---|
| The family (positions, who is trapped) | Your position, HP and stamina |
| The stage (hunt → escape → boss → shop → next house) | Your coins and upgrades (saved on your PC) |
| LF1 and his HP | The shop: each player sells the team's catch for themselves |
| Vision: you can see around your friend too | |

If LF1 knocks you **down**, your friend has to finish him; you get back up when he's
beaten. If both players are down, the run is lost and either player can press **R**
for a new run. If your friend leaves, you keep playing solo.

If a connection drops (a phone switched apps, locked the screen or lost signal), the
game reconnects to the same room by itself and the other player waits up to five
minutes for them, then carries on solo. The badge shows "no signal" while the friend's
game is paused and "lost the connection" while waiting for them.

The bottom-left badge shows the connection: **Direct** (peer-to-peer WebRTC) or
**Relay** (through Metered, used while the direct link is being set up, when a
firewall blocks it, and whenever a phone is playing) plus the ping.

## How it works

* **Metered Realtime** is used to find each other (room code → channel
  `trap-game-<code>`), for the handshake, and as a relay fallback.
* Game traffic goes over a **direct WebRTC data channel** whenever it can be opened.
* The Android version has no WebRTC library (aiortc does not build for Android), so
  it plays over the Metered relay. The handshake says whether each side can do
  WebRTC, so a PC playing with a phone does not try to open a direct link either.
* The **host is the authority**: it runs the family AI, catches, LF1, and stage
  changes and sends a small snapshot ~15 times a second. The guest sends its position
  and requests (catch, attack, open door, next house, restart) that the host checks.
* Two players max; a third person using the code gets "room full". Both players need
  the same game version (it is checked during the handshake).
* Players are recognised by a game id, not by their Metered connection, so a player
  who reconnects (new connection) takes their old place, and the host then sends the
  house and world again. Each house the host starts has a serial number, so a guest
  who missed a new house or a restarted run while reconnecting catches up.
* When a host opens a room it sends anyone already in the channel a `hello` with
  version 0. Every host, of any version (Godot or Python), answers `bad_version`, and
  guests ignore hellos, so an answer means the code is already being hosted.
* Room codes are 4 to 12 letters or numbers (random ones are six characters without 0,
  1, I and O). The Python version accepts the same codes.

The publishable Metered key is embedded in `p2p_client.py`. In the Metered dashboard,
allow its channel access for `trap-game-*` with `subscribe`, `publish`, `presence`
and `send` (`send` is required for the handshake and WebRTC negotiation). Keep the key
publishable (`pk_live_`); never put an `sk_secret_` key in the game.

Relay play sends about 8 small messages a second from each player, which counts
against the Metered account's message allowance.

## Install, run and build

See [README.md](README.md) for running from source and building the Windows exe and
the Android APK. Share the whole `dist/trap_legofan_family/` folder (zip it), not just
the `.exe`, because the WebRTC libraries live next to it.
