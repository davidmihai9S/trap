"""
Trap LEGO FAN 1's Family – trap the family, escape the house, beat LF1, shop, repeat.
Solo or online co-op (2 players). Runs on Windows/Linux/macOS and Android.

    py -m pip install -r requirements.txt
    py trap_legofan_family.py

Set TRAP_TOUCH=1 to try the phone layout (on-screen controls, bigger text) on a PC.
"""
import pygame, sys, time, math, random, json, os, pathlib, shutil
from collections import deque

# ── Platform ──────────────────────────────────────────────────────────────────
IS_ANDROID = (hasattr(sys, "getandroidapilevel") or "ANDROID_ARGUMENT" in os.environ
              or "ANDROID_PRIVATE" in os.environ)
# Touch-first layout: on-screen joystick/buttons and bigger text.
BIG_UI = IS_ANDROID or os.environ.get("TRAP_TOUCH") == "1"
FONT_SCALE = 1.3 if BIG_UI else 1.0
if IS_ANDROID:
    # The Back button arrives as a key press (handled like ESC) instead of closing the app.
    os.environ.setdefault("SDL_ANDROID_TRAP_BACK_BUTTON", "1")
    try:  # CA certificates for the secure connection to the online service
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except Exception:
        pass
from p2p_client import (
    P2PSession, normalize_room_code, clipboard_copy, clipboard_paste,
    online_available, SDK_ERROR, ROOM_CODE_LEN,
)

APP_VERSION = "2.1.2"

# ── Discord RPC ───────────────────────────────────────────────────────────────
DISCORD_APP_ID = "1490446446208483471"
rpc = None; rpc_connected = False
try:
    from pypresence import Presence
    rpc = Presence(DISCORD_APP_ID); rpc.connect()
    rpc_connected = True; print("[RPC] Connected.")
except Exception as e:
    print(f"[RPC] Skipping: {e}")

# ── Constants ─────────────────────────────────────────────────────────────────
TILE          = 48
COLS          = 26
ROWS          = 20
HUD_H         = 64
WIN_W         = COLS * TILE
WIN_H         = ROWS * TILE + HUD_H
FPS           = 60
FLEE_RADIUS   = 5.0
FLEE_SPEED    = 0.13
ROAM_SPEED    = 0.022
PLAYER_SPEED  = 0.17
SPRINT_SPEED  = 0.26
STAMINA_MAX   = 180
STAMINA_DRAIN = 1
STAMINA_REGEN = 0.55
TOTAL_MEMBERS = 8
PER_CATCH     = 11
CATCH_RADIUS  = 0.82
LERP_SPEED    = 0.35   # visual smoothing towards the logical position
PLAYER_HP_MAX = 5
SAVE_SCHEMA_VERSION  = 1
DEV_SKIP_HUNT_SUFFIX = "#LF1TEST"
DEV_SKIP_HUNT = False
OUTDOOR_STAGES = ("outside", "boss", "postboss")
exit_cell       = (13, 18)    # front door (inside the house)
shop_cell       = (23, 17)    # shop (in the yard)
next_house_cell = (20, 14)    # marker for the next house (in the yard)

# Online tuning
NET_STATE_INTERVAL = 0.05     # own position, both sides
NET_WORLD_INTERVAL = 1 / 15   # host -> guest world snapshot
CLAIM_SLACK  = 1.8            # how far (in tiles) a guest catch claim may be off
ATTACK_SLACK = 2.0            # same for guest attacks on LF1
HOST_SPAWN  = (1.0, 1.0)
GUEST_SPAWN = (2.0, 1.0)

# Test hook: when set, called every frame as BOT(state) and returns
# (dx, dy, sprint, set_of_actions) instead of reading the keyboard.
BOT = None

# ── Colours ───────────────────────────────────────────────────────────────────
C_BG       = (12, 10, 16)
C_WALL     = (50, 45, 65)
C_WALL_T   = (70, 65, 90)
C_WALL_S   = (35, 30, 48)
C_FLOOR_A  = (28, 24, 38)
C_FLOOR_B  = (32, 28, 44)
C_CARPET   = (38, 28, 42)
C_CARPET2  = (44, 32, 48)
C_WOOD     = (42, 32, 22)
C_WOOD2    = (48, 36, 24)
C_KITCHEN  = (45, 40, 25)
C_KITCHEN2 = (50, 45, 30)
C_TILE     = (35, 35, 45)
C_TILE2    = (40, 40, 50)
C_HUD_BG   = (8,  6,  12)
C_BAR_BG   = (35, 30, 50)
C_BAR_FG   = (60, 200,100)
C_BAR_DONE = (255,210, 0)
C_WHITE    = (255,255,255)
C_YELLOW   = (255,210, 40)
C_RED      = (255, 70, 70)
C_STAM_HI  = (80, 220,120)
C_STAM_LO  = (220, 80, 80)
C_CAGE     = (180,160, 80)
C_CAGE2    = (120,100, 40)
C_ROPE     = (200,160, 60)

# ── Family members ────────────────────────────────────────────────────────────
FAMILY = [
    {"id":"mum",         "name":"Mum",                   "col":(215,170,120),"body":(236,198,170),"hair":(95,70,40),  "shirt":(156,112,92), "pants":(64,64,78),  "gender":"f","speed_mult":1.05},
    {"id":"dad",         "name":"Dad",                   "col":(120,145,170),"body":(205,170,130),"hair":(50,35,25),  "shirt":(82,104,122), "pants":(52,58,72),  "gender":"m","speed_mult":1.10},
    {"id":"carina",      "name":"Carina",                "col":(190,125,165),"body":(238,202,176),"hair":(70,42,25),  "shirt":(172,108,138), "pants":(72,58,84),  "gender":"f","speed_mult":1.20},
    {"id":"mumsbrother", "name":"Mum's Brother",         "col":(120,165,130),"body":(198,160,120),"hair":(58,38,20),  "shirt":(94,118,92),   "pants":(58,66,72),  "gender":"m","speed_mult":0.95},
    {"id":"dadsaunt",    "name":"Dad's Grandma's Sister","col":(165,150,190),"body":(222,190,160),"hair":(110,90,70), "shirt":(146,130,168), "pants":(78,76,88),  "gender":"f","speed_mult":0.75},
    {"id":"dadsuncle",   "name":"Her Husband",           "col":(185,155,95), "body":(196,164,126),"hair":(45,36,28),  "shirt":(128,112,78),  "pants":(64,58,52),  "gender":"m","speed_mult":0.80},
    {"id":"exwife",      "name":"Mum's Bro's Ex-Wife",   "col":(170,110,110),"body":(232,188,158),"hair":(90,56,44),  "shirt":(158,96,96),   "pants":(76,62,66),  "gender":"f","speed_mult":1.15},
    {"id":"niece",       "name":"Mum's Bro's Daughter",  "col":(110,175,170),"body":(244,210,186),"hair":(120,80,40), "shirt":(102,154,152), "pants":(66,76,82),  "gender":"f","speed_mult":1.25},
]

# ── Player character presets ──────────────────────────────────────────────────
PLAYER_CHARS = [
    {"label":"Guy 1",   "gender":"m","body":(228,190,160),"hair":(58,40,24), "shirt":(74,110,152),"pants":(50,56,72)},
    {"label":"Guy 2",   "gender":"m","body":(204,166,128),"hair":(132,86,42), "shirt":(162,88,72),"pants":(62,66,82)},
    {"label":"Guy 3",   "gender":"m","body":(170,124,92), "hair":(28,22,16), "shirt":(72,132,96), "pants":(48,54,56)},
    {"label":"Woman 1", "gender":"f","body":(238,202,176),"hair":(88,60,34),  "shirt":(168,102,152),"pants":(72,58,92)},
    {"label":"Woman 2", "gender":"f","body":(214,174,140),"hair":(48,32,22),  "shirt":(84,146,166), "pants":(62,52,76)},
    {"label":"Woman 3", "gender":"f","body":(242,208,186),"hair":(172,136,78), "shirt":(188,124,72), "pants":(60,64,92)},
]

# ── Map (more realistic house layout) ─────────────────────────────────────────
RAW_MAP = [
    "11111111111111111111111111",
    "10000000001111110000000001",
    "10000000001000010000000001",
    "10000111111000010000011101",
    "10000100000000010000010001",
    "10000100011111111111010001",
    "10000000000000010001010001",
    "10000100010000010001010001",
    "10000100010000010001011101",
    "10000100010000010000000001",
    "10000100011111111111111101",
    "10000100000000010000000001",
    "10000111111100010001111001",
    "10000000000100010001001001",
    "10111110000100011111001001",
    "10000010000100010000000001",
    "10000010000111110011111001",
    "10000010000000000000001001",
    "10000000000000000000000001",
    "11111111111111111111111111",
]
LEVEL = [[int(c) for c in row] for row in RAW_MAP]
FLOOR_CELLS = [(c,r) for r in range(ROWS) for c in range(COLS) if LEVEL[r][c]==0]
SPAWN_ZONES = [
    (1, 1, 8, 4),
    (9, 1, 16, 4),
    (17, 1, 24, 4),
    (1, 5, 8, 9),
    (9, 5, 16, 9),
    (17, 5, 24, 9),
    (1, 10, 8, 16),
    (9, 10, 16, 16),
    (17, 10, 24, 16),
    (1, 17, 24, 18),
]

def floor_shade(c, r):
    """Room‑aware floor colours."""
    # kitchen (top‑right area)
    if c>=16 and r<10:      return (C_KITCHEN, C_KITCHEN2)
    # living room / lounge
    if 8<=c<16 and 1<r<10:  return (C_WOOD, C_WOOD2)
    # bedroom / office
    if c<9 and 4<r<17:      return (C_CARPET, C_CARPET2)
    # hallway / tile
    return (C_TILE, C_TILE2)

def rand_floor_far(ox, oy, min_dist=8):
    cands = [(c,r) for c,r in FLOOR_CELLS if math.hypot(c-ox,r-oy)>=min_dist]
    return random.choice(cands or FLOOR_CELLS)

def rand_floor_in_zone(zone, used=None):
    x1, y1, x2, y2 = zone
    used = used or set()
    cands = [
        (c, r)
        for c in range(x1, x2 + 1)
        for r in range(y1, y2 + 1)
        if 0 <= c < COLS and 0 <= r < ROWS and LEVEL[r][c] == 0 and (c, r) not in used
    ]
    if cands:
        return random.choice(cands)
    cands = [(c, r) for c, r in FLOOR_CELLS if (c, r) not in used]
    return random.choice(cands or FLOOR_CELLS)

def lerp(a, b, t):
    return a + (b - a) * t

def clamp(v, lo=0, hi=255):
    return max(lo, min(hi, int(v)))

def safe_rgb(col, fallback=(255, 255, 255)):
    try:
        if isinstance(col, pygame.Color):
            return (clamp(col.r), clamp(col.g), clamp(col.b))
        seq = tuple(col)
        if len(seq) >= 3:
            return (clamp(seq[0]), clamp(seq[1]), clamp(seq[2]))
    except Exception:
        pass
    return fallback

def safe_rgba(col, alpha=255, fallback=(255, 255, 255)):
    r, g, b = safe_rgb(col, fallback)
    return (r, g, b, clamp(alpha))
def find_char(label):
    for ch in PLAYER_CHARS:
        if ch["label"] == label:
            return ch
    return None

def new_member(fam, x, y, caught=False):
    ang = random.uniform(0, 2 * math.pi)
    return {
        **fam,
        "x": float(x), "y": float(y),
        "vx2": math.cos(ang) * ROAM_SPEED, "vy2": math.sin(ang) * ROAM_SPEED,
        "vis_x": float(x), "vis_y": float(y),
        "move_timer": random.randint(80, 200),
        "alert_anim": 0, "fleeing": False, "caught": bool(caught), "sold": False,
        "sell_value": max(8, int(round(12 + (1.3 - fam.get("speed_mult", 1.0)) * 14))),
        "is_f": fam.get("gender") == "f",
        "look": {"body": fam["col"], "hair": tuple(max(0, c - 55) for c in fam["col"]),
                 "shirt": tuple(max(0, c - 55) for c in fam["col"]), "pants": (40, 40, 60)},
    }

def new_family():
    used = set()
    members = []
    for fam, zone in zip(FAMILY, random.sample(SPAWN_ZONES, k=len(FAMILY))):
        cell = rand_floor_in_zone(zone, used)
        used.add(cell)
        members.append(new_member(fam, cell[0], cell[1]))
    return members

def dist(ax, ay, bx, by):
    return math.hypot(ax - bx, ay - by)

def num(v, default=0.0, lo=-5.0, hi=None):
    """Parse a number from the network, rejecting junk and clamping to the map."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if f != f:  # NaN
        return default
    hi = max(COLS, ROWS) + 5.0 if hi is None else hi
    return max(lo, min(hi, f))

# ── Save data ─────────────────────────────────────────────────────────────────
if IS_ANDROID and os.environ.get("ANDROID_PRIVATE"):
    SAVE_ROOT = pathlib.Path(os.environ["ANDROID_PRIVATE"]) / "TrapLEGOFANFamily"
else:
    SAVE_ROOT = pathlib.Path(os.environ.get("LOCALAPPDATA") or pathlib.Path.home()) / "TrapLEGOFANFamily"
SAVE_FILE = SAVE_ROOT / "save.json"
INSTALL_PATH = pathlib.Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve()

def default_save_data():
    return {
        "schema_version": SAVE_SCHEMA_VERSION,
        "player_name": "",
        "last_character": None,
        "runs_played": 0,
        "best_caught": 0,
        "best_progress": 0,
        "best_house": 0,
        "currency": 0,
        "upgrades": {},
        "current_run": None,
        "install_signature": None,
        "last_saved": None,
        "skip_cutscenes": False,
    }

def load_save_data():
    data = default_save_data()
    try:
        if SAVE_FILE.exists():
            loaded = json.loads(SAVE_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update({k: v for k, v in loaded.items() if k in data})
    except Exception as e:
        print(f"[SAVE] Load failed: {e}")
    if not isinstance(data.get("upgrades"), dict):
        data["upgrades"] = {}
    return data

def write_save_data(data):
    try:
        SAVE_ROOT.mkdir(parents=True, exist_ok=True)
        payload = default_save_data()
        payload.update(data or {})
        payload["schema_version"] = SAVE_SCHEMA_VERSION
        payload["last_saved"] = time.time()
        tmp = SAVE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, SAVE_FILE)  # never leaves a half-written save behind
        return True
    except Exception as e:
        print(f"[SAVE] Write failed: {e}")
        return False

SAVE_DATA = load_save_data()

def current_install_signature():
    try:
        st = INSTALL_PATH.stat()
        return {"path": str(INSTALL_PATH), "mtime": round(st.st_mtime, 3), "size": st.st_size}
    except Exception as e:
        print(f"[INSTALL] Signature failed: {e}")
        return {"path": str(INSTALL_PATH), "mtime": None, "size": None}

def backup_save_for_new_install():
    try:
        if not SAVE_FILE.exists():
            return False
        SAVE_ROOT.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = SAVE_ROOT / f"save.backup.{stamp}.json"
        shutil.copy2(SAVE_FILE, backup)
        print(f"[SAVE] Backed up to {backup}")
        return True
    except Exception as e:
        print(f"[SAVE] Backup failed: {e}")
        return False

def sync_install_signature():
    sig = current_install_signature()
    prev = SAVE_DATA.get("install_signature")
    if prev and prev != sig:
        backup_save_for_new_install()
    SAVE_DATA["install_signature"] = sig
    write_save_data(SAVE_DATA)

sync_install_signature()

# ── Pygame init ───────────────────────────────────────────────────────────────
def clamp_window_size(w, h):
    info = pygame.display.Info()
    max_w = max(320, info.current_w - 40)
    max_h = max(240, info.current_h - 80)
    return max(320, min(int(w), max_w)), max(240, min(int(h), max_h))

def fit_rect(src_w, src_h, dst_w, dst_h):
    scale = min(dst_w / src_w, dst_h / src_h)
    out_w = max(1, int(src_w * scale))
    out_h = max(1, int(src_h * scale))
    return out_w, out_h, (dst_w - out_w) // 2, (dst_h - out_h) // 2

pygame.init()
pygame.key.set_repeat(350, 35)
TITLE = f"Trap LEGO FAN 1's Family v{APP_VERSION}"

class SoftDisplay:
    """pygame display window; the game picture is scaled on the CPU."""
    gpu = False

    def __init__(self, size, flags):
        self.flags = flags
        self.surf = pygame.display.set_mode(size, flags)
        pygame.display.set_caption(TITLE)

    def get_size(self):
        return self.surf.get_size()

    def blit(self, surf, pos):
        self.surf.blit(surf, pos)

    def resize(self, w, h):
        if self.flags & pygame.RESIZABLE:
            self.surf = pygame.display.set_mode(clamp_window_size(w, h), self.flags)
        else:
            self.refresh()

    def refresh(self):
        self.surf = pygame.display.get_surface() or self.surf

    def present(self, picture, overlay=None):
        win = self.surf
        ww, wh = win.get_size()
        rw, rh, ox, oy = fit_rect(WIN_W, WIN_H, ww, wh)
        win.fill((0, 0, 0))
        if (rw, rh) == (WIN_W, WIN_H):
            win.blit(picture, (ox, oy))
        elif IS_ANDROID:  # plain scaling is much cheaper on a phone CPU
            pygame.transform.scale(picture, (rw, rh), win.subsurface((ox, oy, rw, rh)))
        else:
            win.blit(pygame.transform.smoothscale(picture, (rw, rh)), (ox, oy))
        if overlay is not None:
            overlay(self)
        pygame.display.flip()

class GPUDisplay:
    """Fullscreen window drawn with SDL's renderer (phones): the game picture is
    uploaded as one texture each frame and the GPU scales it to the screen,
    instead of the CPU scaling and copying a whole screen-sized image."""
    gpu = True

    def __init__(self):
        from pygame._sdl2.video import Window, Renderer, Texture
        os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "1")   # smooth scaling
        self._Texture = Texture
        sizes = pygame.display.get_desktop_sizes()
        self.win = Window(TITLE, size=sizes[0] if sizes else (WIN_W, WIN_H), fullscreen_desktop=True)
        self.ren = Renderer(self.win)
        self.tex = None
        self.cache = {}   # id(surface) -> (surface, texture) for overlay pieces

    def get_size(self):
        return tuple(self.win.size)

    def resize(self, w, h):
        pass

    def refresh(self):
        # After the app comes back (or the GPU context was reset) textures may be gone.
        self.tex = None
        self.cache.clear()

    def blit(self, surf, pos):
        entry = self.cache.get(id(surf))
        if entry is None or entry[0] is not surf:
            if len(self.cache) > 200:
                self.cache.clear()
            entry = self.cache[id(surf)] = (surf, self._Texture.from_surface(self.ren, surf))
        w, h = surf.get_size()
        entry[1].draw(dstrect=(int(pos[0]), int(pos[1]), w, h))

    def present(self, picture, overlay=None):
        if self.tex is None:   # same pixel format as the picture: uploads are plain copies
            self.tex = self._Texture.from_surface(self.ren, picture)
        else:
            self.tex.update(picture)
        ww, wh = self.get_size()
        rw, rh, ox, oy = fit_rect(WIN_W, WIN_H, ww, wh)
        self.ren.draw_color = (0, 0, 0, 255)
        self.ren.clear()
        self.tex.draw(dstrect=(ox, oy, rw, rh))
        if overlay is not None:
            overlay(self)
        self.ren.present()

def _open_display():
    use_gpu = os.environ.get("TRAP_GPU", "1" if IS_ANDROID else "0") == "1"
    if use_gpu:
        try:
            return GPUDisplay()
        except Exception as e:
            print(f"[DISPLAY] GPU drawing unavailable ({e}); using the CPU.")
    if IS_ANDROID:
        return SoftDisplay((0, 0), pygame.FULLSCREEN)
    info = pygame.display.Info()
    size = clamp_window_size(min(WIN_W, info.current_w - 80), min(WIN_H, info.current_h - 120))
    return SoftDisplay(size, pygame.RESIZABLE)

window = _open_display()

def new_surface(size):
    """Opaque 32-bit surface in the display's format where there is one."""
    surf = pygame.Surface(size, 0, 32)
    return surf.convert() if pygame.display.get_surface() is not None else surf

