[app]
title = Trap LEGO FAN 1’s Family
package.name = traplf1
package.domain = io.github.davidmihai9s
source.dir = .
source.include_exts = py,png
source.include_patterns = assets/*.png
source.exclude_dirs = build,dist,bin,.buildozer,.github,__pycache__,tools,android
source.exclude_patterns = trap_legofan_family.spec
version = 2.1.0
# metered-realtime + websockets give online play through the Metered relay.
# (The direct WebRTC link needs aiortc, which does not build for Android; the
#  game detects that and stays on the relay, so Android <-> PC cross-play works.)
# certifi provides the CA certificates for the secure websocket on Android.
requirements = python3,pygame,websockets,metered-realtime,certifi
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #0C0A10
orientation = landscape
fullscreen = 1

android.permissions = INTERNET, ACCESS_NETWORK_STATE
android.api = 35
android.minapi = 24
# 64-bit phones (nearly all current ones). For older 32-bit phones build a second
# APK with:  APP_ANDROID_ARCHS=armeabi-v7a buildozer android debug
# (python-for-android cannot build both in one go with this setup.)
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True
# Keep the screen on while playing.
android.wakelock = True
p4a.bootstrap = sdl2
# The python-for-android release this was built and tested with.
p4a.branch = v2026.05.09
# Local recipes: pygame 2.6.1 (the bundled pygame recipe is outdated) and
# websockets 15.0.1 (the version metered-realtime supports).
p4a.local_recipes = ./android/recipes

[buildozer]
log_level = 2
warn_on_root = 0
