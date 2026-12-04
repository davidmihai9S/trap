# Trap LEGO FAN — Online P2P multiplayer

## How to connect

1. Start the game and choose **Online Multiplayer**.
2. The host presses **H**. The game creates a six-character room code and copies it to the clipboard.
3. Send that short code to the other player.
4. The other player presses **J**, enters the code, and waits for the connection.
5. Once connected, both players enter the game. No manual WebRTC offer/answer codes are needed.

## Networking

Metered Realtime is used for room discovery and WebRTC signalling. Gameplay state is sent over a direct WebRTC data channel when possible. The service is not a game-state server, although WebRTC may use TURN relay traffic on networks where a direct connection is impossible.

The publishable Metered key is embedded in `p2p_client.py`. In the Metered dashboard, configure its channel access to `trap-game-*` and enable `subscribe`, `publish`, `presence`, and `send`. The `send` permission is required for WebRTC negotiation. Keep the key publishable (`pk_live_`); never put an `sk_secret_` key in the game.

## Install dependencies (Python 3.12 recommended on Windows)

```powershell
py -3.12 -m pip install -r requirements.txt
```

## Build a Windows EXE

```powershell
py -3.12 -m pip install pyinstaller
py -3.12 -m PyInstaller --onedir --windowed trap_legofan_family.py
```

The build appears under `dist/trap_legofan_family/`.