screen = new_surface((WIN_W, WIN_H))
clock  = pygame.time.Clock()

def present(overlay=None):
    """Show the game picture scaled into the window (letterboxed).
    ``overlay(window)`` draws on top in window pixels (the touch controls)."""
    window.present(screen, overlay)

def set_window_size(w, h):
    window.resize(w, h)

def game_rect_to_window(rect):
    ww, wh = window.get_size()
    rw, rh, ox, oy = fit_rect(WIN_W, WIN_H, ww, wh)
    k = rw / WIN_W
    return pygame.Rect(int(ox + rect.x * k), int(oy + rect.y * k), int(rect.w * k), int(rect.h * k))

def window_to_game_pos(pos):
    ww, wh = window.get_size()
    rw, rh, ox, oy = fit_rect(WIN_W, WIN_H, ww, wh)
    mx, my = pos
    if mx < ox or my < oy or mx >= ox + rw or my >= oy + rh:
        return None
    return (mx - ox) * WIN_W / rw, (my - oy) * WIN_H / rh

def quit_game(online=None):
    if online is not None:
        try: online.close()
        except Exception: pass
    pygame.quit()
    if rpc_connected:
        try: rpc.close()
        except Exception: pass
    sys.exit()

ANDROID_FONTS = ("/system/fonts/DroidSansMono.ttf", "/system/fonts/CutiveMono.ttf",
                 "/system/fonts/RobotoMono-Regular.ttf", "/system/fonts/Roboto-Regular.ttf")

def make_font(size, bold=False):
    size = max(8, int(round(size * FONT_SCALE)))
    try:
        if IS_ANDROID:
            for path in ANDROID_FONTS:
                if os.path.exists(path):
                    f = pygame.font.Font(path, size)
                    f.bold = bold
                    return f
            return pygame.font.Font(None, int(size / 0.6875))  # pygame's built-in font
        return pygame.font.SysFont("consolas", size, bold=bold)
    except Exception:
        return pygame.font.Font(None, int(size / 0.6875))

FNT_HUD   = make_font(17, True)
FNT_SMALL = make_font(13)
FNT_POP   = make_font(22, True)
FNT_BIG   = make_font(34, True)
FNT_HUGE  = make_font(64, True)
FNT_INPUT = make_font(26, True)
FNT_TITLE = make_font(20, True)
FNT_EXCL  = make_font(20, True)
FNT_MED   = make_font(15, True)

_text_cache = {}
def text(font, msg, col):
    """Render text with a small cache (the HUD re-renders the same strings every frame)."""
    key = (id(font), msg, tuple(col))
    surf = _text_cache.get(key)
    if surf is None:
        if len(_text_cache) > 600:
            _text_cache.clear()
        surf = _text_cache[key] = font.render(msg, True, col)
    return surf

