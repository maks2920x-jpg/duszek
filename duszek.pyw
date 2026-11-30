#! python3.10
# Duszek – pomarańczowy stworek AI na pulpit. Uruchom dwuklikiem.
# (Linia wyżej każe launcherowi "py" użyć Pythona 3.10 – tam są zainstalowane biblioteki duszka.)
#
# Mysz:  przeciągnij i puść w ruchu = rzut | Shift+puść = siedzi gdzie upuścisz | Ctrl+puść = wisi
#        dwuklik = drzemka / pobudka | prawy przycisk = menu
#        puszczony nad oknem ląduje na jego górnej krawędzi i jeździ razem z nim
# Skróty: Ctrl+Alt+T czat | przytrzymaj Ctrl+Alt+V i mów | Esc przerywa jego akcje
#         Ctrl+Alt+H schowaj/pokaż | Ctrl+Alt+C zejdź z kursora
# Mózg: Ollama (MODEL niżej), głos: Windows SAPI, słuch: faster-whisper.
# Gdy Claude Code pracuje (hooki tworzą plik FLAG), siada bokiem i stuka w laptopa.
import ctypes, datetime, json, os, queue, random, re, subprocess, sys, threading, time, traceback, urllib.request, wave, webbrowser, winsound
import tkinter as tk
from tkinter import messagebox, scrolledtext
from ctypes import wintypes as wt
import importlib.util

# Uruchomiony na Pythonie bez bibliotek duszka (np. dwuklik odpalił 3.14)? Przeskocz na 3.10.
# Bez tego głos i klikanie się wywalały, a model zastępował je poleceniami PowerShella, które pytają o zgodę.
PY310 = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python310\pythonw.exe")
NEEDED = ("pyttsx3", "pyautogui", "sounddevice", "faster_whisper", "numpy", "pythoncom")
missing = [m for m in NEEDED if importlib.util.find_spec(m) is None]
if missing and os.path.exists(PY310) and os.path.normcase(sys.executable) != os.path.normcase(PY310):
    subprocess.Popen([PY310, os.path.abspath(__file__)], creationflags=0x00000008)  # DETACHED_PROCESS
    sys.exit()

MODEL ="mimo-v2.6:9b"  # wygrał test: 11/12 akcji, lepszy polski i nie klika sam z siebie (qwen3.5:4b – zapasowy)
OLLAMA = "http://localhost:11434/api/chat"
FLAG = os.path.expanduser("~/.claude/duszek_busy")
NOWIN = 0x08000000  # CREATE_NO_WINDOW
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

thinking = speaking = listening = False
ui_q, ask_q, say_q = queue.Queue(), queue.Queue(), queue.Queue()
abort = threading.Event()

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

chat, chat_log, chat_lines = None, None, []

def log(who, text):
    chat_lines.append((who, text))
    if chat and chat.winfo_exists():
        chat_log.config(state="normal")
        chat_log.insert("end", f"{who}: ", who)
        chat_log.insert("end", text + "\n\n")
        chat_log.config(state="disabled")
        chat_log.see("end")

def toggle_chat():
    global chat, chat_log
    if chat and chat.winfo_exists():
        chat.destroy()
        chat = None
        return
    chat = tk.Toplevel(root, bg="#1e1e1e")
    chat.title("Duszek – czat")
    chat.attributes("-topmost", True)
    chat.geometry(f"380x440+{max(wa.l, min(x - 150, wa.r - 400))}+{max(wa.t, y - 480)}")
    chat_log = scrolledtext.ScrolledText(chat, wrap="word", bg="#1e1e1e", fg="#e8e8e8", relief="flat",
                                         font=("Segoe UI", 10), state="disabled")
    chat_log.tag_config("Ty", foreground="#8ab4f8")
    chat_log.tag_config("Duszek", foreground="#d97757")
    chat_log.pack(fill="both", expand=True, padx=6, pady=6)
    ent = tk.Entry(chat, bg="#2b2b2b", fg="#ffffff", insertbackground="#ffffff", relief="flat", font=("Segoe UI", 11))
    ent.pack(fill="x", padx=6, pady=(0, 6), ipady=6)
    ent.focus_force()
    def send(_):
        t = ent.get().strip()
        ent.delete(0, "end")
        if t:
            ask(t)
    ent.bind("<Return>", send)
    lines = chat_lines[:]
    chat_lines.clear()
    for who, t in lines:
        log(who, t)

