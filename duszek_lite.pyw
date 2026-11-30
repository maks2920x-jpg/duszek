# Duszek Lite – pomarańczowy pikselowy stworek na pulpit, bez AI (bez Ollamy, głosu i mikrofonu).
# Potrzebuje tylko Pythona 3 z tkinterem (jest w standardowej instalacji). Uruchom dwuklikiem.
#
# Mysz:  przeciągnij i puść w ruchu = rzut | Shift+puść = siedzi gdzie upuścisz | Ctrl+puść = wisi
#        dwuklik = drzemka / pobudka | prawy przycisk = menu
#        puszczony nad oknem ląduje na jego górnej krawędzi i jeździ razem z nim
#        chodzi po wszystkich monitorach
# Skróty: Ctrl+Alt+H schowaj/pokaż | Ctrl+Alt+C zejdź z kursora
# Gdy Claude Code pracuje (hooki tworzą plik FLAG, patrz README), siada bokiem i stuka w laptopa.
import ctypes, datetime, os, random, subprocess, sys, threading, time, traceback
import tkinter as tk
from ctypes import wintypes as wt

FLAG = os.path.expanduser("~/.claude/duszek_busy")
LOG = os.path.expanduser("~/.claude/duszek.log")

def log_error(etype, value, tb, where=""):
    """pythonw nie ma konsoli, więc błędy lądują w pliku – inaczej znikają bez śladu."""
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S} {where}\n")
            f.write("".join(traceback.format_exception(etype, value, tb)))
    except OSError:
        pass

sys.excepthook = log_error
threading.excepthook = lambda a: log_error(a.exc_type, a.exc_value, a.exc_traceback, f"wątek {a.thread.name}")

# ---------- wygląd ----------
ARM = {"side": [(3, 0), (3, 1), (4, 0), (4, 1)], "up": [(0, 0), (1, 0), (1, 1)], "down": [(4, 1), (5, 1)]}

def body(look=0, arms=("side", "side"), eyes=True, mouth=False, squash=False):
    """Tułów 14x7 (6 wierszy przy squash): look -1/0/1 = kierunek oczu, arms = (lewa, prawa)."""
    g = [list("..XXXXXXXXXX..") for _ in range(7)]
    if eyes:
        for j in (2, 3):
            g[j][3 + look] = g[j][10 + look] = "K"
    else:  # zamknięte oczy: kreski
        g[3][3:5] = g[3][9:11] = "KK"
    for right, a in enumerate(arms):
        for j, i in ARM[a]:
            g[j][13 - i if right else i] = "X"
    if mouth:
        g[5][6:8] = "KK"
    if squash:  # spłaszczony: niższy i szerszy
        g = [g[0]] + g[2:]
        for r in g:
            r[1] = "X" if r[2] == "X" else r[1]
            r[12] = "X" if r[11] == "X" else r[12]
    return g

def stack(top, legs, n_legs=2):
    """Składa klatkę 14x10: tułów/poza na górze, nogi na dole (n_legs=3 to podskok)."""
    rows = [list(r) for r in top] + [list(legs)] * n_legs
    return [list("." * 14)] * (10 - len(rows)) + rows

LEGS = ["..X.X....X.X..", "...X.X..X.X..."]
SPREAD = ".X..X....X..X."
SIDE = [  # siedzi bokiem przy laptopie (G = świecący ekran, L/B = klawiatura, D = cień boku)
    "..............",
    "....XXXXXXXXD.",
    "....XXXXXXXXD.",
    "....XKXXKXXXD.",
    "....XKXXKXXXD.",
    "G...XXXXXXXXD.",
    "G...XXXXXXXXD.",
    ".G..XXXXXXXXD.",
    ".BLLLXXXXXXXD.",
    "....X.XX.XX.D.",
]
assert all(len(r) == 14 for r in LEGS + [SPREAD] + SIDE) and len(SIDE) == 10
assert all(len(r) == 14 for r in body(1, ("up", "down"), squash=True) + body(-1, mouth=True, eyes=False))
assert len(stack(body(), LEGS[0], 3)) == len(stack(body(squash=True), LEGS[0])) == 10