def blit_center(surf, y):
    screen.blit(surf, (WIN_W // 2 - surf.get_width() // 2, y))

# ── Touch controls (phones/tablets) ───────────────────────────────────────────
_circle_cache = {}
def _circle(radius, rgba, width=0):
    key = (radius, rgba, width)
    surf = _circle_cache.get(key)
    if surf is None:
        if len(_circle_cache) > 64:
            _circle_cache.clear()
        surf = pygame.Surface((radius * 2 + 2, radius * 2 + 2), pygame.SRCALPHA)
        pygame.draw.circle(surf, rgba, (radius + 1, radius + 1), radius, width)
        _circle_cache[key] = surf
    return surf

class TouchControls:
    """Floating joystick (left half of the screen), a RUN button to hold and a
    context action button (bottom right), in window pixels so they can sit in
    the black side bars."""
    STICK_DEADZONE = 0.18

    def __init__(self):
        self.enabled = BIG_UI   # switched on by the first touch on any device
        self.font = None
        self.font_px = 0
        self.buttons = []       # [(name, label, cx, cy, r)] of the current frame
        self.reset()

    def reset(self):
        self.stick_id = None
        self.base = self.knob = None
        self.vec = (0.0, 0.0)
        self.held = {}          # finger id -> button name

    @property
    def sprint(self):
        return "run" in self.held.values()

    def _unit(self):
        ww, wh = window.get_size()
        return ww, wh, max(40.0, min(wh, ww * 0.6) / 10.0)

    def set_buttons(self, items):
        """items: [(name, label)] shown this frame. RUN always sits in the corner,
        the action button (HIT / OPEN / SHOP / NEXT) to its left."""
        ww, wh, u = self._unit()
        out = []
        for name, label in items:
            if name == "run":
                out.append((name, label, int(ww - u * 1.5), int(wh - u * 1.5), int(u * 0.95)))
            else:
                out.append((name, label, int(ww - u * 3.95), int(wh - u * 1.35), int(u * 1.0)))
        self.buttons = out

    def handle(self, e):
        """Feed one FINGER* event; returns the action names it triggered."""
        ww, wh, u = self._unit()
        x, y = e.x * ww, e.y * wh
        fid = e.finger_id
        if e.type == pygame.FINGERDOWN:
            for name, _label, cx, cy, r in self.buttons:
                if math.hypot(x - cx, y - cy) <= r * 1.2:
                    self.held[fid] = name
                    return [name]
            _rw, rh, _ox, oy = fit_rect(WIN_W, WIN_H, ww, wh)
            hud_bottom = oy + HUD_H * rh / WIN_H
            if self.stick_id is None and x < ww * 0.5 and y > hud_bottom:
                self.stick_id = fid
                self.base = [x, y]
                self.knob = (x, y)
                self.vec = (0.0, 0.0)
        elif e.type == pygame.FINGERMOTION and fid == self.stick_id and self.base is not None:
            R = u * 1.25
            dx, dy = x - self.base[0], y - self.base[1]
            d = math.hypot(dx, dy)
            if d > R:  # drag the ring along so the knob never leaves it
                k = (d - R) / d
                self.base[0] += dx * k; self.base[1] += dy * k
                dx, dy, d = x - self.base[0], y - self.base[1], R
            self.knob = (x, y)
            self.vec = (dx / R, dy / R) if d / R >= self.STICK_DEADZONE else (0.0, 0.0)
        elif e.type == pygame.FINGERUP:
            self.held.pop(fid, None)
            if fid == self.stick_id:
                self.stick_id = None
                self.base = self.knob = None
                self.vec = (0.0, 0.0)
        return []

    def draw(self, surf):
        ww, wh, u = self._unit()
        px = int(u * 0.42)
        if self.font is None or self.font_px != px:
            self.font = pygame.font.Font(None, px)
            self.font_px = px
        R = int(u * 1.25)
        if self.base is not None:
            bx, by = int(self.base[0]), int(self.base[1])
            surf.blit(_circle(R, (255, 255, 255, 40)), (bx - R - 1, by - R - 1))
            surf.blit(_circle(R, (255, 255, 255, 110), 3), (bx - R - 1, by - R - 1))
            kr = int(u * 0.55)
            kx, ky = int(self.knob[0]), int(self.knob[1])
            surf.blit(_circle(kr, (255, 255, 255, 150)), (kx - kr - 1, ky - kr - 1))
        else:  # resting hint where a left thumb usually is
            bx, by = int(u * 2.0), int(wh - u * 2.0)
            surf.blit(_circle(R, (255, 255, 255, 60), 2), (bx - R - 1, by - R - 1))
            t = text(self.font, "MOVE", (200, 200, 220))
            surf.blit(t, (bx - t.get_width() // 2, by - t.get_height() // 2))
        for name, label, cx, cy, r in self.buttons:
            down = name in self.held.values()
            fill = (255, 210, 40, 120) if down else {"attack": (200, 70, 70, 95), "run": (70, 160, 90, 95)}.get(name, (70, 120, 200, 95))
            surf.blit(_circle(r, fill), (cx - r - 1, cy - r - 1))
            surf.blit(_circle(r, (255, 255, 255, 170), 3), (cx - r - 1, cy - r - 1))
            t = text(self.font, label, C_WHITE)
            surf.blit(t, (cx - t.get_width() // 2, cy - t.get_height() // 2))

TOUCH = TouchControls()

# ── Event glue ────────────────────────────────────────────────────────────────
_textinput_seen = False

def get_events():
    """pygame.event.get() plus platform glue: the Android Back button acts as ESC,
    a touch switches on the on-screen controls, and the display surface is picked
    up again when the app returns to the foreground."""
    global _textinput_seen
    out = []
    for e in pygame.event.get():
        if e.type in (pygame.KEYDOWN, pygame.KEYUP) and e.key == pygame.K_AC_BACK:
            if e.type == pygame.KEYUP:
                continue
            e = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0)
        elif e.type == pygame.FINGERDOWN:
            TOUCH.enabled = True
        elif e.type == pygame.TEXTINPUT:
            _textinput_seen = True
        elif e.type in (pygame.APP_DIDENTERFOREGROUND, pygame.RENDER_DEVICE_RESET, pygame.RENDER_TARGETS_RESET):
            window.refresh()
        out.append(e)
    return out

def typed_text(event):
    """Printable text typed in this event (TEXTINPUT, which the Android keyboard
    sends, or a plain KEYDOWN where the platform sends no TEXTINPUT)."""
    if event.type == pygame.TEXTINPUT:
        return "".join(ch for ch in event.text if ch.isprintable())
    if event.type == pygame.KEYDOWN and not _textinput_seen and not (event.mod & (pygame.KMOD_CTRL | pygame.KMOD_ALT)):
        if event.unicode and event.unicode.isprintable():
            return event.unicode
    return ""

def show_keyboard(rect=None):
    """Bring up the on-screen keyboard (phones); harmless on a PC."""
    try:
        if rect is not None:
            pygame.key.set_text_input_rect(game_rect_to_window(rect))
        pygame.key.start_text_input()
    except Exception:
        pass

def hide_keyboard():
    if IS_ANDROID:
        try:
            pygame.key.stop_text_input()
        except Exception:
            pass

def ui_button(rect, label, primary=False, enabled=True, font=None):
    """Draw a tappable button (game coordinates) and return its rect."""
    rect = pygame.Rect(rect)
    if not enabled:
        fill, edge, col = (22, 20, 30), (60, 56, 70), (110, 105, 125)
    elif primary:
        fill, edge, col = (58, 50, 96), C_YELLOW, C_WHITE
    else:
        fill, edge, col = (28, 26, 46), (110, 104, 140), C_WHITE
    pygame.draw.rect(screen, fill, rect, border_radius=12)
    pygame.draw.rect(screen, edge, rect, 2, border_radius=12)
    t = text(font or FNT_HUD, label, col)
    screen.blit(t, (rect.centerx - t.get_width() // 2, rect.centery - t.get_height() // 2))
    return rect

def clicked(event, rect):
    """True if this event is a left click / tap inside ``rect`` (game coordinates)."""
    if rect is None or event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
        return False
    pos = window_to_game_pos(event.pos)
    return pos is not None and rect.collidepoint(pos)

def button_row(labels, y, h=None, w=None, gap=18):
    """Rects for a centred row of buttons."""
    h = h or (64 if BIG_UI else 52)
    w = w or (230 if BIG_UI else 200)
    total = len(labels) * w + (len(labels) - 1) * gap
    x0 = WIN_W // 2 - total // 2
    return [pygame.Rect(x0 + i * (w + gap), y, w, h) for i in range(len(labels))]

# ── Fog of war: one pre-rendered "light hole" per viewer, combined with MIN blend ─
FOG_RADIUS = int(3.6 * TILE)

def _make_fog_hole(r, fade_start=0.60):
    size = r * 2 + 2
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 255))
    c = size // 2
    for rad in range(r, 0, -1):
        d = rad / r
        alpha = 0 if d <= fade_start else int(((d - fade_start) / (1 - fade_start)) ** 1.3 * 255)
        pygame.draw.circle(surf, (0, 0, 0, alpha), (c, c), rad)
    return surf

FOG_HOLE = _make_fog_hole(FOG_RADIUS)
fog_surf = pygame.Surface((WIN_W, WIN_H - HUD_H), pygame.SRCALPHA)
FOG_AREA = pygame.Rect(0, HUD_H, WIN_W, WIN_H - HUD_H)

def draw_fog(viewers):
    """Darken the map except for a soft light around each viewer. Outside the box
    around the lights the fog is solid black, so only that box is alpha-blended
    (blending the whole map every frame is slow on phones)."""
    size = FOG_HOLE.get_width(); half = size // 2
    holes = [pygame.Rect(int(gx * TILE + TILE // 2) - half, int(gy * TILE + TILE // 2) + HUD_H - half, size, size)
             for gx, gy in viewers]
    box = holes[0].unionall(holes[1:]).clip(FOG_AREA)
    a = FOG_AREA
    if box.w <= 0 or box.h <= 0:
        screen.fill((0, 0, 0), a)
        return
    for r in (pygame.Rect(a.x, a.y, a.w, box.y - a.y), pygame.Rect(a.x, box.bottom, a.w, a.bottom - box.bottom),
              pygame.Rect(a.x, box.y, box.x - a.x, box.h), pygame.Rect(box.right, box.y, a.right - box.right, box.h)):
        if r.w > 0 and r.h > 0:
            screen.fill((0, 0, 0), r)
    old_clip = screen.get_clip()
    screen.set_clip(box)
    if len(holes) == 1:
        screen.blit(FOG_HOLE, holes[0].topleft)   # its corners are solid black
    else:  # overlapping lights: combine them (darkest wins) before blending
        patch = fog_surf.subsurface((0, 0, box.w, box.h))
        patch.fill((0, 0, 0, 255))
        for h in holes:
            patch.blit(FOG_HOLE, (h.x - box.x, h.y - box.y), special_flags=pygame.BLEND_RGBA_MIN)
        screen.blit(patch, box.topleft)
    screen.set_clip(old_clip)

# ── Static map backgrounds (drawn once, blitted every frame) ──────────────────
def _grid_line(col, k=0.8):
    return tuple(int(c * k) for c in col)

def _render_house_bg():
    surf = new_surface((WIN_W, WIN_H - HUD_H))
    for r in range(ROWS):
        for c in range(COLS):
            x, y = c * TILE, r * TILE
            if LEVEL[r][c] == 1:
                pygame.draw.rect(surf, C_WALL_S, (x + 2, y + 2, TILE, TILE))
                pygame.draw.rect(surf, C_WALL, (x, y, TILE, TILE))
                pygame.draw.rect(surf, C_WALL_T, (x, y, TILE, 5))
                pygame.draw.rect(surf, C_WALL_T, (x, y, 5, TILE))
            else:
                shade, shade2 = floor_shade(c, r)
                col = shade if (c + r) % 2 == 0 else shade2
                pygame.draw.rect(surf, col, (x, y, TILE, TILE))
                pygame.draw.rect(surf, _grid_line(col), (x, y, TILE, 1))
                pygame.draw.rect(surf, _grid_line(col), (x, y, 1, TILE))
    # kitchen
    pygame.draw.rect(surf, (76, 58, 34), (16*TILE+4, 1*TILE+8, 6*TILE-8, 16), border_radius=3)
    pygame.draw.rect(surf, (98, 84, 60), (17*TILE+4, 2*TILE+2, 5*TILE-8, 12), border_radius=3)
    pygame.draw.rect(surf, (160, 168, 176), (22*TILE+8, 1*TILE+6, TILE-16, 2*TILE-12), border_radius=4)
    pygame.draw.rect(surf, (210, 210, 220), (22*TILE+12, 1*TILE+10, TILE-24, 12), border_radius=3)
    pygame.draw.rect(surf, (60, 60, 70), (22*TILE+17, 1*TILE+25, 14, 18), border_radius=2)
    # living room
    pygame.draw.rect(surf, (62, 74, 88), (10*TILE+10, 5*TILE+10, 4*TILE-20, 2*TILE-20), border_radius=10)
    pygame.draw.rect(surf, (86, 96, 108), (11*TILE+6, 6*TILE+6, 3*TILE-12, TILE-18), border_radius=8)
    pygame.draw.rect(surf, (92, 72, 48), (12*TILE+14, 6*TILE+10, TILE-28, 16), border_radius=4)
    pygame.draw.rect(surf, (138, 118, 84), (12*TILE+2, 4*TILE+12, 3*TILE-4, 14), border_radius=3)
    pygame.draw.rect(surf, (112, 92, 68), (12*TILE+10, 4*TILE+8, TILE-20, 10), border_radius=3)
    # bedroom / office
    pygame.draw.rect(surf, (132, 96, 74), (2*TILE+6, 11*TILE+8, 4*TILE-12, 2*TILE-16), border_radius=8)
    pygame.draw.rect(surf, (220, 212, 206), (2*TILE+12, 11*TILE+12, 3*TILE-24, 12), border_radius=3)
    pygame.draw.rect(surf, (180, 170, 160), (5*TILE+10, 13*TILE+8, TILE+4, TILE-10), border_radius=4)
    pygame.draw.rect(surf, (96, 72, 52), (5*TILE+20, 13*TILE+16, 18, 18), border_radius=2)
    pygame.draw.rect(surf, (72, 78, 92), (6*TILE+8, 14*TILE+14, 18, 18), border_radius=3)
    # dining / hall accents
    pygame.draw.ellipse(surf, (96, 82, 60), (10*TILE+16, 10*TILE+10, 3*TILE-32, 2*TILE-20))
    pygame.draw.rect(surf, (126, 110, 84), (13*TILE+12, 11*TILE+14, TILE-24, TILE-28), border_radius=5)
    pygame.draw.rect(surf, (70, 64, 82), (14*TILE+8, 12*TILE+4, TILE-16, 12), border_radius=3)
    return surf

def _render_yard_bg():
    surf = new_surface((WIN_W, WIN_H - HUD_H))
    for r in range(ROWS):
        for c in range(COLS):
            x, y = c * TILE, r * TILE
            grass = (34, 52, 36) if (c + r) % 2 == 0 else (28, 46, 32)
            pygame.draw.rect(surf, grass, (x, y, TILE, TILE))
            pygame.draw.rect(surf, _grid_line(grass), (x, y, TILE, 1))
            pygame.draw.rect(surf, _grid_line(grass), (x, y, 1, TILE))
    # house facade / driveway
    pygame.draw.rect(surf, (64, 54, 46), (4*TILE, 2*TILE, 18*TILE, 8*TILE), border_radius=18)
    pygame.draw.rect(surf, (92, 78, 64), (6*TILE, 4*TILE, 14*TILE, 5*TILE), border_radius=12)
    pygame.draw.rect(surf, (42, 38, 44), (11*TILE, 7*TILE, 4*TILE, 3*TILE), border_radius=8)
    pygame.draw.rect(surf, (170, 140, 82), (12*TILE+10, 7*TILE+8, TILE-20, TILE+18), border_radius=5)
    pygame.draw.rect(surf, (240, 220, 160), (12*TILE+16, 7*TILE+14, TILE-32, TILE+6), 2, border_radius=4)
    pygame.draw.rect(surf, (130, 110, 72), (12*TILE+18, 8*TILE+18, TILE-36, 10), border_radius=3)
    pygame.draw.circle(surf, (235, 200, 100), (13*TILE+TILE//2+6, 8*TILE+TILE//2+6), 3)
    pygame.draw.rect(surf, (86, 84, 104), (6*TILE+10, 3*TILE+10, 3*TILE, 2*TILE-18), border_radius=8)
    pygame.draw.rect(surf, (86, 84, 104), (16*TILE+6, 3*TILE+10, 3*TILE, 2*TILE-18), border_radius=8)
    # yard path to the shop area
    for rr in range(12, 18):
        for cc in range(10, 16):
            x, y = cc * TILE, rr * TILE
            pygame.draw.rect(surf, (88, 84, 70), (x, y, TILE, TILE))
            pygame.draw.rect(surf, (74, 70, 58), (x, y, TILE, 1))
    return surf

HOUSE_BG = _render_house_bg()
YARD_BG = _render_yard_bg()

def _render_menu_bg(alpha=185):
    surf = new_surface((WIN_W, WIN_H))
    surf.fill(C_BG)
    for r in range(ROWS):
        for c in range(COLS):
            s, s2 = floor_shade(c, r)
            pygame.draw.rect(surf, s if (c + r) % 2 == 0 else s2, (c * TILE, r * TILE, TILE, TILE))
    ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA); ov.fill((0, 0, 0, alpha))
    surf.blit(ov, (0, 0))
    return surf

MENU_BG = _render_menu_bg()

# ── RPC ───────────────────────────────────────────────────────────────────────
def update_rpc(player_name, house, caught, progress, start_ts, partner=None):
    if not rpc_connected: return
    try:
        rpc.update(
            details=f"House {house} | Progress: {progress}%",
            state=f"{player_name} + {partner} (co-op)" if partner else f"{player_name} (solo)",
            start=int(start_ts),
            party_size=[2 if partner else 1, 2],
            large_image="lf1",
            large_text="LF1",
        )
    except Exception as e: print(f"[RPC] {e}")

# ═════════════════════════════════════════════════════════════════════════════
#  SHARED DRAWING HELPERS
# ═════════════════════════════════════════════════════════════════════════════
_person_cache = {}
_shadow_cache = {}

def draw_person(surf, px, py, char, size=14, bob=0, face_dir=1,
                leg_swing=0, arm_swing=0, is_female=False, alpha=255):
    """Draw a detailed character at pixel position (px,py). Each pose is drawn
    once and then reused, since redrawing every character from shapes each
    frame is slow on phones."""
    py += bob
    skin  = safe_rgb(char.get("body"), (240, 200, 170))
    hair  = safe_rgb(char.get("hair"), (60, 40, 20))
    shirt = safe_rgb(char.get("shirt"), (80, 120, 180))
    pants = safe_rgb(char.get("pants"), (40, 40, 60))
    leg = int(math.sin(leg_swing)*size*0.5)
    arm = int(math.sin(arm_swing)*size*0.4)
    alpha = int(clamp(alpha))

    sh = _shadow_cache.get(size)
    if sh is None:
        sh = _shadow_cache[size] = pygame.Surface((size*4, size//2+4), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (0,0,0,70), sh.get_rect())
    surf.blit(sh, (px-size*2, py+size+2))

    key = (skin, hair, shirt, pants, size, face_dir, leg, arm, bool(is_female), alpha)
    sprite = _person_cache.get(key)
    if sprite is None:
        if len(_person_cache) > 1500:
            _person_cache.clear()
        tmp = _render_person(size, skin, hair, shirt, pants, face_dir, leg, arm, is_female, alpha)
        r = tmp.get_bounding_rect()
        sprite = _person_cache[key] = (tmp.subsurface(r).copy(), r.x, r.y)
    img, ox, oy = sprite
    surf.blit(img, (px - size*3 + ox, py - size*3 + oy))

def _render_person(size, skin, hair, shirt, pants, face_dir, leg, arm, is_female, alpha):
    def col_a(c):
        rgb = safe_rgb(c, C_WHITE)
        return (*rgb, alpha) if alpha < 255 else rgb

    tmp = pygame.Surface((size*6, size*6), pygame.SRCALPHA)
    cx = size*3; cy = size*3

    # legs
    lleg_y = cy + size + leg
    rleg_y = cy + size - leg
    pygame.draw.line(tmp, col_a(pants), (cx-4, cy+size//2), (cx-5, lleg_y+size//2), 5)
    pygame.draw.line(tmp, col_a(pants), (cx+4, cy+size//2), (cx+5, rleg_y+size//2), 5)
    # shoes
    pygame.draw.ellipse(tmp, col_a((30,25,20)), (cx-8, lleg_y+size//2-2, 8, 5))
    pygame.draw.ellipse(tmp, col_a((30,25,20)), (cx+1, rleg_y+size//2-2, 8, 5))

    # body / torso
    if is_female:
        pygame.draw.polygon(tmp, col_a(shirt),
            [(cx-size//2, cy-size//3),(cx+size//2, cy-size//3),
             (cx+size//2+2, cy+size//2),(cx-size//2-2, cy+size//2)])
    else:
        pygame.draw.rect(tmp, col_a(shirt),
            (cx-size//2, cy-size//3, size, size), border_radius=3)

    # arms
    la_y = cy - size//4 + arm
    ra_y = cy - size//4 - arm
    pygame.draw.line(tmp, col_a(shirt), (cx-size//2, cy-size//4), (cx-size-2, la_y+size//2), 4)
    pygame.draw.line(tmp, col_a(shirt), (cx+size//2, cy-size//4), (cx+size+2, ra_y+size//2), 4)
    # hands
    pygame.draw.circle(tmp, col_a(skin), (cx-size-2, la_y+size//2), 3)
    pygame.draw.circle(tmp, col_a(skin), (cx+size+2, ra_y+size//2), 3)

    # head
    pygame.draw.circle(tmp, col_a(skin), (cx, cy-size//2), size//2+2)
    # hair
    if is_female:
        pygame.draw.arc(tmp, col_a(hair),
            (cx-size//2-1, cy-size-3, size+2, size//2+4), 0, math.pi, 5)
        pygame.draw.line(tmp, col_a(hair), (cx-size//2, cy-size//2), (cx-size//2-1, cy+2), 3)
        pygame.draw.line(tmp, col_a(hair), (cx+size//2, cy-size//2), (cx+size//2+1, cy+2), 3)
    else:
        pygame.draw.arc(tmp, col_a(hair),
            (cx-size//2, cy-size-2, size, size//2+2), 0, math.pi, 5)
    # eyes
    ex_off = 3*face_dir
    pygame.draw.circle(tmp, col_a(C_WHITE), (cx+ex_off-3, cy-size//2), 2)
    pygame.draw.circle(tmp, col_a(C_WHITE), (cx+ex_off+3, cy-size//2), 2)
    pygame.draw.circle(tmp, col_a((20,15,30)), (cx+ex_off-2, cy-size//2), 1)
    pygame.draw.circle(tmp, col_a((20,15,30)), (cx+ex_off+4, cy-size//2), 1)
    return tmp

def draw_cage_icon(surf, cx, cy, w=40, h=36):
    """Draw a simple cage (no alpha – works on main screen)."""
    bars = 5
    bar_col  = C_CAGE
    bar_col2 = C_CAGE2
    # top/bottom rails
    pygame.draw.line(surf, bar_col, (cx-w//2, cy-h//2), (cx+w//2, cy-h//2), 3)
    pygame.draw.line(surf, bar_col, (cx-w//2, cy+h//2), (cx+w//2, cy+h//2), 3)
    # side posts
    pygame.draw.line(surf, bar_col2, (cx-w//2, cy-h//2-2), (cx-w//2, cy+h//2+2), 4)
    pygame.draw.line(surf, bar_col2, (cx+w//2, cy-h//2-2), (cx+w//2, cy+h//2+2), 4)
    # vertical bars
    for i in range(bars):
        bx = cx - w//2 + (w*i)//(bars-1)
        pygame.draw.line(surf, bar_col, (bx, cy-h//2), (bx, cy+h//2), 2)

# ═════════════════════════════════════════════════════════════════════════════
#  CUTSCENE — capture animation (solo)
# ═════════════════════════════════════════════════════════════════════════════
def play_capture_cutscene(player_name, player_char, member):
    """
    Plays a short cutscene:
      Phase 0 (0-40):  player runs toward member throwing rope/tape
      Phase 1 (40-80): rope wraps around member, member shakes
      Phase 2 (80-130): player drags member toward cage
      Phase 3 (130-180): member thrown into cage, bars slam shut
      Phase 4 (180-220): fade out with text
    """
    DURATION = 220
    cx = WIN_W//2
    cy = WIN_H//2 + 30

    # positions
    p_start_x = cx - 180
    p_end_x   = cx - 60
    m_x       = cx + 60
    cage_x    = cx + 200
    cage_y    = cy

    is_f = (player_char["gender"]=="f")
    m_col  = member["col"]
    m_dark = tuple(max(0,c-55) for c in m_col)

    # simple member char appearance (reuse a neutral look)
    m_char = {"body":m_col,"hair":m_dark,"shirt":m_dark,"pants":(40,40,60)}
    m_is_f = member["id"] in ("mum","carina","dadsaunt","exwife","niece")

    for frame in range(DURATION):
        clock.tick(FPS)
        for event in get_events():
            if event.type==pygame.QUIT: quit_game()
            if event.type==pygame.VIDEORESIZE: set_window_size(event.w, event.h)
            if event.type==pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_SPACE, pygame.K_RETURN):
                return  # skip cutscene
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                return  # tap to skip

        screen.fill((5,4,8))

        # background — blurred dark room suggestion
        pygame.draw.rect(screen,(15,12,22),(cx-260,cy-160,520,230),border_radius=18)
        pygame.draw.rect(screen,(30,25,45),(cx-260,cy-160,520,230),2,border_radius=18)

        # ── Phase 0: player runs in ──
        if frame < 40:
            pf = frame/40
            px2 = int(lerp(p_start_x, p_end_x, pf))
            leg = math.sin(frame*0.4)*0.8
            arm = math.sin(frame*0.4+math.pi)*0.8
            draw_person(screen, px2, cy, player_char, size=20,
                       face_dir=1, leg_swing=leg, arm_swing=arm, is_female=is_f)
            # member stands nervously
            draw_person(screen, m_x, cy, m_char, size=18,
                       face_dir=-1, bob=int(math.sin(frame*0.3)*1), is_female=m_is_f)
            # rope coil held by player
            pygame.draw.circle(screen, C_ROPE, (px2+18, cy-10), 6, 2)
            pygame.draw.circle(screen, C_ROPE, (px2+18, cy-10), 4, 2)

        # ── Phase 1: rope throw ──
        elif frame < 80:
            pf = (frame-40)/40
            # rope arc from player to member
            rope_x = int(lerp(p_end_x+20, m_x, pf))
            rope_y = int(cy - math.sin(pf*math.pi)*60)
            # player standing
            draw_person(screen, p_end_x, cy, player_char, size=20,
                       face_dir=1, arm_swing=math.pi*0.5, is_female=is_f)
            # member reacting — growing ! above head
            shake = int(math.sin(frame*1.2)*3) if pf>0.7 else 0
            draw_person(screen, m_x+shake, cy, m_char, size=18,
                       face_dir=-1, is_female=m_is_f)
            # rope line
            pygame.draw.line(screen, C_ROPE, (p_end_x+18, cy-10), (rope_x, rope_y), 2)
            pygame.draw.circle(screen, C_ROPE, (rope_x, rope_y), 5)
            # ! marker appears on impact
            if pf > 0.8:
                a2 = int((pf-0.8)/0.2*255)
                excl = FNT_BIG.render("!", True, C_RED)
                excl.set_alpha(a2)
                screen.blit(excl,(m_x-excl.get_width()//2, cy-70))

        # ── Phase 2: drag toward cage ──
        elif frame < 130:
            pf = (frame-80)/50
            drag_x = int(lerp(m_x, cage_x-40, pf))
            drag_y = cy + int(math.sin(pf*math.pi)*10)
            # player drags
            draw_person(screen, int(lerp(p_end_x, cage_x-80, pf)), cy,
                       player_char, size=20, face_dir=1,
                       leg_swing=math.sin(frame*0.35)*0.6, is_female=is_f)
            # member dragged — tilted, shaking
            shake2 = int(math.sin(frame*2)*4)
            draw_person(screen, drag_x+shake2, drag_y, m_char, size=16,
                       face_dir=-1, is_female=m_is_f)
            # rope between them
            pygame.draw.line(screen, C_ROPE,
                (int(lerp(p_end_x,cage_x-80,pf))+18, cy-5),
                (drag_x, drag_y-5), 2)
            # cage on right (drawn fully opaque)
            draw_cage_icon(screen, cage_x+20, cage_y, w=50, h=44)

        # ── Phase 3: throw into cage ──
        elif frame < 180:
            pf = (frame-130)/50
            # arc into cage
            throw_x = int(lerp(cage_x-40, cage_x+10, pf))
            throw_y = int(cy - math.sin(pf*math.pi)*50)
            # player celebrating
            draw_person(screen, cage_x-80, cy, player_char, size=20,
                       face_dir=1,
                       arm_swing=math.sin(frame*0.2)*1.2 if pf>0.5 else 0.5,
                       is_female=is_f)
            # member flying into cage — shrink as they go in
            scale = max(8, int(16*(1-pf*0.5)))
            draw_person(screen, throw_x, throw_y, m_char, size=scale,
                       face_dir=-1, is_female=m_is_f)
            # cage (always visible, no alpha fade to avoid error)
            draw_cage_icon(screen, cage_x+20, cage_y, w=50, h=44)
            # stars/impact
            if pf > 0.8:
                for s in range(6):
                    sang = s*(math.pi/3)+frame*0.2
                    sx2 = throw_x+int(math.cos(sang)*20*pf)
                    sy2 = throw_y+int(math.sin(sang)*20*pf)
                    pygame.draw.circle(screen,C_YELLOW,(sx2,sy2),3)

        # ── Phase 4: fade to text ──
        else:
            pf = (frame-180)/40
            draw_person(screen, cage_x-80, cy, player_char, size=20,
                       face_dir=1, arm_swing=0.4, is_female=is_f)
            draw_cage_icon(screen, cage_x+20, cage_y, w=50, h=44)
            # member tiny inside cage
            draw_person(screen, cage_x+20, cage_y+8, m_char, size=8,
                       face_dir=-1, is_female=m_is_f)
            # text fade in
            a2=int(min(1,pf*2)*255)
            msg=FNT_POP.render(f"{member['name']} has been trapped!",True,C_YELLOW)
            msg.set_alpha(a2)
            screen.blit(msg,(WIN_W//2-msg.get_width()//2, cy+110))
            sub=FNT_SMALL.render("(Tap or press any key to continue)",True,(140,140,160))
            sub.set_alpha(a2)
            screen.blit(sub,(WIN_W//2-sub.get_width()//2, cy+140))
            if pf>=0.9:
                present()
                # wait for keypress
                waiting=True
                while waiting:
                    clock.tick(FPS)
                    for ev in get_events():
                        if ev.type==pygame.QUIT: quit_game()
                        if ev.type==pygame.VIDEORESIZE: set_window_size(ev.w, ev.h)
                        if ev.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                            waiting=False
                    present()
                return

        # title bar during cutscene
        pygame.draw.rect(screen,C_HUD_BG,(0,0,WIN_W,36))
        skip = "tap to skip" if TOUCH.enabled else "skip: SPACE / ESC"
        lbl=FNT_MED.render(f"CAUGHT!  {member['name']}  —  {skip}",True,(140,140,160))
        screen.blit(lbl,(10,10))
        present()

# ═════════════════════════════════════════════════════════════════════════════
#  MENU SCREENS
# ═════════════════════════════════════════════════════════════════════════════
def _basic_events(online=None):
    """Handle quit/resize for a menu frame; yields the remaining events."""
    for event in get_events():
        if event.type == pygame.QUIT:
            quit_game(online)
        if event.type == pygame.APP_WILLENTERBACKGROUND:
            write_save_data(SAVE_DATA)
        if event.type == pygame.VIDEORESIZE:
            set_window_size(event.w, event.h)
            continue
        yield event

def name_entry_screen(initial="", allow_back=False):
    """Returns the chosen name, or None if the player backed out."""
    player_name = str(initial or "")[:20]; cursor_tick = 0; error_msg = ""
    # On a phone the keyboard covers the bottom half, so everything sits up top.
    top = 40 if BIG_UI else WIN_H // 2 - 180
    bw, bh = (460, 64) if BIG_UI else (380, 52)
    box = pygame.Rect(WIN_W // 2 - bw // 2, top + 120, bw, bh)
    labels = ["BACK", "OK"] if allow_back else ["OK"]
    btns = dict(zip(labels, button_row(labels, box.bottom + 52)))
    show_keyboard(box)

    def submit():
        global DEV_SKIP_HUNT
        raw = player_name.strip()
        if raw.upper().endswith(DEV_SKIP_HUNT_SUFFIX):
            DEV_SKIP_HUNT = True
            raw = raw[: -len(DEV_SKIP_HUNT_SUFFIX)].rstrip() or "Tester"
        if len(raw) < 2:
            return None, "Name must be at least 2 characters!"
        return raw, ""

    while True:
        clock.tick(FPS); cursor_tick += 1
        result = None
        for event in _basic_events():
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    result, error_msg = submit()
                elif event.key == pygame.K_BACKSPACE:
                    player_name = player_name[:-1]; error_msg = ""
                elif event.key == pygame.K_ESCAPE:
                    if allow_back:
                        hide_keyboard()
                        return None
                    quit_game()
                elif event.key == pygame.K_v and (event.mod & pygame.KMOD_CTRL):
                    player_name = (player_name + clipboard_paste().strip())[:20]
            typed = typed_text(event)
            if typed:
                player_name = (player_name + typed)[:20]; error_msg = ""
            if clicked(event, box):
                show_keyboard(box)
            elif clicked(event, btns.get("OK")):
                result, error_msg = submit()
            elif clicked(event, btns.get("BACK")):
                hide_keyboard()
                return None
        if result:
            hide_keyboard()
            return result

        screen.blit(MENU_BG, (0, 0))
        blit_center(text(FNT_BIG, "Trap LEGO FAN 1's Family", C_YELLOW), top)
        blit_center(text(FNT_HUD, "Enter your name:", (180, 180, 210)), top + 70)
        pygame.draw.rect(screen, (22, 20, 40), box, border_radius=10)
        pygame.draw.rect(screen, C_YELLOW, box, 2, border_radius=10)
        cur = "|" if (cursor_tick // 30) % 2 == 0 else ""
        name_s = FNT_INPUT.render(player_name + cur, True, C_WHITE)
        screen.blit(name_s, (box.x + 14, box.centery - name_s.get_height() // 2))
        hint = "Tap the box to type" if TOUCH.enabled else ("ENTER continue   ESC back" if allow_back else "Press ENTER to continue")
        blit_center(text(FNT_SMALL, hint, (120, 120, 150)), box.bottom + 10)
        if error_msg:
            blit_center(text(FNT_SMALL, error_msg, (255, 80, 80)), box.bottom + 30)
        for label, rect in btns.items():
            ui_button(rect, label, primary=(label == "OK"))
        present()

def char_select_screen(player_name, initial_label=None, allow_back=False):
    """Returns the chosen character dict, or None if the player backed out."""
    labels = [c["label"] for c in PLAYER_CHARS]
    selected = labels.index(initial_label) if initial_label in labels else 0
    tick = 0
    CARD_W, CARD_H = 160, 220
    cols_n, rows_n, pad_x = 3, 2, 30
    total_w = cols_n * CARD_W + (cols_n - 1) * pad_x
    start_x = WIN_W // 2 - total_w // 2
    start_y = WIN_H // 2 - rows_n * CARD_H // 2 - 20
    labels = ["BACK", "CONFIRM"] if allow_back else ["CONFIRM"]
    btns = dict(zip(labels, button_row(labels, start_y + rows_n * (CARD_H + 20) + 16)))

    while True:
        clock.tick(FPS); tick += 1
        for event in _basic_events():
            if clicked(event, btns.get("CONFIRM")):
                return PLAYER_CHARS[selected]
            if clicked(event, btns.get("BACK")):
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if allow_back:
                        return None
                    quit_game()
                if event.key in (pygame.K_RIGHT, pygame.K_d):
                    selected = (selected + 1) % len(PLAYER_CHARS)
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    selected = (selected - 1) % len(PLAYER_CHARS)
                if event.key in (pygame.K_DOWN, pygame.K_s):
                    selected = (selected + cols_n) % len(PLAYER_CHARS)
                if event.key in (pygame.K_UP, pygame.K_w):
                    selected = (selected - cols_n) % len(PLAYER_CHARS)
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    return PLAYER_CHARS[selected]
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                gpos = window_to_game_pos(event.pos)
                if gpos is None:
                    continue
                mx, my = gpos
                for i in range(len(PLAYER_CHARS)):
                    ci = i % cols_n; ri = i // cols_n
                    cx2 = start_x + ci * (CARD_W + pad_x); cy2 = start_y + ri * (CARD_H + 20)
                    if cx2 <= mx <= cx2 + CARD_W and cy2 <= my <= cy2 + CARD_H:
                        if selected == i: return PLAYER_CHARS[i]
                        selected = i

        screen.blit(MENU_BG, (0, 0))
        blit_center(text(FNT_BIG, f"Choose your character, {player_name}", C_YELLOW), start_y - 80)
        hint = "Tap a character, then CONFIRM" if TOUCH.enabled else "Arrow keys / click to select  |  ENTER to confirm"
        blit_center(text(FNT_SMALL, hint, (130, 130, 160)), start_y - 44)
        for i, ch in enumerate(PLAYER_CHARS):
            ci = i % cols_n; ri = i // cols_n
            cx2 = start_x + ci * (CARD_W + pad_x); cy2 = start_y + ri * (CARD_H + 20)
            is_sel = (i == selected)
            pygame.draw.rect(screen, (30, 28, 50) if is_sel else (18, 16, 28), (cx2, cy2, CARD_W, CARD_H), border_radius=12)
            pygame.draw.rect(screen, C_YELLOW if is_sel else (60, 55, 80), (cx2, cy2, CARD_W, CARD_H), 2, border_radius=12)
            bob = int(math.sin(tick * 0.05 + i) * 3) if is_sel else 0
            swing = math.sin(tick * 0.08 + i) * 0.5 if is_sel else 0
            draw_person(screen, cx2 + CARD_W // 2, cy2 + CARD_H // 2 - 10, ch, size=18, bob=bob, face_dir=1,
                        leg_swing=swing, arm_swing=swing, is_female=(ch["gender"] == "f"))
            lbl = text(FNT_MED, ch["label"], C_YELLOW if is_sel else C_WHITE)
            screen.blit(lbl, (cx2 + CARD_W // 2 - lbl.get_width() // 2, cy2 + CARD_H - 28))
        for label, rect in btns.items():
            ui_button(rect, label, primary=(label == "CONFIRM"))
        present()

def _menu_rows(rows, y0, selected, gap=78):
    """Draw selectable menu rows; returns their rects for mouse hit tests."""
    rects = []
    for i, (key, head, desc, enabled) in enumerate(rows):
        rect = pygame.Rect(WIN_W // 2 - 300, y0 + i * gap, 600, gap - 12)
        sel = i == selected
        pygame.draw.rect(screen, (34, 30, 56) if sel else (18, 16, 30), rect, border_radius=12)
        pygame.draw.rect(screen, C_YELLOW if sel else (70, 64, 96), rect, 2, border_radius=12)
        col = (C_YELLOW if sel else C_WHITE) if enabled else (110, 105, 125)
        screen.blit(text(FNT_HUD, f"[{key}]  {head}", col), (rect.x + 20, rect.y + 10))
        screen.blit(text(FNT_SMALL, desc, (150, 150, 175) if enabled else (100, 96, 112)), (rect.x + 20, rect.y + 36))
        rects.append(rect)
    return rects

def main_menu(player_name, player_char, message=""):
    """Returns 'solo', 'host', 'join', 'profile' or 'quit'."""
    can_online = online_available()
    rows = [
        ("1", "PLAY SOLO", "Trap the family on your own", True),
        ("2", "HOST ONLINE GAME", "Get a room code to send to a friend" if can_online else SDK_ERROR[:70], can_online),
        ("3", "JOIN ONLINE GAME", "Enter the room code your friend sent you" if can_online else "Online play unavailable", can_online),
        ("C", "CHANGE NAME / CHARACTER", f"Currently {player_name} as {player_char['label']}", True),
        ("ESC", "QUIT", "See you next time", True),
    ]
    actions = ["solo", "host", "join", "profile", "quit"]
    hotkeys = {pygame.K_1: 0, pygame.K_KP1: 0, pygame.K_2: 1, pygame.K_h: 1, pygame.K_KP2: 1,
               pygame.K_3: 2, pygame.K_j: 2, pygame.K_KP3: 2, pygame.K_c: 3, pygame.K_ESCAPE: 4}
    selected = 0; tick = 0; rects = []
    while True:
        clock.tick(FPS); tick += 1
        choice = None
        for event in _basic_events():
            if event.type == pygame.KEYDOWN:
                if event.key in hotkeys:
                    choice = hotkeys[event.key]
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    selected = (selected + 1) % len(rows)
                elif event.key in (pygame.K_UP, pygame.K_w):
                    selected = (selected - 1) % len(rows)
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    choice = selected
            if event.type == pygame.MOUSEMOTION:
                gpos = window_to_game_pos(event.pos)
                for i, r in enumerate(rects):
                    if gpos and r.collidepoint(gpos): selected = i
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                gpos = window_to_game_pos(event.pos)
                for i, r in enumerate(rects):
                    if gpos and r.collidepoint(gpos): choice = i
        if choice is not None and rows[choice][3]:
            return actions[choice]

        screen.blit(MENU_BG, (0, 0))
        b = int(math.sin(tick * 0.05) * 4)
        blit_center(text(FNT_BIG, "Trap LEGO FAN 1's Family", C_YELLOW), 90 + b)
        draw_person(screen, WIN_W // 2, 205, player_char, size=20, bob=int(math.sin(tick * 0.08) * 2),
                    leg_swing=math.sin(tick * 0.1) * 0.4, arm_swing=math.sin(tick * 0.1 + math.pi) * 0.4,
                    is_female=player_char["gender"] == "f")
        blit_center(text(FNT_HUD, f"Playing as {player_name}", C_WHITE), 262)
        stats = (f"Coins {int(SAVE_DATA.get('currency', 0))}   |   Best house {int(SAVE_DATA.get('best_house', 0))}"
                 f"   |   Runs {int(SAVE_DATA.get('runs_played', 0))}")
        blit_center(text(FNT_SMALL, stats, (150, 170, 200)), 290)
        rects = _menu_rows(rows, 330, selected)
        if message:
            blit_center(text(FNT_SMALL, message, (255, 140, 120)), WIN_H - 90)
        hint = "Tap an option" if TOUCH.enabled else "Arrows/mouse + ENTER, or press the key in brackets"
        blit_center(text(FNT_SMALL, f"v{APP_VERSION}   {hint}", (100, 100, 130)), WIN_H - 40)
        present()

def _waiting_screen(title, big, lines, status, error="", buttons=None):
    screen.blit(MENU_BG, (0, 0))
    blit_center(text(FNT_BIG, title, C_YELLOW), 150)
    if big:
        code = FNT_HUGE.render(big, True, C_WHITE)
        box = pygame.Rect(WIN_W // 2 - code.get_width() // 2 - 30, 220, code.get_width() + 60, code.get_height() + 30)
        pygame.draw.rect(screen, (20, 18, 36), box, border_radius=14)
        pygame.draw.rect(screen, C_YELLOW, box, 2, border_radius=14)
        screen.blit(code, (box.x + 30, box.y + 15))
    y = 360
    dots = "." * (int(time.time() * 2) % 4)
    blit_center(text(FNT_HUD, (status or "") + ("" if error else dots), C_RED if error else C_WHITE), y)
    for i, (line, col) in enumerate(lines):
        blit_center(text(FNT_SMALL, line, col), y + 50 + i * (32 if BIG_UI else 26))
    for label, rect, primary in buttons or ():
        ui_button(rect, label, primary=primary)
    present()

def host_screen(player_name, player_char):
    """Create a room. Returns (session, None) to play or (None, message) to go back."""
    sess = P2PSession(player_name, player_char, host=True)
    copied = clipboard_copy(sess.room)
    b_cancel, b_copy, b_start = button_row(["CANCEL", "COPY CODE", "START NOW"], 560)
    while True:
        clock.tick(FPS)
        for event in _basic_events(sess):
            if clicked(event, b_cancel):
                sess.close()
                return None, ""
            if clicked(event, b_start) and not sess.error:
                return sess, None
            if clicked(event, b_copy):
                copied = clipboard_copy(sess.room)
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    sess.close()
                    return None, ""
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and not sess.error:
                    return sess, None  # start now, the friend can join mid-game
                if event.key == pygame.K_c and (event.mod & pygame.KMOD_CTRL):
                    copied = clipboard_copy(sess.room)
        if sess.error:
            msg = sess.error
            sess.close()
            return None, msg
        if sess.connected:
            return sess, None
        lines = [
            ("Send this code to your friend. They choose JOIN ONLINE GAME and type it in.", (190, 190, 215)),
            ("Copied to your clipboard." if copied else "Tap COPY CODE (or CTRL+C) to copy it.", (130, 200, 150) if copied else (150, 150, 175)),
            ("START NOW: play right away, your friend can still join while you play.", (150, 150, 175)),
        ]
        _waiting_screen("YOUR ROOM CODE", sess.room, lines, sess.status,
                        buttons=[("CANCEL", b_cancel, False), ("COPY CODE", b_copy, False), ("START NOW", b_start, True)])

def join_screen(player_name, player_char):
    """Ask for a room code and connect. Returns (session, None) or (None, message)."""
    code = ""; tick = 0; error = ""
    top = 40 if BIG_UI else 150   # keep clear of the phone keyboard
    slot_w, gap = (76, 14) if BIG_UI else (64, 12)
    x0 = WIN_W // 2 - (ROOM_CODE_LEN * slot_w + (ROOM_CODE_LEN - 1) * gap) // 2
    slots = pygame.Rect(x0, top + 110, ROOM_CODE_LEN * slot_w + (ROOM_CODE_LEN - 1) * gap, 84)
    b_back, b_paste, b_join = button_row(["BACK", "PASTE", "JOIN"], slots.bottom + 70)
    show_keyboard(slots)
    while True:
        clock.tick(FPS); tick += 1
        submit = False
        for event in _basic_events():
            if clicked(event, b_back):
                hide_keyboard()
                return None, ""
            if clicked(event, b_join):
                submit = True
            if clicked(event, b_paste):
                code = normalize_room_code(clipboard_paste()); error = ""
            if clicked(event, slots):
                show_keyboard(slots)
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    hide_keyboard()
                    return None, ""
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    submit = True
                elif event.key == pygame.K_BACKSPACE:
                    code = code[:-1]; error = ""
                elif event.key == pygame.K_v and (event.mod & pygame.KMOD_CTRL):
                    code = normalize_room_code(code + clipboard_paste()); error = ""
            typed = typed_text(event)
            if typed:
                code = normalize_room_code(code + typed); error = ""
        if submit:
            if len(code) != ROOM_CODE_LEN:
                error = f"Room codes have {ROOM_CODE_LEN} characters."
            else:
                hide_keyboard()
                break
        screen.blit(MENU_BG, (0, 0))
        blit_center(text(FNT_BIG, "JOIN ONLINE GAME", C_YELLOW), top)
        blit_center(text(FNT_HUD, "Type the room code your friend sent you:", C_WHITE), top + 62)
        for i in range(ROOM_CODE_LEN):
            r = pygame.Rect(x0 + i * (slot_w + gap), slots.y, slot_w, 84)
            active = i == len(code) and (tick // 30) % 2 == 0
            pygame.draw.rect(screen, (22, 20, 40), r, border_radius=10)
            pygame.draw.rect(screen, C_YELLOW if (i < len(code) or active) else (70, 64, 96), r, 2, border_radius=10)
            if i < len(code):
                ch = FNT_HUGE.render(code[i], True, C_WHITE)
                screen.blit(ch, (r.centerx - ch.get_width() // 2, r.centery - ch.get_height() // 2))
        hint = "Tap the boxes to type" if TOUCH.enabled else "CTRL+V paste    ENTER join    ESC back"
        blit_center(text(FNT_SMALL, hint, (150, 150, 175)), slots.bottom + 12)
        if error:
            blit_center(text(FNT_SMALL, error, C_RED), slots.bottom + 36)
        ui_button(b_back, "BACK"); ui_button(b_paste, "PASTE"); ui_button(b_join, "JOIN", primary=True)
        present()

    sess = P2PSession(player_name, player_char, host=False, room=code)
    (b_cancel,) = button_row(["CANCEL"], 560)
    while True:
        clock.tick(FPS)
        for event in _basic_events(sess):
            if (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE) or clicked(event, b_cancel):
                sess.close()
                return None, ""
        if sess.error:
            msg = sess.error
            sess.close()
            return None, msg
        if sess.connected:
            return sess, None
        _waiting_screen("JOINING ROOM", code, [], sess.status, buttons=[("CANCEL", b_cancel, False)])

# ═════════════════════════════════════════════════════════════════════════════
#  MAIN GAME
#
#  Solo: everything runs locally.
#  Online: the HOST is the authority for the family AI, catches, LF1 and stage
#  changes, and streams a small world snapshot to the GUEST ~15x per second. The
#  guest moves its own character, and sends its position plus requests (catch
#  claims, attacks, "open the door", "next house", "restart") that the host
#  checks before applying. Each player keeps their own HP, coins and upgrades.
# ═════════════════════════════════════════════════════════════════════════════
class GameState:
    pass

def run_game(player_name, player_char, online=None):
    """Play until the player leaves to the menu. Returns "menu"."""
    global DEV_SKIP_HUNT
    g = GameState()
    g.online = online
    g.is_host = online is None or online.is_host
    g.synced = g.is_host                  # guest: received the world from the host yet?
    g.remote = None                       # the other player (dict) when online
    g.start_time = time.time()
    g.stage = "family"
    g.house = 1
    g.members = new_family() if g.is_host else []
    g.caught = 0; g.progress = 0
    g.lose = False; g.loss_msg = ""
    g.lf1 = None; g.lf1_hp = 0; g.lf1_max = 1
    g.outside_timer = 0.0
    g.in_shop = False; g.visited_shop = False
    g.paused = False
    g.tick = 0
    g.particles = []
    g.popup_msg = ""; g.popup_timer = 0.0
    g.stage_msg = ""; g.stage_msg_timer = 0.0
    g.save_msg = ""; g.save_msg_timer = 0.0
    g.shake_x = 0; g.shake_y = 0; g.shake_timer = 0
    g.rpc_timer = 0.0; g.autosave_timer = 0.0
    g.net_state_timer = 0.0; g.net_world_timer = 0.0
    g.claims = {}                         # guest: member id -> time of last claim
    g.remote_atk_cd = 0.0
    g.pending_cutscene = None
    g.path_cache = (None, None, [])
    g.rects = {}
    g.upgrades = dict(SAVE_DATA.get("upgrades") or {})
    g.currency = int(SAVE_DATA.get("currency", 0))
    g.px, g.py = HOST_SPAWN if g.is_host else GUEST_SPAWN
    g.vx, g.vy = g.px, g.py
    g.face = 1
    g.hp = PLAYER_HP_MAX; g.down = False
    g.hurt_cd = 0.0; g.atk_cd = 0.0
    g.moving = False
    g.sprint_lock = False                 # touch: rest after running out of stamina
    g.fps = 60.0; g.frame_t = time.perf_counter()   # measured frame rate (pause menu)
    g.is_female = (player_char["gender"] == "f")
    TOUCH.reset()

    def key_hint(keyboard, touch):
        return touch if TOUCH.enabled else keyboard

    def use_label():
        """Label of the context action for the touch USE button, if any."""
        if g.lose or g.down or g.in_shop or not g.synced:
            return None
        if g.stage == "escape" and dist(g.px, g.py, *exit_cell) < 1.2:
            return "OPEN"
        if g.stage == "postboss" and dist(g.px, g.py, *shop_cell) < 1.2:
            return "SHOP"
        if g.stage == "postboss" and dist(g.px, g.py, *next_house_cell) < 1.3:
            return "NEXT"
        return None

    def recompute_stats():
        g.speed_level = int(g.upgrades.get("speed", 0))
        g.stamina_level = int(g.upgrades.get("stamina", 0))
        g.attack_level = int(g.upgrades.get("attack", 0))
        g.hint_level = int(g.upgrades.get("hint", 0))
        g.walk_speed = PLAYER_SPEED + g.speed_level * 0.012
        g.sprint_speed = SPRINT_SPEED + g.speed_level * 0.018
        g.stamina_cap = STAMINA_MAX + g.stamina_level * 20
        g.stamina_regen = STAMINA_REGEN + g.stamina_level * 0.06
        g.attack_power = 1 + g.attack_level
    recompute_stats()
    g.stamina = float(g.stamina_cap)

    SAVE_DATA["player_name"] = player_name
    SAVE_DATA["last_character"] = player_char.get("label")
    SAVE_DATA["runs_played"] = int(SAVE_DATA.get("runs_played", 0)) + 1

    # ── small helpers ────────────────────────────────────────────────────────
    def partner_name():
        return g.remote["name"] if g.remote else None

    def say(msg, secs=2.0):
        g.stage_msg = msg; g.stage_msg_timer = secs

    def popup(msg, secs=2.5):
        g.popup_msg = msg; g.popup_timer = secs

    def shake(n, frames):
        g.shake_x = random.randint(-n, n); g.shake_y = random.randint(-n, n); g.shake_timer = frames

    def net_send(msg, key=None):
        if g.online is not None and g.online.connected:
            g.online.send(msg, key=key)

    def recount():
        g.caught = sum(1 for m in g.members if m["caught"])
        g.progress = 100 if g.caught >= TOTAL_MEMBERS else int(round(g.caught * 100 / TOTAL_MEMBERS))

    def rpc_refresh():
        update_rpc(player_name, g.house, g.caught, g.progress, g.start_time, partner_name())

    def save_current_run(source="manual", quiet=False):
        SAVE_DATA["player_name"] = player_name
        SAVE_DATA["last_character"] = player_char.get("label")
        SAVE_DATA["best_caught"] = max(int(SAVE_DATA.get("best_caught", 0)), g.caught)
        SAVE_DATA["best_progress"] = max(int(SAVE_DATA.get("best_progress", 0)), g.progress)
        SAVE_DATA["best_house"] = max(int(SAVE_DATA.get("best_house", 0)), g.house)
        SAVE_DATA["currency"] = int(g.currency)
        SAVE_DATA["upgrades"] = g.upgrades
        SAVE_DATA["current_run"] = {
            "player_name": player_name, "character": player_char.get("label"),
            "house": g.house, "caught": g.caught, "progress": g.progress, "stage": g.stage,
            "lose": g.lose, "player_hp": g.hp, "boss_hp": g.lf1_hp, "currency": g.currency,
            "online": g.online is not None, "timestamp": time.time(), "source": source,
        }
        SAVE_DATA["install_signature"] = current_install_signature()
        ok = write_save_data(SAVE_DATA)
        if not quiet or not ok:
            g.save_msg = "Saved." if ok else "Save failed."
            g.save_msg_timer = 1.6
        return ok

    def wall_at(gx, gy):
        c, r = int(math.floor(gx)), int(math.floor(gy))
        if c < 0 or c >= COLS or r < 0 or r >= ROWS:
            return True
        if g.stage in OUTDOOR_STAGES:
            return False
        return LEVEL[r][c] == 1

    def can_move(nx, ny, margin=0.27):
        for ox, oy in ((margin, margin), (1 - margin, margin), (margin, 1 - margin), (1 - margin, 1 - margin)):
            if wall_at(nx + ox, ny + oy): return False
        return True

    def spawn_particles(gx, gy, col, n=26):
        base_col = safe_rgb(col, C_YELLOW)
        for _ in range(n):
            ang2 = random.uniform(0, 2 * math.pi); spd = random.uniform(0.5, 3.5)
            g.particles.append({"x": gx * TILE + TILE // 2, "y": gy * TILE + TILE // 2,
                                "vx": math.cos(ang2) * spd, "vy": math.sin(ang2) * spd - 2.0,
                                "life": random.randint(25, 60), "col": base_col, "r": random.randint(2, 5)})

    def players():
        """(x, y, down, who) for everyone in the game; who is 'me' or 'remote'."""
        out = [(g.px, g.py, g.down, "me")]
        if g.remote is not None and not g.remote.get("shop"):
            out.append((g.remote["x"], g.remote["y"], g.remote.get("down", False), "remote"))
        return out

    def spawn_point():
        return HOST_SPAWN if g.is_host else GUEST_SPAWN

    def reset_player():
        g.px, g.py = spawn_point()
        g.vx, g.vy = g.px, g.py
        g.hp = PLAYER_HP_MAX; g.down = False
        g.hurt_cd = 0.0; g.atk_cd = 0.0
        g.stamina = float(g.stamina_cap); g.face = 1
        g.in_shop = False; g.visited_shop = False
        g.lose = False; g.loss_msg = ""
        g.particles.clear(); g.popup_msg = ""; g.popup_timer = 0.0
        g.pending_cutscene = None
        g.shake_x = g.shake_y = g.shake_timer = 0

    # ── world sync (host -> guest) ───────────────────────────────────────────
    def house_msg(reset):
        return {"t": "house", "h": g.house, "reset": bool(reset), "s": g.stage,
                "m": [[round(m["x"], 2), round(m["y"], 2), int(m["caught"])] for m in g.members]}

    def world_msg():
        lf1 = None
        if g.lf1 is not None and g.stage == "boss":
            lf1 = [round(g.lf1["x"], 2), round(g.lf1["y"], 2), g.lf1_hp, g.lf1_max]
        return {"t": "w", "s": g.stage, "h": g.house, "l": int(g.lose), "lm": g.loss_msg,
                "m": [[round(m["x"], 2), round(m["y"], 2), int(m["fleeing"]), int(m["caught"])] for m in g.members],
                "b": lf1}

    def start_house(index, announce=None):
        """Host/solo: build a fresh house and tell the guest."""
        g.house = max(1, int(index))
        g.members = new_family()
        g.stage = "family"
        g.lf1 = None; g.lf1_hp = 0
        g.outside_timer = 0.0
        g.path_cache = (None, None, [])
        reset_player()
        recount()
        say(announce or f"House {g.house}: trap the family!", 2.5)
        net_send(house_msg(reset=True))
        save_current_run("new_house", quiet=True)
        rpc_refresh()

    def enter_stage(new, broadcast=True):
        """Switch the shared campaign stage, applying the local side effects."""
        if new == g.stage:
            return
        old = g.stage
        g.stage = new
        g.path_cache = (None, None, [])
        if new in OUTDOOR_STAGES and old not in OUTDOOR_STAGES:
            # Walked out of the front door: both players appear on the porch.
            g.px, g.py = float(exit_cell[0]) + (0.0 if g.is_host else 1.0), 16.4
            g.vx, g.vy = g.px, g.py
        if new == "escape":
            say("Run for the front door!", 3.0)
        elif new == "outside":
            say("You made it outside!", 2.0)
            g.outside_timer = 0.0
        elif new == "boss":
            say("LF1 is coming!", 2.0)
        elif new == "postboss":
            g.lf1 = None
            if g.down or g.hp <= 0:
                g.down = False; g.hp = 2
                popup("Back on your feet!", 2.0)
            g.visited_shop = False
            say("LF1 is down. Visit the shop, then go to the next house.", 3.0)
        save_current_run(f"stage_{new}", quiet=True)
        if broadcast and g.is_host:
            net_send({"t": "stage", "s": new})

    def apply_house(msg):
        """Guest: replace the world with the host's."""
        rows = msg.get("m")
        if not isinstance(rows, list) or len(rows) != len(FAMILY):
            return
        if msg.get("reset") or not g.synced:
            reset_player()
        g.house = max(1, int(num(msg.get("h"), 1, 1, 10_000)))
        g.members = [new_member(fam, num(r[0], 1.0), num(r[1], 1.0), bool(r[2]) if len(r) > 2 else False)
                     for fam, r in zip(FAMILY, rows) if isinstance(r, list) and len(r) >= 2]
        if len(g.members) != len(FAMILY):
            g.members = new_family()
        g.lf1 = None
        g.stage = "family"
        stage = msg.get("s")
        if stage in ("escape",) + OUTDOOR_STAGES:
            enter_stage(stage, broadcast=False)
        recount()
        if not g.synced or msg.get("reset"):
            say(f"House {g.house}: trap the family!", 2.5)
        g.synced = True
        rpc_refresh()

    def apply_world(msg):
        """Guest: apply a host snapshot."""
        if not g.synced or int(num(msg.get("h"), 0, 0, 10_000)) != g.house:
            return  # a new house is on its way; wait for it
        stage = msg.get("s")
        if stage in ("family", "escape") + OUTDOOR_STAGES and stage != g.stage:
            enter_stage(stage, broadcast=False)
        rows = msg.get("m")
        if isinstance(rows, list) and len(rows) == len(g.members):
            for m, r in zip(g.members, rows):
                if not isinstance(r, list) or len(r) < 4:
                    continue
                m["x"] = num(r[0], m["x"]); m["y"] = num(r[1], m["y"])
                m["fleeing"] = bool(r[2])
                if r[3] and not m["caught"]:
                    m["caught"] = True
            recount()
        b = msg.get("b")
        if isinstance(b, list) and len(b) >= 4 and g.stage == "boss":
            bx, by = num(b[0], 10.0), num(b[1], 3.0)
            if g.lf1 is None:
                g.lf1 = {"x": bx, "y": by, "vis_x": bx, "vis_y": by}
            g.lf1["x"], g.lf1["y"] = bx, by
            g.lf1_hp = int(num(b[2], 0, 0, 999)); g.lf1_max = max(1, int(num(b[3], 1, 1, 999)))
        elif b is None:
            g.lf1 = None
        lose = bool(msg.get("l"))
        if lose and not g.lose:
            g.lose = True
            g.loss_msg = str(msg.get("lm") or "The trap has failed.")[:80]
            g.in_shop = False
        elif not lose and g.lose:
            g.lose = False

    def become_solo(reason):
        """Partner gone for good: keep playing alone with the current world."""
        if g.online is not None:
            try: g.online.close()
            except Exception: pass
        g.online = None
        g.remote = None
        g.is_host = True
        g.synced = True
        for m in g.members:
            m.setdefault("vx2", 0.0); m.setdefault("vy2", 0.0); m.setdefault("move_timer", 0)
        if g.stage == "boss" and g.lf1 is None:
            spawn_lf1()
        popup(reason + " Continuing solo.", 3.5)
        rpc_refresh()

    # ── host-side rules ──────────────────────────────────────────────────────
    def trap_member(m, by_me):
        m["caught"] = True
        recount()
        spawn_particles(m["x"], m["y"], m["col"])
        shake(3, 8)
        who = player_name if by_me else (partner_name() or "Your friend")
        print(f"[GAME] {who} trapped {m['name']}! {g.caught}/{TOTAL_MEMBERS} {g.progress}%")
        net_send({"t": "ev", "k": "caught", "mid": m["id"], "by": who})
        if g.online is None and not SAVE_DATA.get("skip_cutscenes"):
            g.pending_cutscene = m
        popup(f"{who} trapped {m['name']}!" if g.online else f"{m['name']} has been trapped. Sell them later.", 3.0)
        save_current_run("auto", quiet=True)
        rpc_refresh()

    def spawn_lf1():
        coop = g.remote is not None
        target = min(players(), key=lambda p: p[1])  # whoever is furthest north
        spawn_c = max(2, min(COLS - 3, int(target[0])))
        if abs(spawn_c - int(target[0])) < 3:
            spawn_c = max(2, min(COLS - 3, spawn_c + 6))
        g.lf1 = {"x": float(spawn_c), "y": 3.0, "vis_x": float(spawn_c), "vis_y": 3.0}
        g.lf1_max = int((8 + (g.house - 1) * 2) * (1.5 if coop else 1.0))
        g.lf1_hp = g.lf1_max
        say("LF1 spotted you!", 2.2)

    def damage_lf1(amount, by_me):
        if g.lf1 is None or g.lf1_hp <= 0:
            return
        g.lf1_hp = max(0, g.lf1_hp - int(amount))
        who = "You" if by_me else (partner_name() or "Your friend")
        say(f"{who} hit LF1 for {int(amount)}!", 1.2)
        shake(3, 6)
        net_send({"t": "ev", "k": "boss_hit", "by": player_name if by_me else who, "dmg": int(amount)})
        if g.lf1_hp <= 0:
            enter_stage("postboss")
            save_current_run("boss_win", quiet=True)

    def do_action(action, actor_xy, by_me):
        """Host/solo: run a player action after checking it is allowed."""
        ax, ay = actor_xy
        if action == "door":
            if g.stage == "escape" and dist(ax, ay, *exit_cell) < 1.6:
                enter_stage("outside")
        elif action == "next":
            if g.stage == "postboss" and not g.lose and dist(ax, ay, *next_house_cell) < 1.7:
                who = "" if by_me else f"{partner_name() or 'Your friend'} opened the next house. "
                start_house(g.house + 1, announce=f"{who}House {g.house + 1}: trap the family!")
        elif action == "restart":
            if g.lose:
                SAVE_DATA["runs_played"] = int(SAVE_DATA.get("runs_played", 0)) + 1
                start_house(1, announce="New run! House 1: trap the family!")
        elif action == "defeat":
            if not g.lose:
                who = "You" if by_me else (partner_name() or "Your friend")
                set_lose(f"{who} gave up.")

    def request_action(action):
        if g.is_host:
            do_action(action, (g.px, g.py), True)
        else:
            net_send({"t": "act", "a": action})

    def set_lose(msg):
        g.lose = True; g.loss_msg = msg; g.in_shop = False
        save_current_run("lose", quiet=True)

    def host_update_members(fs):
        alive = [(x, y) for x, y, down, _ in players() if not down]
        for m in g.members:
            if m["caught"]:
                continue
            near = min(alive, key=lambda p: dist(p[0], p[1], m["x"], m["y"])) if alive else None
            d = dist(near[0], near[1], m["x"], m["y"]) if near else 99
            fspd = FLEE_SPEED * m["speed_mult"] * fs
            if d < FLEE_RADIUS:
                m["fleeing"] = True
                flee_ang = math.atan2(m["y"] - near[1], m["x"] - near[0]) + random.uniform(-0.35, 0.35)
                fdx = math.cos(flee_ang) * fspd; fdy = math.sin(flee_ang) * fspd
                moved = False
                if can_move(m["x"] + fdx, m["y"]): m["x"] += fdx; moved = True
                if can_move(m["x"], m["y"] + fdy): m["y"] += fdy; moved = True
                if not moved:
                    for alt in (flee_ang + math.pi / 2, flee_ang - math.pi / 2, flee_ang + math.pi, flee_ang + random.uniform(-1, 1)):
                        adx = math.cos(alt) * fspd; ady = math.sin(alt) * fspd
                        if can_move(m["x"] + adx, m["y"] + ady):
                            m["x"] += adx; m["y"] += ady; break
            else:
                m["fleeing"] = False
                m["move_timer"] -= fs
                if m["move_timer"] <= 0:
                    ang2 = random.uniform(0, 2 * math.pi); rspd = random.uniform(0.015, 0.030)
                    m["vx2"] = math.cos(ang2) * rspd; m["vy2"] = math.sin(ang2) * rspd
                    m["move_timer"] = random.randint(60, 220)
                nx2 = m["x"] + m["vx2"] * fs; ny2 = m["y"] + m["vy2"] * fs
                if can_move(nx2, m["y"]): m["x"] = nx2
                else: m["vx2"] *= -1; m["move_timer"] = 0
                if can_move(m["x"], ny2): m["y"] = ny2
                else: m["vy2"] *= -1; m["move_timer"] = 0

    def host_check_catches():
        if g.stage != "family":
            return
        for x, y, down, who in players():
            if down:
                continue
            for m in g.members:
                if not m["caught"] and dist(x, y, m["x"], m["y"]) < CATCH_RADIUS:
                    trap_member(m, who == "me")
                    break
        if g.caught >= TOTAL_MEMBERS and g.stage == "family" and g.pending_cutscene is None:
            enter_stage("escape")
            save_current_run("family_clear", quiet=True)

    def host_update_boss(dt, fs):
        if g.lf1 is None:
            spawn_lf1()
        if g.lf1_hp <= 0:
            return
        alive = [(x, y) for x, y, down, _ in players() if not down]
        if not alive:
            return
        tx, ty = min(alive, key=lambda p: dist(p[0], p[1], g.lf1["x"], g.lf1["y"]))
        speed = (0.085 + min(0.035, (g.house - 1) * 0.004)) * fs
        ang = math.atan2(ty - g.lf1["y"], tx - g.lf1["x"])
        sx, sy = math.cos(ang) * speed, math.sin(ang) * speed
        if can_move(g.lf1["x"] + sx, g.lf1["y"]): g.lf1["x"] += sx
        if can_move(g.lf1["x"], g.lf1["y"] + sy): g.lf1["y"] += sy

    def local_hurt_check(dt):
        """Each player checks their own collision with LF1 (host-simulated)."""
        g.hurt_cd = max(0.0, g.hurt_cd - dt)
        if g.stage != "boss" or g.lf1 is None or g.lf1_hp <= 0 or g.down or g.lose:
            return
        if dist(g.px, g.py, g.lf1["x"], g.lf1["y"]) < 0.95 and g.hurt_cd <= 0:
            g.hp -= 1
            g.hurt_cd = 1.15
            shake(4, 10)
            say("LF1 hit you!", 1.1)
            if g.hp <= 0:
                g.hp = 0
                if g.online is None and g.remote is None:
                    set_lose("LF1 caught you.")
                else:
                    g.down = True
                    say("You're down! Your friend has to beat LF1.", 3.0)

    # ── shop ─────────────────────────────────────────────────────────────────
    def shop_cost(key):
        lvl = int(g.upgrades.get(key, 0))
        base, step = {"speed": (18, 10), "stamina": (18, 10), "attack": (24, 14), "hint": (12, 8)}[key]
        return base + lvl * step

    def buy_upgrade(key, label):
        cost = shop_cost(key)
        if g.currency < cost:
            g.save_msg = "Not enough coins."; g.save_msg_timer = 1.5
            return False
        g.currency -= cost
        g.upgrades[key] = int(g.upgrades.get(key, 0)) + 1
        recompute_stats()
        save_current_run(f"buy_{key}", quiet=True)
        g.save_msg = f"Bought {label} (Lv {g.upgrades[key]})."; g.save_msg_timer = 1.5
        return True

    def sell_caught_family():
        sold = [m for m in g.members if m["caught"] and not m.get("sold")]
        if not sold:
            g.save_msg = "Nothing left to sell."; g.save_msg_timer = 1.5
            return False
        value = sum(int(m.get("sell_value", PER_CATCH)) for m in sold)
        for m in sold:
            m["sold"] = True
        g.currency += value
        save_current_run("sell_family", quiet=True)
        g.save_msg = f"Sold {len(sold)} family for {value} coins."; g.save_msg_timer = 2.0
        return True

    def leave_shop():
        g.in_shop = False
        g.visited_shop = True
        say(key_hint("Walk to the next house and press E.", "Walk to the next house and tap NEXT."), 2.0)
        save_current_run("leave_shop", quiet=True)

    # ── drawing ──────────────────────────────────────────────────────────────
    def draw_marker(cell, ox, oy, kind):
        x = cell[0] * TILE + ox
        y = cell[1] * TILE + oy + HUD_H
        if kind == "door":
            glow = pygame.Surface((TILE + 24, TILE + 24), pygame.SRCALPHA)
            pygame.draw.ellipse(glow, (255, 220, 90, 80), (0, 0, TILE + 24, TILE + 24))
            screen.blit(glow, (x - 12, y - 12))
            pygame.draw.rect(screen, (88, 46, 28), (x + 10, y + 6, TILE - 20, TILE - 8), border_radius=5)
            pygame.draw.rect(screen, (190, 150, 70), (x + 14, y + 10, TILE - 28, TILE - 16), 2, border_radius=4)
            pygame.draw.circle(screen, (235, 200, 100), (x + TILE - 18, y + TILE // 2), 3)
        elif kind == "shop":
            glow = pygame.Surface((TILE + 30, TILE + 30), pygame.SRCALPHA)
            pygame.draw.ellipse(glow, (180, 220, 255, 55), (0, 0, TILE + 30, TILE + 30))
            screen.blit(glow, (x - 15, y - 15))
            pygame.draw.rect(screen, (34, 42, 58), (x + 4, y + 4, TILE - 8, TILE - 8), border_radius=6)
            pygame.draw.rect(screen, (80, 120, 170), (x + 8, y + 8, TILE - 16, 12), border_radius=4)
            pygame.draw.rect(screen, (190, 220, 255), (x + 10, y + 12, TILE - 20, 8), border_radius=3)
            pygame.draw.rect(screen, (74, 52, 30), (x + 14, y + 20, TILE - 28, TILE - 24), border_radius=4)
            pygame.draw.rect(screen, (220, 210, 160), (x + 18, y + 24, TILE - 36, TILE - 32), 2, border_radius=4)
            sign = text(FNT_SMALL, "BUY / SELL", (255, 235, 160))
            screen.blit(sign, (x + TILE // 2 - sign.get_width() // 2, y - 14))
        elif kind == "next":
            glow = pygame.Surface((TILE + 38, TILE + 38), pygame.SRCALPHA)
            pygame.draw.ellipse(glow, (255, 220, 120, 70), (0, 0, TILE + 38, TILE + 38))
            screen.blit(glow, (x - 19, y - 19))
            pygame.draw.rect(screen, (72, 58, 46), (x + 8, y + 10, TILE - 16, TILE - 12), border_radius=6)
            pygame.draw.rect(screen, (205, 180, 110), (x + 12, y + 14, TILE - 24, TILE - 20), 2, border_radius=5)
            door = pygame.draw.rect(screen, (120, 86, 54), (x + 18, y + 20, TILE - 36, TILE - 24), border_radius=4)
            pygame.draw.circle(screen, (240, 215, 120), (door.right - 4, door.centery), 3)
            label = text(FNT_SMALL, "NEXT HOUSE", (255, 230, 140))
            screen.blit(label, (x + TILE // 2 - label.get_width() // 2, y - 16))

    def draw_map(ox, oy):
        if g.stage in OUTDOOR_STAGES:
            screen.blit(YARD_BG, (ox, oy + HUD_H))
            draw_marker(shop_cell, ox, oy, "shop")
            if g.stage == "postboss":
                draw_marker(next_house_cell, ox, oy, "next")
        else:
            screen.blit(HOUSE_BG, (ox, oy + HUD_H))
            if g.stage == "escape":
                draw_marker(exit_cell, ox, oy, "door")

    def find_grid_path(start, goal):
        if start == goal:
            return [start]
        q = deque([start]); prev = {start: None}
        while q:
            c, r = q.popleft()
            if (c, r) == goal:
                break
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = c + dc, r + dr
                if not (0 <= nc < COLS and 0 <= nr < ROWS) or (nc, nr) in prev:
                    continue
                if g.stage not in OUTDOOR_STAGES and LEVEL[nr][nc] == 1:
                    continue
                prev[(nc, nr)] = (c, r)
                q.append((nc, nr))
        if goal not in prev:
            return []
        path = []; cur = goal
        while cur is not None:
            path.append(cur); cur = prev[cur]
        path.reverse()
        return path

    def draw_objective_path(ox, oy):
        if g.stage == "escape":
            target, color = exit_cell, (255, 220, 120, 80)
        elif g.stage == "postboss" and not g.visited_shop:
            target, color = shop_cell, (180, 220, 255, 70)
        elif g.stage == "postboss":
            target, color = next_house_cell, (255, 220, 120, 75)
        else:
            return
        start = (int(g.px + 0.5), int(g.py + 0.5))
        key = (start, target, g.stage)
        if g.path_cache[0] != key:
            g.path_cache = (key, None, find_grid_path(start, target))
        path = g.path_cache[2]
        if len(path) < 2:
            return
        surf = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        for i in range(1, len(path)):
            c1, r1 = path[i - 1]; c2, r2 = path[i]
            x1 = c1 * TILE + TILE // 2 + ox; y1 = r1 * TILE + TILE // 2 + oy + HUD_H
            x2 = c2 * TILE + TILE // 2 + ox; y2 = r2 * TILE + TILE // 2 + oy + HUD_H
            pygame.draw.line(surf, color, (x1, y1), (x2, y2), 3)
            if i % 2 == 1:
                ang = math.atan2(y2 - y1, x2 - x1)
                left = (x2 - math.cos(ang - 0.45) * 8, y2 - math.sin(ang - 0.45) * 8)
                right = (x2 - math.cos(ang + 0.45) * 8, y2 - math.sin(ang + 0.45) * 8)
                pygame.draw.polygon(surf, color, [(x2, y2), left, right])
        screen.blit(surf, (0, 0))

    def draw_final_hint():
        remaining = [m for m in g.members if not m["caught"]]
        if not remaining or len(remaining) > 2 + g.hint_level:
            return
        target = min(remaining, key=lambda m: dist(m["x"], m["y"], g.px, g.py))
        ang = math.atan2(target["y"] - g.py, target["x"] - g.px)
        cx, cy = 50, 28  # inside a small strip under the banner
        pts = [(cx + math.cos(ang) * 20, cy + math.sin(ang) * 20),
               (cx + math.cos(ang + 2.6) * 12, cy + math.sin(ang + 2.6) * 12),
               (cx + math.cos(ang - 2.6) * 12, cy + math.sin(ang - 2.6) * 12)]
        pulse = 160 + int(60 * (0.5 + 0.5 * math.sin(g.tick * 0.2)))
        msg = text(FNT_SMALL, "You hear movement nearby...", (220, 210, 170))
        strip = pygame.Surface((110 + msg.get_width(), 56), pygame.SRCALPHA)
        strip.fill((10, 8, 16, 150))
        pygame.draw.polygon(strip, (255, 220, 80, pulse), pts)
        strip.blit(msg, (90, 28 - msg.get_height() // 2))
        screen.blit(strip, (WIN_W // 2 - strip.get_width() // 2, HUD_H + 100))

    def draw_stage_banner():
        if g.lose or g.in_shop:
            return
        title, subtitle = {
            "family": ("TRAP THE FAMILY", "Find everyone in the house"),
            "escape": ("ESCAPE THE HOUSE", key_hint("Press E at the front door", "Tap OPEN at the front door")),
            "outside": ("YOU'RE OUTSIDE", "Keep running"),
            "boss": ("LF1 IS COMING", key_hint("Press SPACE to strike when close", "Tap HIT to strike when close")),
            "postboss": ("SHOP, THEN NEXT HOUSE", "Follow the arrows" if not g.visited_shop
                         else key_hint("Go to NEXT HOUSE and press E", "Go to NEXT HOUSE and tap NEXT")),
        }.get(g.stage, ("", ""))
        if not title:
            return
        pulse = 170 + int(50 * (0.5 + 0.5 * math.sin(g.tick * 0.12)))
        box_w, box_h = min(WIN_W - 120, 720), (68 if BIG_UI else 54)
        box = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        box.fill((12, 10, 18, 170))
        pygame.draw.rect(box, (255, 220, 120, pulse), (0, 0, box_w, box_h), 2, border_radius=12)
        t = text(FNT_TITLE, title, (255, 230, 140)); s = text(FNT_SMALL, subtitle, (210, 210, 230))
        box.blit(t, (box_w // 2 - t.get_width() // 2, 6)); box.blit(s, (box_w // 2 - s.get_width() // 2, 38 if BIG_UI else 30))
        screen.blit(box, (WIN_W // 2 - box_w // 2, HUD_H + 6))
        if g.stage_msg_timer > 0 and g.stage_msg:
            msg = text(FNT_MED, g.stage_msg, (255, 230, 160))
            bg = pygame.Surface((msg.get_width() + 24, msg.get_height() + 10), pygame.SRCALPHA)
            bg.fill((10, 8, 16, 190))
            y = HUD_H + box_h + 12
            screen.blit(bg, (WIN_W // 2 - bg.get_width() // 2, y))
            screen.blit(msg, (WIN_W // 2 - msg.get_width() // 2, y + 5))

    def hud_button(key, rect, label, fill, edge):
        g.rects[key] = rect
        pygame.draw.rect(screen, fill, rect, border_radius=5)
        pygame.draw.rect(screen, edge, rect, 1, border_radius=5)
        t = text(FNT_SMALL, label, C_WHITE)
        screen.blit(t, (rect.centerx - t.get_width() // 2, rect.centery - t.get_height() // 2))

    def draw_hud():
        pygame.draw.rect(screen, C_HUD_BG, (0, 0, WIN_W, HUD_H))
        pygame.draw.line(screen, C_WALL_T, (0, HUD_H), (WIN_W, HUD_H), 2)
        title = text(FNT_TITLE, f"House {g.house}", C_YELLOW)
        screen.blit(title, (10, 4 if BIG_UI else 6))
        who = f"Trapper: {player_name}" + (f"  +  {partner_name()}" if g.remote else "")
        if BIG_UI:  # bigger text: names go next to the house number
            screen.blit(text(FNT_SMALL, who, (160, 200, 255)), (24 + title.get_width(), 10))
        else:
            screen.blit(text(FNT_SMALL, who, (160, 200, 255)), (10, 30))
        # HP
        hx, hy, hw, hh = 12, 48, 120, 8
        pygame.draw.rect(screen, C_BAR_BG, (hx, hy, hw, hh), border_radius=4)
        fill = int(hw * max(0, g.hp) / PLAYER_HP_MAX)
        if fill > 0:
            pygame.draw.rect(screen, (255, 110, 110), (hx, hy, fill, hh), border_radius=4)
        pygame.draw.rect(screen, C_WHITE, (hx, hy, hw, hh), 1, border_radius=4)
        screen.blit(text(FNT_SMALL, "DOWN" if g.down else f"HP {g.hp}/{PLAYER_HP_MAX}", (255, 185, 185)), (hx + hw + 6, hy - 5))
        # progress
        bx, by, bw, bh = WIN_W // 2 - 140, 6, 280, (26 if BIG_UI else 18)
        pygame.draw.rect(screen, C_BAR_BG, (bx, by, bw, bh), border_radius=9)
        fw = int(bw * g.progress / 100)
        if fw > 0: pygame.draw.rect(screen, C_BAR_DONE if g.progress >= 100 else C_BAR_FG, (bx, by, fw, bh), border_radius=9)
        pygame.draw.rect(screen, C_WHITE, (bx, by, bw, bh), 1, border_radius=9)
        pt = text(FNT_HUD, f"Progress: {g.progress}%", C_WHITE)
        screen.blit(pt, (bx + bw // 2 - pt.get_width() // 2, by + bh // 2 - pt.get_height() // 2))
        # stamina
        sx2, sy2, sw, sh2 = WIN_W // 2 - 140, (37 if BIG_UI else 30), 280, 10
        pygame.draw.rect(screen, C_BAR_BG, (sx2, sy2, sw, sh2), border_radius=5)
        sf = int(sw * g.stamina / max(1, g.stamina_cap))
        if sf > 0:
            pygame.draw.rect(screen, C_STAM_LO if g.stamina < g.stamina_cap * 0.3 else C_STAM_HI, (sx2, sy2, sf, sh2), border_radius=5)
        pygame.draw.rect(screen, (100, 100, 130), (sx2, sy2, sw, sh2), 1, border_radius=5)
        screen.blit(text(FNT_SMALL, "SPRINT", (100, 100, 130)), (sx2 + sw + 6, sy2 - 1))
        # boss bar
        if g.stage == "boss" and g.lf1 is not None and g.lf1_hp > 0:
            bx2, by2, bw2, bh2 = WIN_W // 2 - 110, 50, 220, 8
            pygame.draw.rect(screen, C_BAR_BG, (bx2, by2, bw2, bh2), border_radius=4)
            pygame.draw.rect(screen, (255, 110, 110), (bx2, by2, int(bw2 * g.lf1_hp / max(1, g.lf1_max)), bh2), border_radius=4)
            pygame.draw.rect(screen, C_WHITE, (bx2, by2, bw2, bh2), 1, border_radius=4)
            lt = text(FNT_SMALL, f"LF1 {g.lf1_hp}/{g.lf1_max}", (255, 150, 150))
            # (big text: label on the left so it clears the SPRINT label)
            screen.blit(lt, (bx2 - lt.get_width() - 8 if BIG_UI else bx2 + bw2 + 8, by2 + bh2 // 2 - lt.get_height() // 2))
        # right side
        right = WIN_W - 12
        if TOUCH.enabled:  # one big button; save / give up / quit live in its menu
            menu = pygame.Rect(WIN_W - 150, 7, 140, HUD_H - 14)
            g.rects["menu"] = menu
            pygame.draw.rect(screen, (54, 60, 92), menu, border_radius=10)
            pygame.draw.rect(screen, (150, 160, 200), menu, 2, border_radius=10)
            t = text(FNT_HUD, "II  MENU", C_WHITE)
            screen.blit(t, (menu.centerx - t.get_width() // 2, menu.centery - t.get_height() // 2))
            right = menu.x - 14
        ct = text(FNT_HUD, f"Caught: {g.caught}/{TOTAL_MEMBERS}", C_WHITE)
        screen.blit(ct, (right - ct.get_width(), 6))
        money = text(FNT_SMALL, f"Coins: {g.currency}", (240, 210, 120))
        screen.blit(money, (right - money.get_width(), 34 if BIG_UI else 28))
        if not TOUCH.enabled:
            hud_button("save", pygame.Rect(WIN_W - 290, 44, 60, 17), "SAVE", (60, 88, 64), (110, 150, 118))
            hud_button("defeat", pygame.Rect(WIN_W - 224, 44, 64, 17), "GIVE UP", (88, 52, 52), (150, 80, 80))
            hud_button("menu", pygame.Rect(WIN_W - 154, 44, 60, 17), "MENU", (54, 60, 82), (120, 130, 165))
            hud_button("quit", pygame.Rect(WIN_W - 88, 44, 60, 17), "QUIT", (54, 60, 82), (120, 130, 165))
        if g.save_msg_timer > 0 and g.save_msg and not g.in_shop:
            st = text(FNT_SMALL, g.save_msg, (170, 220, 170))
            screen.blit(st, (WIN_W - st.get_width() - 12, HUD_H + 8))
        if TOUCH.enabled:
            return  # the on-screen controls explain themselves
        # controls line along the bottom
        tips = {
            "family": "WASD/Arrows move   SHIFT sprint   ESC pause",
            "escape": "WASD/Arrows move   SHIFT sprint   E open the door",
            "outside": "WASD/Arrows move   SHIFT sprint   SPACE attack LF1",
            "boss": "WASD/Arrows move   SHIFT sprint   SPACE attack LF1",
            "postboss": "WASD/Arrows move   SHIFT sprint   E shop / next house",
        }
        tip = text(FNT_SMALL, tips.get(g.stage, ""), (150, 150, 180))
        bg = pygame.Surface((tip.get_width() + 16, tip.get_height() + 8), pygame.SRCALPHA); bg.fill((0, 0, 0, 150))
        screen.blit(bg, (WIN_W - bg.get_width() - 6, WIN_H - bg.get_height() - 6))
        screen.blit(tip, (WIN_W - tip.get_width() - 14, WIN_H - tip.get_height() - 10))

    def draw_online_badge():
        if g.online is None:
            return
        if g.remote is not None:
            link = g.online.link
            ping = f" {g.online.ping_ms}ms" if g.online.ping_ms is not None else ""
            label = f"ONLINE  {partner_name()}  |  {'Direct' if link == 'direct' else 'Relay'}{ping}"
            col = (130, 220, 150) if link == "direct" else (230, 200, 120)
        else:
            label = f"ROOM {g.online.room}  |  waiting for a friend to join"
            col = C_YELLOW
        t = text(FNT_SMALL, label, col)
        bg = pygame.Surface((t.get_width() + 16, t.get_height() + 8), pygame.SRCALPHA); bg.fill((10, 10, 24, 200))
        screen.blit(bg, (6, WIN_H - bg.get_height() - 6))
        screen.blit(t, (14, WIN_H - t.get_height() - 10))

    def draw_popup(msg, alpha_f):
        txt = text(FNT_POP, msg, C_YELLOW)
        w, h = txt.get_width() + 44, txt.get_height() + 22
        x, y = WIN_W // 2 - w // 2, WIN_H // 2 - h // 2 + 40
        box = pygame.Surface((w, h), pygame.SRCALPHA); a = int(215 * alpha_f)
        box.fill((18, 18, 36, a))
        pygame.draw.rect(box, (*C_YELLOW, a), (0, 0, w, h), 2, border_radius=10)
        screen.blit(box, (x, y))
        ts = txt.copy(); ts.set_alpha(int(255 * alpha_f)); screen.blit(ts, (x + 22, y + 11))

    def draw_shop():
        ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA); ov.fill((0, 0, 0, 185))
        screen.blit(ov, (0, 0))
        b = int(math.sin(g.tick * 0.08) * 8)
        pending_value = sum(int(m.get("sell_value", PER_CATCH)) for m in g.members if m["caught"] and not m.get("sold"))
        top = WIN_H // 2 - (230 if BIG_UI else 170)
        blit_center(text(FNT_BIG, "BUY / SELL", C_YELLOW), top + b)
        blit_center(text(FNT_HUD, "Sell the trapped family, then buy upgrades.", C_BAR_FG), top + 48 + b)
        blit_center(text(FNT_HUD, f"Coins: {g.currency}", (240, 210, 120)), top + 80 + b)
        box_w, box_h, gap = (480, 52, 10) if BIG_UI else (400, 38, 8)
        base_x = WIN_W // 2 - box_w // 2
        rect = pygame.Rect(base_x, WIN_H // 2 - 60, box_w, box_h)
        g.rects["sell"] = rect
        pygame.draw.rect(screen, (78, 62, 42) if pending_value else (58, 52, 46), rect, border_radius=8)
        pygame.draw.rect(screen, (220, 180, 100) if pending_value else (140, 130, 120), rect, 1, border_radius=8)
        t = text(FNT_SMALL, f"{'' if TOUCH.enabled else '[S] '}Sell trapped family  +{pending_value} coins", C_WHITE)
        screen.blit(t, (rect.centerx - t.get_width() // 2, rect.centery - t.get_height() // 2))
        rows = [("speed", "Speed", "Faster walking/sprinting"), ("stamina", "Stamina", "Bigger stamina bar"),
                ("attack", "Attack", "More damage vs LF1"), ("hint", "Hint", "Earlier hint arrows")]
        start_y = WIN_H // 2 - 60 + box_h + 14
        for idx, (key, label, desc) in enumerate(rows):
            rect = pygame.Rect(base_x, start_y + idx * (box_h + gap), box_w, box_h)
            g.rects["buy_" + key] = rect
            cost = shop_cost(key)
            ok = g.currency >= cost
            pygame.draw.rect(screen, (48, 62, 78) if ok else (58, 46, 46), rect, border_radius=8)
            pygame.draw.rect(screen, (120, 170, 220) if ok else (170, 110, 110), rect, 1, border_radius=8)
            screen.blit(text(FNT_SMALL, f"[{idx+1}] {label} +1  -  {cost} coins", C_WHITE), (rect.x + 12, rect.y + 4))
            screen.blit(text(FNT_SMALL, f"Lv {int(g.upgrades.get(key, 0))}  |  {desc}", (190, 200, 220)),
                        (rect.x + 12, rect.y + (27 if BIG_UI else 20)))
        rect = pygame.Rect(base_x, start_y + 4 * (box_h + gap) + 8, box_w, 52 if BIG_UI else 40)
        g.rects["leave_shop"] = rect
        pygame.draw.rect(screen, (62, 84, 62), rect, border_radius=8)
        pygame.draw.rect(screen, (140, 190, 140), rect, 1, border_radius=8)
        t = text(FNT_MED, "Leave the shop" if TOUCH.enabled else "[E] Leave the shop", C_WHITE)
        screen.blit(t, (rect.centerx - t.get_width() // 2, rect.centery - t.get_height() // 2))
        if g.save_msg_timer > 0 and g.save_msg:
            blit_center(text(FNT_SMALL, g.save_msg, (170, 220, 170)), rect.bottom + 14)

    def draw_center_overlay(lines, alpha=185):
        ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA); ov.fill((0, 0, 0, alpha))
        screen.blit(ov, (0, 0))
        b = int(math.sin(g.tick * 0.08) * 5)
        y = WIN_H // 2 - 80
        for font, msg, col, gap in lines:
            blit_center(text(font, msg, col), y + b)
            y += gap

    def draw_lose():
        draw_center_overlay([
            (FNT_BIG, "DEFEATED", (255, 120, 120), 60),
            (FNT_HUD, g.loss_msg or "The trap has failed.", C_WHITE, 34),
            (FNT_SMALL, f"Reached house {g.house}.  Your coins and upgrades are kept.", (190, 190, 210), 34),
        ])
        labels = ["NEW RUN (R)" if g.is_host else "ASK FOR NEW RUN (R)", "MAIN MENU (ESC)"]
        b_new, b_menu = button_row(labels, WIN_H // 2 + 50, w=300 if BIG_UI else 270)
        g.rects["l_restart"] = ui_button(b_new, labels[0], primary=True)
        g.rects["l_menu"] = ui_button(b_menu, labels[1])

    def draw_pause():
        ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA); ov.fill((0, 0, 0, 200))
        screen.blit(ov, (0, 0))
        kb = not TOUCH.enabled
        items = [
            ("p_resume", "RESUME" + (" (ESC)" if kb else ""), True),
            ("p_save", "SAVE NOW", False),
            ("p_cut", "CUTSCENES: " + ("OFF" if SAVE_DATA.get("skip_cutscenes") else "ON") + (" (C)" if kb else ""), False),
        ]
        if not g.lose:
            items.append(("p_defeat", "GIVE UP THIS RUN", False))
        items += [("p_menu", "SAVE & MAIN MENU" + (" (M)" if kb else ""), False),
                  ("p_quit", "SAVE & QUIT" + (" (Q)" if kb else ""), False)]
        bh, gap = (62, 12) if BIG_UI else (50, 10)
        y = WIN_H // 2 - (len(items) * (bh + gap)) // 2 + 30
        blit_center(text(FNT_BIG, "PAUSED" if g.online is None else "MENU", C_YELLOW), y - 70)
        for key, label, primary in items:
            g.rects[key] = ui_button(pygame.Rect(WIN_W // 2 - 220, y, 440, bh), label, primary=primary)
            y += bh + gap
        if g.online is not None:
            blit_center(text(FNT_SMALL, "The game keeps running while a friend is online.", (160, 160, 190)), y + 6)
            y += 26
        blit_center(text(FNT_SMALL, f"Running at {g.fps:.0f} FPS", (130, 130, 160)), y + 6)

    def draw_person_at(x, y, look, size, face, leg, arm, female, alpha=255):
        draw_person(screen, int(x * TILE + TILE // 2 + g.shake_x), int(y * TILE + TILE // 2 + HUD_H + g.shake_y),
                    look, size=size, face_dir=face, leg_swing=leg, arm_swing=arm, is_female=female, alpha=alpha)

    def label_at(x, y, msg, col, dy=-44):
        t = text(FNT_SMALL, msg, col)
        screen.blit(t, (int(x * TILE + TILE // 2 + g.shake_x) - t.get_width() // 2, int(y * TILE + TILE // 2 + HUD_H + g.shake_y) + dy))

    def leave_to_menu():
        save_current_run("menu", quiet=True)
        if g.online is not None:
            g.online.close()
        return "menu"

    # ── first frame setup ────────────────────────────────────────────────────
    if DEV_SKIP_HUNT and g.is_host:
        for m in g.members:
            m["caught"] = True
        recount()
        enter_stage("escape")
        say("Cheat active: family hunt skipped.", 2.4)
    DEV_SKIP_HUNT = False
    recount()
    save_current_run("start", quiet=True)
    rpc_refresh()

    # ── main loop ────────────────────────────────────────────────────────────
    while True:
        dt = min(0.1, clock.tick(FPS) / 1000.0)
        fs = dt * 60.0  # frame scale: game speeds were tuned per 60 FPS frame
        now_t = time.perf_counter()
        if not g.paused:
            g.fps += (1.0 / max(1e-3, now_t - g.frame_t) - g.fps) * 0.05
        g.frame_t = now_t
        g.tick += 1; g.rpc_timer += dt
        simulate = not (g.paused and g.online is None)

        # ── network in ──
        if g.online is not None:
            for msg in g.online.poll():
                t = msg.get("t")
                if t == "_joined":
                    g.remote = {"id": msg.get("id"), "name": str(msg.get("name") or "Friend")[:24],
                                "character": msg.get("character") or {}, "x": -5.0, "y": -5.0, "vx": -5.0, "vy": -5.0,
                                "face": 1, "moving": False, "hp": PLAYER_HP_MAX, "down": False, "shop": False, "seen": False}
                    popup(f"{g.remote['name']} joined!", 2.5)
                    if g.is_host:
                        net_send(house_msg(reset=False))
                        net_send(world_msg(), key="w")
                    rpc_refresh()
                elif t == "_left":
                    if g.is_host:
                        g.remote = None
                        popup(f"{msg.get('reason', 'Your friend left.')} Room {g.online.room} stays open.", 3.5)
                        rpc_refresh()
                    else:
                        become_solo(msg.get("reason") or "The host left.")
                        break
                elif t == "_error":
                    become_solo(msg.get("message") or "Connection lost.")
                    break
                elif t == "st" and g.remote is not None:
                    r = g.remote
                    r["x"] = num(msg.get("x"), r["x"]); r["y"] = num(msg.get("y"), r["y"])
                    if not r["seen"]:
                        r["vx"], r["vy"] = r["x"], r["y"]; r["seen"] = True
                    r["face"] = -1 if msg.get("f") == -1 else 1
                    r["moving"] = bool(msg.get("mv")); r["down"] = bool(msg.get("dn")); r["shop"] = bool(msg.get("shop"))
                    r["hp"] = int(num(msg.get("hp"), PLAYER_HP_MAX, 0, 99))
                elif t == "house" and not g.is_host:
                    apply_house(msg)
                elif t == "w" and not g.is_host:
                    apply_world(msg)
                elif t == "stage" and not g.is_host and g.synced:
                    if msg.get("s") in ("family", "escape") + OUTDOOR_STAGES:
                        enter_stage(msg["s"], broadcast=False)
                elif t == "ev" and not g.is_host:
                    k = msg.get("k"); by = str(msg.get("by") or "Your friend")[:24]
                    if k == "caught":
                        m = next((mm for mm in g.members if mm["id"] == msg.get("mid")), None)
                        if m is not None:
                            m["caught"] = True; recount()
                            spawn_particles(m["x"], m["y"], m["col"]); shake(3, 8)
                            popup(f"{'You' if by == player_name else by} trapped {m['name']}!", 3.0)
                            rpc_refresh()
                    elif k == "boss_hit":
                        say(f"{'You' if by == player_name else by} hit LF1 for {int(num(msg.get('dmg'), 1, 0, 99))}!", 1.2)
                        shake(3, 6)
                elif g.is_host and g.remote is not None:
                    if t == "claim":
                        m = next((mm for mm in g.members if mm["id"] == msg.get("mid")), None)
                        if (m is not None and not m["caught"] and g.stage == "family" and not g.remote["down"]
                                and dist(g.remote["x"], g.remote["y"], m["x"], m["y"]) < CLAIM_SLACK):
                            trap_member(m, False)
                    elif t == "atk":
                        if (g.stage == "boss" and g.lf1 is not None and g.remote_atk_cd <= 0 and not g.remote["down"]
                                and dist(g.remote["x"], g.remote["y"], g.lf1["x"], g.lf1["y"]) < ATTACK_SLACK):
                            g.remote_atk_cd = 0.4
                            damage_lf1(int(num(msg.get("p"), 1, 1, 30)), False)
                    elif t == "act" and msg.get("a") in ("door", "next", "restart", "defeat"):
                        do_action(msg["a"], (g.remote["x"], g.remote["y"]), False)

        # ── capture cutscene (solo only) ──
        if g.pending_cutscene is not None:
            m = g.pending_cutscene; g.pending_cutscene = None
            play_capture_cutscene(player_name, player_char, m)
            clock.tick(FPS)  # don't count the cutscene as one giant frame
            if g.caught >= TOTAL_MEMBERS and g.stage == "family":
                enter_stage("escape")

        # ── input ──
        actions = set()
        touch_live = not (g.paused or g.in_shop or g.lose)
        if not touch_live:
            TOUCH.reset()   # release the stick when a menu opens
        for event in get_events():
            if event.type == pygame.QUIT:
                save_current_run("exit", quiet=True)
                quit_game(g.online)
            if event.type == pygame.VIDEORESIZE:
                set_window_size(event.w, event.h)
            if event.type == pygame.APP_WILLENTERBACKGROUND:
                # Phone: app switched away (it may be closed without notice).
                save_current_run("background", quiet=True)
                if g.online is None:
                    g.paused = True
                TOUCH.reset()
            if event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
                if touch_live:
                    actions.update(TOUCH.handle(event))
                continue
            if event.type == pygame.KEYDOWN:
                k = event.key
                if g.paused:
                    if k == pygame.K_ESCAPE: g.paused = False
                    elif k == pygame.K_m: return leave_to_menu()
                    elif k == pygame.K_q:
                        save_current_run("exit", quiet=True); quit_game(g.online)
                    elif k == pygame.K_c:
                        SAVE_DATA["skip_cutscenes"] = not SAVE_DATA.get("skip_cutscenes"); write_save_data(SAVE_DATA)
                    continue
                if g.in_shop:
                    if k in (pygame.K_ESCAPE, pygame.K_e): leave_shop()
                    elif k == pygame.K_s: sell_caught_family()
                    elif k in (pygame.K_1, pygame.K_KP1): buy_upgrade("speed", "Speed")
                    elif k in (pygame.K_2, pygame.K_KP2): buy_upgrade("stamina", "Stamina")
                    elif k in (pygame.K_3, pygame.K_KP3): buy_upgrade("attack", "Attack")
                    elif k in (pygame.K_4, pygame.K_KP4): buy_upgrade("hint", "Hint")
                    continue
                if g.lose:
                    if k == pygame.K_r: actions.add("restart")
                    elif k == pygame.K_ESCAPE: return leave_to_menu()
                    continue
                if k == pygame.K_ESCAPE: g.paused = True
                elif k == pygame.K_e: actions.add("use")
                elif k == pygame.K_SPACE: actions.add("attack")
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                pos = window_to_game_pos(event.pos)
                if pos is None:
                    continue
                hit = next((name for name, rect in g.rects.items() if rect.collidepoint(pos)), None)
                if g.paused:
                    if hit == "p_resume":
                        g.paused = False
                    elif hit == "p_save":
                        save_current_run("manual"); popup("Game saved.", 1.5)
                    elif hit == "p_cut":
                        SAVE_DATA["skip_cutscenes"] = not SAVE_DATA.get("skip_cutscenes"); write_save_data(SAVE_DATA)
                    elif hit == "p_defeat" and not g.lose:
                        g.paused = False
                        actions.add("defeat")
                    elif hit == "p_menu":
                        return leave_to_menu()
                    elif hit == "p_quit":
                        save_current_run("exit", quiet=True); quit_game(g.online)
                    continue
                if g.lose and not g.in_shop and hit in ("l_restart", "l_menu"):
                    if hit == "l_restart":
                        actions.add("restart")
                    else:
                        return leave_to_menu()
                    continue
                if g.in_shop:
                    if hit == "sell": sell_caught_family()
                    elif hit == "leave_shop": leave_shop()
                    elif hit and hit.startswith("buy_"): buy_upgrade(hit[4:], hit[4:].title())
                    continue
                if hit == "save":
                    save_current_run("manual"); popup("Game saved.", 1.5)
                elif hit == "menu":
                    g.paused = True
                elif hit == "quit":
                    save_current_run("exit", quiet=True); quit_game(g.online)
                elif hit == "defeat" and not g.lose:
                    actions.add("defeat")

        dx = dy = 0.0; sprint = False
        if BOT is not None:
            dx, dy, sprint, bot_actions = BOT(g)
            actions |= set(bot_actions)
        elif not g.paused:
            keys = pygame.key.get_pressed()
            if keys[pygame.K_LEFT] or keys[pygame.K_a]: dx -= 1
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]: dx += 1
            if keys[pygame.K_UP] or keys[pygame.K_w]: dy -= 1
            if keys[pygame.K_DOWN] or keys[pygame.K_s]: dy += 1
            sprint = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
            if not dx and not dy and TOUCH.vec != (0.0, 0.0):
                dx, dy = TOUCH.vec
            if TOUCH.sprint:
                # Holding RUN sprints; after running dry, rest until a third of
                # the stamina is back instead of stuttering.
                if g.stamina <= 0.5:
                    g.sprint_lock = True
                elif g.stamina >= g.stamina_cap * 0.33:
                    g.sprint_lock = False
                sprint = not g.sprint_lock

        # ── actions ──
        if "restart" in actions and g.lose:
            request_action("restart")
        if "defeat" in actions and not g.lose:
            request_action("defeat")
        if "use" in actions and not g.lose and not g.down and g.synced:
            if g.stage == "escape" and dist(g.px, g.py, *exit_cell) < 1.2:
                request_action("door")
            elif g.stage == "postboss" and dist(g.px, g.py, *shop_cell) < 1.2:
                g.in_shop = True
                say("Welcome to the shop.", 1.5)
            elif g.stage == "postboss" and dist(g.px, g.py, *next_house_cell) < 1.3:
                request_action("next")
                if not g.is_host:
                    say("Opening the next house...", 1.5)
        if "attack" in actions and g.stage == "boss" and not g.lose and not g.down and g.lf1 is not None and g.lf1_hp > 0:
            if g.atk_cd <= 0 and dist(g.px, g.py, g.lf1["x"], g.lf1["y"]) < 1.35:
                g.atk_cd = 0.45
                if g.is_host:
                    damage_lf1(g.attack_power, True)
                else:
                    net_send({"t": "atk", "p": g.attack_power})
                    shake(2, 4)

        # ── simulation ──
        leg_s = arm_s = 0.0; bob = 0
        g.moving = False
        if simulate:
            g.atk_cd = max(0.0, g.atk_cd - dt)
            g.remote_atk_cd = max(0.0, g.remote_atk_cd - dt)
            can_walk = not g.in_shop and not g.lose and not g.down
            if can_walk:
                if dx or dy:
                    length = math.hypot(dx, dy); dx /= length; dy /= length
                    if dx: g.face = 1 if dx > 0 else -1
                moving = bool(dx or dy)
                sprinting = sprint and moving and g.stamina > 0
                if sprinting:
                    g.stamina = max(0.0, g.stamina - STAMINA_DRAIN * fs); spd = g.sprint_speed
                else:
                    g.stamina = min(g.stamina_cap, g.stamina + g.stamina_regen * fs); spd = g.walk_speed
                    if g.stamina < 10: spd *= 0.7
                if moving:
                    step = spd * fs
                    if can_move(g.px + dx * step, g.py): g.px += dx * step
                    if can_move(g.px, g.py + dy * step): g.py += dy * step
                    g.moving = True
                    spd_frac = spd / max(0.001, g.sprint_speed)
                    leg_s = math.sin(g.tick * 0.5) * spd_frac * 1.8
                    arm_s = math.sin(g.tick * 0.5 + math.pi) * spd_frac * 1.4
                    bob = int(abs(math.sin(g.tick * 0.5)) * 3 * spd_frac)
                    if sprinting and g.tick % 6 == 0:
                        shake(1, 3)
            g.vx = lerp(g.vx, g.px, LERP_SPEED); g.vy = lerp(g.vy, g.py, LERP_SPEED)

            if g.is_host and g.synced:
                if not g.lose:
                    if g.stage == "family":
                        host_update_members(fs)
                        host_check_catches()
                    elif g.stage == "outside":
                        g.outside_timer += dt
                        if g.outside_timer >= 1.1:
                            enter_stage("boss")
                            spawn_lf1()
                    elif g.stage == "boss":
                        host_update_boss(dt, fs)
                    if g.stage == "boss" and g.online is not None and g.remote is not None:
                        if g.down and g.remote.get("down"):
                            set_lose("LF1 got both of you.")
                    elif g.stage == "boss" and g.down and g.remote is None:
                        set_lose("LF1 caught you.")
            elif not g.is_host and g.synced and g.stage == "family" and not g.down and not g.lose:
                # Guest: claim catches we can see; the host confirms them.
                now = time.time()
                for m in g.members:
                    if not m["caught"] and dist(g.px, g.py, m["x"], m["y"]) < CATCH_RADIUS:
                        if now - g.claims.get(m["id"], 0) > 0.3:
                            g.claims[m["id"]] = now
                            net_send({"t": "claim", "mid": m["id"]})
                        break
            local_hurt_check(dt)

            for m in g.members:
                if not m["caught"]:
                    m["alert_anim"] = min(30, m["alert_anim"] + 3) if m["fleeing"] else max(0, m["alert_anim"] - 2)
                m["vis_x"] = lerp(m["vis_x"], m["x"], LERP_SPEED if g.is_host else 0.25)
                m["vis_y"] = lerp(m["vis_y"], m["y"], LERP_SPEED if g.is_host else 0.25)
            if g.lf1 is not None:
                g.lf1["vis_x"] = lerp(g.lf1["vis_x"], g.lf1["x"], 0.18 if g.is_host else 0.25)
                g.lf1["vis_y"] = lerp(g.lf1["vis_y"], g.lf1["y"], 0.18 if g.is_host else 0.25)
            if g.shake_timer > 0: g.shake_timer -= 1
            else: g.shake_x = g.shake_y = 0

        for timer in ("popup_timer", "save_msg_timer", "stage_msg_timer"):
            setattr(g, timer, max(0.0, getattr(g, timer) - dt))
        if g.stage == "escape" and g.stage_msg_timer <= 0 and dist(g.px, g.py, *exit_cell) < 1.2:
            say(key_hint("Press E to open the door.", "Tap OPEN to open the door."), 0.4)
        elif g.stage == "postboss" and g.stage_msg_timer <= 0 and not g.in_shop:
            if dist(g.px, g.py, *shop_cell) < 1.2:
                say(key_hint("Press E to open the shop.", "Tap SHOP to open the shop."), 0.4)
            elif dist(g.px, g.py, *next_house_cell) < 1.3:
                say(key_hint("Press E to start the next house.", "Tap NEXT to start the next house."), 0.4)

        # ── network out ──
        if g.online is not None and g.online.connected:
            g.net_state_timer += dt
            if g.net_state_timer >= NET_STATE_INTERVAL:
                g.net_state_timer = 0.0
                net_send({"t": "st", "x": round(g.px, 2), "y": round(g.py, 2), "f": g.face, "mv": int(g.moving),
                          "hp": g.hp, "dn": int(g.down), "shop": int(g.in_shop)}, key="st")
            if g.is_host:
                g.net_world_timer += dt
                if g.net_world_timer >= NET_WORLD_INTERVAL:
                    g.net_world_timer = 0.0
                    net_send(world_msg(), key="w")

        g.autosave_timer += dt
        if g.autosave_timer >= 30.0:
            save_current_run("autosave", quiet=True); g.autosave_timer = 0.0
        if g.rpc_timer >= 15:
            rpc_refresh(); g.rpc_timer = 0

        # ── draw ─────────────────────────────────────────────────────────────
        ox, oy = g.shake_x, g.shake_y
        screen.fill(C_BG)
        draw_map(ox, oy)
        g.rects = {}

        for m in g.members:
            if m["caught"]:
                continue
            f_leg = math.sin(g.tick * 0.06 + hash(m["id"])) * 0.4 if m["fleeing"] else math.sin(g.tick * 0.04 + hash(m["id"])) * 0.2
            draw_person_at(m["vis_x"], m["vis_y"], m["look"], 14, -1, f_leg, f_leg, m["is_f"])
            if m["alert_anim"] > 0:
                excl = text(FNT_EXCL, "!", C_RED).copy(); excl.set_alpha(min(255, m["alert_anim"] * 8))
                screen.blit(excl, (int(m["vis_x"] * TILE + TILE // 2 + ox) - excl.get_width() // 2, int(m["vis_y"] * TILE + TILE // 2 + HUD_H + oy) - 44))
            label_at(m["vis_x"], m["vis_y"], m["name"], m["col"], -38)

        r = g.remote
        if r is not None and r["seen"] and not r.get("shop"):
            r["vx"] = lerp(r["vx"], r["x"], 0.3); r["vy"] = lerp(r["vy"], r["y"], 0.3)
            rc = r["character"] if isinstance(r["character"], dict) and r["character"] else PLAYER_CHARS[0]
            swing = math.sin(g.tick * 0.5) * 1.2 if r["moving"] else 0.0
            draw_person_at(r["vx"], r["vy"], rc, 16, r["face"], swing, -swing, rc.get("gender") == "f", 110 if r["down"] else 255)
            label_at(r["vx"], r["vy"], r["name"] + (" (DOWN)" if r["down"] else ""), (120, 210, 255))

        draw_person(screen, int(g.vx * TILE + TILE // 2 + ox), int(g.vy * TILE + TILE // 2 + HUD_H + oy), player_char,
                    size=16, bob=bob, face_dir=g.face, leg_swing=leg_s, arm_swing=arm_s, is_female=g.is_female,
                    alpha=110 if g.down else 255)
        ppx = int(g.vx * TILE + TILE // 2 + ox); ppy = int(g.vy * TILE + TILE // 2 + HUD_H + oy) + bob
        coil_x = ppx + 14 * g.face; coil_y = ppy - 8
        pygame.draw.circle(screen, C_ROPE, (coil_x, coil_y), 5, 2)
        pygame.draw.circle(screen, C_ROPE, (coil_x + g.face * 2, coil_y + 1), 4, 2)
        pygame.draw.circle(screen, (220, 180, 80), (coil_x, coil_y), 3)
        label_at(g.vx, g.vy, player_name + (" (DOWN)" if g.down else ""), C_YELLOW)

        if g.stage == "boss" and g.lf1 is not None and g.lf1_hp > 0:
            lf1_look = {"body": (205, 145, 135), "hair": (40, 24, 18), "shirt": (132, 58, 58), "pants": (52, 48, 56)}
            draw_person_at(g.lf1["vis_x"], g.lf1["vis_y"], lf1_look, 18, 1 if g.lf1["x"] >= g.lf1["vis_x"] else -1,
                           math.sin(g.tick * 0.35) * 0.4, math.sin(g.tick * 0.35 + math.pi) * 0.3, False)
            label_at(g.lf1["vis_x"], g.lf1["vis_y"], "LF1", (255, 150, 150), -48)

        alive = []
        for p in g.particles:
            p["x"] += p["vx"]; p["y"] += p["vy"]; p["vy"] += 0.14; p["life"] -= 1
            if p["life"] > 0:
                ps = pygame.Surface((p["r"] * 2, p["r"] * 2), pygame.SRCALPHA)
                pygame.draw.circle(ps, safe_rgba(p["col"], clamp(255 * p["life"] / 55)), (p["r"], p["r"]), p["r"])
                screen.blit(ps, (int(p["x"]) - p["r"] + ox, int(p["y"]) - p["r"] + HUD_H + oy))
                alive.append(p)
        g.particles[:] = alive

        if not g.in_shop and not g.lose:
            viewers = [(g.vx, g.vy)]
            if r is not None and r["seen"] and not r.get("shop"):
                viewers.append((r["vx"], r["vy"]))  # co-op: you share your friend's light
            draw_fog(viewers)
        draw_objective_path(ox, oy)
        draw_hud()
        draw_stage_banner()
        if g.stage == "family" and not g.lose and not g.in_shop:
            draw_final_hint()
        if g.popup_msg and g.popup_timer > 0:
            draw_popup(g.popup_msg, min(1.0, g.popup_timer / 0.5))
        draw_online_badge()
        if not g.synced:
            draw_center_overlay([(FNT_BIG, "Syncing with the host...", C_YELLOW, 40)], alpha=120)
        if g.in_shop:
            draw_shop()
        elif g.lose:
            draw_lose()
        if g.paused:
            draw_pause()
        if TOUCH.enabled:
            items = []
            if not (g.paused or g.in_shop or g.lose or g.down):
                items.append(("run", "RUN"))
                if g.stage == "boss" and g.lf1 is not None and g.lf1_hp > 0:
                    items.append(("attack", "HIT"))
                label = use_label()
                if label:
                    items.append(("use", label))
            TOUCH.set_buttons(items)
            present(TOUCH.draw if touch_live and not g.paused else None)
        else:
            present()

# ═════════════════════════════════════════════════════════════════════════════
#  ENTRY
# ═════════════════════════════════════════════════════════════════════════════
def main():
    name = str(SAVE_DATA.get("player_name") or "").strip()[:20]
    char = find_char(SAVE_DATA.get("last_character"))
    if len(name) < 2 or char is None or DEV_SKIP_HUNT:
        name = name_entry_screen(name)
        char = char_select_screen(name, SAVE_DATA.get("last_character"))
    SAVE_DATA["player_name"] = name
    SAVE_DATA["last_character"] = char["label"]
    write_save_data(SAVE_DATA)

    message = ""
    while True:
        choice = main_menu(name, char, message)
        message = ""
        if choice == "quit":
            break
        if choice == "profile":
            new_name = name_entry_screen(name, allow_back=True)
            if new_name is None:
                continue
            new_char = char_select_screen(new_name, char["label"], allow_back=True)
            if new_char is None:
                continue
            name, char = new_name, new_char
            SAVE_DATA["player_name"] = name
            SAVE_DATA["last_character"] = char["label"]
            write_save_data(SAVE_DATA)
            continue
        online = None
        if choice == "host":
            online, message = host_screen(name, char)
            if online is None:
                continue
        elif choice == "join":
            online, message = join_screen(name, char)
            if online is None:
                continue
        run_game(name, char, online)
        if online is not None:
            online.close()
    quit_game()

if __name__ == "__main__":
    main()