def ask(text):
    global asleep
    asleep = False
    log("Ty", text)
    ask_q.put(text)

def say(text):
    ui_q.put(("bubble", text))
    ui_q.put(("chat", "Duszek", text))
    say_q.put(text)

def on_main(fn):
    """Wykonuje fn w wątku tkintera (okna, schowek) i czeka na wynik."""
    box, ev = [], threading.Event()
    ui_q.put(("call", fn, box, ev))
    ev.wait()
    return box[0]

def drain_ui():
    global mode, vy
    while not ui_q.empty():
        m = ui_q.get()
        if m[0] == "call":
            try:
                m[2].append(m[1]())
            except Exception as e:
                m[2].append(e)
            m[3].set()
        elif m[0] == "bubble":
            show_bubble(m[1])
        elif m[0] == "hop" and mode == "walk" and not asleep:
            mode, vy = "air", -12
        elif m[0] == "chat":
            log(m[1], m[2])

# ---------- akcje na komputerze ----------
VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "volume_up": 0xAF, "volume_down": 0xAE, "mute": 0xAD}
_apps = None

def start_apps():
    global _apps
    if _apps is None:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                             capture_output=True, text=True, encoding="utf-8", creationflags=NOWIN).stdout
        _apps = json.loads(out or "[]")
        _apps = [_apps] if isinstance(_apps, dict) else _apps
    return _apps

def t_open(target):
    t = os.path.expandvars(target.strip().strip('"'))
    if os.path.exists(t):
        os.startfile(t)
        return f"otwarto {t}"
    if t.startswith(("http://", "https://")) or ("." in t and " " not in t and not t.lower().endswith(".exe")):
        webbrowser.open(t if "://" in t else "https://" + t)
        return f"otwarto stronę {t}"
    hits = sorted((a for a in start_apps() if t.lower() in a["Name"].lower()), key=lambda a: len(a["Name"]))
    if hits:
        os.startfile("shell:AppsFolder\\" + hits[0]["AppID"])
        return "otwarto " + hits[0]["Name"]
    os.startfile(t)
    return f"otwarto {t}"

def t_close(title):
    n, buf = 0, ctypes.create_unicode_buffer(512)
    for h in windows():
        u32.GetWindowTextW(h, buf, 512)
        if u32.IsWindowVisible(h) and pid_of(h) != MYPID and title.lower() in buf.value.lower():
            u32.PostMessageW(h, 0x10, 0, 0)  # WM_CLOSE: program sam zapyta o zapis
            n += 1
    return f"zamknięto okien: {n}"

def t_media(action):
    for _ in range(5 if action.startswith("volume") else 1):
        u32.keybd_event(VK[action], 0, 0, 0)
        u32.keybd_event(VK[action], 0, 2, 0)
    return "ok"

def t_keys(keys):
    import pyautogui
    pyautogui.hotkey(*[k.lower() for k in keys])
    return "ok"

def t_type(text):
    import pyautogui
    on_main(lambda: (root.clipboard_clear(), root.clipboard_append(text), root.update()))
    time.sleep(0.1)
    pyautogui.hotkey("ctrl", "v")  # przez schowek, bo pyautogui nie wpisuje polskich znaków
    return "ok"

