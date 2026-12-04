"""
Trap LEGO FAN1's Family  v5 – realistic map, smooth walking, always-visible rope
pip install -r requirements.txt
"""
import pygame, sys, time, math, random, json, os, pathlib, shutil
from p2p_client import P2PSession, new_room_code, clipboard_copy, clipboard_paste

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
WIN_W         = COLS * TILE
WIN_H         = ROWS * TILE + 64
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
LERP_SPEED    = 0.35   # slightly faster visual smoothing
PLAYER_HP_MAX = 5
SAVE_SCHEMA_VERSION  = 1
DEV_SKIP_HUNT_SUFFIX = "#LF1TEST"
DEV_SKIP_HUNT = False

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
        "currency": 0,
        "upgrades": {},
        "current_run": None,
        "install_signature": None,
        "last_saved": None,
        "cheat_skip_hunt": False,
    }

def load_save_data():
    data = default_save_data()
    try:
        if SAVE_FILE.exists():
            loaded = json.loads(SAVE_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update({k: v for k, v in loaded.items() if k in data or k == "schema_version"})
    except Exception as e:
        print(f"[SAVE] Load failed: {e}")
    return data

def write_save_data(data):
    try:
        SAVE_ROOT.mkdir(parents=True, exist_ok=True)
        payload = default_save_data()
        payload.update(data or {})
        payload["schema_version"] = SAVE_SCHEMA_VERSION
        payload["last_saved"] = time.time()
        SAVE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return True
    except Exception as e:
        print(f"[SAVE] Write failed: {e}")
        return False

SAVE_DATA = load_save_data()

def current_install_signature():
    try:
        st = INSTALL_PATH.stat()
        return {
            "path": str(INSTALL_PATH),
            "mtime": round(st.st_mtime, 3),
            "size": st.st_size,
        }
    except Exception as e:
        print(f"[INSTALL] Signature failed: {e}")
        return {
            "path": str(INSTALL_PATH),
            "mtime": None,
            "size": None,
        }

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

# ── Pygame init ───────────────────────────────────────────────────────────────
pygame.init()
_init_info = pygame.display.Info()
_win_w, _win_h = clamp_window_size(min(WIN_W, _init_info.current_w - 80), min(WIN_H, _init_info.current_h - 120))
window = pygame.display.set_mode((_win_w, _win_h), pygame.RESIZABLE)
screen = pygame.Surface((WIN_W, WIN_H)).convert_alpha()
pygame.display.set_caption("Trap LEGO FAN 1's Family")
clock  = pygame.time.Clock()

def present():
    ww, wh = window.get_size()
    rw, rh, ox, oy = fit_rect(WIN_W, WIN_H, ww, wh)
    frame = pygame.transform.smoothscale(screen, (rw, rh))
    window.fill((0, 0, 0))
    window.blit(frame, (ox, oy))
    pygame.display.flip()

def set_window_size(w, h):
    global window
    window = pygame.display.set_mode(clamp_window_size(w, h), pygame.RESIZABLE)

def window_to_game_pos(pos):
    ww, wh = window.get_size()
    rw, rh, ox, oy = fit_rect(WIN_W, WIN_H, ww, wh)
    mx, my = pos
    if mx < ox or my < oy or mx >= ox + rw or my >= oy + rh:
        return None
    sx = (mx - ox) * WIN_W / rw
    sy = (my - oy) * WIN_H / rh
    return sx, sy

try:
    FNT_HUD   = pygame.font.SysFont("consolas", 17, bold=True)
    FNT_SMALL = pygame.font.SysFont("consolas", 13)
    FNT_POP   = pygame.font.SysFont("consolas", 22, bold=True)
    FNT_BIG   = pygame.font.SysFont("consolas", 34, bold=True)
    FNT_INPUT = pygame.font.SysFont("consolas", 26, bold=True)
    FNT_TITLE = pygame.font.SysFont("consolas", 20, bold=True)
    FNT_EXCL  = pygame.font.SysFont("consolas", 20, bold=True)
    FNT_MED   = pygame.font.SysFont("consolas", 15, bold=True)
except:
    f = pygame.font.Font(None, 24)
    FNT_HUD=FNT_SMALL=FNT_POP=FNT_BIG=FNT_INPUT=FNT_TITLE=FNT_EXCL=FNT_MED=f

fog_surf = pygame.Surface((WIN_W, WIN_H-64), pygame.SRCALPHA)

# ── RPC ───────────────────────────────────────────────────────────────────────
def update_rpc(player_name, caught, progress, start_ts):
    if not rpc_connected: return
    try:
        rpc.update(
            name="Trap LEGO FAN 1's Family",
            details="Trap LEGO FAN 1's Family",
            state=f"{player_name} | Progress: {progress}%",
            start=int(start_ts),
            party_size=[caught, TOTAL_MEMBERS],
            large_image="lf1",
            large_text="LF1",
        )
    except Exception as e: print(f"[RPC] {e}")

# ═════════════════════════════════════════════════════════════════════════════
#  SHARED DRAWING HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def draw_person(surf, px, py, char, size=14, bob=0, face_dir=1,
                leg_swing=0, arm_swing=0, is_female=False, alpha=255):
    """Draw a detailed character at pixel position (px,py)."""
    py += bob
    skin  = safe_rgb(char.get("body"), (240, 200, 170))
    hair  = safe_rgb(char.get("hair"), (60, 40, 20))
    shirt = safe_rgb(char.get("shirt"), (80, 120, 180))
    pants = safe_rgb(char.get("pants"), (40, 40, 60))

    def col_a(c):
        rgb = safe_rgb(c, C_WHITE)
        return (*rgb, clamp(alpha)) if alpha < 255 else rgb

    tmp = pygame.Surface((size*6, size*6), pygame.SRCALPHA)
    cx = size*3; cy = size*3

    # shadow
    sh = pygame.Surface((size*4, size//2+4), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0,0,0,70), sh.get_rect())
    surf.blit(sh, (px-size*2, py+size+2))

    # legs
    lleg_y = cy + size + int(math.sin(leg_swing)*size*0.5)
    rleg_y = cy + size - int(math.sin(leg_swing)*size*0.5)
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
    la_y = cy - size//4 + int(math.sin(arm_swing)*size*0.4)
    ra_y = cy - size//4 - int(math.sin(arm_swing)*size*0.4)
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

    surf.blit(tmp, (px - size*3, py - size*3))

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
#  SCREEN 1 — NAME ENTRY
# ═════════════════════════════════════════════════════════════════════════════
def name_entry_screen():
    global DEV_SKIP_HUNT
    player_name=""; cursor_tick=0; error_msg=""
    while True:
        clock.tick(FPS); cursor_tick+=1
        for event in pygame.event.get():
            if event.type==pygame.QUIT: pygame.quit(); sys.exit()
            if event.type==pygame.VIDEORESIZE: set_window_size(event.w, event.h)
            if event.type==pygame.KEYDOWN:
                if event.key==pygame.K_RETURN:
                    n=player_name.strip()
                    if len(n)<2: error_msg="Name must be at least 2 characters!"
                    else:
                        raw = n
                        if raw.upper().endswith(DEV_SKIP_HUNT_SUFFIX):
                            DEV_SKIP_HUNT = True
                            raw = raw[: -len(DEV_SKIP_HUNT_SUFFIX)].rstrip()
                            if len(raw) < 2:
                                raw = "Tester"
                        return raw
                elif event.key==pygame.K_BACKSPACE:
                    player_name=player_name[:-1]; error_msg=""
                elif event.key==pygame.K_ESCAPE: pygame.quit(); sys.exit()
                else:
                    if len(player_name)<20 and event.unicode.isprintable():
                        player_name+=event.unicode; error_msg=""

        screen.fill(C_BG)
        for r in range(ROWS):
            for c in range(COLS):
                s,s2=floor_shade(c,r)
                pygame.draw.rect(screen,s if (c+r)%2==0 else s2,(c*TILE,r*TILE,TILE,TILE))
        ov=pygame.Surface((WIN_W,WIN_H),pygame.SRCALPHA); ov.fill((0,0,0,185)); screen.blit(ov,(0,0))
        t1=FNT_BIG.render("Trap LEGO FAN 1's Family",True,C_YELLOW)
        screen.blit(t1,(WIN_W//2-t1.get_width()//2,WIN_H//2-180))
        t2=FNT_HUD.render("Enter your name:",True,(180,180,210))
        screen.blit(t2,(WIN_W//2-t2.get_width()//2,WIN_H//2-110))
        bw,bh=380,52; bx=WIN_W//2-bw//2; by=WIN_H//2-60
        pygame.draw.rect(screen,(22,20,40),(bx,by,bw,bh),border_radius=10)
        pygame.draw.rect(screen,C_YELLOW,(bx,by,bw,bh),2,border_radius=10)
        cur="|" if (cursor_tick//30)%2==0 else ""
        inp=FNT_INPUT.render(player_name+cur,True,C_WHITE)
        screen.blit(inp,(bx+14,by+12))
        hint=FNT_SMALL.render("Press ENTER to continue",True,(120,120,150))
        screen.blit(hint,(WIN_W//2-hint.get_width()//2,by+bh+14))
        if error_msg:
            err=FNT_SMALL.render(error_msg,True,(255,80,80))
            screen.blit(err,(WIN_W//2-err.get_width()//2,by+bh+36))
        present()

# ═════════════════════════════════════════════════════════════════════════════
#  SCREEN 2 — CHARACTER SELECT
# ═════════════════════════════════════════════════════════════════════════════
def char_select_screen(player_name):
    selected = 0
    tick = 0
    CARD_W, CARD_H = 160, 220
    cols_n = 3
    rows_n = 2
    pad_x = 30
    total_w = cols_n * CARD_W + (cols_n-1)*pad_x
    start_x = WIN_W//2 - total_w//2
    start_y = WIN_H//2 - rows_n*CARD_H//2 - 20

    while True:
        clock.tick(FPS); tick+=1
        for event in pygame.event.get():
            if event.type==pygame.QUIT: pygame.quit(); sys.exit()
            if event.type==pygame.VIDEORESIZE: set_window_size(event.w, event.h)
            if event.type==pygame.KEYDOWN:
                if event.key==pygame.K_ESCAPE: pygame.quit(); sys.exit()
                if event.key in (pygame.K_RIGHT,pygame.K_d):
                    selected=(selected+1)%len(PLAYER_CHARS)
                if event.key in (pygame.K_LEFT,pygame.K_a):
                    selected=(selected-1)%len(PLAYER_CHARS)
                if event.key in (pygame.K_DOWN,pygame.K_s):
                    selected=(selected+cols_n)%len(PLAYER_CHARS)
                if event.key in (pygame.K_UP,pygame.K_w):
                    selected=(selected-cols_n)%len(PLAYER_CHARS)
                if event.key==pygame.K_RETURN:
                    return PLAYER_CHARS[selected]
            if event.type==pygame.MOUSEBUTTONDOWN:
                gpos = window_to_game_pos(event.pos)
                if gpos is None:
                    continue
                mx,my=gpos
                for i,ch in enumerate(PLAYER_CHARS):
                    ci=i%cols_n; ri=i//cols_n
                    cx2=start_x+ci*(CARD_W+pad_x); cy2=start_y+ri*(CARD_H+20)
                    if cx2<=mx<=cx2+CARD_W and cy2<=my<=cy2+CARD_H:
                        if selected==i: return PLAYER_CHARS[i]
                        selected=i

        screen.fill(C_BG)
        for r in range(ROWS):
            for c in range(COLS):
                s,s2=floor_shade(c,r)
                pygame.draw.rect(screen,s if (c+r)%2==0 else s2,(c*TILE,r*TILE,TILE,TILE))
        ov=pygame.Surface((WIN_W,WIN_H),pygame.SRCALPHA); ov.fill((0,0,0,185)); screen.blit(ov,(0,0))

        t1=FNT_BIG.render(f"Choose your character, {player_name}",True,C_YELLOW)
        screen.blit(t1,(WIN_W//2-t1.get_width()//2,start_y-80))
        hint=FNT_SMALL.render("Arrow keys / click to select  |  ENTER to confirm",True,(130,130,160))
        screen.blit(hint,(WIN_W//2-hint.get_width()//2,start_y-44))

        for i,ch in enumerate(PLAYER_CHARS):
            ci=i%cols_n; ri=i//cols_n
            cx2=start_x+ci*(CARD_W+pad_x); cy2=start_y+ri*(CARD_H+20)
            is_sel=(i==selected)
            border_col=C_YELLOW if is_sel else (60,55,80)
            bg_col=(30,28,50) if is_sel else (18,16,28)
            pygame.draw.rect(screen,bg_col,(cx2,cy2,CARD_W,CARD_H),border_radius=12)
            pygame.draw.rect(screen,border_col,(cx2,cy2,CARD_W,CARD_H),2,border_radius=12)

            # preview character
            bob=int(math.sin(tick*0.05+i)*3) if is_sel else 0
            is_f=(ch["gender"]=="f")
            swing=math.sin(tick*0.08+i)*0.5 if is_sel else 0
            draw_person(screen, cx2+CARD_W//2, cy2+CARD_H//2-10, ch,
                       size=18, bob=bob, face_dir=1,
                       leg_swing=swing, arm_swing=swing, is_female=is_f)

            lbl=FNT_MED.render(ch["label"],True,C_YELLOW if is_sel else C_WHITE)
            screen.blit(lbl,(cx2+CARD_W//2-lbl.get_width()//2, cy2+CARD_H-28))
            if is_sel:
                glow=pygame.Surface((CARD_W,CARD_H),pygame.SRCALPHA)
                pygame.draw.rect(glow,(*C_YELLOW,18),(0,0,CARD_W,CARD_H),border_radius=12)
                screen.blit(glow,(cx2,cy2))

        present()


# ═════════════════════════════════════════════════════════════════════════════
#  ONLINE MULTIPLAYER LOBBY
# ═════════════════════════════════════════════════════════════════════════════
def _p2p_text_input(title, prompt, initial="", max_len=20000, allow_paste=True):
    """Simple full-screen text input used for manual WebRTC signaling codes."""
    value = (initial or "").replace("\x00", "")
    tick = 0
    while True:
        clock.tick(FPS); tick += 1
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.VIDEORESIZE:
                set_window_size(event.w, event.h)
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return None
                if event.key == pygame.K_RETURN:
                    return value.strip()
                if allow_paste and event.key == pygame.K_v and (event.mod & pygame.KMOD_CTRL):
                    pasted = clipboard_paste().replace("\x00", "")
                    if pasted:
                        value = (value + pasted)[:max_len]
                    continue
                if event.key == pygame.K_BACKSPACE:
                    value = value[:-1]
                    continue
                if event.unicode and event.unicode.isprintable() and len(value) < max_len:
                    value += event.unicode

        screen.fill(C_BG)
        for r in range(ROWS):
            for c in range(COLS):
                s1, s2 = floor_shade(c, r)
                pygame.draw.rect(screen, s1 if (c+r)%2==0 else s2, (c*TILE,r*TILE,TILE,TILE))
        ov=pygame.Surface((WIN_W,WIN_H),pygame.SRCALPHA); ov.fill((0,0,0,210)); screen.blit(ov,(0,0))
        t=FNT_BIG.render(title,True,C_YELLOW)
        screen.blit(t,(WIN_W//2-t.get_width()//2,105))
        p=FNT_HUD.render(prompt,True,C_WHITE)
        screen.blit(p,(WIN_W//2-p.get_width()//2,165))
        box=pygame.Rect(70,215,WIN_W-140,180)
        pygame.draw.rect(screen,(18,17,34),box,border_radius=12)
        pygame.draw.rect(screen,C_YELLOW,box,2,border_radius=12)
        # Wrap long codes for readability.
        shown=value
        if len(shown) > 420:
            shown = shown[:180] + " ... " + shown[-180:]
        lines=[]
        while shown:
            lines.append(shown[:82]); shown=shown[82:]
        if not lines: lines=[""]
        for i,line in enumerate(lines[:5]):
            txt=FNT_SMALL.render(line,True,C_WHITE)
            screen.blit(txt,(box.x+14,box.y+14+i*28))
        hint=FNT_SMALL.render("CTRL+V paste   ENTER confirm   ESC back",True,(150,150,175))
        screen.blit(hint,(WIN_W//2-hint.get_width()//2,430))
        present()


def multiplayer_lobby_screen(player_name, player_char):
    """Metered-assisted lobby; gameplay itself is sent over a direct WebRTC data channel."""
    error = ""
    while True:
        clock.tick(FPS)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == pygame.VIDEORESIZE:
                set_window_size(event.w, event.h)
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_s):
                    return None
                if event.key == pygame.K_h:
                    room = new_room_code()
                    sess = P2PSession(player_name, player_char, host=True, room=room)
                    deadline = time.time() + 45
                    clipboard_copy(room)
                    while time.time() < deadline and not sess.connected and not sess.error:
                        clock.tick(FPS)
                        for ev in pygame.event.get():
                            if ev.type == pygame.QUIT:
                                sess.close(); pygame.quit(); sys.exit()
                            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                                sess.close(); sess = None; break
                        if sess is None: break
                        screen.fill(C_BG)
                        title = FNT_BIG.render("YOUR ROOM CODE", True, C_YELLOW)
                        screen.blit(title, (WIN_W//2-title.get_width()//2, 115))
                        code = FNT_BIG.render(room, True, C_WHITE)
                        screen.blit(code, (WIN_W//2-code.get_width()//2, 185))
                        sub = FNT_HUD.render(sess.status, True, C_WHITE)
                        screen.blit(sub, (WIN_W//2-sub.get_width()//2, 255))
                        hint = FNT_SMALL.render("Send this 6-character code to your friend. ESC cancels.", True, (170,170,195))
                        screen.blit(hint, (WIN_W//2-hint.get_width()//2, 315))
                        present()
                    if sess is None: continue
                    if sess.connected: return sess
                    error = sess.error or "Timed out waiting for a friend to join."
                    sess.close(); continue
                if event.key == pygame.K_j:
                    room = _p2p_text_input("JOIN GAME", "Enter your friend's 6-character room code", "", max_len=12, allow_paste=True)
                    if room is None: continue
                    room = "".join(ch for ch in room.upper() if ch.isalnum())
                    if len(room) != 6:
                        error = "Room codes must be 6 characters."
                        continue
                    sess = P2PSession(player_name, player_char, host=False, room=room)
                    deadline = time.time() + 45
                    while time.time() < deadline and not sess.connected and not sess.error:
                        clock.tick(FPS)
                        for ev in pygame.event.get():
                            if ev.type == pygame.QUIT:
                                sess.close(); pygame.quit(); sys.exit()
                            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                                sess.close(); sess = None; break
                        if sess is None: break
                        screen.fill(C_BG)
                        title = FNT_BIG.render("JOINING ROOM " + room, True, C_YELLOW)
                        screen.blit(title, (WIN_W//2-title.get_width()//2, 165))
                        sub = FNT_HUD.render(sess.status, True, C_WHITE)
                        screen.blit(sub, (WIN_W//2-sub.get_width()//2, 230))
                        hint = FNT_SMALL.render("Waiting for the host... ESC cancels.", True, (170,170,195))
                        screen.blit(hint, (WIN_W//2-hint.get_width()//2, 285))
                        present()
                    if sess is None: continue
                    if sess.connected: return sess
                    error = sess.error or "Timed out. Check the room code and try again."
                    sess.close(); continue

        screen.fill(C_BG)
        for r in range(ROWS):
            for c in range(COLS):
                s1, s2 = floor_shade(c, r)
                pygame.draw.rect(screen, s1 if (c+r)%2==0 else s2, (c*TILE,r*TILE,TILE,TILE))
        ov = pygame.Surface((WIN_W,WIN_H), pygame.SRCALPHA); ov.fill((0,0,0,205)); screen.blit(ov,(0,0))
        title = FNT_BIG.render("ONLINE P2P", True, C_YELLOW)
        screen.blit(title, (WIN_W//2-title.get_width()//2, 105))
        sub = FNT_HUD.render(f"Playing as {player_name}", True, C_WHITE)
        screen.blit(sub, (WIN_W//2-sub.get_width()//2, 160))
        lines = [
            ("[H] HOST GAME", "Generate a short room code and wait for your friend"),
            ("[J] JOIN GAME", "Enter your friend's 6-character room code"),
            ("[S] PLAY SOLO", "Continue without multiplayer"),
        ]
        y = 245
        for head, desc in lines:
            h = FNT_HUD.render(head, True, C_YELLOW if head[1] in "HJ" else C_WHITE)
            d = FNT_SMALL.render(desc, True, (145,145,170))
            screen.blit(h, (WIN_W//2-260,y)); screen.blit(d, (WIN_W//2-260,y+28)); y += 82
        info = FNT_SMALL.render("Room setup uses Metered; game traffic is sent directly over WebRTC P2P.", True, (135,175,205))
        screen.blit(info, (WIN_W//2-info.get_width()//2, 500))
        if error:
            err = FNT_SMALL.render(error, True, C_RED)
            screen.blit(err, (WIN_W//2-err.get_width()//2, WIN_H-48))
        present()

# ═════════════════════════════════════════════════════════════════════════════
#  MAIN GAME
# ═════════════════════════════════════════════════════════════════════════════
def run_game(player_name, player_char, online=None):
    global DEV_SKIP_HUNT
    start_time=time.time()
    caught=0; progress=0
    remote_players={}
    if online is not None:
        for pl in getattr(online, "initial_players", []):
            if pl.get("id") != online.client_id:
                remote_players[pl.get("id", "remote")] = {
                    "name": pl.get("name", "Player"), "character": pl.get("character", {}),
                    "x": float(pl.get("x", 1.0)), "y": float(pl.get("y", 1.0)),
                    "vx": float(pl.get("x", 1.0)), "vy": float(pl.get("y", 1.0)), "face": 1
                }
    net_stage_sent=""
    net_caught_sent=set()
    net_host=False
    if online is not None:
        net_host = bool(getattr(online, "is_host", False))
    particles=[]; popup_msg=""; popup_timer=0.0
    win=False; lose=False; loss_msg=""; tick=0; rpc_timer=0.0
    shake_x=0; shake_y=0; shake_timer=0
    pending_cutscene=None
    save_status_msg=""
    save_status_timer=0.0
    autosave_timer=0.0
    campaign_stage="family"
    stage_msg=""
    stage_msg_timer=0.0
    outside_timer=0.0
    hud_quit_rect = pygame.Rect(0, 0, 0, 0)
    hud_defeat_rect = pygame.Rect(0, 0, 0, 0)
    hud_save_rect = pygame.Rect(0, 0, 0, 0)
    shop_sell_rect = pygame.Rect(0, 0, 0, 0)
    shop_speed_rect = pygame.Rect(0, 0, 0, 0)
    shop_stamina_rect = pygame.Rect(0, 0, 0, 0)
    shop_attack_rect = pygame.Rect(0, 0, 0, 0)
    shop_hint_rect = pygame.Rect(0, 0, 0, 0)
    shop_continue_rect = pygame.Rect(0, 0, 0, 0)
    player_hp=PLAYER_HP_MAX
    lf1_hp=0
    lf1=None
    house_index=1
    boss_hit_cooldown=0.0
    player_hurt_cooldown=0.0
    lf1_path_recalc=0.0
    lf1_path=[]
    exit_cell=(13, 18)
    shop_cell=(23, 17)
    next_house_cell=(20, 14)
    upgrades=dict(SAVE_DATA.get("upgrades") or {})
    speed_level=int(upgrades.get("speed", 0))
    stamina_level=int(upgrades.get("stamina", 0))
    attack_level=int(upgrades.get("attack", 0))
    hint_level=int(upgrades.get("hint", 0))
    currency=int(SAVE_DATA.get("currency", 0))
    walk_speed=PLAYER_SPEED + speed_level * 0.012
    sprint_speed=SPRINT_SPEED + speed_level * 0.018
    stamina_cap=STAMINA_MAX + stamina_level * 20
    stamina_regen=STAMINA_REGEN + stamina_level * 0.06
    attack_power=1 + attack_level
    hint_bonus=hint_level

    # actual logical positions
    px,py=1.0,1.0
    # visual (lerped) positions
    vx,vy=1.0,1.0
    stamina=float(stamina_cap)
    move_dir_x=1

    is_female=(player_char["gender"]=="f")

    members=[]
    used=set()
    spawn_zones = random.sample(SPAWN_ZONES, k=len(FAMILY))
    for fam, zone in zip(FAMILY, spawn_zones):
        cell = rand_floor_in_zone(zone, used)
        used.add(cell)
        ang=random.uniform(0,2*math.pi)
        members.append({
            **fam,
            "x":float(cell[0]),"y":float(cell[1]),
            "vx2":math.cos(ang)*ROAM_SPEED,"vy2":math.sin(ang)*ROAM_SPEED,
            "vis_x":float(cell[0]),"vis_y":float(cell[1]),
            "move_timer":random.randint(80,200),
            "alert_anim":0,"fleeing":False,"caught":False,"sold":False,"stuck_timer":0,
            "sell_value":max(8, int(round(12 + (1.3 - fam.get("speed_mult", 1.0)) * 14))),
        })

    if DEV_SKIP_HUNT:
        for m in members:
            m["caught"] = True
            m["sold"] = False
        caught = TOTAL_MEMBERS
        progress = 100
        campaign_stage = "escape"
        stage_msg = "Cheat active: family hunt skipped."
        stage_msg_timer = 2.4
        DEV_SKIP_HUNT = False

    update_rpc(player_name,caught,progress,start_time)

    def save_current_run(source="manual"):
        nonlocal save_status_msg, save_status_timer
        SAVE_DATA["player_name"] = player_name
        SAVE_DATA["last_character"] = player_char.get("label")
        SAVE_DATA["runs_played"] = int(SAVE_DATA.get("runs_played", 0))
        SAVE_DATA["best_caught"] = max(int(SAVE_DATA.get("best_caught", 0)), caught)
        SAVE_DATA["best_progress"] = max(int(SAVE_DATA.get("best_progress", 0)), progress)
        SAVE_DATA["currency"] = int(currency)
        SAVE_DATA["upgrades"] = upgrades
        SAVE_DATA["current_run"] = {
            "player_name": player_name,
            "character": player_char.get("label"),
            "caught": caught,
            "progress": progress,
            "stage": campaign_stage,
            "win": win,
            "lose": lose,
            "player_hp": player_hp,
            "boss_hp": lf1_hp,
            "currency": currency,
            "stamina": round(stamina, 2),
            "timestamp": time.time(),
            "source": source,
            "upgrades": upgrades,
        }
        SAVE_DATA["install_signature"] = current_install_signature()
        if write_save_data(SAVE_DATA):
            save_status_msg = "Saved."
            save_status_timer = 1.6
            return True
        save_status_msg = "Save failed."
        save_status_timer = 1.6
        return False

    def build_fog(pgx,pgy):
        fog_surf.fill((0,0,0,255))
        cx2=int(pgx*TILE+TILE//2); cy2=int(pgy*TILE+TILE//2)
        r=int(3.6*TILE); fade_start=0.60
        for dy in range(-r,r+1):
            dx_max=int(math.sqrt(max(0,r*r-dy*dy)))
            for dx in range(-dx_max,dx_max+1):
                dist=math.sqrt(dx*dx+dy*dy)/r
                alpha=0 if dist<=fade_start else int(((dist-fade_start)/(1-fade_start))**1.3*255)
                sx,sy=cx2+dx,cy2+dy
                if 0<=sx<WIN_W and 0<=sy<WIN_H-64:
                    fog_surf.set_at((sx,sy),(0,0,0,alpha))

    def draw_final_hint():
        remaining = [m for m in members if not m["caught"]]
        if len(remaining) > 2 + hint_bonus:
            return
        if not remaining:
            return
        target = min(remaining, key=lambda m: math.hypot(m["x"]-px, m["y"]-py))
        ang = math.atan2(target["y"] - py, target["x"] - px)
        cx = WIN_W // 2
        cy = 58
        vec_x = math.cos(ang)
        vec_y = math.sin(ang)
        tip = (cx + int(vec_x * 20), cy + int(vec_y * 20))
        left = (cx + int(math.cos(ang + 2.6) * 12), cy + int(math.sin(ang + 2.6) * 12))
        right = (cx + int(math.cos(ang - 2.6) * 12), cy + int(math.sin(ang - 2.6) * 12))
        pulse = 160 + int(60 * (0.5 + 0.5 * math.sin(tick * 0.2)))
        hint_surf = pygame.Surface((WIN_W, 82), pygame.SRCALPHA)
        pygame.draw.polygon(hint_surf, (255, 220, 80, pulse), [tip, left, right])
        txt = FNT_SMALL.render("You hear movement nearby...", True, (220, 210, 170))
        hint_surf.blit(txt, (cx - txt.get_width() // 2, 22))
        screen.blit(hint_surf, (0, 0))

    def draw_stage_banner():
        if lose:
            return
        if campaign_stage == "family":
            title, subtitle = "TRAP THE FAMILY", "Find everyone in the house"
        elif campaign_stage == "escape":
            title, subtitle = "ESCAPE THE HOUSE", "Press E at the front door"
        elif campaign_stage == "outside":
            title, subtitle = "YOU'RE OUTSIDE", "Keep running"
        elif campaign_stage == "boss":
            title, subtitle = "LF1 IS COMING", "Use SPACE to strike when close"
        elif campaign_stage == "postboss":
            title, subtitle = "FIND THE SHOP", "Follow the arrows to the shop"
        elif campaign_stage == "travel":
            title, subtitle = "GO TO THE NEXT HOUSE", "Follow the arrows to the next marker"
        elif campaign_stage == "shop":
            title, subtitle = "BUY / SELL", "Sell trapped family, then buy upgrades"
        else:
            return

        pulse = 170 + int(50 * (0.5 + 0.5 * math.sin(tick * 0.12)))
        box_w = min(WIN_W - 120, 720)
        box_h = 54
        box = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        box.fill((12, 10, 18, 170))
        pygame.draw.rect(box, (255, 220, 120, pulse), (0, 0, box_w, box_h), 2, border_radius=12)
        title_s = FNT_TITLE.render(title, True, (255, 230, 140))
        sub_s = FNT_SMALL.render(subtitle, True, (210, 210, 230))
        box.blit(title_s, (box_w // 2 - title_s.get_width() // 2, 6))
        box.blit(sub_s, (box_w // 2 - sub_s.get_width() // 2, 30))
        screen.blit(box, (WIN_W // 2 - box_w // 2, 66))

    def draw_exit_door(ox, oy):
        ex_c, ex_r = exit_cell
        x = ex_c * TILE + ox
        y = ex_r * TILE + oy + 64
        glow = pygame.Surface((TILE + 24, TILE + 24), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (255, 220, 90, 80), (0, 0, TILE + 24, TILE + 24))
        screen.blit(glow, (x - 12, y - 12))
        pygame.draw.rect(screen, (88, 46, 28), (x + 10, y + 6, TILE - 20, TILE - 8), border_radius=5)
        pygame.draw.rect(screen, (190, 150, 70), (x + 14, y + 10, TILE - 28, TILE - 16), 2, border_radius=4)
        pygame.draw.circle(screen, (235, 200, 100), (x + TILE - 18, y + TILE // 2), 3)

    def draw_shopfront(ox, oy):
        sc, sr = shop_cell
        x = sc * TILE + ox
        y = sr * TILE + oy + 64
        glow = pygame.Surface((TILE + 30, TILE + 30), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (180, 220, 255, 55), (0, 0, TILE + 30, TILE + 30))
        screen.blit(glow, (x - 15, y - 15))
        pygame.draw.rect(screen, (34, 42, 58), (x + 4, y + 4, TILE - 8, TILE - 8), border_radius=6)
        pygame.draw.rect(screen, (80, 120, 170), (x + 8, y + 8, TILE - 16, 12), border_radius=4)
        pygame.draw.rect(screen, (190, 220, 255), (x + 10, y + 12, TILE - 20, 8), border_radius=3)
        pygame.draw.rect(screen, (74, 52, 30), (x + 14, y + 20, TILE - 28, TILE - 24), border_radius=4)
        pygame.draw.rect(screen, (220, 210, 160), (x + 18, y + 24, TILE - 36, TILE - 32), 2, border_radius=4)
        sign = FNT_SMALL.render("BUY / SELL", True, (255, 235, 160))
        screen.blit(sign, (x + TILE // 2 - sign.get_width() // 2, y - 14))

    def draw_next_house_marker(ox, oy):
        nc, nr = next_house_cell
        x = nc * TILE + ox
        y = nr * TILE + oy + 64
        glow = pygame.Surface((TILE + 38, TILE + 38), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (255, 220, 120, 70), (0, 0, TILE + 38, TILE + 38))
        screen.blit(glow, (x - 19, y - 19))
        pygame.draw.rect(screen, (72, 58, 46), (x + 8, y + 10, TILE - 16, TILE - 12), border_radius=6)
        pygame.draw.rect(screen, (205, 180, 110), (x + 12, y + 14, TILE - 24, TILE - 20), 2, border_radius=5)
        door = pygame.draw.rect(screen, (120, 86, 54), (x + 18, y + 20, TILE - 36, TILE - 24), border_radius=4)
        pygame.draw.circle(screen, (240, 215, 120), (door.right - 4, door.centery), 3)
        label = FNT_SMALL.render("NEXT HOUSE", True, (255, 230, 140))
        screen.blit(label, (x + TILE // 2 - label.get_width() // 2, y - 16))

    def find_grid_path(start, goal):
        if start == goal:
            return [start]
        from collections import deque
        q = deque([start])
        prev = {start: None}
        while q:
            c, r = q.popleft()
            if (c, r) == goal:
                break
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = c + dc, r + dr
                if not (0 <= nc < COLS and 0 <= nr < ROWS):
                    continue
                if LEVEL[nr][nc] == 1:
                    continue
                nxt = (nc, nr)
                if nxt in prev:
                    continue
                prev[nxt] = (c, r)
                q.append(nxt)
        if goal not in prev:
            return []
        path = []
        cur = goal
        while cur is not None:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        return path

    def draw_objective_path(ox, oy):
        if campaign_stage == "escape":
            target = exit_cell
            color = (255, 220, 120, 80)
        elif campaign_stage == "postboss":
            target = shop_cell
            color = (180, 220, 255, 70)
        elif campaign_stage == "travel":
            target = next_house_cell
            color = (255, 220, 120, 75)
        else:
            return
        start = (int(px), int(py))
        path = find_grid_path(start, target)
        if len(path) < 2:
            return
        surf = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        for i in range(1, len(path)):
            c1, r1 = path[i - 1]
            c2, r2 = path[i]
            x1 = c1 * TILE + TILE // 2 + ox
            y1 = r1 * TILE + TILE // 2 + oy + 64
            x2 = c2 * TILE + TILE // 2 + ox
            y2 = r2 * TILE + TILE // 2 + oy + 64
            pygame.draw.line(surf, color, (x1, y1), (x2, y2), 3)
            if i % 2 == 1:
                ang = math.atan2(y2 - y1, x2 - x1)
                tip = (x2, y2)
                left = (x2 - math.cos(ang - 0.45) * 8, y2 - math.sin(ang - 0.45) * 8)
                right = (x2 - math.cos(ang + 0.45) * 8, y2 - math.sin(ang + 0.45) * 8)
                pygame.draw.polygon(surf, color, [tip, left, right])
        screen.blit(surf, (0, 0))

    def spawn_lf1():
        nonlocal lf1, lf1_hp, stage_msg, stage_msg_timer, boss_hit_cooldown, player_hurt_cooldown
        if campaign_stage in ("outside", "boss", "postboss", "shop"):
            spawn_c = max(2, min(COLS - 3, int(px)))
            spawn_r = 3
            if abs(spawn_c - int(px)) < 3:
                spawn_c = max(2, min(COLS - 3, spawn_c + 6))
        else:
            spawn_c, spawn_r = rand_floor_far(int(px), int(py), min_dist=9)
        lf1 = {
            "x": float(spawn_c),
            "y": float(spawn_r),
            "vis_x": float(spawn_c),
            "vis_y": float(spawn_r),
            "vx2": 0.0,
            "vy2": 0.0,
            "walk": 0.0,
        }
        lf1_hp = 8 + attack_level * 2
        boss_hit_cooldown = 0.0
        player_hurt_cooldown = 0.0
        stage_msg = "LF1 spotted you!"
        stage_msg_timer = 2.2

    def start_new_house(reason="next_house"):
        nonlocal members, caught, progress, particles, popup_msg, popup_timer
        nonlocal win, lose, loss_msg, shake_x, shake_y, shake_timer, pending_cutscene
        nonlocal campaign_stage, stage_msg, stage_msg_timer, outside_timer, lf1, lf1_hp
        nonlocal boss_hit_cooldown, player_hurt_cooldown, lf1_path_recalc, lf1_path
        nonlocal px, py, vx, vy, stamina, move_dir_x, player_hp, house_index

        house_index += 1
        caught = 0
        progress = 0
        player_hp = PLAYER_HP_MAX
        lf1 = None
        lf1_hp = 0
        boss_hit_cooldown = 0.0
        player_hurt_cooldown = 0.0
        lf1_path_recalc = 0.0
        lf1_path = []
        outside_timer = 0.0
        win = False
        lose = False
        loss_msg = ""
        pending_cutscene = None
        particles.clear()
        popup_msg = ""
        popup_timer = 0.0
        shake_x = 0
        shake_y = 0
        shake_timer = 0
        px, py = 1.0, 1.0
        vx, vy = 1.0, 1.0
        stamina = float(stamina_cap)
        move_dir_x = 1

        new_members = []
        used_cells = set()
        spawn_zones = random.sample(SPAWN_ZONES, k=len(FAMILY))
        for fam, zone in zip(FAMILY, spawn_zones):
            cell = rand_floor_in_zone(zone, used_cells)
            used_cells.add(cell)
            ang = random.uniform(0, 2 * math.pi)
            new_members.append({
                **fam,
                "x": float(cell[0]), "y": float(cell[1]),
                "vx2": math.cos(ang) * ROAM_SPEED, "vy2": math.sin(ang) * ROAM_SPEED,
                "vis_x": float(cell[0]), "vis_y": float(cell[1]),
                "move_timer": random.randint(80, 200),
                "alert_anim": 0, "fleeing": False, "caught": False, "sold": False, "stuck_timer": 0,
                "sell_value": max(8, int(round(12 + (1.3 - fam.get("speed_mult", 1.0)) * 14))),
            })
        members = new_members

        campaign_stage = "family"
        stage_msg = f"House {house_index}: trap them again."
        stage_msg_timer = 2.5
        save_current_run(reason)
        update_rpc(player_name, caught, progress, start_time)

    def buy_upgrade(key, label, cost):
        nonlocal currency, save_status_msg, save_status_timer
        if currency < cost:
            save_status_msg = "Not enough coins."
            save_status_timer = 1.5
            return False
        currency -= cost
        upgrades[key] = int(upgrades.get(key, 0)) + 1
        SAVE_DATA["currency"] = currency
        SAVE_DATA["upgrades"] = upgrades
        save_current_run(f"buy_{key}")
        save_status_msg = f"Bought {label}."
        save_status_timer = 1.5
        return True

    def sell_caught_family():
        nonlocal currency, save_status_msg, save_status_timer
        sold_members = []
        total_value = 0
        for m in members:
            if m["caught"] and not m.get("sold"):
                m["sold"] = True
                total_value += int(m.get("sell_value", PER_CATCH))
                sold_members.append(m["name"])
        if not sold_members:
            save_status_msg = "Nothing left to sell."
            save_status_timer = 1.5
            return False
        currency += total_value
        SAVE_DATA["currency"] = currency
        save_current_run("sell_family")
        save_status_msg = f"Sold {len(sold_members)} family for {total_value} coins."
        save_status_timer = 2.0
        return True

    def shop_cost(key):
        lvl = int(upgrades.get(key, 0))
        base, step = {
            "speed": (18, 10),
            "stamina": (18, 10),
            "attack": (24, 14),
            "hint": (12, 8),
        }[key]
        return base + lvl * step

    def wall_at(gx,gy):
        c,r=int(gx),int(gy)
        if campaign_stage in ("outside", "boss", "postboss", "shop", "travel"):
            return c<0 or c>=COLS or r<0 or r>=ROWS
        if c<0 or c>=COLS or r<0 or r>=ROWS: return True
        return LEVEL[r][c]==1

    def can_move(nx,ny,margin=0.27):
        for ox,oy in [(margin,margin),(1-margin,margin),(margin,1-margin),(1-margin,1-margin)]:
            if wall_at(nx+ox,ny+oy): return False
        return True

    def spawn_particles(gx,gy,col,n=26):
        base_col = safe_rgb(col, C_YELLOW)
        for _ in range(n):
            ang2=random.uniform(0,2*math.pi); spd=random.uniform(0.5,3.5)
            particles.append({"x":gx*TILE+TILE//2,"y":gy*TILE+TILE//2,
                "vx":math.cos(ang2)*spd,"vy":math.sin(ang2)*spd-2.0,
                "life":random.randint(25,60),"col":base_col,"r":random.randint(2,5)})

    def draw_map(ox,oy):
        if campaign_stage in ("outside", "boss", "postboss", "shop", "travel"):
            for r in range(ROWS):
                for c in range(COLS):
                    x,y=c*TILE+ox,r*TILE+oy+64
                    grass = (34, 52, 36) if (c+r)%2==0 else (28, 46, 32)
                    pygame.draw.rect(screen, grass, (x,y,TILE,TILE))
                    pygame.draw.rect(screen,(0,0,0,18),(x,y,TILE,1))
                    pygame.draw.rect(screen,(0,0,0,18),(x,y,1,TILE))

            # house facade / driveway
            pygame.draw.rect(screen, (64, 54, 46), (4*TILE+ox, 2*TILE+oy+64, 18*TILE, 8*TILE), border_radius=18)
            pygame.draw.rect(screen, (92, 78, 64), (6*TILE+ox, 4*TILE+oy+64, 14*TILE, 5*TILE), border_radius=12)
            pygame.draw.rect(screen, (42, 38, 44), (11*TILE+ox, 7*TILE+oy+64, 4*TILE, 3*TILE), border_radius=8)
            pygame.draw.rect(screen, (170, 140, 82), (12*TILE+ox+10, 7*TILE+oy+64+8, TILE-20, TILE+18), border_radius=5)
            pygame.draw.rect(screen, (240, 220, 160), (12*TILE+ox+16, 7*TILE+oy+64+14, TILE-32, TILE+6), 2, border_radius=4)
            pygame.draw.rect(screen, (130, 110, 72), (12*TILE+ox+18, 8*TILE+oy+64+18, TILE-36, 10), border_radius=3)
            pygame.draw.circle(screen, (235, 200, 100), (13*TILE+ox+TILE//2+6, 8*TILE+oy+64+TILE//2+6), 3)
            pygame.draw.rect(screen, (86, 84, 104), (6*TILE+ox+10, 3*TILE+oy+64+10, 3*TILE, 2*TILE-18), border_radius=8)
            pygame.draw.rect(screen, (86, 84, 104), (16*TILE+ox+6, 3*TILE+oy+64+10, 3*TILE, 2*TILE-18), border_radius=8)

            # yard path to the shop area
            for rr in range(12, 18):
                for cc in range(10, 16):
                    x,y=cc*TILE+ox,rr*TILE+oy+64
                    pygame.draw.rect(screen, (88, 84, 70), (x,y,TILE,TILE))
                    pygame.draw.rect(screen,(0,0,0,16),(x,y,TILE,1))
            draw_shopfront(ox, oy)
            if campaign_stage == "travel":
                draw_next_house_marker(ox, oy)
            return

        for r in range(ROWS):
            for c in range(COLS):
                x,y=c*TILE+ox,r*TILE+oy+64
                if LEVEL[r][c]==1:
                    pygame.draw.rect(screen,C_WALL_S,(x+2,y+2,TILE,TILE))
                    pygame.draw.rect(screen,C_WALL,(x,y,TILE,TILE))
                    pygame.draw.rect(screen,C_WALL_T,(x,y,TILE,5))
                    pygame.draw.rect(screen,C_WALL_T,(x,y,5,TILE))
                else:
                    shade,shade2=floor_shade(c,r)
                    col=shade if (c+r)%2==0 else shade2
                    pygame.draw.rect(screen,col,(x,y,TILE,TILE))
                    pygame.draw.rect(screen,(0,0,0,30),(x,y,TILE,1))
                    pygame.draw.rect(screen,(0,0,0,30),(x,y,1,TILE))

        # room dressing so the house reads as a lived-in space
        # kitchen
        pygame.draw.rect(screen, (76, 58, 34), (16*TILE+ox+4, 1*TILE+oy+64+8, 6*TILE-8, 16), border_radius=3)
        pygame.draw.rect(screen, (98, 84, 60), (17*TILE+ox+4, 2*TILE+oy+64+2, 5*TILE-8, 12), border_radius=3)
        pygame.draw.rect(screen, (160, 168, 176), (22*TILE+ox+8, 1*TILE+oy+64+6, TILE-16, 2*TILE-12), border_radius=4)
        pygame.draw.rect(screen, (210, 210, 220), (22*TILE+ox+12, 1*TILE+oy+64+10, TILE-24, 12), border_radius=3)
        pygame.draw.rect(screen, (60, 60, 70), (22*TILE+ox+17, 1*TILE+oy+64+25, 14, 18), border_radius=2)

        # living room
        pygame.draw.rect(screen, (62, 74, 88), (10*TILE+ox+10, 5*TILE+oy+64+10, 4*TILE-20, 2*TILE-20), border_radius=10)
        pygame.draw.rect(screen, (86, 96, 108), (11*TILE+ox+6, 6*TILE+oy+64+6, 3*TILE-12, TILE-18), border_radius=8)
        pygame.draw.rect(screen, (92, 72, 48), (12*TILE+ox+14, 6*TILE+oy+64+10, TILE-28, 16), border_radius=4)
        pygame.draw.rect(screen, (138, 118, 84), (12*TILE+ox+2, 4*TILE+oy+64+12, 3*TILE-4, 14), border_radius=3)
        pygame.draw.rect(screen, (112, 92, 68), (12*TILE+ox+10, 4*TILE+oy+64+8, TILE-20, 10), border_radius=3)

        # bedroom / office
        pygame.draw.rect(screen, (132, 96, 74), (2*TILE+ox+6, 11*TILE+oy+64+8, 4*TILE-12, 2*TILE-16), border_radius=8)
        pygame.draw.rect(screen, (220, 212, 206), (2*TILE+ox+12, 11*TILE+oy+64+12, 3*TILE-24, 12), border_radius=3)
        pygame.draw.rect(screen, (180, 170, 160), (5*TILE+ox+10, 13*TILE+oy+64+8, TILE+4, TILE-10), border_radius=4)
        pygame.draw.rect(screen, (96, 72, 52), (5*TILE+ox+20, 13*TILE+oy+64+16, 18, 18), border_radius=2)
        pygame.draw.rect(screen, (72, 78, 92), (6*TILE+ox+8, 14*TILE+oy+64+14, 18, 18), border_radius=3)

        # dining / hall accents
        pygame.draw.ellipse(screen, (96, 82, 60), (10*TILE+ox+16, 10*TILE+oy+64+10, 3*TILE-32, 2*TILE-20))
        pygame.draw.rect(screen, (126, 110, 84), (13*TILE+ox+12, 11*TILE+oy+64+14, TILE-24, TILE-28), border_radius=5)
        pygame.draw.rect(screen, (70, 64, 82), (14*TILE+ox+8, 12*TILE+oy+64+4, TILE-16, 12), border_radius=3)

        if campaign_stage in ("escape", "boss"):
            draw_exit_door(ox, oy)
        if campaign_stage in ("postboss", "shop"):
            draw_shopfront(ox, oy)

    def draw_hud(stam):
        nonlocal hud_quit_rect, hud_defeat_rect, hud_save_rect
        pygame.draw.rect(screen,C_HUD_BG,(0,0,WIN_W,64))
        pygame.draw.line(screen,C_WALL_T,(0,64),(WIN_W,64),2)
        tt=FNT_TITLE.render("Trap LEGO FAN 1's Family",True,C_YELLOW)
        screen.blit(tt,(10,8))
        pn=FNT_SMALL.render(f"Trapper: {player_name}",True,(160,200,255))
        screen.blit(pn,(10,34))
        bx,by,bw,bh=WIN_W//2-140,6,280,18
        pygame.draw.rect(screen,C_BAR_BG,(bx,by,bw,bh),border_radius=9)
        fw=int(bw*progress/100)
        bc=C_BAR_DONE if progress>=100 else C_BAR_FG
        if fw>0: pygame.draw.rect(screen,bc,(bx,by,fw,bh),border_radius=9)
        pygame.draw.rect(screen,C_WHITE,(bx,by,bw,bh),1,border_radius=9)
        pt=FNT_HUD.render(f"Progress: {progress}%",True,C_WHITE)
        screen.blit(pt,(bx+bw//2-pt.get_width()//2,by+1))
        sx2,sy2,sw,sh2=WIN_W//2-140,30,280,10
        pygame.draw.rect(screen,C_BAR_BG,(sx2,sy2,sw,sh2),border_radius=5)
        sf=int(sw*stam/STAMINA_MAX)
        sc=C_STAM_LO if stam<STAMINA_MAX*0.3 else C_STAM_HI
        if sf>0: pygame.draw.rect(screen,sc,(sx2,sy2,sf,sh2),border_radius=5)
        pygame.draw.rect(screen,(100,100,130),(sx2,sy2,sw,sh2),1,border_radius=5)
        sl=FNT_SMALL.render("SPRINT",True,(100,100,130))
        screen.blit(sl,(sx2+sw+6,sy2-1))
        hp_bar_x, hp_bar_y, hp_bar_w, hp_bar_h = 12, 48, 120, 8
        pygame.draw.rect(screen, C_BAR_BG, (hp_bar_x, hp_bar_y, hp_bar_w, hp_bar_h), border_radius=4)
        hp_fill = int(hp_bar_w * max(0, player_hp) / PLAYER_HP_MAX)
        if hp_fill > 0:
            pygame.draw.rect(screen, (255, 110, 110), (hp_bar_x, hp_bar_y, hp_fill, hp_bar_h), border_radius=4)
        pygame.draw.rect(screen, C_WHITE, (hp_bar_x, hp_bar_y, hp_bar_w, hp_bar_h), 1, border_radius=4)
        hp_lbl = FNT_SMALL.render(f"HP {player_hp}/{PLAYER_HP_MAX}", True, (255, 185, 185))
        screen.blit(hp_lbl, (hp_bar_x + hp_bar_w + 6, hp_bar_y - 6))
        ct=FNT_HUD.render(f"Caught: {caught}/{TOTAL_MEMBERS}",True,C_WHITE)
        screen.blit(ct,(WIN_W-ct.get_width()-12,8))
        money=FNT_SMALL.render(f"Coins: {currency}",True,(240,210,120))
        screen.blit(money,(WIN_W-money.get_width()-12,30))
        if campaign_stage == "family":
            tip_text = "WASD/Arrows move  SHIFT sprint  SAVE/DEFEAT/QUIT buttons on top"
        elif campaign_stage == "escape":
            tip_text = "WASD/Arrows move  SHIFT sprint  E open the door"
        elif campaign_stage == "outside" or campaign_stage == "boss":
            tip_text = "WASD/Arrows move  SHIFT sprint  SPACE attack LF1"
        elif campaign_stage == "postboss":
            tip_text = "WASD/Arrows move  SHIFT sprint  E enter the shop"
        elif campaign_stage == "travel":
            tip_text = "WASD/Arrows move  SHIFT sprint  E start the next house"
        else:
            tip_text = "WASD/Arrows move  SHIFT sprint"
        ht=FNT_SMALL.render(tip_text,True,(90,90,120))
        screen.blit(ht,(WIN_W-ht.get_width()-12,48))
        hud_save_rect = pygame.Rect(WIN_W-214, 34, 60, 20)
        hud_defeat_rect = pygame.Rect(WIN_W-148, 34, 60, 20)
        hud_quit_rect = pygame.Rect(WIN_W-82, 34, 60, 20)
        pygame.draw.rect(screen,(60,88,64),hud_save_rect,border_radius=5)
        pygame.draw.rect(screen,(110,150,118),hud_save_rect,1,border_radius=5)
        pygame.draw.rect(screen,(88,52,52),hud_defeat_rect,border_radius=5)
        pygame.draw.rect(screen,(150,80,80),hud_defeat_rect,1,border_radius=5)
        pygame.draw.rect(screen,(54,60,82),hud_quit_rect,border_radius=5)
        pygame.draw.rect(screen,(120,130,165),hud_quit_rect,1,border_radius=5)
        s_txt = FNT_SMALL.render("SAVE",True,C_WHITE)
        d_txt = FNT_SMALL.render("DEFEAT",True,C_WHITE)
        q_txt = FNT_SMALL.render("QUIT",True,C_WHITE)
        screen.blit(s_txt,(hud_save_rect.centerx-s_txt.get_width()//2,hud_save_rect.centery-s_txt.get_height()//2))
        screen.blit(d_txt,(hud_defeat_rect.centerx-d_txt.get_width()//2,hud_defeat_rect.centery-d_txt.get_height()//2))
        screen.blit(q_txt,(hud_quit_rect.centerx-q_txt.get_width()//2,hud_quit_rect.centery-q_txt.get_height()//2))
        if campaign_stage == "boss" and lf1_hp > 0:
            bx2, by2, bw2, bh2 = WIN_W//2-110, 50, 220, 8
            pygame.draw.rect(screen, C_BAR_BG, (bx2, by2, bw2, bh2), border_radius=4)
            fw2 = int(bw2 * lf1_hp / max(1, 8 + attack_level * 2))
            pygame.draw.rect(screen, (255, 110, 110), (bx2, by2, fw2, bh2), border_radius=4)
            pygame.draw.rect(screen, C_WHITE, (bx2, by2, bw2, bh2), 1, border_radius=4)
            boss_txt = FNT_SMALL.render("LF1", True, (255, 150, 150))
            screen.blit(boss_txt, (bx2 + bw2//2 - boss_txt.get_width()//2, by2 - 12))
        if save_status_timer > 0 and save_status_msg:
            st=FNT_SMALL.render(save_status_msg,True,(170,220,170))
            screen.blit(st,(WIN_W-st.get_width()-12,56))
        if stage_msg_timer > 0 and stage_msg:
            msg=FNT_MED.render(stage_msg,True,(255,230,160))
            screen.blit(msg,(WIN_W//2-msg.get_width()//2,64))

    def draw_popup(msg,alpha_f):
        txt=FNT_POP.render(msg,True,C_YELLOW)
        w,h=txt.get_width()+44,txt.get_height()+22
        x,y=WIN_W//2-w//2,WIN_H//2-h//2+40
        box=pygame.Surface((w,h),pygame.SRCALPHA); a=int(215*alpha_f)
        box.fill((18,18,36,a))
        pygame.draw.rect(box,(*C_YELLOW,a),(0,0,w,h),2,border_radius=10)
        screen.blit(box,(x,y))
        ts=pygame.Surface(txt.get_size(),pygame.SRCALPHA); ts.blit(txt,(0,0))
        ts.set_alpha(int(255*alpha_f)); screen.blit(ts,(x+22,y+11))

    def draw_shop():
        nonlocal shop_sell_rect, shop_speed_rect, shop_stamina_rect, shop_attack_rect, shop_hint_rect, shop_continue_rect
        ov=pygame.Surface((WIN_W,WIN_H),pygame.SRCALPHA); ov.fill((0,0,0,185))
        screen.blit(ov,(0,0))
        b=int(math.sin(tick*0.08)*8)
        title=FNT_BIG.render("BUY / SELL",True,C_YELLOW)
        pending_value = sum(int(m.get("sell_value", PER_CATCH)) for m in members if m["caught"] and not m.get("sold"))
        sub=FNT_HUD.render("Sell the trapped family, then buy upgrades.",True,C_BAR_FG)
        coins=FNT_HUD.render(f"Coins: {currency}",True,(240,210,120))
        screen.blit(title,(WIN_W//2-title.get_width()//2,WIN_H//2-120+b))
        screen.blit(sub,(WIN_W//2-sub.get_width()//2,WIN_H//2-78+b))
        screen.blit(coins,(WIN_W//2-coins.get_width()//2,WIN_H//2-46+b))

        box_w = 360
        box_h = 34
        base_x = WIN_W//2 - box_w//2
        start_y = WIN_H//2 + 20
        gap = 8
        shop_sell_rect = pygame.Rect(base_x, WIN_H//2 - 20, box_w, 34)
        sell_fill = (78, 62, 42) if pending_value > 0 else (58, 52, 46)
        sell_edge = (220, 180, 100) if pending_value > 0 else (140, 130, 120)
        pygame.draw.rect(screen, sell_fill, shop_sell_rect, border_radius=8)
        pygame.draw.rect(screen, sell_edge, shop_sell_rect, 1, border_radius=8)
        sell_txt=FNT_SMALL.render(f"Sell trapped family  +{pending_value} coins",True,C_WHITE)
        screen.blit(sell_txt,(shop_sell_rect.centerx-sell_txt.get_width()//2,shop_sell_rect.centery-sell_txt.get_height()//2))
        shop_rows = [
            ("speed", "Speed", "Faster walking/sprinting"),
            ("stamina", "Stamina", "Bigger stamina bar"),
            ("attack", "Attack", "More damage vs LF1"),
            ("hint", "Hint", "Earlier hint arrows"),
        ]
        for idx, (key, label, desc) in enumerate(shop_rows):
            rect = pygame.Rect(base_x, start_y + idx * (box_h + gap), box_w, box_h)
            if key == "speed":
                shop_speed_rect = rect
            elif key == "stamina":
                shop_stamina_rect = rect
            elif key == "attack":
                shop_attack_rect = rect
            elif key == "hint":
                shop_hint_rect = rect
            level = int(upgrades.get(key, 0))
            cost = shop_cost(key)
            fill = (48, 62, 78) if currency >= cost else (58, 46, 46)
            edge = (120, 170, 220) if currency >= cost else (170, 110, 110)
            pygame.draw.rect(screen, fill, rect, border_radius=8)
            pygame.draw.rect(screen, edge, rect, 1, border_radius=8)
            txt=FNT_SMALL.render(f"{idx+1}. {label} +1  -  {cost} coins",True,C_WHITE)
            sub_txt=FNT_SMALL.render(f"Lv {level}  |  {desc}",True,(190,200,220))
            screen.blit(txt,(rect.x+12,rect.y+3))
            screen.blit(sub_txt,(rect.x+12,rect.y+17))

        cont_y = start_y + 4 * (box_h + gap) + 8
        shop_continue_rect = pygame.Rect(base_x, cont_y, box_w, 40)
        pygame.draw.rect(screen,(62,84,62),shop_continue_rect,border_radius=8)
        pygame.draw.rect(screen,(140,190,140),shop_continue_rect,1,border_radius=8)
        c_txt=FNT_MED.render("E = leave shop",True,C_WHITE)
        screen.blit(c_txt,(shop_continue_rect.centerx-c_txt.get_width()//2,shop_continue_rect.centery-c_txt.get_height()//2))
        tip=FNT_SMALL.render("Sell, then click a row or press 1-4 to buy.",True,(170,170,200))
        screen.blit(tip,(WIN_W//2-tip.get_width()//2,shop_continue_rect.bottom+12))

    def draw_win():
        ov=pygame.Surface((WIN_W,WIN_H),pygame.SRCALPHA); ov.fill((0,0,0,175))
        screen.blit(ov,(0,0))
        b=int(math.sin(tick*0.08)*8)
        m1=FNT_BIG.render("FAMILY FULLY TRAPPED!",True,C_YELLOW)
        m2=FNT_HUD.render(f"{player_name} caught them all — 100%!",True,C_BAR_FG)
        m3=FNT_SMALL.render("R = restart     ESC = quit",True,(170,170,200))
        screen.blit(m1,(WIN_W//2-m1.get_width()//2,WIN_H//2-70+b))
        screen.blit(m2,(WIN_W//2-m2.get_width()//2,WIN_H//2+b))
        screen.blit(m3,(WIN_W//2-m3.get_width()//2,WIN_H//2+44+b))

    def draw_lose():
        ov=pygame.Surface((WIN_W,WIN_H),pygame.SRCALPHA); ov.fill((0,0,0,185))
        screen.blit(ov,(0,0))
        b=int(math.sin(tick*0.08)*5)
        m1=FNT_BIG.render("DEFEATED",True,(255,120,120))
        m2=FNT_HUD.render(loss_msg or "The trap has failed.",True,C_WHITE)
        m3=FNT_SMALL.render("R = restart     ESC = quit",True,(170,170,200))
        screen.blit(m1,(WIN_W//2-m1.get_width()//2,WIN_H//2-70+b))
        screen.blit(m2,(WIN_W//2-m2.get_width()//2,WIN_H//2+b))
        screen.blit(m3,(WIN_W//2-m3.get_width()//2,WIN_H//2+44+b))

    # ── Main loop ────────────────────────────────────────────────────────────
    while True:
        dt=clock.tick(FPS)/1000.0
        tick+=1; rpc_timer+=dt

        # ── online multiplayer sync ──
        if online is not None:
            for netmsg in online.poll():
                typ = netmsg.get("type")
                if typ == "player_joined":
                    remote_players[netmsg["id"]] = {"name":netmsg.get("name","Player"), "character":netmsg.get("character",{}), "x":1.0, "y":1.0, "vx":1.0, "vy":1.0, "face":1}
                elif typ == "player_left":
                    remote_players.pop(netmsg.get("id"), None)
                elif typ == "state":
                    rid = netmsg.get("id")
                    if rid and rid != getattr(online, "client_id", ""):
                        rp=remote_players.setdefault(rid,{"name":"Player","character":{},"x":1.0,"y":1.0,"vx":1.0,"vy":1.0,"face":1})
                        rp["x"]=float(netmsg.get("x",rp["x"])); rp["y"]=float(netmsg.get("y",rp["y"]))
                        rp["vx"]=rp["x"]; rp["vy"]=rp["y"]; rp["face"]=int(netmsg.get("face",1))
                elif typ == "catch":
                    caught_ids = netmsg.get("caught",[]) or ([netmsg.get("member")] if netmsg.get("member") else [])
                    for mid in caught_ids:
                        for mm in members:
                            if mm.get("id") == mid: mm["caught"] = True
                    caught=sum(1 for mm in members if mm.get("caught"))
                    progress=min(100,int(round(caught*100/TOTAL_MEMBERS)))
                    if netmsg.get("stage"):
                        campaign_stage=netmsg["stage"]
                elif typ == "stage":
                    campaign_stage=str(netmsg.get("stage",campaign_stage))
                elif typ == "boss":
                    if lf1 is not None:
                        lf1_hp=int(netmsg.get("hp",lf1_hp))
                        lf1["x"]=float(netmsg.get("x",lf1.get("x",0))); lf1["y"]=float(netmsg.get("y",lf1.get("y",0)))
            if not online.connected and online.error:
                stage_msg = "Multiplayer disconnected — continuing locally."
                stage_msg_timer = 2.0
                online = None

        # ── trigger pending cutscene outside of draw loop ──
        if pending_cutscene is not None:
            m=pending_cutscene; pending_cutscene=None
            play_capture_cutscene(player_name, player_char, m)
            if progress>=100 and campaign_stage == "family":
                campaign_stage = "escape"
                stage_msg = "Run for the front door!"
                stage_msg_timer = 3.0

        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                save_current_run("exit")
                pygame.quit()
                if rpc_connected:
                    try: rpc.close()
                    except: pass
                sys.exit()
            if event.type==pygame.VIDEORESIZE:
                set_window_size(event.w, event.h)
            if event.type==pygame.KEYDOWN:
                if event.key==pygame.K_ESCAPE and campaign_stage == "shop":
                    campaign_stage = "travel"
                    save_current_run("leave_shop")
                    stage_msg = "Walk to the next house."
                    stage_msg_timer = 1.2
                    continue
                if event.key==pygame.K_ESCAPE:
                    save_current_run("exit")
                    pygame.quit()
                    if rpc_connected:
                        try: rpc.close()
                        except: pass
                    sys.exit()
                if event.key==pygame.K_e:
                    if campaign_stage=="escape" and math.hypot(px-exit_cell[0], py-exit_cell[1]) < 1.2:
                        campaign_stage = "outside"
                        px, py = exit_cell[0], 16.4
                        vx, vy = px, py
                        outside_timer = 0.0
                        save_current_run("escape_exit")
                        stage_msg = "You made it outside!"
                        stage_msg_timer = 2.0
                        continue
                    if campaign_stage=="postboss" and math.hypot(px-shop_cell[0], py-shop_cell[1]) < 1.1:
                        campaign_stage = "shop"
                        save_current_run("enter_shop")
                        stage_msg = "Welcome to the shop."
                        stage_msg_timer = 1.8
                    elif campaign_stage=="shop":
                        campaign_stage = "travel"
                        save_current_run("leave_shop")
                        stage_msg = "Walk to the next house."
                        stage_msg_timer = 1.2
                    elif campaign_stage=="travel" and math.hypot(px-next_house_cell[0], py-next_house_cell[1]) < 1.2:
                        start_new_house("next_house")
                        stage_msg = f"House {house_index} loaded."
                        stage_msg_timer = 1.2
                if event.key==pygame.K_SPACE and campaign_stage=="boss" and not lose and campaign_stage!="shop":
                    if lf1 is not None and lf1_hp > 0 and boss_hit_cooldown <= 0:
                        if math.hypot(px-lf1["x"], py-lf1["y"]) < 1.35:
                            lf1_hp = max(0, lf1_hp - attack_power)
                            boss_hit_cooldown = 0.45
                            stage_msg = f"Hit LF1 for {attack_power}!"
                            stage_msg_timer = 1.2
                            shake_x=random.randint(-3,3); shake_y=random.randint(-3,3); shake_timer=6
                            if lf1_hp <= 0:
                                campaign_stage = "postboss"
                                save_current_run("boss_win")
                                stage_msg = "LF1 is down. Walk to the shop."
                                stage_msg_timer = 3.0
                if event.key==pygame.K_r and lose:
                    return True
            if event.type==pygame.MOUSEBUTTONDOWN:
                game_pos = window_to_game_pos(event.pos)
                if game_pos is not None:
                    if hud_save_rect.collidepoint(game_pos):
                        save_current_run("manual")
                        popup_msg = "Game saved."
                        popup_timer = 1.5
                        continue
                    if hud_quit_rect.collidepoint(game_pos):
                        save_current_run("exit")
                        pygame.quit()
                        if rpc_connected:
                            try: rpc.close()
                            except: pass
                        sys.exit()
                    if hud_defeat_rect.collidepoint(game_pos) and campaign_stage != "shop":
                        lose = True
                        loss_msg = "You chose to give up."
                        save_current_run("defeat")
                    if campaign_stage == "shop":
                        if shop_sell_rect.collidepoint(game_pos):
                            sell_caught_family()
                            continue
                        if shop_speed_rect.collidepoint(game_pos):
                            buy_upgrade("speed", "Speed", shop_cost("speed"))
                        elif shop_stamina_rect.collidepoint(game_pos):
                            buy_upgrade("stamina", "Stamina", shop_cost("stamina"))
                        elif shop_attack_rect.collidepoint(game_pos):
                            buy_upgrade("attack", "Attack", shop_cost("attack"))
                        elif shop_hint_rect.collidepoint(game_pos):
                            buy_upgrade("hint", "Hint", shop_cost("hint"))
                        elif shop_continue_rect.collidepoint(game_pos):
                            campaign_stage = "postboss"
                            save_current_run("leave_shop")
                            stage_msg = "Back outside."
                            stage_msg_timer = 1.2

        spd_frac=0.0; leg_s=0.0; arm_s=0.0; bob=0
        if campaign_stage != "shop" and not lose:
            keys=pygame.key.get_pressed()
            dx,dy=0.0,0.0
            if keys[pygame.K_LEFT]  or keys[pygame.K_a]: dx-=1; move_dir_x=-1
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]: dx+=1; move_dir_x=1
            if keys[pygame.K_UP]    or keys[pygame.K_w]: dy-=1
            if keys[pygame.K_DOWN]  or keys[pygame.K_s]: dy+=1
            moving=dx!=0 or dy!=0
            sprinting=(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) and moving and stamina>0

            if sprinting:
                stamina=max(0,stamina-STAMINA_DRAIN); spd=sprint_speed
            else:
                stamina=min(stamina_cap,stamina+stamina_regen); spd=walk_speed
                if stamina<10: spd*=0.7

            if moving:
                length = math.hypot(dx, dy)
                if length:
                    dx /= length
                    dy /= length
            if moving:
                spd_frac=spd/max(0.001,sprint_speed)
                if can_move(px+dx*spd,py): px+=dx*spd
                if can_move(px,py+dy*spd): py+=dy*spd
                # more visible leg swing + body bob
                leg_s=math.sin(tick*0.5)*spd_frac*1.8
                arm_s=math.sin(tick*0.5+math.pi)*spd_frac*1.4
                bob = int(abs(math.sin(tick*0.5))*3*spd_frac)
                if sprinting and tick%6==0:
                    shake_x=random.randint(-1,1); shake_y=random.randint(-1,1); shake_timer=3
            if shake_timer>0: shake_timer-=1
            else: shake_x=0; shake_y=0

            # smooth visual lerp
            vx=lerp(vx,px,LERP_SPEED)
            vy=lerp(vy,py,LERP_SPEED)

            # ── Member AI ──
            for m in members:
                if m["caught"]: continue
                dist2=math.hypot(px-m["x"],py-m["y"])
                fspd=FLEE_SPEED*m["speed_mult"]
                if dist2<FLEE_RADIUS:
                    m["fleeing"]=True
                    m["alert_anim"]=min(30,m["alert_anim"]+3)
                    flee_ang=math.atan2(m["y"]-py,m["x"]-px)+random.uniform(-0.35,0.35)
                    fdx=math.cos(flee_ang)*fspd; fdy=math.sin(flee_ang)*fspd
                    moved=False
                    if can_move(m["x"]+fdx,m["y"]): m["x"]+=fdx; moved=True
                    if can_move(m["x"],m["y"]+fdy): m["y"]+=fdy; moved=True
                    if not moved:
                        for alt in [flee_ang+math.pi/2,flee_ang-math.pi/2,
                                    flee_ang+math.pi,flee_ang+random.uniform(-1,1)]:
                            adx=math.cos(alt)*fspd; ady=math.sin(alt)*fspd
                            if can_move(m["x"]+adx,m["y"]+ady):
                                m["x"]+=adx; m["y"]+=ady; break
                else:
                    m["fleeing"]=False
                    m["alert_anim"]=max(0,m["alert_anim"]-2)
                    m["move_timer"]-=1
                    if m["move_timer"]<=0:
                        ang2=random.uniform(0,2*math.pi); rspd=random.uniform(0.015,0.030)
                        m["vx2"]=math.cos(ang2)*rspd; m["vy2"]=math.sin(ang2)*rspd
                        m["move_timer"]=random.randint(60,220)
                    nx2=m["x"]+m["vx2"]; ny2=m["y"]+m["vy2"]
                    if can_move(nx2,m["y"]): m["x"]=nx2
                    else: m["vx2"]*=-1; m["move_timer"]=0
                    if can_move(m["x"],ny2): m["y"]=ny2
                    else: m["vy2"]*=-1; m["move_timer"]=0

                m["vis_x"]=lerp(m["vis_x"],m["x"],LERP_SPEED)
                m["vis_y"]=lerp(m["vis_y"],m["y"],LERP_SPEED)

            # ── Catch check ──
            for m in members:
                if m["caught"]: continue
                if math.hypot(px-m["x"],py-m["y"])<0.82:
                    m["caught"]=True
                    caught+=1
                    progress=int(round(caught * 100 / TOTAL_MEMBERS))
                    if caught>=TOTAL_MEMBERS: progress=100
                    spawn_particles(m["x"],m["y"],m["col"])
                    shake_x=random.randint(-3,3); shake_y=random.randint(-3,3); shake_timer=8
                    print(f"[GAME] {m['name']} trapped! {caught}/{TOTAL_MEMBERS} {progress}%")
                    update_rpc(player_name,caught,progress,start_time)
                    if online is not None:
                        online.send({"type":"catch","member":m["id"],"caught":[m["id"]],"stage":campaign_stage})
                    save_current_run("auto")
                    pending_cutscene=m
                    popup_msg=f"{m['name']} has been trapped. Sell them later."
                    popup_timer=3.0
                    break

            if caught >= TOTAL_MEMBERS and campaign_stage == "family":
                campaign_stage = "escape"
                stage_msg = "Run for the front door!"
                stage_msg_timer = 3.0
                save_current_run("family_clear")

            if popup_timer>0: popup_timer-=dt
            if save_status_timer>0: save_status_timer=max(0.0,save_status_timer-dt)

            if campaign_stage == "outside":
                outside_timer += dt
                if outside_timer >= 1.1:
                    campaign_stage = "boss"
                    spawn_lf1()
                    stage_msg = "LF1 is coming!"
                    stage_msg_timer = 2.0

            elif campaign_stage == "escape":
                ex_c, ex_r = exit_cell
                if math.hypot(px - ex_c, py - ex_r) < 1.2:
                    stage_msg = "Press E to open the door."
                    stage_msg_timer = 0.4

            elif campaign_stage == "boss":
                if lf1 is None:
                    spawn_lf1()
                if lf1 is not None and lf1_hp > 0:
                    boss_hit_cooldown = max(0.0, boss_hit_cooldown - dt)
                    player_hurt_cooldown = max(0.0, player_hurt_cooldown - dt)
                    lf1_speed = 0.085 + attack_level * 0.004
                    lf1_ang = math.atan2(py - lf1["y"], px - lf1["x"])
                    step_x = math.cos(lf1_ang) * lf1_speed
                    step_y = math.sin(lf1_ang) * lf1_speed
                    moved = False
                    if can_move(lf1["x"] + step_x, lf1["y"]):
                        lf1["x"] += step_x
                        moved = True
                    if can_move(lf1["x"], lf1["y"] + step_y):
                        lf1["y"] += step_y
                        moved = True
                    if not moved:
                        if can_move(lf1["x"] + step_x, lf1["y"] + step_y):
                            lf1["x"] += step_x
                            lf1["y"] += step_y
                    lf1["vis_x"] = lerp(lf1["vis_x"], lf1["x"], 0.18)
                    lf1["vis_y"] = lerp(lf1["vis_y"], lf1["y"], 0.18)
                    if math.hypot(px-lf1["x"], py-lf1["y"]) < 0.95 and player_hurt_cooldown <= 0:
                        player_hp -= 1
                        player_hurt_cooldown = 1.15
                        shake_x=random.randint(-4,4); shake_y=random.randint(-4,4); shake_timer=10
                        stage_msg = "LF1 hit you!"
                        stage_msg_timer = 1.1
                        if player_hp <= 0:
                            lose = True
                            loss_msg = "LF1 caught you."
                            save_current_run("boss_lose")
                if lf1_hp <= 0 and campaign_stage == "boss":
                    campaign_stage = "postboss"
                    save_current_run("boss_win")
                    stage_msg = "LF1 is down. Walk to the shop."
                    stage_msg_timer = 3.0

            if stage_msg_timer>0: stage_msg_timer=max(0.0,stage_msg_timer-dt)
            if campaign_stage == "postboss" and stage_msg_timer <= 0:
                if math.hypot(px - shop_cell[0], py - shop_cell[1]) < 1.1:
                    stage_msg = "Press E to open the shop."
                else:
                    stage_msg = "Walk to the shop."
                stage_msg_timer = 0.45
            elif campaign_stage == "travel" and stage_msg_timer <= 0:
                if math.hypot(px - next_house_cell[0], py - next_house_cell[1]) < 1.1:
                    stage_msg = "Press E to start the next house."
                else:
                    stage_msg = "Walk to the next house."
                stage_msg_timer = 0.45

        if online is not None:
            net_send_timer += dt
            if net_send_timer >= 0.05:
                online.send({"type":"state","x":px,"y":py,"stage":campaign_stage,"moving":bool(spd_frac>0),"face":move_dir_x})
                if campaign_stage != net_stage_sent:
                    online.send({"type":"stage","stage":campaign_stage})
                    net_stage_sent = campaign_stage
                net_send_timer = 0.0

        autosave_timer += dt
        if autosave_timer >= 30.0:
            save_current_run("autosave")
            autosave_timer = 0.0

        if rpc_timer>=15:
            update_rpc(player_name,caught,progress,start_time); rpc_timer=0

        # ── Draw ─────────────────────────────────────────────────────────
        ox=shake_x; oy=shake_y
        screen.fill(C_BG)
        draw_map(ox,oy)

        # member characters
        for m in members:
            if not m["caught"]:
                m_is_f=m["id"] in ("mum","carina","dadsaunt","exwife","niece")
                m_char={"body":m["col"],"hair":tuple(max(0,c-55) for c in m["col"]),
                        "shirt":tuple(max(0,c-55) for c in m["col"]),"pants":(40,40,60)}
                mpx=int(m["vis_x"]*TILE+TILE//2+ox)
                mpy=int(m["vis_y"]*TILE+TILE//2+64+oy)
                f_leg=math.sin(tick*0.06+hash(m["id"]))*0.4 if m["fleeing"] else math.sin(tick*0.04+hash(m["id"]))*0.2
                draw_person(screen,mpx,mpy,m_char,size=14,
                           face_dir=-1,leg_swing=f_leg,arm_swing=f_leg,is_female=m_is_f)
                if m["alert_anim"]>0:
                    a_alpha=min(255,m["alert_anim"]*8)
                    excl=FNT_EXCL.render("!",True,C_RED); excl.set_alpha(a_alpha)
                    screen.blit(excl,(mpx-excl.get_width()//2,mpy-44))
                lbl=FNT_SMALL.render(m["name"],True,m["col"])
                screen.blit(lbl,(mpx-lbl.get_width()//2,mpy-38))

        # remote online players
        for rid, rp in list(remote_players.items()):
            rvx=lerp(rp.get("vx",rp.get("x",1.0)),rp.get("x",1.0),0.28)
            rvy=lerp(rp.get("vy",rp.get("y",1.0)),rp.get("y",1.0),0.28)
            rp["vx"],rp["vy"]=rvx,rvy
            rc=rp.get("character") or PLAYER_CHARS[0]
            rpx=int(rvx*TILE+TILE//2+ox); rpy=int(rvy*TILE+TILE//2+64+oy)
            draw_person(screen,rpx,rpy,rc,size=16,face_dir=rp.get("face",1),leg_swing=math.sin(tick*0.5)*0.25,arm_swing=math.sin(tick*0.5+math.pi)*0.2,is_female=rc.get("gender")=="f")
            rlbl=FNT_SMALL.render(rp.get("name","Player"),True,(120,210,255))
            screen.blit(rlbl,(rpx-rlbl.get_width()//2,rpy-44))

        # player with bob and equipment
        ppx=int(vx*TILE+TILE//2+ox)
        ppy=int(vy*TILE+TILE//2+64+oy)
        draw_person(screen,ppx,ppy,player_char,size=16,
                   face_dir=move_dir_x,leg_swing=leg_s,arm_swing=arm_s,
                   bob=bob, is_female=is_female)

        # rope coil in hand
        hand_offset_x = 14 * move_dir_x
        hand_offset_y = -8
        bob_equip = bob  # sync with body bob
        coil_x = ppx + hand_offset_x
        coil_y = ppy + hand_offset_y + bob_equip
        pygame.draw.circle(screen, C_ROPE, (coil_x, coil_y), 5, 2)
        pygame.draw.circle(screen, C_ROPE, (coil_x + move_dir_x*2, coil_y + 1), 4, 2)
        pygame.draw.circle(screen, (220, 180, 80), (coil_x, coil_y), 3)

        # player name
        pnl=FNT_SMALL.render(player_name,True,C_YELLOW)
        screen.blit(pnl,(ppx-pnl.get_width()//2,ppy-44))

        if campaign_stage == "boss" and lf1 is not None and lf1_hp > 0:
            lpx=int(lf1["vis_x"]*TILE+TILE//2+ox)
            lpy=int(lf1["vis_y"]*TILE+TILE//2+64+oy)
            lf1_char={
                "body":(205,145,135),
                "hair":(40,24,18),
                "shirt":(132,58,58),
                "pants":(52,48,56),
            }
            draw_person(screen,lpx,lpy,lf1_char,size=18,face_dir=1,leg_swing=math.sin(tick*0.35)*0.4,arm_swing=math.sin(tick*0.35+math.pi)*0.3,is_female=False)
            lbl=FNT_SMALL.render("LF1",True,(255,150,150))
            screen.blit(lbl,(lpx-lbl.get_width()//2,lpy-48))

        # particles
        alive=[]
        for p in particles:
            p["x"]+=p["vx"]; p["y"]+=p["vy"]; p["vy"]+=0.14; p["life"]-=1
            if p["life"]>0:
                a=clamp(255*p["life"]/55)
                ps=pygame.Surface((p["r"]*2,p["r"]*2),pygame.SRCALPHA)
                pygame.draw.circle(ps,safe_rgba(p["col"],a),(p["r"],p["r"]),p["r"])
                screen.blit(ps,(int(p["x"])-p["r"],int(p["y"])-p["r"]))
                alive.append(p)
        particles[:]=alive

        if campaign_stage != "shop" and not lose:
            build_fog(vx,vy)
            screen.blit(fog_surf,(0,64))
        draw_objective_path(ox, oy)
        draw_hud(stamina)
        draw_stage_banner()
        if campaign_stage in ("family", "escape", "boss", "postboss") and not lose:
            draw_final_hint()
        if popup_msg and popup_timer>0:
            draw_popup(popup_msg,min(1.0,popup_timer/0.5))
        if campaign_stage == "shop":
            draw_shop()
        elif lose:
            draw_lose()
        if online is not None:
            room_badge = FNT_SMALL.render(f"ONLINE ROOM: {online.room}  |  SHARE CODE", True, C_YELLOW)
            badge_bg = pygame.Surface((room_badge.get_width()+20, room_badge.get_height()+12), pygame.SRCALPHA)
            badge_bg.fill((10, 10, 24, 205))
            screen.blit(badge_bg, (10, 70))
            screen.blit(room_badge, (20, 76))
        present()

# ═════════════════════════════════════════════════════════════════════════════
#  ENTRY
# ═════════════════════════════════════════════════════════════════════════════
while True:
    name  = name_entry_screen()
    char  = char_select_screen(name)
    online = multiplayer_lobby_screen(name, char)
    again = run_game(name, char, online)
    if online is not None:
        online.close()
    if not again: break

pygame.quit()
if rpc_connected:
    try: rpc.close()
    except: pass
sys.exit()
