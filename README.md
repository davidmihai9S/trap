# Trap LEGO FAN 1's Family

Trap the family, escape the house, beat LF1, shop, then on to the next house.
Play solo or online co-op with a friend, on **Windows** and **Android**. PC and phone
players can play together.

The game is made with [Godot 4.7](https://godotengine.org) and lives in [`godot/`](godot/).
The original Python/pygame version is still in the repository root; see
[Python version](#python-version) below.

## Get the game

Every push builds both versions on GitHub (Actions tab, workflow **Build Windows and
Android**, then **Artifacts** at the bottom of the run):

* **TrapLF1-Windows**: unzip and run `TrapLF1.exe` (one file).
* **TrapLF1-Android**: `TrapLF1-Android.apk`. Copy it to the phone, open it and allow
  "install unknown apps" when Android asks. Android 7.0 or newer, 64- and 32-bit phones.

Pushing a tag such as `v3.0.0` also attaches both files to a GitHub release.

Android signing: without the repository secrets `ANDROID_KEYSTORE_BASE64`,
`ANDROID_KEYSTORE_PASSWORD` and `ANDROID_KEY_ALIAS`, each build is signed with a new
key, so uninstall the old app before installing a newer build. With the secrets set,
new builds install as updates.

On first start on Windows the game imports the Python version's save (coins,
upgrades, name).

## Controls

| | PC | Phone / tablet |
|---|---|---|
| Move | WASD / arrow keys | drag anywhere on the left half of the screen |
| Sprint | hold SHIFT | hold the RUN button |
| Open door / shop / next house | E | the button that appears (OPEN, SHOP, NEXT) |
| Hit LF1 | SPACE | the HIT button |
| Pause / menu | ESC | the MENU button, or Android's Back |

Your coins and upgrades are kept between runs, and **CONTINUE** on the main menu takes
a solo run back to the house it reached. **SETTINGS** (main menu) switches sound
effects, vibration on phones, the catch cutscenes and an FPS counter.

## Online co-op

One player picks **HOST ONLINE GAME** and sends the room code (random, or tap **OWN
CODE** to type your own); the other picks **JOIN ONLINE GAME** and types it in. Phones
can switch to a chat app to send the code: the game reconnects when you come back. See [README_MULTIPLAYER.md](README_MULTIPLAYER.md)
for how it works. The Godot and Python versions use the same messages, so they can play
together.

## Working on the game

Open the `godot/` folder in Godot 4.7 (the free editor from godotengine.org) and press
F5. Code is in `godot/scripts/`:

| File | What it does |
|---|---|
| `main.gd` | window setup and the flow between screens |
| `screens/game_screen.gd` | the game: stages, family AI, LF1, shop, online sync, HUD |
| `screens/*.gd` | name, character, main menu, settings, host and join screens |
| `sfx.gd` | sound effects (made from simple waveforms at start, no audio files) and vibration |
| `data.gd` | map, family, characters, speeds and other constants |
| `gfx.gd` | drawing helpers (characters, rooms, buttons, text) |
| `touch.gd` | on-screen joystick and buttons |
| `session.gd`, `metered.gd` | online rooms over Metered Realtime |
| `save.gd` | save file |

Automated tests (used by CI) run with `godot --path godot -- --test=MODE`:
`full` (menus + two houses), `touch` (phone controls; set `TRAP_TOUCH=1` and use a wide
window), `unit` (online sync rules, sounds, settings), `continue` (with
`TEST_SOLO_HOUSE=3`). `monkey` throws random input at every screen and `perf` times
the game code per frame; `host`/`guest`/`mhost`/`mguest` need the internet.

Exports: `Project > Export` in the editor, or from the command line
`godot --headless --path godot --export-release "Windows Desktop" ../exports/windows/TrapLF1.exe`
and `... --export-release "Android" ../exports/android/TrapLF1.apk` (needs the Godot export
templates, the Android SDK and a keystore set in the editor settings).

## Python version

The first version, in Python/pygame, still runs on a PC:

```powershell
py -3.12 -m pip install -r requirements.txt
py -3.12 trap_legofan_family.py
```

`trap_legofan_family.spec` builds it into a Windows folder with PyInstaller, and
`buildozer.spec` with `android/recipes/` builds it for Android with Buildozer (slow on
phones; the Godot version replaces it there).