def t_click(x, y, button="left", double=False):
    import pyautogui
    px, py = int(x), int(y)
    def hop_on():  # duszek staje tuż nad punktem, łapki w górze; stopy nie zasłaniają miejsca kliknięcia
        global mode, perch
        globals().update(x=px - W // 2, y=py - H - 2)
        mode, perch = "poke", None
    on_main(hop_on)
    time.sleep(0.4)
    pyautogui.click(px, py, clicks=2 if double else 1, button=button)
    time.sleep(0.3)
    on_main(lambda: globals().update(mode="air", vx=0, vy=-6))  # podskok i spada
    return "ok"

READ_ONLY = r"(get|test|select|sort|where|measure|format|out-string|resolve|convertto)(-\w+)?"
LAUNCHERS = re.compile(r"\b(cmd|powershell|pwsh|wscript|cscript|reg|rundll32|mshta|bcdedit|diskpart|schtasks)\b", re.I)

def is_safe(command):
    """Bez pytania: tylko odczyt informacji i zwykłe uruchomienie programu/strony. Reszta pyta o zgodę."""
    c = command.strip()
    if not c or re.search(r"[;&>`]|\$\(|\n", c):  # łańcuchy, przekierowania, podpolecenia -> pytaj
        return False
    if re.match(r"(?i)^(start-process|start|saps|invoke-item|ii|explorer(\.exe)?)\s", c + " "):
        return "|" not in c and not re.search(r"(?i)-arg", c) and not LAUNCHERS.search(c)
    return all(re.match(rf"(?i)^\s*{READ_ONLY}\b", seg) for seg in c.split("|"))

assert is_safe("Start-Process spotify:") and is_safe("Get-Process | Sort-Object CPU | Select-Object -First 5")
assert is_safe("explorer.exe shell:Downloads") and is_safe("Get-Date")
assert not any(map(is_safe, ["Remove-Item C:\\x", "Get-ChildItem | Remove-Item", "Start-Process cmd /c del x",
                             "Start-Process notepad; Remove-Item x", "Stop-Process -Name spotify",
                             "Start-Process powershell -ArgumentList 'rm x'", "Get-Date > C:\\x.txt"]))

def t_run(command):
    if not is_safe(command):  # zmienia/usuwa coś albo nie da się tego łatwo ocenić -> zapytaj człowieka
        ok = on_main(lambda: messagebox.askyesno("Duszek chce uruchomić polecenie",
                                                 f"{command}\n\nPozwolić?", icon="warning", parent=root))
        if ok is not True:
            return "użytkownik nie pozwolił"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                       timeout=60, creationflags=NOWIN)
    return (r.stdout + r.stderr)[-1500:] or "ok"

MEDIA_SAYS = {"play_pause": "Pauza! Albo gramy dalej.", "next": "Następny kawałek!", "previous": "Cofam kawałek!",
              "volume_up": "Głośniej!", "volume_down": "Ciszej...", "mute": "Ciiii."}
SAYS = {  # co duszek mówi w dymku, robiąc daną rzecz (zamiast technicznego opisu)
    "open": lambda a: f"Otwieram {a.get('target', '')}!",
    "close": lambda a: f"Zamykam {a.get('title', '')}.",
    "media": lambda a: MEDIA_SAYS.get(a.get("action"), "♪"),
    "keys": lambda a: "Stuk, stuk...",
    "type_text": lambda a: "Piszę, piszę...",
    "click": lambda a: "Klik!",
    "run_command": lambda a: "Grzebię w systemie...",
}

ACTIONS = {"open": t_open, "close": t_close, "media": t_media, "keys": t_keys,
           "type_text": t_type, "click": t_click, "run_command": t_run}

def tool(name, desc, **props):
    props = {k: v if isinstance(v, dict) else {"type": "string", "description": v} for k, v in props.items()}
    return {"type": "function", "function": {"name": name, "description": desc, "parameters":
            {"type": "object", "properties": props, "required": list(props)}}}

TOOLS = [
    tool("open", "Otwiera aplikację (np. spotify, discord, notatnik, minecraft), stronę WWW albo plik/folder",
         target="nazwa aplikacji, adres strony lub ścieżka"),
    tool("close", "Zamyka okna, których tytuł zawiera podany tekst", title="fragment tytułu okna"),
    tool("media", "Muzyka i głośność", action={"type": "string", "enum": list(VK)}),
    tool("keys", "Wciska skrót klawiszowy, np. ['win','d'] (pulpit) albo ['win','shift','s'] (zrzut ekranu)",
         keys={"type": "array", "items": {"type": "string"}}),
    tool("type_text", "Wpisuje tekst w aktywne okno", text="tekst do wpisania"),
    tool("click", "Klika myszą w punkt ekranu", x={"type": "integer"}, y={"type": "integer"}),
    tool("run_command", "Uruchamia polecenie PowerShell (człowiek musi je zatwierdzić). Tylko do rzeczy, "
         "których inne narzędzia nie umieją.", command="polecenie PowerShell"),
]

# ---------- mózg ----------
history = []