S = 6  # rozmiar piksela
W, H = 14 * S, 10 * S
KEY = "#ff00fe"  # kolor przezroczysty
COL = {"X": "#d97757", "K": "#1a1a1a", "L": "#a8a8a8", "D": "#b8613f", "G": "#8ab4f8"}

def busy():
    # shortcut: plik starszy niż 10 min = Claude padł bez Stop; przy wielu sesjach jedna może zgasić flagę drugiej
    try:
        return time.time() - os.path.getmtime(FLAG) < 600
    except OSError:
        return False

# ---------- Windows ----------
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass
class RECT(ctypes.Structure):
    _fields_ = [(n, ctypes.c_long) for n in ("l", "t", "r", "b")]
u32 = ctypes.windll.user32
class MONITORINFO(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("mon", RECT), ("work", RECT), ("flags", wt.DWORD)]
u32.MonitorFromPoint.argtypes, u32.MonitorFromPoint.restype = [wt.POINT, wt.DWORD], wt.HANDLE
u32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.c_void_p]

def mon_at(px, py, near=False):
    """Obszar roboczy (bez paska zadań) monitora pod punktem; None gdy punkt poza monitorami."""
    m = u32.MonitorFromPoint(wt.POINT(int(px), int(py)), 2 if near else 0)  # 2 = najbliższy
    if not m:
        return None
    mi = MONITORINFO(ctypes.sizeof(MONITORINFO))
    u32.GetMonitorInfoW(m, ctypes.byref(mi))
    return mi.work

def beyond(side):
    """Monitor tuż za lewą (side<0) / prawą krawędzią obecnego, jeśli tam jest."""
    px = wa.r if side > 0 else wa.l - 1
    return mon_at(px, wa.t + 1) or mon_at(px, wa.b - 2)

wa = mon_at(0, 0, True)  # monitor, na którym jest duszek; odświeżany co klatkę
for fn in ("IsWindow", "IsWindowVisible", "IsIconic"):
    getattr(u32, fn).argtypes = [wt.HWND]
u32.GetWindowRect.argtypes = [wt.HWND, ctypes.c_void_p]
u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.c_void_p]
u32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.GetAncestor.argtypes, u32.GetAncestor.restype = [wt.HWND, wt.UINT], wt.HWND
u32.WindowFromPoint.argtypes, u32.WindowFromPoint.restype = [wt.POINT], wt.HWND
ctypes.windll.dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
ENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
MYPID = os.getpid()

def pid_of(h):
    p = wt.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value

def wrect(h):
    r = RECT()  # widoczna ramka okna (bez niewidzialnych krawędzi Win11)
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)):
        u32.GetWindowRect(h, ctypes.byref(r))
    return r

def windows():
    out = []
    u32.EnumWindows(ENUMPROC(lambda h, _: out.append(h) or True), 0)
    return out

def find_perch(cx, bottom, tol):
    """(góra, okno) najbliższego okna pod duszkiem z widoczną górną krawędzią; (dół ekranu, None) gdy brak."""
    best = []
    for h in windows():
        if not h or not u32.IsWindowVisible(h) or u32.IsIconic(h) or pid_of(h) == MYPID:
            continue
        r = wrect(h)
        if (r.l < cx < r.r and bottom - tol <= r.t < wa.b and r.t - H >= wa.t and r.r - r.l > W):
            top = u32.WindowFromPoint(wt.POINT(cx, r.t + 4))
            if top and (u32.GetAncestor(top, 2) == h or pid_of(top) == MYPID):
                best.append((r.t, h))
    return min(best) if best else (wa.b, None)

