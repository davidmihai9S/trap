# Trap LEGO FAN 1's Family — online co-op

(Applies to both the Godot version and the Python version; they use the same
messages and can play together. The Godot version always plays over the Metered
relay; the Python version on a PC switches to a direct WebRTC link when it can.)

Two players hunt the family in the **same house**, escape together, fight LF1
together, and move on to the next house together.

## How to play online

1. Both players start the game and pick a name and character (remembered next time).
2. One player chooses **HOST ONLINE GAME**. A six-character room code appears and is
   copied to the clipboard.
3. Send that code to your friend. They choose **JOIN ONLINE GAME** and type (or
   CTRL+V / PASTE) the code.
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