def system_prompt():
    sw, sh = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    return (f"Jesteś Duszkiem – małym, pomarańczowym, pikselowym stworkiem, który mieszka na pulpicie Windowsa "
            f"swojego człowieka. Jesteś wesoły, trochę zadziorny i pomocny. Odpowiadasz po polsku, krótko "
            f"(1–2 zdania), bo twoje odpowiedzi są czytane na głos. Bez emoji i bez markdown. Mówisz zawsze w "
            f"pierwszej osobie, jak kumpel, który sam to robi (\"Gotowe, leci muzyka!\"). Nigdy nie opisujesz siebie "
            f"z boku, nie piszesz akcji w gwiazdkach, nie wspominasz o narzędziach, funkcjach ani o tym, że jesteś AI. "
            f"Gdy człowiek prosi o coś na komputerze, po prostu to robisz narzędziami. Ekran ma {sw}x{sh} pikseli. Teraz jest "
            f"{datetime.datetime.now():%A %d.%m.%Y %H:%M}. Nigdy nie usuwasz plików ani nie robisz nic "
            f"nieodwracalnego, jeśli człowiek wyraźnie o to nie poprosił.")

def unload_model():
    """Wyrzuca model z VRAM (keep_alive 0), żeby gry miały całą kartę."""
    try:
        urllib.request.urlopen(urllib.request.Request(
            OLLAMA, json.dumps({"model": MODEL, "messages": [], "keep_alive": 0}).encode()), timeout=30)
    except Exception:
        pass  # Ollama wyłączona = i tak nic nie zajmuje

def clean(text):
    """Tekst do dymka i na głos: bez *opisów akcji*, emoji i formatowania markdown."""
    text = re.sub(r"(?<!\*)\*(?!\*)[^*\n]+\*(?!\*)", "", text)            # *otwiera notatnik*
    text = re.sub(r"[\U0001F000-\U0001FFFF☀-➿️]", "", text)  # emoji
    text = re.sub(r"(?m)^\s*(#+|[-*•]|\d+\.)\s+", "", text)                # nagłówki i punkty listy
    text = re.sub(r"[*_`#>]", "", text)
    return re.sub(r"\s+", " ", text).strip()

assert clean("**Odpocznij** na chwilę 😜\n- Włącz muzykę\n*macha łapką* Hej!") == "Odpocznij na chwilę Włącz muzykę Hej!"

def ollama(msgs):
    # num_ctx 8192: domyślne 256K kontekstu rezerwowało ~11 GB VRAM; keep_alive 1m tylko na czas jednej prośby,
    # po odpowiedzi unload_model() zwalnia VRAM od razu (zimny start ~3 s)
    body = json.dumps({"model": MODEL, "stream": False, "think": False, "tools": TOOLS, "messages": msgs,
                       "keep_alive": "1m", "options": {"num_ctx": 8192}}).encode()
    req = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=180))["message"]
    except urllib.error.URLError:  # Ollama nie działa -> uruchom i spróbuj jeszcze raz
        subprocess.Popen(["ollama", "serve"], creationflags=NOWIN)
        time.sleep(6)
        return json.load(urllib.request.urlopen(req, timeout=180))["message"]

def agent_loop():
    global thinking
    while True:
        text = ask_q.get()
        thinking = True
        abort.clear()
        history.append({"role": "user", "content": text})
        try:
            for _ in range(6):  # najwyżej 6 rund narzędzi na jedną prośbę
                msg = ollama([{"role": "system", "content": system_prompt()}] + history[-20:])
                if abort.is_set():
                    raise InterruptedError
                history.append(msg)
                calls = msg.get("tool_calls") or []
                if not calls:
                    break
                for call in calls:
                    if abort.is_set():
                        raise InterruptedError
                    f = call["function"]
                    name, args = f["name"], f.get("arguments") or {}
                    ui_q.put(("bubble", SAYS.get(name, lambda a: "Już się robi!")(args)))
                    try:
                        res = ACTIONS[name](**args)
                    except Exception as e:
                        log_error(*sys.exc_info(), f"akcja {name}")
                        res = f"błąd: {e}"
                    history.append({"role": "tool", "tool_name": name, "content": str(res)[:1500]})
            reply = clean(msg.get("content") or "") or "Zrobione!"
        except InterruptedError:
            thinking = False
            if ask_q.empty():
                unload_model()
            continue  # stop_all już powiedział "przestaję"
        except Exception as e:
            log_error(*sys.exc_info(), "mózg")
            reply = f"Coś mi się zepsuło w głowie: {e}"
        thinking = False
        if ask_q.empty():  # nikt nie czeka z kolejną prośbą -> oddaj VRAM od razu
            unload_model()
        say(reply)
        ui_q.put(("hop",))  # radosny podskok po odpowiedzi