# ---------- okno duszka ----------
root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True, "-transparentcolor", KEY)
root.report_callback_exception = lambda *e: log_error(*e, "okno")  # błędy w obsłudze myszy/klawiszy
c = tk.Canvas(root, width=W, height=H, bg=KEY, highlightthickness=0)
c.pack()

x, y, vx, vy = random.randint(wa.l, wa.r - W), wa.b - H, 0, 0
mode = "walk"  # walk / air / drag / sit / hang / ride / poke (klika)
dx, step, pause, blink = 3, 0, 0, 0
idle, land = None, 0  # co robi na postoju (look/stretch/wave/sit) i ile klatek jeszcze spłaszczony po lądowaniu
asleep = hidden = False
perch, perch_l = None, 0  # okno, na którym siedzi, i jego ostatnia lewa krawędź
grab, trail, hk = (0, 0), [], set()

thinking = speaking = listening = False  # w wersji z AI mówi i myśli; tu zawsze False

def flail():
    a = (step // 2) % 2  # łapki i nogi wierzgają, oczy patrzą w stronę lotu
    look = (vx > 0) - (vx < 0) if mode == "air" else 0
    return stack(body(look, ("up", "side") if a else ("side", "up")), SPREAD if a else LEGS[0])

def pose(walking):
    eyes, talk = not blink, speaking and (step // 2) % 2
    if land:  # spłaszczony po lądowaniu
        return stack(body(0, ("down", "down"), eyes, squash=True), SPREAD)
    if mode == "hang":
        return stack(body(0, ("up", "up"), eyes, talk), LEGS[(step // 8) % 2])
    if mode == "poke":  # skacze na miejsce kliknięcia: łapki w górze, nogi rozstawione
        return stack(body(0, ("up", "up"), eyes, True), SPREAD)
    if mode == "ride":
        return stack(body(0, ("up", "up"), eyes, talk, squash=True), LEGS[0])
    if asleep:  # leży i oddycha
        return stack(body(0, ("down", "down"), False, squash=(step // 12) % 2 == 0), LEGS[0])
    if (busy() or thinking) and mode in ("walk", "sit"):
        rows = [list(r) for r in SIDE]
        rows[7 if (step // 3) % 2 else 6][2:4] = "XX"  # łapka: stuk w klawiaturę / uniesiona
        if blink:
            rows[3] = list("....XXXXXXXXD.")
        return rows
    if walking:  # podskakuje, macha łapkami i patrzy, dokąd idzie
        a = (step // 2) % 2
        return stack(body(dx > 0 or -1, ("side", "down") if a else ("down", "side"), eyes, talk),
                     LEGS[a], 3 if a else 2)
    if idle == "look":
        return stack(body(-1 if (pause // 10) % 2 else 1, eyes=eyes, mouth=talk), LEGS[0])
    if idle == "stretch":
        return stack(body(0, ("up", "up"), (pause // 6) % 3 != 0, talk), LEGS[0], 3)
    if idle == "wave":
        return stack(body(1, ("side", "up" if (step // 3) % 2 else "side"), eyes, talk), LEGS[0])
    if idle == "sit":
        return stack(body(0, ("down", "down"), eyes, talk, squash=True), LEGS[0])
    return stack(body(0, ("side", "side"), eyes, talk), LEGS[0])

last_frame = None

def draw(rows):
    global last_frame
    z = asleep and mode not in ("air", "drag")
    frame = ("".join(map("".join, rows)), z and (step // 8) % 3)
    if frame == last_frame:  # ta sama klatka -> nie przerysowuj (oszczędza CPU)
        return
    last_frame = frame
    c.delete("all")
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch in COL:
                c.create_rectangle(i*S, j*S, i*S+S, j*S+S, fill=COL[ch], width=0)
    if z:  # "z" unosi się w górę
        k = (step // 8) % 3
        c.create_text(W - 8 + k * 2, 14 - k * 5, text="z", fill="#ffffff", font=("Consolas", 7 + k * 2, "bold"))

def walk_step():
    global x, y, vx, vy, dx, pause, perch, perch_l, mode, idle, land, wa
    wa = mon_at(x + W // 2, y + H // 2, True)
    land = max(land - 1, 0)
    floor, lo, hi = wa.b - H, wa.l, wa.r - W
    if perch:
        r = wrect(perch)
        if (not u32.IsWindow(perch) or not u32.IsWindowVisible(perch) or u32.IsIconic(perch)
                or r.t - H < wa.t or r.r - r.l <= W):
            perch = None  # okno zamknięte / zminimalizowane / zmaksymalizowane -> spada
        else:
            x += r.l - perch_l  # jedzie razem z oknem
            perch_l, floor, lo, hi = r.l, r.t - H, r.l, r.r - W
            x = max(lo, min(x, hi))
    if y < floor:  # coś zniknęło spod nóg
        mode, vx, vy = "air", 0, 0
        return False
    y = floor
    if asleep or busy() or thinking or land:
        return False
    if pause:
        pause -= 1
        return False
    idle = None
    x += dx
    if x < lo and dx < 0 or x > hi and dx > 0:  # tylko krawędź, w którą idzie (po przejściu może wystawać za drugą)
        nb = None if perch else beyond(dx)
        if not nb:  # koniec ekranu (albo okna) -> zawraca
            dx = -dx
            x = max(lo, min(x, hi))
        elif nb.b - H < y:  # podłoga sąsiedniego monitora wyżej -> wskakuje na niego
            mode, vx, vy = "air", dx * 3, -int((4 * (y - nb.b + H)) ** 0.5) - 4
            return False
        # niżej / równo: idzie dalej, a po przejściu środka spada na nową podłogę
    if random.random() < 0.01:
        pause = random.randint(30, 90)
        idle = random.choice(["look", "stretch", "wave", "sit", None])
        if random.random() < 0.5:
            dx = -dx
    return True

def air_step():
    global x, y, vx, vy, mode, perch, perch_l, land, wa
    wa = mon_at(x + W // 2, y + H // 2, True)
    vy = min(vy + 2, 40)
    nx = x + vx
    if not wa.l <= nx <= wa.r - W and not beyond(vx):  # odbicie od krawędzi, chyba że obok jest monitor
        nx, vx = max(wa.l, min(nx, wa.r - W)), -vx // 2
    ny = max(y + vy, wa.t)
    if ny == wa.t:
        vy = max(vy, 0)
    if vy > 0:
        top, h = find_perch(nx + W // 2, y + H, 0)
        if ny >= top - H:  # wylądował na oknie albo na dole ekranu
            land = 2 + vy // 6  # im mocniej uderzył, tym dłużej spłaszczony
            ny, mode, perch, vx, vy = top - H, "walk", h, 0, 0
            if not mon_at(nx + W // 2, ny + H // 2):  # wylądował w dziurze między monitorami różnej wysokości
                nx = max(wa.l, min(nx, wa.r - W))
            if h:
                perch_l = wrect(h).l
    x, y = nx, ny

# ---------- dymek i czat ----------
bub = tk.Toplevel(root)
bub.overrideredirect(True)
bub.attributes("-topmost", True)
bub.withdraw()
bub_lbl = tk.Label(bub, bg="#2b2b2b", fg="#ffffff", font=("Segoe UI", 10), wraplength=280, justify="left", padx=10, pady=6)
bub_lbl.pack()
bub_until = 0

def show_bubble(text, secs=None):
    global bub_until
    bub_lbl.config(text=text)
    bub_until = time.time() + (secs or max(3, len(text) / 12))
    if not hidden:
        bub.deiconify()

def place_bubble():
    if bub.state() != "normal":
        return
    if time.time() > bub_until and not speaking and not listening:
        bub.withdraw()
        return
    bw, bh = bub.winfo_reqwidth(), bub.winfo_reqheight()
    bx = max(wa.l, min(x + W // 2 - bw // 2, wa.r - bw))
    by = y - bh - 6 if y - bh - 6 > wa.t else y + H + 6
    bub.geometry(f"+{bx}+{by}")
# ---------- sterowanie ----------
def reset():
    """Menu Reset: uruchamia duszka od nowa."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__)], creationflags=0x00000008)  # DETACHED_PROCESS
    os._exit(0)

def toggle_hide():
    global hidden
    hidden = not hidden
    if hidden:
        root.withdraw()
        bub.withdraw()
    else:
        root.deiconify()
        root.attributes("-topmost", True)

def toggle_sleep():
    global asleep
    asleep = not asleep

def ride():
    global mode, asleep, perch
    mode, asleep, perch = "ride", False, None
    show_bubble("Wskakuję! Ctrl+Alt+C żeby mnie zrzucić.")

def hotkeys():
    global hk, mode, vx, vy
    down = lambda k: u32.GetAsyncKeyState(k) & 0x8000
    combo = down(0x11) and down(0x12)  # Ctrl+Alt
    now = {k for k in (0x43, 0x48) if combo and down(k)}
    new, hk = now - hk, now
    if 0x48 in new:
        toggle_hide()
    if 0x43 in new and mode == "ride":
        mode, vx, vy = "air", 0, 0

def tick():
    global x, y, step, blink
    step += 1
    hotkeys()
    if not hidden:
        walking, rows = False, None
        if mode == "drag":
            rows = flail()
        elif mode == "ride":
            p = wt.POINT()
            u32.GetCursorPos(ctypes.byref(p))
            x, y = p.x - W // 2, p.y - H - 2
        elif mode == "air":
            air_step()
            rows = flail()
        elif mode == "walk":
            walking = walk_step()
        root.geometry(f"+{x}+{y}")
        blink = blink - 1 if blink else (2 if random.random() < 0.02 else 0)
        draw(rows or pose(walking))
        place_bubble()
    root.after(60, tick)

def press(e):
    global mode, grab, trail, perch
    mode, grab, perch = "drag", (e.x, e.y), None
    trail = [(e.time / 1000, e.x_root, e.y_root)]  # czas zdarzenia, nie obsługi: odporne na przycięcia

def move(e):
    global x, y, asleep
    if mode != "drag":
        return
    asleep = False
    x, y = e.x_root - grab[0], e.y_root - grab[1]
    trail.append((e.time / 1000, e.x_root, e.y_root))
    del trail[:-6]
    root.geometry(f"+{x}+{y}")

def release(e):
    global mode, vx, vy
    if mode != "drag":
        return
    if e.state & 0x1:      # Shift: siedzi tam, gdzie puścisz
        mode = "sit"
    elif e.state & 0x4:    # Ctrl: wisi
        mode = "hang"
    else:                  # rzut z prędkością ostatnich ruchów myszy
        t0, x0, y0 = trail[0]
        t1, x1, y1 = trail[-1]
        held = e.time / 1000 - t1 > 0.1 or t1 - t0 < 0.01
        k = 0 if held else 0.06 / (t1 - t0)  # px/s -> px na klatkę (60 ms)
        vx, vy = max(-60, min(int((x1 - x0) * k), 60)), max(-40, min(int((y1 - y0) * k), 40))
        mode = "air"

menu = tk.Menu(root, tearoff=0)
menu.add_command(label="Reset – uruchom od nowa", command=reset)
menu.add_command(label="Jedź na kursorze (Ctrl+Alt+C zejdź)", command=ride)
menu.add_command(label="Drzemka / pobudka", command=toggle_sleep)
menu.add_command(label="Schowaj (Ctrl+Alt+H)", command=toggle_hide)
menu.add_separator()
menu.add_command(label="Zamknij", command=root.destroy)
c.bind("<Button-1>", press)
c.bind("<B1-Motion>", move)
c.bind("<ButtonRelease-1>", release)
c.bind("<Double-Button-1>", lambda e: toggle_sleep())
c.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
tick()
root.mainloop()