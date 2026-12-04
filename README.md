# Trap LEGO FAN 1's Family

Trap the family, escape the house, beat LF1, shop, then on to the next house.
Play solo or online co-op with a friend. Runs on **Windows** and **Android** (and
Linux/macOS from source). PC and phone players can play together.

## Get the game

Every push builds both versions on GitHub (Actions tab, workflow **Build Windows and
Android**, then **Artifacts** at the bottom of the run):

* **TrapLF1-Windows**: unzip it and run `trap_legofan_family/trap_legofan_family.exe`.
  Keep the whole folder together.
* **TrapLF1-Android**: two `.apk` files. Almost every phone needs the
  `arm64-v8a` one; the `armeabi-v7a` one is for old 32-bit phones. Copy it to the
  phone, open it and allow "install unknown apps" when Android asks. Android 7.0 or
  newer.

Pushing a tag such as `v2.1.0` also attaches both files to a GitHub release.

## Controls

| | PC | Phone / tablet |
|---|---|---|
| Move | WASD / arrow keys | drag anywhere on the left half of the screen |
| Sprint | hold SHIFT | push the stick to the edge of its ring |
| Open door / shop / next house | E | the round button that appears (OPEN, SHOP, NEXT) |
| Hit LF1 | SPACE | the round HIT button |
| Pause / menu | ESC | the MENU button, or Android's Back |

Menus work with the mouse, the keyboard, or by tapping. On a phone the name and
room-code screens open the on-screen keyboard (tap the box if it is hidden).

## Online co-op

See [README_MULTIPLAYER.md](README_MULTIPLAYER.md). In short: one player picks
**HOST ONLINE GAME** and sends the six-character room code, the other picks
**JOIN ONLINE GAME** and types it in. Phones and PCs can join each other's rooms.

## Run from source

```powershell
py -3.12 -m pip install -r requirements.txt
py -3.12 trap_legofan_family.py
```

Set the environment variable `TRAP_TOUCH=1` to try the phone layout on a PC.

## Build it yourself

**Windows exe** (on Windows):

```powershell
py -3.12 -m pip install -r requirements.txt pyinstaller
py -3.12 -m PyInstaller trap_legofan_family.spec
```

The game ends up in `dist/trap_legofan_family/`; share that whole folder (zip it).

**Android APK** (on Linux, or WSL on Windows) with
[Buildozer](https://buildozer.readthedocs.io/):

```bash
sudo apt-get install -y autoconf automake libtool libltdl-dev pkg-config cmake zip unzip \
    zlib1g-dev libffi-dev libssl-dev gettext autopoint openjdk-21-jdk
python3 -m pip install buildozer==1.6.0 cython==0.29.37 setuptools
buildozer android debug        # the APK appears in bin/
```

For old 32-bit phones run `APP_ANDROID_ARCHS=armeabi-v7a buildozer android debug` as well.

The first build downloads the Android SDK/NDK and compiles Python, SDL2 and pygame,
which takes a while; later builds are quick. `buildozer.spec` has the settings,
`main.py` is the Android entry point and `android/recipes/` has the pygame 2.6.1
and websockets recipes the build uses.