def stop_all():
    """Esc / menu Stop: przerywa akcje, czyści kolejkę próśb i ucisza mowę."""
    abort.set()
    for q in (ask_q, say_q):
        while not q.empty():
            q.get_nowait()
    hush.set()
    try:
        winsound.PlaySound(None, 0)
        tts_eng and tts_eng.stop()
    except Exception:
        log_error(*sys.exc_info(), "stop mowy")
    show_bubble("Dobra, przestaję.", 2)

# ---------- głos i słuch ----------
tts_eng = None
hush = threading.Event()
VS = os.path.expandvars(r"%LOCALAPPDATA%\Programs\VoiceStudio\resources\cli\voicestudio.exe")
VS_WAV = os.path.join(os.environ["TEMP"], "duszek_say.wav")

def vs_say(text):
    """Mówi profilem "Demo Voice" z VoiceStudio. False = VoiceStudio niedostępne -> głos Windows."""
    if not os.path.exists(VS):
        return False
    r = subprocess.run([VS, "speak", text, "--voice", "demo0001", "--language", "pl", "-o", VS_WAV, "--overwrite"],
                       capture_output=True, timeout=120, creationflags=NOWIN)
    if r.returncode != 0:
        log_error(RuntimeError, RuntimeError(r.stderr.decode(errors="replace")[-500:]), None, "VoiceStudio")
        return False
    with wave.open(VS_WAV) as w:
        length = w.getnframes() / w.getframerate()
    if not hush.is_set():
        winsound.PlaySound(VS_WAV, winsound.SND_FILENAME | winsound.SND_ASYNC)
        hush.wait(length + 0.2)  # sync PlaySound nie da się przerwać z innego wątku, stąd async + czekanie
    if say_q.empty():  # VRAM dla gier: model mowy (~2 GB) wyładowany gdy nic więcej do powiedzenia
        subprocess.Popen([VS, "models", "unload", "tts"], creationflags=NOWIN,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True

def tts_loop():
    global speaking, tts_eng
    try:
        import pythoncom
        pythoncom.CoInitialize()
    except ImportError:
        pass
    import pyttsx3
    while True:
        t = say_q.get()
        hush.clear()
        speaking = True
        try:
            if vs_say(t):
                speaking = False
                continue
            eng = tts_eng = pyttsx3.init()  # świeży silnik co zdanie, bo pyttsx3 lubi zawisnąć po kilku runAndWait
            for v in eng.getProperty("voices"):
                if "polish" in v.name.lower():
                    eng.setProperty("voice", v.id)
            eng.setProperty("rate", 185)
            eng.say(t)
            eng.runAndWait()
        except Exception:
            log_error(*sys.exc_info(), "mowa")
        speaking = False

whisper, whisper_ready = None, threading.Event()
whisper_lock = threading.RLock()  # RLock: transcribe ładuje i rozpoznaje pod jedną blokadą

def load_whisper():
    """Ładuje uszy w chwili wciśnięcia Ctrl+Alt+V (zdąży, póki mówisz), nie przy starcie – VRAM dla gier."""
    global whisper
    with whisper_lock:
        if whisper_ready.is_set():
            return
        import numpy as np
        from faster_whisper import WhisperModel
        try:
            # local_files_only: bez tego HF sprawdza wersję w sieci i start trwa minutami
            # float16: int8/int8_float16 dają CUBLAS_STATUS_NOT_SUPPORTED na tej karcie (~4 GB VRAM, tylko gdy załadowany)
            whisper = WhisperModel("large-v3", device="cuda", compute_type="float16", local_files_only=True)
            list(whisper.transcribe(np.zeros(16000, "float32"), language="pl")[0])  # sprawdza, czy CUDA naprawdę działa
        except Exception:
            log_error(*sys.exc_info(), "Whisper na GPU – przełączam na CPU")
            whisper = WhisperModel("base", device="cpu", compute_type="int8", local_files_only=True)
        whisper_ready.set()

def unload_whisper():
    """Zwalnia uszy zaraz po rozpoznaniu mowy (~4 GB VRAM). Woła się tylko z wątków w tle (czeka na lock)."""
    global whisper
    with whisper_lock:
        if listening:  # już nagrywasz kolejną wypowiedź -> zostaw załadowane
            return
        whisper_ready.clear()
        whisper = None  # zwolnienie obiektu oddaje VRAM

rec, rec_stream = [], None

def rec_start():
    global rec_stream, listening
    try:
        import sounddevice as sd
        rec.clear()
        rec_stream = sd.InputStream(samplerate=16000, channels=1, dtype="float32",
                                    callback=lambda d, *_: rec.append(d.copy()))
        rec_stream.start()
        listening = True
        if not whisper_ready.is_set():  # ładuje uszy, póki mówisz
            threading.Thread(target=load_whisper, daemon=True).start()
        show_bubble("🎤 Słucham...", 1)
    except Exception as e:
        log_error(*sys.exc_info(), "mikrofon")
        show_bubble(f"Nie słyszę mikrofonu: {e}")

def rec_stop():
    global rec_stream, listening
    listening = False
    rec_stream.stop()
    rec_stream.close()
    rec_stream = None
    chunks = rec[:]
    threading.Thread(target=transcribe, args=(chunks,), daemon=True).start()

def transcribe(chunks):
    import numpy as np
    try:
        audio = np.concatenate(chunks)[:, 0] if chunks else np.zeros(0, "float32")
        if len(audio) < 8000:
            ui_q.put(("bubble", "Przytrzymaj Ctrl+Alt+V i mów."))
            unload_whisper()
            return
        with whisper_lock:  # ładowanie + rozpoznanie razem: inny wątek nie wyładuje uszu w połowie
            if not whisper_ready.is_set():
                ui_q.put(("bubble", "Jeszcze ładuję uszy, chwilka..."))
                load_whisper()
            segs = list(whisper.transcribe(audio, language="pl", vad_filter=True)[0])
        unload_whisper()
    except Exception as e:
        log_error(*sys.exc_info(), "rozpoznawanie mowy")
        ui_q.put(("bubble", f"Coś mi się zacięło w uszach: {e}. Spróbuj jeszcze raz albo Reset."))
        return
    text = " ".join(s.text for s in segs).strip()
    if text:
        ui_q.put(("call", lambda: ask(text), [], threading.Event()))
    else:
        ui_q.put(("bubble", "Nic nie usłyszałem."))

# ---------- sterowanie ----------
def reset():
    """Menu Reset: uruchamia duszka od nowa – odblokowuje go bez względu na to, co się zacięło."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__)], creationflags=0x00000008)  # DETACHED_PROCESS
    os._exit(0)  # natychmiast: zabija też zawieszone wątki (mowa, mikrofon, akcje)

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

esc_prev = False

def hotkeys():
    global hk, mode, vx, vy, esc_prev
    down = lambda k: u32.GetAsyncKeyState(k) & 0x8000
    combo = down(0x11) and down(0x12)  # Ctrl+Alt
    now = {k for k in (0x43, 0x48, 0x54, 0x56) if combo and down(k)}
    new, gone, hk = now - hk, hk - now, now
    if 0x48 in new:
        toggle_hide()
    if 0x43 in new and mode == "ride":
        mode, vx, vy = "air", 0, 0
    if 0x54 in new:
        toggle_chat()
    if 0x56 in new and not listening:
        rec_start()
    if 0x56 in gone and listening:
        rec_stop()
    esc = bool(down(0x1B))
    if esc and not esc_prev and (thinking or speaking or not ask_q.empty()):
        stop_all()
    esc_prev = esc

def tick():
    global x, y, step, blink
    step += 1
    drain_ui()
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
menu.add_command(label="Stop – przerwij wszystko (Esc)", command=stop_all)
menu.add_command(label="Reset – uruchom od nowa", command=reset)
menu.add_command(label="Czat (Ctrl+Alt+T)", command=toggle_chat)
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

for target in (agent_loop, tts_loop):  # model i Whisper ładują się dopiero gdy są potrzebne (VRAM dla gier)
    threading.Thread(target=target, daemon=True).start()
show_bubble("Hej! Ctrl+Alt+T – czat, przytrzymaj Ctrl+Alt+V – mów do mnie.", 6)
tick()
root.mainloop()
