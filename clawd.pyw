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
import ctypes, datetime, json, math, os, queue, random, re, shutil, subprocess, sys, threading, time, traceback, urllib.request, wave, webbrowser, winsound
import tkinter as tk
from tkinter import font as tkfont, messagebox, scrolledtext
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
LEG_HOME, LEG_IN, LEG_WIDE = (2, 4, 9, 11), (3, 5, 8, 10), (1, 4, 9, 12)  # kolumny czterech nóg: zwykle, bliżej środka, w rozkroku
LEG_SIDE = ((4, 5), (6, 8), (9, 11), (12, 13))  # nogi widziane z boku, przy laptopie

def blocks(rows):
    """Łączy kratki tego samego koloru w prostokąty (x0, y0, x1, y1, znak), żeby było mniej do rysowania."""
    out = []
    for j, row in enumerate(rows):
        for m in re.finditer(r"([^.])\1*", row):
            above = next((k for k, o in enumerate(out) if (o[0], o[2], o[3], o[4]) == (m.start(), m.end(), j, m[1])), None)
            if above is None:
                out.append((m.start(), j, m.end(), j + 1, m[1]))
            else:
                out[above] = (*out[above][:3], j + 1, m[1])
    return out

assert blocks(["XX.K", "XX.."]) == [(0, 0, 2, 2, "X"), (3, 0, 4, 1, "K")]

S = 6  # rozmiar piksela
W, H = 14 * S, 15 * S  # 15 wierszy: 10 na duszka + miejsce na znak zapytania nad głową
PAD = 100  # przezroczysty zapas wokół duszka na zwis, plask i konfetti; stały, bo przy zmianie rozmiaru okna Windows mignie czernią
KEY = "#ff00fe"  # kolor przezroczysty
COL = {"X": "#d97757", "K": "#1a1a1a", "L": "#a8a8a8", "D": "#b8613f", "G": "#8ab4f8", "H": "#d4e6ff", "B": "#6f6f6f",
       "N": "#5a5a5a", "Q": "#e8683a",  # N = szary duszek w kłopocie, Q = pomarańczowy znak zapytania
       "R": "#e8453c", "Y": "#f5c542", "T": "#3ec9a7", "W": "#ffffff", "P": "#ff9bb0", "V": "#5b3fa0", "S": "#8a5a2b", "C": "#3b5fb0", "E": "#8b5cc4", "F": "#dfe8ff",
       "J": "#4a4a5c", "A": "#3b8fd0", "M": "#4fa35a", "U": "#b3322b"}  # R/Y/T = stożek z konfetti, W = dymek po strzale, P = rumieniec
CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ustawienia", "duszek.json")  # język i skórka; brak pliku = pierwsze uruchomienie
OLD_CFG = os.path.expanduser("~/.claude/duszek.json")  # starsze miejsce zapisu
cfg = {}
for _f in (CFG, OLD_CFG):
    try:
        cfg = json.load(open(_f, encoding="utf-8"))
        break
    except Exception:
        pass
first_run = not (os.path.exists(CFG) or os.path.exists(OLD_CFG))
setup_pos = None  # gdy okno ustawień jest otwarte: gdzie duszek siedzi i macha
lang, sound_on = cfg.get("lang", "pl"), cfg.get("sound", True)
volume = max(0, min(10, int(cfg.get("volume", 7))))  # głośność efektów 0-10
TXT = {
    "pl": dict(stop="Stop – przerwij wszystko (Esc)", reset="Reset – uruchom od nowa", chat="Czat (Ctrl+Alt+T)",
               ride="Jedź na kursorze (Ctrl+Alt+C zejdź)", sleep="Drzemka / pobudka", hide="Schowaj (Ctrl+Alt+H)",
               q="Pokaż „?” (podgląd na 6 s)", conf="Konfetti 🎉 (podgląd)", settings="Ubranie i ustawienia…", close="Zamknij",
               greet="Co dziś zrobimy?", sound="Dźwięki", vol="Głośność", mute="Wycisz", unmute="Włącz", wear="Ubranie", rnd="Losuj strój", ok="Start", pl="Polski (Domyślny)", en="Angielski"),
    "en": dict(stop="Stop – cancel everything (Esc)", reset="Reset – restart", chat="Chat (Ctrl+Alt+T)",
               ride="Ride the cursor (Ctrl+Alt+C to get off)", sleep="Nap / wake up", hide="Hide (Ctrl+Alt+H)",
               q="Show “?” (6 s preview)", conf="Confetti 🎉 (preview)", settings="Outfit and settings…", close="Quit",
               greet="What shall we do today?", sound="Sounds", vol="Volume", mute="Mute", unmute="Unmute", wear="Outfit", rnd="Random outfit", ok="Start", pl="Polish (Default)", en="English"),
}
# Garderoba: miejsce -> (nazwa pl, en, {rzecz: (pl, en)}); pierwsza rzecz jest domyślna
WEAR = {
    "head": ("Głowa", "Head", {"none": ("nic", "none"), "wizard": ("czarodziej", "wizard"), "crown": ("korona", "crown"), "santa": ("mikołaj", "santa"),
                               "cap": ("czapka", "cap"), "tophat": ("cylinder", "top hat"), "phones": ("słuchawki", "headphones"), "cat": ("kocie uszy", "cat ears")}),
    "face": ("Oczy", "Eyes", {"none": ("nic", "none"), "glasses": ("okulary", "glasses"), "shades": ("ciemne", "shades")}),
    "neck": ("Szyja", "Neck", {"none": ("nic", "none"), "scarf": ("szalik", "scarf"), "bow": ("muszka", "bow tie"), "cape": ("peleryna", "cape")}),
    "hand": ("Łapka", "Hand", {"none": ("nic", "none"), "wand": ("różdżka", "wand"), "flower": ("kwiatek", "flower"), "mug": ("kubek", "mug")}),
    "color": ("Kolor", "Color", {"orange": ("pomarańcz", "orange"), "blue": ("niebieski", "blue"), "green": ("zielony", "green"),
                                 "pink": ("różowy", "pink"), "purple": ("fioletowy", "purple"), "gold": ("złoty", "gold")}),
}
FUR = {"orange": ("#d97757", "#b8613f"), "blue": ("#5b9bd5", "#437cb0"), "green": ("#6fb36b", "#539150"),
       "pink": ("#e58aa8", "#c26a88"), "purple": ("#9b7fd1", "#7b60b0"), "gold": ("#e0b040", "#b98c28")}  # kolor ciała i cienia boku

_worn = cfg.get("outfit")
if not isinstance(_worn, dict):  # ustawienia sprzed garderoby: skórka Wizard = kapelusz + różdżka
    _worn = {"head": "wizard", "hand": "wand"} if cfg.get("skin") == "wizard" else {}
outfit = {k: _worn.get(k) if _worn.get(k) in items else next(iter(items)) for k, (_, _, items) in WEAR.items()}

def rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]

fur = rgb(FUR[outfit["color"]][0]) + rgb(FUR[outfit["color"]][1])  # aktualny kolor ciała i cienia; płynnie dąży do wybranego
Z_ART = blocks(["XXXXX", "...X.", "..X..", ".X...", "XXXXX"])
HATS = {  # (wiersze, ile ostatnich wierszy zachodzi na głowę); reszta stoi nad nią, najwyżej 5 wierszy
    "wizard": (["......VV......", ".....VVVV.....", "....VVYVVV....", "....VVVVVV....", ".VVVVVVVVVVVV."], 0),
    "crown": (["...Y..YY..Y...", "...YYYYYYYY...", "...YRYTTYRY..."], 0),
    "santa": (["......RRRR....", ".....RRRRRR...", "....RRRRRRRWW.", "...RRRRRRRRWW.", "..WWWWWWWWWW.."], 0),
    "cap": (["....AAAAAA....", "...AAAWWAAA...", "..AAAAAAAACCCC"], 0),
    "tophat": (["....JJJJJJ....", "....JJJJJJ....", "....JJJJJJ....", "....RRRRRR....", "..JJJJJJJJJJ.."], 0),
    "phones": (["..JJJJJJJJJJ..", ".J..........J.", "TT..........TT", "TT..........TT"], 3),
    "cat": (["..X........X..", "..XPX....XPX.."], 0),
}
assert set(HATS) == set(WEAR["head"][2]) - {"none"} and set(FUR) == set(WEAR["color"][2])
assert all(len(r) == 14 and set(r) <= set(COL) | {"."} for rows, _ in HATS.values() for r in rows) and all(len(r) - n <= 5 for r, n in HATS.values())

HAT_ART = {k: (blocks(rows), len(rows)) for k, (rows, _) in HATS.items()}

def T(k):
    return TXT[lang][k]

def L(pl, en):
    """Tekst w wybranym języku (tylko pl/en, więc zwykły wybór zamiast słowników)."""
    return pl if lang == "pl" else en

LUCIDE = {  # ikony z lucide.dev (licencja ISC), siatka 24x24, kreska 2: ścieżki SVG rysowane łamanymi
    "x": ["M18 6 6 18", "m6 6 12 12"],
    "chevron-down": ["m6 9 6 6 6-6"],
    "arrow-up": ["m5 12 7-7 7 7", "M12 19V5"],
    "arrow-down": ["M12 5v14", "m19 12-7 7-7-7"],
    "refresh-cw": ["M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8", "M21 3v5h-5",
                   "M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16", "M8 16H3v5"],
}

def svg_polylines(d):
    """Minimalny parser ścieżek SVG (M L H V A Z, także względne) -> lista łamanych."""
    tk_ = re.findall(r"[MmLlHhVvAaZz]|-?\d*\.?\d+", d)
    i, cur, start, out, poly, cmd = 0, (0.0, 0.0), (0.0, 0.0), [], [], None
    def num():
        nonlocal i
        i += 1
        return float(tk_[i - 1])
    while i < len(tk_):
        if tk_[i].isalpha():
            cmd = tk_[i]
            i += 1
            if cmd in "Zz":
                poly.append(start)
                continue
        rel, c = cmd.islower(), cmd.upper()
        ox, oy = cur if rel else (0.0, 0.0)
        if c == "H":
            nx, ny = num() + ox, cur[1]
        elif c == "V":
            nx, ny = cur[0], num() + oy
        elif c == "A":
            rx, ry, _, fa, fs = abs(num()), abs(num()), num(), int(num()), int(num())
            nx, ny = num() + ox, num() + oy
            (x1, y1), dx, dy = cur, (cur[0] - nx) / 2, (cur[1] - ny) / 2
            k = dx * dx / rx ** 2 + dy * dy / ry ** 2
            if k > 1:
                rx, ry = rx * k ** .5, ry * k ** .5
            den = rx ** 2 * dy ** 2 + ry ** 2 * dx ** 2
            co = (max(0.0, rx ** 2 * ry ** 2 - den) / den) ** .5 * (-1 if fa == fs else 1)
            cxp, cyp = co * rx * dy / ry, -co * ry * dx / rx
            ccx, ccy = cxp + (x1 + nx) / 2, cyp + (y1 + ny) / 2
            t1 = math.atan2((dy - cyp) / ry, (dx - cxp) / rx)
            dt = math.atan2((-dy - cyp) / ry, (-dx - cxp) / rx) - t1
            if fs == 0 and dt > 0:
                dt -= 2 * math.pi
            elif fs == 1 and dt < 0:
                dt += 2 * math.pi
            poly += [(ccx + rx * math.cos(t1 + dt * j / 12), ccy + ry * math.sin(t1 + dt * j / 12)) for j in range(1, 13)]
            cur = (nx, ny)
            continue
        else:
            nx, ny = num() + ox, num() + oy
            if c == "M":
                if poly:
                    out.append(poly)
                poly, start, cmd = [], (nx, ny), "l" if rel else "L"
        poly.append((nx, ny))
        cur = (nx, ny)
    return out + [poly]

def lucide(cv, name, cx, cy, size, color, tags=()):
    """Rysuje ikonę Lucide na canvasie (środek cx, cy; bok size px) z polem kliku w kolorze tła czatu."""
    k = size / 24
    cv.create_rectangle(cx - size / 2 - 3, cy - size / 2 - 3, cx + size / 2 + 3, cy + size / 2 + 3, fill="#1e1e1e", width=0, tags=tags)
    for d in LUCIDE[name]:
        for pl in svg_polylines(d):
            pts = [v for px_, py_ in pl for v in (cx + (px_ - 12) * k, cy + (py_ - 12) * k)]
            cv.create_line(*pts, fill=color, width=max(1.5, 2 * k), capstyle="round", joinstyle="round", tags=tags)

RATE = 22050

def _snd(*parts):
    """Chiptune'owy dźwięk w pamięci: części (f0, f1, czas, głośność, kształt) sklejone w jeden WAV; kształt sq/tri/noise."""
    import io, array
    buf = array.array("h")
    for part in parts:
        f0, f1, dur, vol, shape = part[:5]
        curve = part[5] if len(part) > 5 else 1  # krzywa zaniku: im wyższa, tym ostrzejszy atak i szybszy zanik
        n, ph, lp = int(RATE * dur), 0.0, 0.0
        for i in range(n):
            ph += 2 * math.pi * (f0 + (f1 - f0) * i / n) / RATE
            if shape == "noise":
                v = random.uniform(-1, 1)
            elif shape == "crackle":  # szelest papieru: rzadkie losowe trzaski, lekko wygładzone
                lp += .5 * ((random.uniform(-1, 1) if random.random() < .3 else 0) - lp)
                v = lp * 2
            elif shape == "sq":
                v = 1.0 if math.sin(ph) >= 0 else -1.0
            else:
                v = 2 / math.pi * math.asin(math.sin(ph))
            buf.append(int(32767 * vol * volume / 10 * max(-1, min(1, v)) * (1 - i / n) ** curve))
    out = io.BytesIO()
    with wave.open(out, "wb") as w_:
        w_.setnchannels(1)
        w_.setsampwidth(2)
        w_.setframerate(RATE)
        w_.writeframes(buf.tobytes())
    return out.getvalue()

def build_snd():
    """Generuje efekty od nowa (po zmianie głośności)."""
    global SND
    glitter = []  # drobne miękkie "brzdęki" opadających błyszczących papierków
    for _ in range(9):
        f = random.randint(2200, 4200)
        glitter += [(f, f * .9, .05, .07, "tri", 2), (0, 0, random.uniform(.03, .09), 0, "sq")]
    SND = {
        "confetti": _snd((0, 0, .04, .7, "noise", 4), (170, 50, .11, .55, "tri", 2),  # trzask + głuchy huk strzału
                         (0, 0, .5, .35, "crackle", 1.3), *glitter),  # szelest sypiącego się konfetti i błyski
        "grab": _snd((500, 750, .05, .25, "sq")),
        "throw": _snd((300, 1000, .14, .22, "tri")),
        "land": _snd((200, 90, .08, .3, "sq")),
        "splat": _snd((0, 0, .1, .35, "noise"), (160, 40, .18, .35, "sq")),
        "pop": _snd((0, 0, .05, .4, "noise"), (900, 200, .07, .25, "sq")),
        "tada": _snd((523, 523, .09, .22, "sq"), (659, 659, .09, .22, "sq"), (784, 784, .09, .22, "sq"), (1047, 1047, .22, .22, "sq")),
        "worried": _snd((440, 330, .15, .3, "tri"), (330, 230, .25, .3, "tri")),
        "open": _snd((400, 800, .09, .22, "sq")),
        "close": _snd((800, 400, .09, .22, "sq")),
        "msg": _snd((880, 880, .05, .22, "sq"), (1175, 1175, .09, .22, "sq")),
        "step": _snd((140, 100, .03, .16, "sq")),
        "step2": _snd((110, 80, .03, .16, "sq")),
        "bump": _snd((0, 0, .04, .25, "noise"), (130, 70, .07, .25, "sq")),
        "key": _snd((0, 0, .02, .18, "noise")),
        "hello": _snd((660, 660, .07, .22, "sq"), (880, 880, .07, .22, "sq"), (660, 660, .07, .22, "sq"), (990, 990, .12, .22, "sq")),
    }

    # winsound nie gra asynchronicznie z pamięci (RuntimeError), więc dźwięki leżą w plikach w katalogu tymczasowym
    os.makedirs(SND_DIR, exist_ok=True)
    for name, data in SND.items():
        try:
            open(os.path.join(SND_DIR, name + ".wav"), "wb").write(data)
        except OSError:
            pass

SND_DIR = os.path.join(os.environ.get("TEMP", "."), "clawd_sfx")
SND, sfx_until = {}, 0.0
build_snd()

def sfx(name, low=False):
    """Krótki dźwięk; pomijany przy wyciszeniu i gdy duszek właśnie mówi (żeby nie przerwać głosu). low = drobiazg (kroki): nie przerywa innego dźwięku."""
    global sfx_until
    if sound_on and volume and not speaking and not (low and time.time() < sfx_until):
        sfx_until = time.time() + len(SND[name]) / (RATE * 2)
        try:
            winsound.PlaySound(os.path.join(SND_DIR, name + ".wav"), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            pass

def save_cfg():
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    json.dump({"lang": lang, "outfit": outfit, "sound": sound_on, "volume": volume}, open(CFG, "w", encoding="utf-8"))

NIGHTCAP = ["...CCCCCC.....", "..CCCCCWCCCC..", ".CCWCCCCCCCWC.", "CCFFFFFFFFFF.."]  # niebieska czapka do spania: białe kropki, jasne rondo, po lewej zwisa ogon z pomponem
NIGHTCAP_ART = (blocks(NIGHTCAP), len(NIGHTCAP))

art = {}  # aktualne ułożenie części ciała; goals() mówi, dokąd mają dojść, settle() płynnie je tam prowadzi
SOFT = dict(armL=.03, armR=.03, leg0=.03, leg1=.03, leg2=.03, leg3=.03, up0=.03, up1=.03, tap=.03, eyes=.025, mouth=.03,
            look=.06, side=.07, sleep=.12, flow=.09, face=.07, help=.07, cone=.06)  # czas dochodzenia w sekundach (reszta .045)

def goals(tt):
    """Docelowe ułożenie części ciała w chwili tt (w krokach). Łapki: -1 w dół, 0 na boki, 1 w górę; reszta zwykle 0..1."""
    osc = lambda period: .5 - .5 * math.cos(2 * math.pi * tt / period)  # płynnie 0..1..0
    legs = lambda a, b, k: [p + (q - p) * k for p, q in zip(a, b)]
    d, leg, up = 1 if dx > 0 else -1, LEG_HOME, (0, 0)
    talk = osc(4) if speaking else 0
    g = dict(armL=0, armR=0, look=gaze, eyes=0 if blink or asleep else 1, mouth=talk, flat=0, tall=0, side=0, tap=0, lap=lap, help=0, cone=0, puff=0,
             joy=0, flash=0, sleep=1 if asleep else 0, item=0 if party_t or lap or asleep else 1, flow=0, face=d, lift=1 if mode == "air" and vy > 14 else 0)
    if mode == "hang" or mode == "drag" and hang_grab:
        g.update(armL=1, armR=1, look=0)
        leg = legs(LEG_HOME, LEG_IN, osc(16))
    elif mode in ("drag", "air") or step == hit:  # wierzga łapkami i nogami, oczy patrzą w stronę lotu
        k = osc(4)
        g.update(armL=k, armR=1 - k, look=(vx > 0) - (vx < 0) if mode == "air" else 0, mouth=0, flow=-d if mode == "air" else 0)
        leg = legs(LEG_HOME, LEG_WIDE, k)
    elif mode == "poke":  # skacze na miejsce kliknięcia: łapki w górze, nogi rozstawione
        g.update(armL=1, armR=1, look=0, mouth=1)
        leg = LEG_WIDE
    elif mode == "ride":
        g.update(armL=1, armR=1, look=0, flat=1)
    elif land:  # spłaszczony po lądowaniu
        g.update(armL=-1, armR=-1, look=0, flat=1, mouth=0)
        leg = LEG_WIDE
    elif asleep:
        g.update(armL=-1, armR=-1, look=0, flat=1, mouth=0)
    elif party_t:  # trzyma stożek, a po strzale obie łapki w górze i radosna minka
        hold = party_t > 48
        g.update(armL=0 if hold else 1, armR=1, look=1 if hold else 0, mouth=0, cone=1, joy=0 if hold else 1, puff=1 if 42 < party_t <= 48 else 0)
        leg = legs(LEG_HOME, LEG_IN, osc(8))
    elif trouble:
        g.update(look=0, mouth=0, help=1)
    elif lap:  # siedzi bokiem i stuka; ekran rozbłyska przy pisaniu
        g.update(look=0, mouth=0, side=1, face=-1, tap=osc(6) if lap == 5 else 0, flash=osc(15) ** 3 if lap == 5 else 0)
    elif walking:  # pary nóg na zmianę: jedna w górze idzie do przodu, druga na ziemi zostaje w tyle
        k, leg, up = osc(8), list(LEG_HOME), [0, 0]
        for p in (0, 1):
            u = (tt / 8 + p / 2) % 1 * 2
            if u < 1:
                up[p] = math.sin(math.pi * u)
            sway = -.8 * math.cos(math.pi * u) * d
            for i in (p, p + 2):
                leg[i] = max(2, min(leg[i] + sway, 11))
        g.update(armL=-k, armR=k - 1, look=d, flow=-d)
    elif idle == "look":
        g.update(look=-1 if (pause // 10) % 2 else 1)
    elif idle == "stretch":
        g.update(armL=1, armR=1, look=0, tall=1, eyes=1 if (pause // 6) % 3 else 0)
    elif idle == "wave":  # z czymś w prawej łapce macha lewą
        g.update({"armL" if outfit["hand"] != "none" else "armR": osc(6), "look": 1})
    elif idle == "dance":
        k = .5 - .5 * math.sin(tt * .52)  # w rytm przechyłu z motion()
        g.update(armL=k, armR=1 - k, look=2 * k - 1, mouth=1)
        leg = legs(LEG_HOME, LEG_IN, k)
    elif idle == "jump":
        fly = 4 <= (tt - step - pause) % 16 < 11
        g.update(armL=1 if fly else -1, armR=1 if fly else -1, look=0, mouth=1 if fly else talk)
        leg = LEG_WIDE if fly else LEG_HOME
    elif idle == "sit":
        g.update(armL=-1, armR=-1, flat=1)
    if not g["side"]:  # przodem (kłopot, drzemka, konfetti) laptop się chowa
        g["lap"] = 0
    g.update({f"leg{i}": v for i, v in enumerate(leg)}, up0=up[0], up1=up[1])
    return g

def settle(tt, dt):
    """Przesuwa każdą część ciała i kolor futra o kawałek w stronę celu (dt w sekundach)."""
    for k, v in goals(tt).items():
        a = art.get(k, v)
        a += (v - a) * (1 - math.exp(-dt / SOFT.get(k, .045)))
        art[k] = v if abs(v - a) < .003 else a
    want = rgb(FUR[outfit["color"]][0]) + rgb(FUR[outfit["color"]][1])
    for i, v in enumerate(want):
        fur[i] += (v - fur[i]) * (1 - math.exp(-dt / .1))
    grey = rgb(COL["N"])
    for ch, part in (("X", fur[:3]), ("D", fur[3:])):  # szarzeje, gdy ma problem
        COL[ch] = tint(part, grey, art["help"])

def tint(a, b, k):
    return "#%02x%02x%02x" % tuple(round(p + (q - p) * k) for p, q in zip(a, b))

def rig(tt):
    """Duszek z ubraniem jako lista prostokątów (x0, y0, x1, y1, kolor) w kratkach 14x15, od tyłu do przodu; położenia mogą być ułamkowe."""
    A, out = art, []
    s, flat, z = A["side"], A["flat"], A["sleep"]
    mix = lambda a, b, k: a + (b - a) * k

    def add(x0, y0, x1, y1, col, k=1, cx=None, cy=None):
        """k < 1 zmniejsza prostokąt wokół (cx, cy), domyślnie wokół jego środka."""
        if k < 1:
            cx, cy = (x0 + x1) / 2 if cx is None else cx, (y0 + y1) / 2 if cy is None else cy
            x0, x1, y0, y1 = cx + (x0 - cx) * k, cx + (x1 - cx) * k, cy + (y0 - cy) * k, cy + (y1 - cy) * k
        if x1 - x0 > .03 and y1 - y0 > .03:
            out.append((x0, y0, x1, y1, COL.get(col, col)))

    b = 6 - A["tall"]  # wiersz 0 ciała
    t = b + flat  # czubek głowy
    left, right, bottom = mix(2 - flat, 4, s), mix(12 + flat, 12, s), mix(b + 7, 14, s)
    r = A["armR"]
    h = b + 3 + (-2 * r if r > 0 else -r)  # wiersz prawej łapki
    neck, head, hand, flow = outfit["neck"], outfit["head"], outfit["hand"], A["flow"]
    flap = .5 + .5 * math.sin(tt * math.pi / 2)
    held = lambda x0, y0, x1, y1, col: add(x0, h + y0, x1, h + y1, col, A["item"], 13, h + 1)

    # za plecami
    if neck == "cape":
        x0, x1 = mix(1, 4, s), mix(13, 14, s)
        add(x0, b + 2, x1, b + 8, "R")
        add(mix(2, 4, s), b + 2, x1 - 1, b + 8, "U")
        if abs(flow) > .03:  # łopocze za duszkiem
            add(*((1 + flow, b + 5 - flap, 1, b + 8 - flap) if flow < 0 else (13, b + 5 - flap, 13 + flow, b + 8 - flap)), "R")
    if z > .5:  # ogon czapki do spania z pomponem
        k = 2 * z - 1
        add(1 - k, t, 1, t + 1, "C")
        add(2 - 2 * k, t + 1, 2, t + 3, "F")
    if hand == "mug":  # para
        for i, w in ((12, math.sin(tt * math.pi / 8)), (13, -math.sin(tt * math.pi / 8))):
            held(i, -4.5 + w / 2, i + 1, -3.5 + w / 2, "F")
    grow = abs(2 * z - 1)  # przy zasypianiu jedna czapka się chowa, a druga wyrasta
    shapes, n = NIGHTCAP_ART if z > .5 else HAT_ART.get(head, ((), 0))
    if z > .5 or head != "phones":
        turn = 1 if z > .5 else A["face"] if head == "cap" else -A["face"] if head == "santa" else 1  # daszek patrzy tam, gdzie duszek, a pompon zwisa z tyłu
        turn = math.copysign(max(abs(turn), .12), turn)
        for x0, y0, x1, y1, ch in shapes:
            x0, x1 = sorted((7 + (x0 - 7) * turn + s, 7 + (x1 - 7) * turn + s))
            add(x0, t - A["lift"] - (n - y0) * grow, x1, t - A["lift"] - (n - y1) * grow, ch)
    if hand == "wand":
        held(12, -5, 13, 2, "S")
    elif hand == "flower":
        held(12, -3, 13, 2, "M")

    # ciało
    def arm(a):
        """Łapka: początek zewnętrznej kratki, jej góra i dół, góra i dół kratki przy ciele."""
        return (0, 3 - 3 * a, 5 - 3 * a, 3 - 2 * a, 5 - 3 * a) if a > 0 else (-a, 3 - a, 5 - a, 3 - a, 5 - a)
    ox, oy0, oy1, iy0, iy1 = arm(r)
    add(12, b + iy0, mix(13, 12, s), b + iy1, "X")
    add(mix(13, 12, s), b + oy0, mix(14 - ox, 12, s), b + oy1, "X")
    for i, (a0, a1) in enumerate(LEG_SIDE):
        add(mix(A[f"leg{i}"], a0, s), bottom - .3, mix(A[f"leg{i}"] + 1, a1, s), 15 - A["up0" if i % 2 == 0 else "up1"] * (1 - s), "D" if i == 3 and s > .5 else "X")
    add(left, t, right, bottom, "X")
    add(12, t, 12 + s, bottom, "D")
    if A["lap"] > .03:  # laptop wysuwa się zza lewej krawędzi
        for x0, y0, x1, y1, ch in LAPTOP_ART:
            x0, x1 = max(0, x0 + A["lap"] - 5), x1 + A["lap"] - 5
            add(x0, y0, x1, y1, tint(rgb(COL["G"]), rgb(COL["H"]), A["flash"]) if ch == "G" else ch)
    ox, oy0, oy1, iy0, iy1 = arm(A["armL"])
    tap = 11 + A["tap"]  # przy laptopie lewa łapka stuka na przemian w górne i dolne klawisze
    add(mix(ox, 2, s), mix(b + oy0, tap, s), mix(1, 3, s), mix(b + oy1, tap + 1, s), "X")
    add(mix(1, 3, s), mix(b + iy0, tap, s), mix(2, 4, s), mix(b + iy1, tap + 1, s), "X")

    # buzia
    eyes, joy, look = A["eyes"], A["joy"], A["look"]
    for x0 in (3, 9):  # fioletowe cienie pod zamkniętymi oczami i rumieńce radości
        add(x0, b + 4, x0 + 2, b + 5, "E", max(0, 2 * z - 1))
        add(x0, b + 3, x0 + 2, b + 4, "P", joy)
    lenses, dark = (mix(2, 4, s), mix(9, 8, s)) if outfit["face"] != "none" and z < .5 else (), outfit["face"] == "shades"
    for x0 in lenses:
        add(x0, b + 1, x0 + 3, b + 4, "F", grow)
    if joy < .5:
        for shut, wide in ((3, 3 + look), (9, 10 + look)):  # zamknięte oko to kreska na dwie kratki, otwarte to słupek
            side_x = 5 if shut == 3 else 8
            x0, x1 = mix(mix(shut, wide, eyes), side_x, s), mix(mix(shut + 2, wide + 1, eyes), side_x + 1, s)
            add(x0, b + 4 - (1 + eyes) * (1 - 2 * joy), x1, b + 4, "K")
    else:  # oczy-łuki "^ ^"
        for i, j in ((4, 1), (9, 1), (3, 2), (5, 2), (8, 2), (10, 2)):
            k = 2 * joy - 1
            add(i, b + 3 - (3 - j) * k, i + 1, b + 3 - (2 - j) * k, "K")
    my, m = b + 5 - (neck not in ("none", "cape")), max(A["mouth"], joy) * (1 - s)  # szalik i muszka podnoszą buzię o wiersz
    add(6, my + .5 - m / 2, 8, my + .5 + m / 2, "K")
    for i in (5, 8):  # kąciki uśmiechu
        add(i, my - joy, i + 1, my, "K", joy)
    for x0 in lenses:
        add(x0, b + 1, x0 + 3, b + 2, "J", grow)
        if dark:
            add(x0, b + 2, x0 + 3, b + 4, "K", grow)
            k = tt % 70 / 6
            if k < 1:  # błysk przesuwa się po szkłach
                add(x0 + 2 * k, b + 3 - k, x0 + 2 * k + 1, b + 4 - k, "W", math.sin(math.pi * k))
    if lenses:
        add(lenses[0] + 3, b + 2, lenses[1], b + 3, "J", grow)

    # szyja
    if neck == "scarf":
        for i in range(2, 12):
            add(i + s, b + 5, i + s + 1, b + 6, "R" if i % 4 < 2 else "W")
        k = 1 - abs(flow)
        for i, y0, ch in ((3, 6, "R"), (3, 7, "W"), (4, 6, "R"), (4, 7, "W")):
            add(i + s, b + 6 + (y0 - 6) * k, i + s + 1, b + 6 + (y0 - 5) * k, ch)
        for n, ch in ((1, "R"), (2, "W")):  # koniec szalika powiewa z tyłu
            y0, k = b + 5 - (flap if n == 2 else 0) - A["lift"], abs(flow)
            add(*((2 - n * k, y0, 2 - (n - 1) * k, y0 + 1) if flow < 0 else (12 + (n - 1) * k, y0, 12 + n * k, y0 + 1)), ch)
    elif neck == "bow":
        add(4 + s, b + 5, 10 + s, b + 6, "R")
        add(6 + s, b + 5, 8 + s, b + 6, "U")
        for i in (4, 9):
            add(i + s, b + 4, i + s + 1, b + 7, "R")

    if head == "phones" and z < .5:  # z boku: pałąk nad głową i jedna słuchawka z tyłu, za oczami
        add(mix(2, 4, s), t - grow, mix(12, 13, s), t, "J")
        for x0, x1, y0, y1, ch in ((1, 2, 0, 1, "J"), (0, 2, 1, 3, "T")):
            add(mix(x0, 4, s), t + y0, mix(x1, 4, s), t + y1, ch, grow)
        add(mix(12, 11, s), t, 13, t + 1, "J", grow)
        add(mix(12, 11, s), t + 1, mix(14, 13, s), t + 3, "T", grow)

    # rzecz w prawej łapce jedzie razem z łapką
    if hand == "wand":
        k = max(0, math.sin(math.pi * (tt % 60) / 10)) if tt % 60 < 10 else 0
        held(12, -6, 13, -5, tint(rgb(COL["Y"]), rgb(COL["W"]), k))
        for i, j in ((12, -7), (11, -6), (13, -6)):
            add(i, h + j, i + 1, h + j + 1, "Y", k * A["item"])
    elif hand == "flower":
        held(11, -4, 14, -3, "P")
        held(12, -5, 13, -2, "P")
        held(12, -4, 13, -3, "Y")
    elif hand == "mug":
        held(12, -3, 14, -2, "S")
        held(12, -2, 14, 0, "T")
    if A["cone"] > .03:
        for x0, y0, x1, y1, ch in CONE_ART:
            add(x0, y0, x1, y1, ch, A["cone"], 13, 6)
        add(10, 1, 13, 2, "W", A["puff"])  # dymek po strzale
    if A["help"] > .03:  # nakrycie głowy zajmuje miejsce nad głową: "?" stoi po lewej i kołysze się na boki zamiast podskakiwać
        k = .5 - .5 * math.cos(tt * math.pi / 6)
        cx, cy = (6, k) if head == "none" else (k, 0)
        for x0, y0, x1, y1, _ in QMARK_ART:
            add(cx + x0, cy + y0, cx + x1, cy + y1, "Q", A["help"], cx + 1.5, 6)
    return out

DONE = os.path.expanduser("~/.claude/duszek_done")  # hook Stop: Claude skończył -> duszek strzela konfetti
CONE_ART = [(10, 2, 14, 3, "Y"), (10, 3, 11, 4, "R"), (11, 3, 12, 4, "Y"), (12, 3, 13, 4, "R"), (13, 3, 14, 4, "T"),  # stożek: pyszczek u góry, czubek w dłoni
            (11, 4, 12, 5, "R"), (12, 4, 13, 5, "T"), (13, 4, 14, 5, "R"), (12, 5, 14, 6, "R")]
CONFETTI_COL = ["#e8453c", "#f5c542", "#3ec9a7", "#a06cd5", "#ffffff", "#8ab4f8", "#d97757"]
QMARK_ART = blocks(["XXX", "..X", ".X.", "...", ".X."])
HELP = os.path.expanduser("~/.claude/duszek_help")  # hook Notification: Claude czeka na Ciebie / ma problem
cc_problem = False  # czat z Claude Code zakończył się błędem albo odmową narzędzia
LAPTOP_ART = [(0, 10, 1, 12, "G"), (1, 12, 2, 13, "G"), (1, 13, 2, 14, "B"), (2, 13, 5, 14, "L")]  # świecący ekran i klawiatura na swoim miejscu
lap = 0  # wysunięcie laptopa: 0 = schowany za lewą krawędzią, 5 = na miejscu

def busy():
    # shortcut: plik starszy niż 10 min = Claude padł bez Stop; przy wielu sesjach jedna może zgasić flagę drugiej
    try:
        return time.time() - os.path.getmtime(FLAG) < 600
    except OSError:
        return False

def problem():
    try:
        return cc_problem or time.time() - os.path.getmtime(HELP) < 600
    except OSError:
        return cc_problem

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
root.configure(bg=KEY)  # odsłonięte fragmenty okna (przy zmianie rozmiaru) są przezroczyste, a nie czarne
root.attributes("-topmost", True, "-transparentcolor", KEY)
root.report_callback_exception = lambda *e: log_error(*e, "okno")  # błędy w obsłudze myszy/klawiszy
c = tk.Canvas(root, width=W + 2 * PAD, height=H + 2 * PAD, bg=KEY, highlightthickness=0)
c.pack()

x, y, vx, vy = random.randint(wa.l, wa.r - W), wa.b - H, 0, 0
mode = "walk"  # walk / air / drag / sit / hang / ride / poke (klika)
dx, step, pause, blink = 3, 0, 0, 0
trouble = False  # problem() z ostatniego kroku
splat = None  # rzut o ścianę/podłogę: [rodzaj "floor"/"l"/"r", pozostałe klatki] – duszek się spłaszcza
SPLAT_T = 14
idle, land = None, 0  # co robi na postoju (look/stretch/wave/sit/dance/jump) i ile klatek jeszcze spłaszczony po lądowaniu
asleep = hidden = walking = False
hit, impact, gaze = -1, 0.0, 0.0  # krok lądowania, czekające ugięcie po nim i kierunek oczu w stronę kursora
perch, perch_l = None, 0  # okno, na którym siedzi, i jego ostatnia lewa krawędź
grab, trail, hk = (0, 0), [], set()

thinking = speaking = listening = False
ui_q, ask_q, say_q = queue.Queue(), queue.Queue(), queue.Queue()
abort = threading.Event()

def cursor_look():
    """Kierunek oczu w stronę kursora, gdy ten jest niedaleko."""
    p = wt.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    ddx, ddy = p.x - x - W // 2, p.y - y - H // 2
    return 0 if math.hypot(ddx, ddy) > 700 else max(-1, min(ddx / W, 1))

sq, sq_v, lean, lean_v, bob = 1.0, 0.0, 0.0, 0.0, 0.0  # sprężyna: rozciągnięcie w pionie i przechył (z prędkościami); bob = px nad ziemią

def motion(tt, dt):
    """Płynny ruch między klatkami: każdy stan ma cel, a sprężyna do niego dociąga i lekko go przeskakuje (tt = czas w krokach, dt w sekundach)."""
    global sq, sq_v, lean, lean_v, bob
    goal, tilt, up = 1 + .018 * math.sin(tt * .22), 0.0, 0.0  # oddech
    if mode == "air":  # rozciąga się w locie, przechył zostaje za ruchem
        goal, tilt = 1 + min(abs(vy), 30) * .006, max(-.2, min(-vx * .006, .2))
    elif mode in ("walk", "sit"):
        if asleep:
            goal = 1 + .05 * math.sin(tt * .13)
        elif party_t:
            if party_t <= 48:
                up = 14 * abs(math.sin(math.pi * (48 - party_t + tt - step) / 8))  # pełne podskoki: zaczyna i kończy na ziemi
                goal = .92 + .012 * up
        elif trouble:
            tilt = .04 * math.sin(tt * .3)
        elif lap:
            goal = 1 + .015 * art.get("tap", 0)
        elif walking:
            k = abs(math.sin(math.pi * tt / 4))  # najwyżej, gdy noga jest w powietrzu
            up, goal, tilt = 4 * k, .96 + .06 * k, .07 if dx > 0 else -.07
        elif land:
            goal = .95
        elif idle == "wave":
            tilt = .05 * math.sin(tt * .5)
        elif idle == "dance":
            tilt, goal = .15 * math.sin(tt * .52), 1 + .05 * math.cos(tt * 1.04)
        elif idle == "jump":  # przykuca, wybija się, ląduje
            k = (tt - step - pause) % 16
            if 4 <= k < 11:
                up, goal = 16 * math.sin(math.pi * (k - 4) / 7), 1.1
            elif k < 4 or k < 13:
                goal = .82
    n = dt / .03  # stałe sprężyn są dobrane dla kroku 30 ms
    sq_v += (.25 * (goal - sq) - .35 * sq_v) * n
    sq = max(.5, min(sq + sq_v * n, 1.3))
    lean_v += (.2 * (tilt - lean) - .4 * lean_v) * n
    lean += lean_v * n
    bob += (up - bob) * (1 - math.exp(-dt / .02))

pool = []  # kształty na canvasie do ponownego użycia: [id, punkty, kolor]

def draw(tt, f):
    """Rysuje duszka w chwili tt (f = ile bieżącego kroku minęło). Zmienia tylko te kształty, które się ruszyły; zwraca, czy coś się ruszyło."""
    ang = hang_prev + (hang_ang - hang_prev) * f
    sx, sy, sp = sq ** -.6, sq, None  # niższy = szerszy
    if splat and splat[1] < SPLAT_T:  # plask: w chwili uderzenia bardzo płaski, potem wraca do kształtu; pierwszy krok to jeszcze dolot
        t = SPLAT_T - 1 - splat[1] + f
        k = min(1, t / .6) * (1 - (t / (SPLAT_T - 1)) ** 2)
        sp = (W / 2, H, 1 + .4 * k, 1 - .65 * k) if splat[0] == "floor" else (0 if splat[0] == "l" else W, H / 2, 1 - .65 * k, 1 + .2 * k)
    ca, sa = math.cos(ang), math.sin(ang)

    def place(i, j):
        """Kratka -> piksel: spłaszczenie względem ziemi, przechył, podskok, plask i obrót wokół chwytu (wahadło)."""
        u, v = (i * S - W / 2) * sx, (j * S - H) * sy
        px, py = W / 2 + u - v * lean, H + v - bob
        if sp:
            px, py = sp[0] + (px - sp[0]) * sp[2], sp[1] + (py - sp[1]) * sp[3]
        u, v = px - grab[0], py - grab[1]
        return PAD + grab[0] + u * ca - v * sa, PAD + grab[1] + u * sa + v * ca

    ox, oy = place(0, 0)
    (ax, ay), (bx, by) = [(p - ox, q - oy) for p, q in (place(1, 0), place(0, 1))]  # przekształcenie jest liniowe
    e = 0 if ang else 1  # obrys dodaje piksel z prawej i z dołu
    ex = 0 if ang or abs(lean) * H >= .5 else 1  # w przechyle zostaje z prawej, bo inaczej między łapką a ciałem widać szpary
    new = []
    for x0, y0, x1, y1, col in rig(tt):
        new.append(((round(ox + x0 * ax + y0 * bx), round(oy + x0 * ay + y0 * by), round(ox + x1 * ax + y0 * bx) - ex, round(oy + x1 * ay + y0 * by),
                     round(ox + x1 * ax + y1 * bx) - ex, round(oy + x1 * ay + y1 * by) - e, round(ox + x0 * ax + y1 * bx), round(oy + x0 * ay + y1 * by) - e), col))

    def box(x0, y0, w, h, col):
        x0, y0, x1, y1 = round(x0), round(y0), round(x0 + w) - 1, round(y0 + h) - 1
        if x1 >= x0 and y1 >= y0:
            new.append(((x0, y0, x1, y0, x1, y1, x0, y1), col))

    for p in confetti:  # kolorowe kwadraciki i paski; pod koniec maleją
        w, h = (4, 4) if p[4][1] in "ef3" else (2, 6)
        k = min(1, (p[5] + 1 - f) / 6)
        box(PAD + p[0] - p[2] * (1 - f), PAD + p[1] - p[3] * (1 - f), w * k, h * k, p[4])
    if art["sleep"] > .5 and mode not in ("air", "drag"):  # "z" unosi się w górę, rośnie i na końcu znika
        k = tt / 8 % 3
        u = (2 + k) * min(1, k * 4, (3 - k) * 4, 2 * art["sleep"] - 1)  # z kwadracików, z ciemnym cieniem
        zx, zy = PAD + W - 2.5 * (2 + k) - 2 - 2.5 * u, PAD + 18 - k * 8
        for i0, j0, i1, j1, _ in Z_ART:
            box(zx + i0 * u + 1, zy + j0 * u + 1, (i1 - i0) * u, (j1 - j0) * u, "#1a1a1a")
        for i0, j0, i1, j1, _ in Z_ART:
            box(zx + i0 * u, zy + j0 * u, (i1 - i0) * u, (j1 - j0) * u, "#ffffff")

    moved = False
    for n, (pts, col) in enumerate(new):
        if n == len(pool):
            pool.append([c.create_polygon(pts, fill=col, outline=col), pts, col])
            moved = True
            continue
        it = pool[n]
        if it[1] != pts:
            c.coords(it[0], *pts)
            it[1], moved = pts, True
        if it[2] != col:
            c.itemconfig(it[0], fill=col, outline=col)
            it[2], moved = col, True
    for it in pool[len(new):]:  # niepotrzebne czekają poza oknem
        if it[1] != AWAY:
            c.coords(it[0], *AWAY)
            it[1], moved = AWAY, True
    return moved

AWAY = (-9,) * 8

def walk_step():
    global x, y, vx, vy, dx, pause, perch, perch_l, mode, idle, land, wa, carried
    wa = mon_at(x + W // 2, y + H // 2, True)
    land = max(land - 1, 0)
    floor, lo, hi = wa.b - H, wa.l, wa.r - W
    if perch:
        r = wrect(perch)
        if (not u32.IsWindow(perch) or not u32.IsWindowVisible(perch) or u32.IsIconic(perch)
                or r.t - H < wa.t or r.r - r.l <= W):
            perch = None  # okno zamknięte / zminimalizowane / zmaksymalizowane -> spada
        else:
            carried = r.l - perch_l  # jedzie razem z oknem
            x += carried
            perch_l, floor, lo, hi = r.l, r.t - H, r.l, r.r - W
            x = max(lo, min(x, hi))
    if y < floor:  # coś zniknęło spod nóg
        mode, vx, vy = "air", 0, 0
        return False
    y = floor
    if asleep or busy() or thinking or land or lap or problem() or party_t:  # przy laptopie nie chodzi, dopóki go nie schowa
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
        idle = random.choice(["look", "stretch", "wave", "sit", "dance", "jump", None])
        if idle == "jump":
            pause = 48  # trzy pełne skoki
        if random.random() < 0.5:
            dx = -dx
    return True

def air_step():
    global x, y, vx, vy, mode, perch, perch_l, land, wa, splat, impact, hit
    wa = mon_at(x + W // 2, y + H // 2, True)
    vy = min(vy + 2, 40)
    nx = x + vx
    if not wa.l <= nx <= wa.r - W and not beyond(vx):  # odbicie od krawędzi, chyba że obok jest monitor
        if abs(vx) >= 16:  # mocny rzut: przylepia się do ściany i spłaszcza
            splat = ["l" if nx < wa.l else "r", SPLAT_T]
            sfx("splat")
            nx, vx, vy = max(wa.l, min(nx, wa.r - W)), 0, 0
        else:
            if abs(vx) >= 6:
                sfx("bump")
            nx, vx = max(wa.l, min(nx, wa.r - W)), -vx // 2
    ny = max(y + vy, wa.t)
    if ny == wa.t:
        vy = max(vy, 0)
    if vy > 0:
        top, h = find_perch(nx + W // 2, y + H, 0)
        if ny >= top - H:  # wylądował na oknie albo na dole ekranu
            if vy >= 32:  # uderzenie z dużą prędkością: plask o podłogę
                splat = ["floor", SPLAT_T]
                sfx("splat")
                land = max(land, SPLAT_T)
            if vy >= 12 and vy < 32:
                sfx("land")
            if vy < 32:
                impact = vy * .008  # po dolocie ugina się i sprężynuje; mocniejsze uderzenie obsługuje splat
            land = max(land, 2 + vy // 6)  # im mocniej uderzył, tym dłużej spłaszczony
            hit = step
            ny, mode, perch, vx, vy = top - H, "walk", h, 0, 0
            if not mon_at(nx + W // 2, ny + H // 2):  # wylądował w dziurze między monitorami różnej wysokości
                nx = max(wa.l, min(nx, wa.r - W))
            if h:
                perch_l = wrect(h).l
    x, y = nx, ny

# ---------- dymek i czat ----------
bub = tk.Toplevel(root, bg=KEY)  # pikselowy dymek jak w czacie: schodkowe rogi, ogonek w stronę duszka, twardy cień
bub.overrideredirect(True)
bub.attributes("-topmost", True, "-transparentcolor", KEY)
bub.withdraw()
bub_cv = tk.Canvas(bub, bg=KEY, highlightthickness=0)
bub_cv.pack()
bub_until, bub_k = 0, 0.0  # do kiedy wisi i postęp pojawiania 0..1

def move_win(win, px, py, alpha):
    """Przesuwa okno i zmienia przezroczystość tylko wtedy, gdy coś się zmieniło."""
    spot = (round(px), round(py), round(max(.05, alpha), 2))
    if getattr(win, "spot", None) != spot:
        win.spot = spot
        win.geometry(f"+{spot[0]}+{spot[1]}")
        win.attributes("-alpha", spot[2])

def glide(k):
    """Odległość do końca animacji okienka (px): szybki start, miękkie dojście."""
    return 18 * (1 - k) ** 3

def show_bubble(text, secs=None):
    global bub_until, bub_k
    P, SH, TR = 4, 5, 0  # piksel, cień, rzędy ogonka
    fam = "Press Start 2P" if "Press Start 2P" in tkfont.families() else "Consolas"
    font = (fam, 10)
    bub_cv.delete("all")
    probe = bub_cv.create_text(0, 0, text=text, anchor="nw", width=280, font=font)
    x0, y0, x1, y1 = bub_cv.bbox(probe)
    bub_cv.delete(probe)
    w, h = (x1 - x0 + 32) // P * P, max(5 * P, (y1 - y0 + 24) // P * P)
    bub_cv.config(width=w + 3 * P + SH, height=h + SH)
    shape = bubble_rows(w, h, P, 0, 0) + [(w - P, h - (8 - i) * P, w + (3 - i) * P, h - (7 - i) * P) for i in range(3)]  # ogonek z boku, wskazuje w prawo na duszka
    for a, b, c_, d in shape:
        bub_cv.create_rectangle(a + SH, b + SH, c_ + SH, d + SH, fill="#3a3a3a", width=0)
    for a, b, c_, d in shape:
        bub_cv.create_rectangle(a, b, c_, d, fill="#1e1e1e", width=0)
    bub_cv.create_text(16, h // 2, text=text, anchor="w", width=280, fill="#e8e8e8", font=font)
    bub_until = time.time() + (secs or max(3, len(text) / 12))
    if not hidden and bub.state() != "normal":
        bub_k = 0.0
        place_bubble(0, True)
        bub.deiconify()

def place_bubble(dt, opening=False):
    global bub_k
    if bub.state() != "normal" and not opening:
        return
    gone = time.time() > bub_until and not speaking and not listening
    bub_k = max(0.0, bub_k - dt / .2) if gone else min(1.0, bub_k + dt / .2)
    if gone and bub_k <= 0:
        bub.withdraw()
        return
    bw, bh = bub.winfo_reqwidth(), bub.winfo_reqheight()
    bx = max(wa.l, vis[0] + S - bw)  # dymek obok duszka po lewej, czubek ogonka przy jego głowie
    by = max(wa.t, vis[1] + 6 * S - (bh - 27))
    move_win(bub, bx, by + glide(bub_k), bub_k)

chat, chat_log, chat_lines = None, None, []

chat_hdr = None  # (canvas, id napisu z nazwą modelu)

AGENTS = {"claude": ("Claude Code", "claude.exe"), "opencode": ("OpenCode", "opencode.exe")}  # czat łączy się tylko z nimi
agent = "claude"  # z którym agentem rozmawia czat
run_cache = (0.0, set())
oc_pick, oc_model, oc_started = None, None, False  # OpenCode: wybrany model, model z ostatniej odpowiedzi, czy rozmowa już trwa

def running():
    """Którzy agenci mają teraz uruchomiony proces (tasklist, odświeżane co 2 s)."""
    global run_cache
    if time.time() - run_cache[0] > 2:
        try:
            out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                                 creationflags=NOWIN, timeout=5).stdout.lower()
        except Exception:
            out = ""
        run_cache = (time.time(), {k for k, (_, exe) in AGENTS.items() if f'"{exe}"' in out})
    return run_cache[1]

def active_model():
    name = AGENTS[agent][0]
    if agent not in running():
        return f"{name} · {L('nieuruchomiony', 'not running')}"
    return f"{name} · {(cc_model if agent == 'claude' else oc_model) or L('czeka na pierwszą odpowiedź', 'waiting for first reply')}"

CC_MODELS = ["claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
cc_pick = None  # model wybrany w czacie dla Claude Code (None = domyślny z konta)
chat_sel = None  # (canvas, id napisu z wyborem modelu)

def sel_text():
    return f"{(cc_pick if agent == 'claude' else oc_pick) or L('domyślny', 'default')}"

def opencode_models():
    """Modele znane OpenCode (opencode models: provider/model w każdej linii)."""
    exe = shutil.which("opencode")
    try:
        out = subprocess.run([exe, "models"], capture_output=True, text=True, timeout=8, creationflags=NOWIN).stdout
        return [l.strip() for l in out.splitlines() if "/" in l][:40]
    except Exception:
        return []

usage, usage_win = {}, None  # limity użycia z Claude Code: {"five_hour": (0..1, resetsAt), "seven_day": ...}
DNI = {"pl": ["pn", "wt", "śr", "cz", "pt", "sb", "nd"], "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]}

tokens, think_since = {"in": 0, "out": 0}, None  # suma tokenów w tej rozmowie; kiedy zaczęło się "Thinking"

def fmt_tok(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)

def draw_think():
    """Przy dolnej krawędzi czatu: czterokropkowy spinner i "Thinking 1m 1s", dopóki agent odpowiada."""
    if not (chat_hdr and chat and chat.winfo_exists()):
        return
    cv = chat_hdr[0]
    cv.delete("think")
    if think_since is None:
        return
    s = int(time.time() - think_since)
    label = f"Thinking {s // 60}m {s % 60}s" if s >= 60 else f"Thinking {s}s"
    lit = (step // 4) % 4
    for k, (dx, dy) in enumerate(((0, 0), (8, 0), (8, 8), (0, 8))):  # kropki po obwodzie, jedna jaśniejsza
        cv.create_rectangle(20 + dx, CHAT_BH - 70 + dy, 24 + dx, CHAT_BH - 66 + dy,
                            fill="#d97757" if k == lit else "#5a3a2e", width=0, tags="think")
    cv.create_text(42, CHAT_BH - 62, text=label, anchor="w", fill="#a8a8a8", font=("Consolas", 9), tags="think")

def read_stream(out):
    """Czyta wyjście claude -p --output-format stream-json: zapisuje limity użycia, zwraca końcowy wynik (albo None)."""
    result = None
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "rate_limit_event":
            for k, w in ev.get("rate_limit_info", {}).get("unifiedWindows", {}).items():
                usage[k] = (w.get("utilization", 0), w.get("resetsAt", 0))
        elif ev.get("type") == "result":
            result = ev
    return result

def fmt_reset(ts, weekly):
    t = time.localtime(ts)
    return f"{DNI[lang][t.tm_wday]} {t.tm_hour}:{t.tm_min:02d}" if weekly else f"{t.tm_hour}:{t.tm_min:02d}"

def draw_ring():
    """Pikselowe kółko przy X: ile z limitu 5-godzinnego Claude Code już zużyto (jak w aplikacji)."""
    if not (chat_hdr and chat and chat.winfo_exists()):
        return
    cv, (cx, cy) = chat_hdr[0], (CHAT_BW - 80, 20)
    cv.delete("ring")
    u = usage.get("five_hour", (None,))[0]
    cv.create_rectangle(cx - 13, cy - 13, cx + 13, cy + 13, fill="#1e1e1e", outline="", tags="ring")  # pole kliku
    for k in range(24):
        a = math.radians(-90 + k * 15)
        px_, py_ = cx + 9 * math.cos(a), cy + 9 * math.sin(a)
        on = u is not None and (k + 0.5) / 24 <= u
        cv.create_rectangle(px_ - 1.5, py_ - 1.5, px_ + 1.5, py_ + 1.5, fill="#d97757" if on else "#3a3a3a", width=0, tags="ring")

def close_usage():
    global usage_win
    if usage_win and usage_win.winfo_exists():
        usage_win.destroy()
    usage_win = None

def place_usage():
    if not (usage_win and usage_win.winfo_exists()):
        return
    px, py = chat_target()
    move_win(usage_win, px + CHAT_BW - 80 + 30 - 340, py + glide(chat_k) + 40, chat_k)

def refresh_usage():
    """Najtańsze zapytanie do Claude Code (haiku, bez zapisu sesji) tylko po to, by odczytać aktualne limity."""
    def work():
        try:
            r = subprocess.run([CLAUDE, "-p", "ok", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
                                "--model", "claude-haiku-5-5"], capture_output=True, text=True, encoding="utf-8", timeout=90,
                               cwd=os.path.dirname(os.path.abspath(__file__)), creationflags=NOWIN)
            read_stream(r.stdout)
        except Exception:
            pass
        on_main(lambda: (draw_ring(), usage_win and (close_usage(), toggle_usage())))
    threading.Thread(target=work, daemon=True).start()

def toggle_usage(_=None):
    """Chmurka z limitami (5-godzinny i tygodniowy), pikselowa jak reszta; jeździ razem z czatem."""
    global usage_win
    if usage_win and usage_win.winfo_exists():
        close_usage()
        return
    if not (chat and chat.winfo_exists()):
        return
    fam = "Press Start 2P" if "Press Start 2P" in tkfont.families() else "Consolas"
    P, UW, UH, SH = 4, 340, 160, 6
    usage_win = tk.Toplevel(root, bg=KEY)
    usage_win.overrideredirect(True)
    usage_win.attributes("-topmost", True, "-transparentcolor", KEY, "-alpha", max(0.05, chat_k))
    uc = tk.Canvas(usage_win, width=UW + SH, height=UH + SH, bg=KEY, highlightthickness=0)
    uc.pack()
    shape = bubble_rows(UW, UH - UH % P, P, 0, 0)
    for x0, y0, x1, y1 in shape:
        uc.create_rectangle(x0 + SH, y0 + SH, x1 + SH, y1 + SH, fill="#3a3a3a", width=0)
    for x0, y0, x1, y1 in shape:
        uc.create_rectangle(x0, y0, x1, y1, fill="#1e1e1e", width=0)
    uc.create_text(18, 20, text=L("Limity użycia", "Usage limits"), anchor="w", fill="#e8e8e8", font=(fam, 9, "bold"))
    ref = uc.create_text(UW - 34, 20, text=L("odśwież", "refresh"), anchor="e", fill="#8a8a8a", font=(fam, 8), tags="refresh_btn")
    lucide(uc, "refresh-cw", UW - 24, 20, 12, "#8a8a8a", "refresh_btn")
    uc.tag_bind("refresh_btn", "<Button-1>", lambda _: (uc.itemconfig(ref, text=L("odświeżam…", "refreshing…")), refresh_usage()))
    for n, (key, label, weekly) in enumerate((("five_hour", L("Limit 5-godzinny", "5-hour limit"), False), ("seven_day", L("Tygodniowy · wszystkie modele", "Weekly · all models"), True))):
        y0 = 46 + n * 42
        u, ts = usage.get(key, (None, 0))
        right = L("brak danych", "no data") if u is None else f"reset {fmt_reset(ts, weekly)}   {round(u * 100)}%"
        uc.create_text(18, y0, text=label, anchor="w", fill="#e8e8e8", font=(fam, 8))
        uc.create_text(UW - 18, y0, text=right, anchor="e", fill="#8a8a8a", font=(fam, 8))
        uc.create_rectangle(18, y0 + 12, UW - 18, y0 + 20, fill="#3a3a3a", width=0)
        if u:
            uc.create_rectangle(18, y0 + 12, 18 + int((UW - 36) * min(1, u) / 4) * 4, y0 + 20, fill="#d97757", width=0)  # pasek co 4 px
    lab = uc.create_text(18, 140, text=L("Tokeny w tej rozmowie", "Tokens this chat") + ":", anchor="w", fill="#a8a8a8", font=(fam, 8))
    tx = uc.bbox(lab)[2] + 6
    for ic, key in (("arrow-up", "in"), ("arrow-down", "out")):
        lucide(uc, ic, tx + 6, 140, 12, "#a8a8a8", ())
        num_ = uc.create_text(tx + 15, 140, text=fmt_tok(tokens[key]), anchor="w", fill="#a8a8a8", font=(fam, 8))
        tx = uc.bbox(num_)[2] + 8
    place_usage()

pick_win, pick_dim = None, (0, 0)  # chmurka wyboru modelu i jej rozmiar

def close_pick():
    global pick_win
    if pick_win and pick_win.winfo_exists():
        pick_win.destroy()
    pick_win = None

def place_pick():
    """Chmurka wyboru jedzie razem z dymkiem czatu: stoi nad napisem wyboru modelu, wyrównana do prawej."""
    if not (pick_win and pick_win.winfo_exists()):
        return
    px, py = chat_target()
    move_win(pick_win, px + CHAT_BW - 24 - pick_dim[0] + 6, py + glide(chat_k) + CHAT_BH - 62 - pick_dim[1] - 12, chat_k)

def pick_model(e):
    """Menu wyboru modelu pod prawym dolnym rogiem okna rozmowy: lista dla aktualnego trybu (Claude Code / Ollama)."""
    def choose(v):
        global cc_pick, cc_model, oc_pick, oc_model
        if agent == "claude":
            cc_pick, cc_model = v, v or cc_model
        else:
            oc_pick, oc_model = v, v or oc_model
        refresh_model()
    global pick_win, pick_dim
    if pick_win and pick_win.winfo_exists():  # drugi klik w napis zamyka chmurkę
        close_pick()
        return
    items = [None] + (CC_MODELS if agent == "claude" else opencode_models())[:12]
    fam = "Press Start 2P" if "Press Start 2P" in tkfont.families() else "Consolas"
    P, RH, PW, SH = 4, 26, 280, 6
    PH = len(items) * RH + 16
    pick_dim = (PW + SH, PH + SH)
    pick_win = tk.Toplevel(root, bg=KEY)  # pikselowa chmurka: ten sam styl co dymek czatu (schodkowe rogi, twardy cień)
    pick_win.overrideredirect(True)
    pick_win.attributes("-topmost", True, "-transparentcolor", KEY, "-alpha", max(0.05, chat_k))
    pc = tk.Canvas(pick_win, width=PW + SH, height=PH + SH, bg=KEY, highlightthickness=0)
    pc.pack()
    shape = bubble_rows(PW, PH - PH % P, P, 0, 0)
    for x0, y0, x1, y1 in shape:
        pc.create_rectangle(x0 + SH, y0 + SH, x1 + SH, y1 + SH, fill="#3a3a3a", width=0)
    for x0, y0, x1, y1 in shape:
        pc.create_rectangle(x0, y0, x1, y1, fill="#1e1e1e", width=0)
    for k, v in enumerate(items):
        y0 = 8 + k * RH
        bg = pc.create_rectangle(10, y0, PW - 10, y0 + RH - 2, fill="#1e1e1e", width=0)
        tx = pc.create_text(20, y0 + RH / 2 - 1, text=v or L("domyślny (z konta)", "default (from account)"), anchor="w", fill="#e8e8e8", font=(fam, 8))
        def hover(on, bg=bg, tx=tx):
            pc.itemconfig(bg, fill="#d97757" if on else "#1e1e1e")
            pc.itemconfig(tx, fill="#1a1a1a" if on else "#e8e8e8")
        for it in (bg, tx):
            pc.tag_bind(it, "<Enter>", lambda _, h=hover: h(True))
            pc.tag_bind(it, "<Leave>", lambda _, h=hover: h(False))
            pc.tag_bind(it, "<Button-1>", lambda _, v=v: (close_pick(), choose(v)))
    place_pick()

def refresh_model():
    if chat_hdr and chat and chat.winfo_exists():
        chat_hdr[0].itemconfig(chat_hdr[1], text=f"[{active_model()}]")
        chat_sel[0].itemconfig(chat_sel[1], text=sel_text())
        draw_ring()

def log(who, text, note=""):
    chat_lines.append((who, text, note))
    if chat and chat.winfo_exists():
        mine = who == "Ty"  # Ty = użytkownik (po prawej), reszta = Duszek/Claude (po lewej)
        if not mine:
            sfx("msg")
            refresh_model()  # odpowiedź = model jest właśnie załadowany
        chat_log.config(state="normal")
        chat_log.insert("end", (USER if mine else (who if who == "OpenCode" else "Claude")) + "\n", "name_user" if mine else "name_bot")
        chat_log.insert("end", text + ("\n" if note else "\n\n"), "user" if mine else "bot")
        if note:  # np. zużycie tokenów pod odpowiedzią
            chat_log.insert("end", note + "\n\n", "note")
        chat_log.config(state="disabled")
        chat_log.see("end")

def bubble_rows(w, h, p, tail_rows, tx):
    """Pikselowy dymek: paski (x0, y0, x1, y1) – korpus w x h ze schodkowo ściętymi rogami + schodkowy ogonek przy x = tx."""
    n = h // p
    rows = [(max(0, 3 - r, 3 - (n - 1 - r)) * p, r * p, w - max(0, 3 - r, 3 - (n - 1 - r)) * p, r * p + p) for r in range(n)]
    for t in range(tail_rows):  # ogonek zwęża się w dół i skręca w prawo
        rows.append((tx + t * p, n * p + t * p, tx + (tail_rows + 2) * p, n * p + t * p + p))
    return rows

CHAT_P, CHAT_BW, CHAT_BH, CHAT_TR, CHAT_SH = 5, 380, 440, 6, 8  # piksel, korpus, ogonek (rzędy), cień
chat_k, chat_closing = 0.0, False  # postęp animacji 0..1 i czy właśnie się zamyka

def chat_target():
    """Gdzie ma być dymek: nad duszkiem, ogonek celuje w niego (dymek jest pod nim, gdy brak miejsca nad)."""
    tail = CHAT_TR * CHAT_P
    px = max(wa.l, min(vis[0] + W // 2 - CHAT_BW + 40, wa.r - CHAT_BW - CHAT_SH))
    py = max(wa.t, vis[1] - CHAT_BH - tail - CHAT_SH + 6)
    return px, py

def place_chat(dt):
    """Co klatkę: dymek jedzie za duszkiem, wsuwa się w górę i pojawia (albo znika przy zamykaniu)."""
    global chat, chat_k, chat_log, chat_hdr
    if not chat or not chat.winfo_exists():
        return
    chat_k = max(0.0, chat_k - dt / .25) if chat_closing else min(1.0, chat_k + dt / .25)
    if chat_closing and chat_k <= 0:
        close_pick()
        close_usage()
        chat.destroy()
        chat, chat_hdr = None, None
        return
    px, py = chat_target()
    move_win(chat, px, py + glide(chat_k), chat_k)  # wsuwa się z dołu
    place_pick()
    place_usage()

def toggle_chat():
    global chat, chat_log, chat_hdr, chat_sel, chat_closing, chat_k
    if chat and chat.winfo_exists():
        chat_closing = not chat_closing  # klik w trakcie animacji odwraca ją
        sfx("close" if chat_closing else "open")
        return
    sfx("open")
    chat_closing, chat_k = False, 0.0
    BW, BH, TR, SH, BG = CHAT_BW, CHAT_BH, CHAT_TR, CHAT_SH, "#1e1e1e"
    P = CHAT_P
    TAIL = TR * P
    chat = tk.Toplevel(root, bg=KEY)
    chat.overrideredirect(True)  # kształt dymka rysuje Canvas, reszta okna jest przezroczysta
    chat.attributes("-topmost", True, "-transparentcolor", KEY, "-alpha", 0.05)
    px, py = chat_target()
    chat.geometry(f"{BW + SH}x{BH + TAIL + SH}+{px}+{py + 18}")
    cv = tk.Canvas(chat, width=BW + SH, height=BH + TAIL + SH, bg=KEY, highlightthickness=0)
    cv.pack()
    shape = bubble_rows(BW, BH, P, TR, BW - 60)
    for x0, y0, x1, y1 in shape:  # twardy pikselowy cień (bez rozmycia), potem korpus bez obramowania
        cv.create_rectangle(x0 + SH, y0 + SH, x1 + SH, y1 + SH, fill="#3a3a3a", width=0)
    for x0, y0, x1, y1 in shape:
        cv.create_rectangle(x0, y0, x1, y1, fill=BG, width=0)
    fam = "Press Start 2P" if "Press Start 2P" in tkfont.families() else "Consolas"
    chat_hdr = (cv, cv.create_text(20, 20, text=f"[{active_model()}]", fill="#8a8a8a", font=(fam, 8), anchor="w"))
    def flip(_):  # klik w nazwę modelu przełącza czat: Claude Code <-> OpenCode
        global agent
        agent = "opencode" if agent == "claude" else "claude"
        refresh_model()
    cv.tag_bind(chat_hdr[1], "<Button-1>", flip)
    cv.tag_bind("ring", "<Button-1>", toggle_usage)  # kółko z limitami; rysuje je draw_ring()
    draw_ring()
    lucide(cv, "x", BW - 24, 20, 14, "#8a8a8a", "close_btn")
    cv.tag_bind("close_btn", "<Button-1>", lambda _: toggle_chat())
    box = tk.Frame(chat, bg=BG)
    chat_log = tk.Text(box, wrap="word", bg=BG, fg="#e8e8e8", relief="flat", borderwidth=0, highlightthickness=0,
                       font=(fam, 10), state="disabled", padx=4, pady=4)
    sb = tk.Canvas(box, width=12, bg="#2b2b2b", highlightthickness=0)  # pikselowy pasek przewijania
    sb.pack(side="right", fill="y")
    chat_log.pack(side="left", fill="both", expand=True)
    def sb_set(lo, hi):
        sb.delete("all")
        lo, hi, h = float(lo), float(hi), sb.winfo_height()
        if lo <= 0 and hi >= 1:
            return
        y0, y1 = int(lo * h) // 4 * 4, max(int(lo * h) // 4 * 4 + 16, int(hi * h) // 4 * 4)
        sb.create_rectangle(0, y0, 12, y1, fill="#8a8a8a", width=0)
        for cx in (0, 8):  # ścięte schodkowo rogi suwaka
            for cy in (y0, y1 - 4):
                sb.create_rectangle(cx, cy, cx + 4, cy + 4, fill="#2b2b2b", width=0)
    def sb_move(e):
        lo, hi = chat_log.yview()
        chat_log.yview_moveto(e.y / max(1, sb.winfo_height()) - (hi - lo) / 2)
    sb.bind("<Button-1>", sb_move)
    sb.bind("<B1-Motion>", sb_move)
    sb.bind("<Configure>", lambda e: sb_set(*chat_log.yview()))
    chat_log.config(yscrollcommand=sb_set)
    chat_log.tag_config("name_bot", foreground="#d97757", font=(fam, 9, "bold"))
    chat_log.tag_config("name_user", foreground="#8a8a8a", font=(fam, 9, "bold"), justify="right")
    chat_log.tag_config("note", foreground="#6b6b6b", font=(fam, 8))
    chat_log.tag_config("bot", foreground="#e8e8e8", justify="left")
    chat_log.tag_config("user", foreground="#8ab4f8", justify="right")
    cv.create_window(18, 38, window=box, anchor="nw", width=BW - 38, height=BH - 38 - 80)
    chat_sel = (cv, cv.create_text(BW - 38, BH - 62, text=sel_text(), anchor="e", fill="#8a8a8a", font=(fam, 8)))
    lucide(cv, "chevron-down", BW - 30, BH - 62, 12, "#8a8a8a", "sel_btn")
    cv.tag_bind(chat_sel[1], "<Button-1>", pick_model)
    cv.tag_bind("sel_btn", "<Button-1>", pick_model)  # wybór modelu: tuż nad polem pisania, po prawej
    ent = tk.Entry(chat, bg="#2b2b2b", fg="#ffffff", insertbackground="#ffffff", relief="flat", font=(fam, 11))
    cv.create_window(18, BH - 46, window=ent, anchor="nw", width=BW - 38, height=32)
    ent.focus_force()
    def send(_):
        t = ent.get().strip()
        ent.delete(0, "end")
        if t:
            ask_agent(t)
    ent.bind("<Return>", send)
    lines = chat_lines[:]
    chat_lines.clear()
    for who, t, n in lines:
        log(who, t, n)

def ask(text):
    global asleep
    asleep = False
    log("Ty", text)
    ask_q.put(text)

def claude_user():
    """Nazwa konta zalogowanego w Claude Code (z lokalnego ~/.claude.json); bez niego – "User"."""
    try:
        with open(os.path.expanduser("~/.claude.json"), encoding="utf-8") as f:
            a = json.load(f)["oauthAccount"]
        return a.get("displayName") or a.get("fullName") or "User"
    except Exception:
        return "User"

USER = claude_user()
CLAUDE = os.path.expanduser("~/.local/bin/claude.exe")
SESS = os.path.expanduser("~/.claude/duszek_session")  # id rozmowy z Claude Code, którą czat duszka wznawia
cc_model, cc_lock = None, threading.Lock()  # model z ostatniej odpowiedzi Claude Code; blokada: jedna wiadomość naraz

def cc_worker(text):
    """Wysyła wiadomość do Claude Code (claude -p, wznawiając zapisaną rozmowę) i oddaje odpowiedź do czatu."""
    global thinking, cc_model, cc_problem, think_since
    with cc_lock:
        thinking, think_since = True, time.time()  # duszek wyciąga laptopa, dopóki Claude odpowiada
        note = ""
        try:
            cmd = [CLAUDE, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits"]
            if cc_pick:
                cmd += ["--model", cc_pick]
            if os.path.exists(SESS):
                cmd += ["--resume", open(SESS).read().strip()]
            # acceptEdits: edycje plików bez pytania; polecenia powłoki nadal wymagają zgody, więc w trybie -p są odrzucane
            r = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf-8", timeout=600,
                               cwd=os.path.dirname(os.path.abspath(__file__)), creationflags=NOWIN)
            data = read_stream(r.stdout)  # linie JSON: zdarzenia (m.in. limity użycia) i końcowy wynik
            if data is None:
                raise RuntimeError(r.stderr.strip()[:200] or "brak odpowiedzi")
            open(SESS, "w").write(data["session_id"])
            cc_model = next(iter(data.get("modelUsage", {})), cc_model)
            out = data.get("result") or L("(pusta odpowiedź)", "(empty reply)")
            u = data.get("usage", {})  # wejście = zwykłe + cache; wyjście = to, co model napisał
            tin = sum(u.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            tout = u.get("output_tokens", 0)
            tokens["in"] += tin
            tokens["out"] += tout
            note = f"↑ {fmt_tok(tin)} " + L("wej.", "in") + f"  ↓ {fmt_tok(tout)} " + L("wyj. tokenów", "out tokens") + f" · {round(data.get('duration_ms', 0) / 1000)} s"
            cc_problem = bool(data.get("is_error") or data.get("permission_denials"))  # błąd lub odrzucone narzędzie
            if not cc_problem:
                open(DONE, "w").close()  # odpowiedź gotowa -> duszek strzela konfetti
        except Exception as e:
            out = L("Nie udało się połączyć z Claude Code", "Could not reach Claude Code") + f": {e}"
            cc_problem = True
        finally:
            thinking, think_since = False, None
        ui_q.put(("chat", "Claude", out, note))

def oc_worker(text):
    """Wysyła wiadomość do OpenCode (opencode run, kolejne wiadomości z --continue) i oddaje odpowiedź do czatu."""
    global thinking, oc_model, oc_started, cc_problem, think_since
    with cc_lock:
        thinking, think_since = True, time.time()
        try:
            exe = shutil.which("opencode")
            if not exe:
                raise FileNotFoundError("opencode nie jest w PATH")
            cmd = [exe, "run"] + (["--model", oc_pick] if oc_pick else []) + (["--continue"] if oc_started else []) + [text]
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=600,
                               cwd=os.path.dirname(os.path.abspath(__file__)), creationflags=NOWIN)
            out = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout).strip() or r.stderr.strip() or L("(pusta odpowiedź)", "(empty reply)")
            cc_problem, oc_started = r.returncode != 0, True
            oc_model = oc_pick or oc_model
            if not cc_problem:
                open(DONE, "w").close()
        except Exception as e:
            out = L("Nie udało się połączyć z OpenCode", "Could not reach OpenCode") + f": {e}"
            cc_problem = True
        finally:
            thinking, think_since = False, None
        ui_q.put(("chat", "OpenCode", out))

def ask_agent(text):
    """Wysyła do wybranego agenta, ale tylko jeśli jest uruchomiony; inaczej próbuje drugiego, a bez żadnego tylko informuje."""
    global cc_problem, agent
    cc_problem = False  # nowa wiadomość = problem „odebrany”
    log("Ty", text)
    up = running()
    if agent not in up:
        if not up:
            cc_problem = True
            ui_q.put(("chat", "Clawd", L("Uruchom Claude Code albo OpenCode – łączę się tylko z nimi.", "Start Claude Code or OpenCode – I only connect to them.")))
            return
        agent = next(iter(up))
        refresh_model()
    threading.Thread(target=cc_worker if agent == "claude" else oc_worker, args=(text,), daemon=True).start()

def say(text):
    ui_q.put(("bubble", text))
    ui_q.put(("chat", "Clawd", text))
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
            log(m[1], m[2], *m[3:])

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
        ok = on_main(lambda: messagebox.askyesno(L("Clawd chce uruchomić polecenie", "Clawd wants to run a command"),
                                                 f"{command}\n\n" + L("Pozwolić?", "Allow?"), icon="warning", parent=root))
        if ok is not True:
            return "użytkownik nie pozwolił"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                       timeout=60, creationflags=NOWIN)
    return (r.stdout + r.stderr)[-1500:] or "ok"

MEDIA_SAYS = {"play_pause": ("Pauza! Albo gramy dalej.", "Pause! Or we keep playing."), "next": ("Następny kawałek!", "Next track!"),
              "previous": ("Cofam kawałek!", "Going back a track!"), "volume_up": ("Głośniej!", "Louder!"),
              "volume_down": ("Ciszej...", "Quieter..."), "mute": ("Ciiii.", "Shhh.")}
SAYS = {  # co duszek mówi w dymku, robiąc daną rzecz (zamiast technicznego opisu)
    "open": lambda a: L("Otwieram", "Opening") + f" {a.get('target', '')}!",
    "close": lambda a: L("Zamykam", "Closing") + f" {a.get('title', '')}.",
    "media": lambda a: L(*MEDIA_SAYS.get(a.get("action"), ("♪", "♪"))),
    "keys": lambda a: L("Stuk, stuk...", "Tap, tap..."),
    "type_text": lambda a: L("Piszę, piszę...", "Typing, typing..."),
    "click": lambda a: L("Klik!", "Click!"),
    "run_command": lambda a: L("Grzebię w systemie...", "Poking around the system..."),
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
    return (f"Jesteś Clawdem – małym, pomarańczowym, pikselowym stworkiem, który mieszka na pulpicie Windowsa "
            f"swojego człowieka. Jesteś wesoły, trochę zadziorny i pomocny. Odpowiadasz {'po polsku' if lang == 'pl' else 'po angielsku (in English)'}, krótko "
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
                    ui_q.put(("bubble", SAYS.get(name, lambda a: L("Już się robi!", "On it!"))(args)))
                    try:
                        res = ACTIONS[name](**args)
                    except Exception as e:
                        log_error(*sys.exc_info(), f"akcja {name}")
                        res = f"błąd: {e}"
                    history.append({"role": "tool", "tool_name": name, "content": str(res)[:1500]})
            reply = clean(msg.get("content") or "") or L("Zrobione!", "Done!")
        except InterruptedError:
            thinking = False
            if ask_q.empty():
                unload_model()
            continue  # stop_all już powiedział "przestaję"
        except Exception as e:
            log_error(*sys.exc_info(), "mózg")
            reply = L("Coś mi się zepsuło w głowie", "Something broke in my head") + f": {e}"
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
    show_bubble(L("Dobra, przestaję.", "Okay, stopping."), 2)

# ---------- głos i słuch ----------
tts_eng = None
hush = threading.Event()
VS = os.path.expandvars(r"%LOCALAPPDATA%\Programs\VoiceStudio\resources\cli\voicestudio.exe")
VS_WAV = os.path.join(os.environ["TEMP"], "duszek_say.wav")

def vs_say(text):
    """Mówi profilem "Demo Voice" z VoiceStudio. False = VoiceStudio niedostępne -> głos Windows."""
    if not os.path.exists(VS):
        return False
    r = subprocess.run([VS, "speak", text, "--voice", "demo0001", "--language", lang, "-o", VS_WAV, "--overwrite"],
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
        show_bubble(L("🎤 Słucham...", "🎤 Listening..."), 1)
    except Exception as e:
        log_error(*sys.exc_info(), "mikrofon")
        show_bubble(L("Nie słyszę mikrofonu", "I can't hear the microphone") + f": {e}")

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
            ui_q.put(("bubble", L("Przytrzymaj Ctrl+Alt+V i mów.", "Hold Ctrl+Alt+V and speak.")))
            unload_whisper()
            return
        with whisper_lock:  # ładowanie + rozpoznanie razem: inny wątek nie wyładuje uszu w połowie
            if not whisper_ready.is_set():
                ui_q.put(("bubble", L("Jeszcze ładuję uszy, chwilka...", "Still loading my ears, one sec...")))
                load_whisper()
            segs = list(whisper.transcribe(audio, language=lang, vad_filter=True)[0])
        unload_whisper()
    except Exception as e:
        log_error(*sys.exc_info(), "rozpoznawanie mowy")
        ui_q.put(("bubble", L("Coś mi się zacięło w uszach", "My ears got stuck") + f": {e}. " + L("Spróbuj jeszcze raz albo Reset.", "Try again or Reset.")))
        return
    text = " ".join(s.text for s in segs).strip()
    if text:
        ui_q.put(("call", lambda: ask(text), [], threading.Event()))
    else:
        ui_q.put(("bubble", L("Nic nie usłyszałem.", "I heard nothing.")))

# ---------- sterowanie ----------
def reset():
    """Menu Reset: uruchamia duszka od nowa – odblokowuje go bez względu na to, co się zacięło."""
    if getattr(sys, "frozen", False):
        subprocess.Popen([sys.executable], env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))
    else:
        subprocess.Popen([sys.executable, os.path.abspath(__file__)], creationflags=0x00000008)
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
    show_bubble(L("Wskakuję! Ctrl+Alt+C żeby mnie zrzucić.", "Hopping on! Ctrl+Alt+C to knock me off."))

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
    """Jeden krok logiki (60 ms); obraz między krokami dorysowuje show()."""
    global x, y, step, blink, party_t, idle, splat, walking, frm, sq_v, lap, trouble, gaze, impact, slip, last_at, carried, land
    step += 1
    frm, walking, carried = (x, y), False, 0
    pr = problem()
    if pr and not trouble:
        sfx("worried")
    trouble = pr
    if lap == 5 and step % 5 == 0 and random.random() < .7:
        sfx("key")
    if impact:  # obraz właśnie doleciał do podłogi
        sq_v, impact = sq_v - impact, 0.0
    if splat:
        splat[1] -= 1
        if splat[1] <= 0 or mode == "drag":
            splat, sq_v = None, .06  # po plasku lekko wyskakuje ponad swój kształt
    drain_ui()
    hotkeys()
    check_done()
    if party_t:  # radość: najpierw trzyma stożek, w klatce 48 strzela
        party_t -= 1
        if party_t == 48:
            fire()
    confetti_step()
    hang_step()
    if hidden:
        return
    if mode == "air":
        air_step()
    elif mode == "walk" and setup_pos:  # okno ustawień: siedzi na jego krawędzi i macha
        x, y = setup_pos
        idle, land = "wave", max(land - 1, 0)
    elif mode == "walk":
        walking = walk_step()
        if walking and step % 4 == 0:  # noga właśnie staje
            sfx("step2" if (step // 4) % 2 else "step", low=True)
    if (busy() or thinking) and mode in ("walk", "sit"):
        lap = min(lap + 1, 5)
    elif lap:
        lap -= 1
    blink = blink - 1 if blink else (2 if random.random() < 0.02 else 0)
    gaze = cursor_look()
    if mode not in ("drag", "ride") and not carried and abs(x - frm[0]) + abs(y - frm[1]) > 120:  # przeskok w inne miejsce: szybko tam wjeżdża zamiast znikać
        slip = [vis[0] - x, vis[1] - y]
        frm = last_at = (x, y)
    draw_think()

frm = vis = last_at = (x, y)  # miejsce z poprzedniego kroku, miejsce na ekranie i cel z poprzedniej klatki
slip, was_mode = [0.0, 0.0], mode  # o ile obraz jest jeszcze za celem
carried = 0  # o ile px okno pod duszkiem przewiozło go w tym kroku

def show(f, dt):
    """Rysuje chwilę f (0..1) między poprzednim a bieżącym krokiem; dt = sekundy od ostatniej klatki. Zwraca, czy coś się ruszyło."""
    global x, y, frm, last_at, slip, was_mode
    if mode == "ride":  # kursor czytany co klatkę
        p = wt.POINT()
        u32.GetCursorPos(ctypes.byref(p))
        x, y = frm = p.x - W // 2, p.y - H - 2
    tx, ty = (x, y) if mode == "drag" else (frm[0] + (x - frm[0]) * f, frm[1] + (y - frm[1]) * f)
    if mode == "drag":
        slip = [0.0, 0.0]
    elif mode == "ride" and was_mode != "ride":
        slip = [vis[0] - tx, vis[1] - ty]
    elif mode == "walk" and step != hit and not carried:  # miękko rusza, staje i zawraca; dolot i jazda z oknem bez opóźnienia
        slip[0] -= tx - last_at[0]
    was_mode, last_at = mode, (tx, ty)
    k = math.exp(-dt / (.15 if setup_pos else .07 if mode == "walk" else .04))
    slip = [slip[0] * k, slip[1] * k]
    before, tt = vis, step - 1 + f
    motion(tt, dt)
    settle(tt, dt)
    place_root(round(tx + slip[0]), round(ty + slip[1]))
    moved = draw(tt, f)
    place_bubble(dt)
    place_chat(dt)
    return moved or vis != before or 0 < chat_k < 1 or 0 < bub_k < 1

STEP = .06
step_at = frame_at = time.perf_counter()
still = 0  # ile ostatnich klatek nic się nie ruszyło

def frame():
    """Pętla obrazu: ok. 60 klatek na sekundę; ok. 30, gdy duszek śpi albo od 8 klatek nic się nie ruszyło (oszczędza CPU)."""
    global step_at, frame_at, still
    now = time.perf_counter()
    dt, frame_at = min(now - frame_at, .05), now  # dłuższy krok rozhuśtałby sprężynę z motion()
    if now - step_at > .3:  # po przycięciu albo uśpieniu komputera nie nadrabia zaległych kroków
        step_at = now - STEP
    while now - step_at >= STEP:
        step_at += STEP
        tick()
    still = 0 if not hidden and show((now - step_at) / STEP, dt) else still + 1
    root.after(30 if still > 7 or art.get("sleep") == 1 else 12, frame)  # zegar Windows chodzi co ok. 16 ms, więc 12 daje równe 16

hang_grab, hang_ang, hang_prev, hang_v, last_cx, last_cv = False, 0.0, 0.0, 0.0, None, 0.0  # wahadło: chwyt przy boku, kąt (rad) teraz i krok temu, prędkość

def hang_step():
    """Duszek zwisa z punktu chwytu: środek ciężkości dąży pod chwyt, a ruch myszy go kołysze. Puszczony wraca do pionu."""
    global hang_ang, hang_prev, hang_v, last_cx, last_cv
    hang_prev = hang_ang
    if not (mode == "drag" and hang_grab):
        hang_ang = hang_ang * .55 if abs(hang_ang) > .02 else 0.0
        return
    cx = x + grab[0]  # pozycja kursora w poziomie
    if last_cx is None:
        last_cx = cx
    cv = cx - last_cx
    ca = cv - last_cv  # przyspieszenie kursora
    last_cx, last_cv = cx, cv
    # kąt spoczynku: obrót, przy którym środek ciężkości (środek sprite'a) wisi tuż pod chwytem
    com_x, com_y = W / 2, (H // S - 10) * S + 5 * S
    rest = math.atan2(com_x - grab[0], com_y - grab[1])
    hang_v += -0.12 * (hang_ang - rest) - 0.15 * hang_v - 0.012 * ca
    hang_ang += hang_v

geo_last = None

def place_root(px, py):
    """Ustawia okno tak, żeby sprite stał w punkcie (px, py) ekranu."""
    global geo_last, vis
    vis = (px, py)
    geo = f"+{px - PAD}+{py - PAD}"
    if geo != geo_last:  # przesuwanie okna tylko gdy naprawdę się zmieniło (mniej migania)
        root.geometry(geo)
        geo_last = geo

party_t, confetti = 0, []  # party_t: klatek do końca radości (0 = wyłączona); confetti: [x, y, vx, vy, kolor, życie]
try:
    party_seen = os.path.getmtime(DONE)  # stary plik nie odpala konfetti przy starcie
except OSError:
    party_seen = 0.0

def start_party():
    global party_t
    if not asleep and not hidden and mode in ("walk", "sit"):
        party_t = 60
        confetti.clear()
        sfx("tada")

def check_done():
    """Hook Stop dotyka pliku DONE; świeży plik = Claude właśnie skończył."""
    global party_seen
    try:
        m = os.path.getmtime(DONE)
    except OSError:
        return
    if m > party_seen:
        party_seen = m
        if time.time() - m < 20:
            start_party()

def fire():
    """Strzał ze stożka: konfetti leci łukiem w górę z pyszczka (x ≈ 11.5 kolumny, wiersz 2)."""
    sfx("confetti")
    for _ in range(45):
        a, v = math.radians(random.uniform(-125, -55)), random.uniform(8, 15)
        confetti.append([11.5 * S, 2.5 * S, math.cos(a) * v, math.sin(a) * v, random.choice(CONFETTI_COL), random.randint(26, 40)])

def confetti_step():
    for p in confetti:
        p[3] += 1.4  # grawitacja
        p[2] *= 0.9  # opór powietrza
        p[0] += p[2]
        p[1] += p[3]
        p[5] -= 1
    confetti[:] = [p for p in confetti if p[5] > 0]

def press(e):
    global mode, grab, trail, perch, hang_grab, hang_ang, hang_prev, hang_v, last_cx, last_cv, x, y, land
    x, y = vis  # obraz bywa kilka pikseli za celem, a chwyt liczy się od obrazu
    land = 0
    mode, grab, perch = "drag", (e.x - PAD, e.y - PAD), None
    sfx("grab")
    hang_grab = not W * 0.3 <= grab[0] <= W * 0.7  # chwyt blisko boku -> zwisa
    hang_ang = hang_prev = hang_v = last_cv = 0.0
    last_cx = None
    trail = [(e.time / 1000, e.x_root, e.y_root)]  # czas zdarzenia, nie obsługi: odporne na przycięcia

def move(e):
    global x, y, asleep
    if mode != "drag":
        return
    asleep = False
    x, y = e.x_root - grab[0], e.y_root - grab[1]
    trail.append((e.time / 1000, e.x_root, e.y_root))
    del trail[:-6]
    place_root(x, y)

def release(e):
    global mode, vx, vy, hang_grab, idle, frm, last_at, step_at
    if mode != "drag":
        return
    hang_grab = False
    frm = last_at = (x, y)
    step_at = time.perf_counter() - STEP  # następny krok od razu, żeby rzut nie zaczynał się od postoju
    if e.state & 0x1:      # Shift: siedzi tam, gdzie puścisz
        mode, idle = "sit", None
    elif e.state & 0x4:    # Ctrl: wisi
        mode = "hang"
    else:                  # rzut z prędkością ostatnich ruchów myszy
        t0, x0, y0 = trail[0]
        t1, x1, y1 = trail[-1]
        held = e.time / 1000 - t1 > 0.1 or t1 - t0 < 0.01
        k = 0 if held else 0.06 / (t1 - t0)  # px/s -> px na klatkę (60 ms)
        vx, vy = max(-60, min(int((x1 - x0) * k), 60)), max(-40, min(int((y1 - y0) * k), 40))
        mode = "air"
        if abs(vx) + abs(vy) > 8:
            sfx("throw")

sound_var = tk.BooleanVar(value=sound_on)

def set_sound():
    global sound_on
    sound_on = sound_var.get()
    save_cfg()
    sfx("hello")

menu = tk.Menu(root, tearoff=0)

def demo_problem():
    """Podgląd: duszek na 6 s udaje, że ma problem (znak zapytania), jakby Claude o coś pytał."""
    global cc_problem
    cc_problem = True
    root.after(6000, lambda: globals().update(cc_problem=False))

def build_menu():
    menu.delete(0, "end")
    for k, f in (("stop", stop_all), ("reset", reset), ("chat", toggle_chat), ("ride", ride), ("sleep", toggle_sleep),
                 ("hide", toggle_hide), ("q", demo_problem), ("conf", start_party), ("settings", open_setup)):
        menu.add_command(label=T(k), command=f)
    menu.add_checkbutton(label=T("sound"), variable=sound_var, command=set_sound)
    menu.add_separator()
    menu.add_command(label=T("close"), command=root.destroy)

def greet():
    global idle, pause
    sfx("hello")
    idle, pause = "wave", 55  # po pojawieniu się macha do użytkownika (stoi w miejscu ok. 3 s) i się wita
    show_bubble(T("greet"), 4)

def open_setup():
    """Szare pikselowe okno: język, garderoba i dźwięk (przy pierwszym uruchomieniu oraz z menu); duszek na krawędzi od razu się przebiera."""
    global setup_pos
    P, SH, WW, HH = 4, 6, 344, 522
    win = tk.Toplevel(root, bg=KEY)
    win.overrideredirect(True)
    win.attributes("-topmost", True, "-transparentcolor", KEY)
    wx, wy = (root.winfo_screenwidth() - WW) // 2, (root.winfo_screenheight() - HH) // 3
    win.geometry(f"+{wx}+{wy}")
    setup_pos = (wx + 30, wy - H + 2)  # stoi na górnej krawędzi okna, po lewej
    cv = tk.Canvas(win, width=WW + SH, height=HH + SH, bg=KEY, highlightthickness=0)
    cv.pack()
    fam = "Press Start 2P" if "Press Start 2P" in tkfont.families() else "Consolas"
    shape = bubble_rows(WW, HH, P, 0, 0)

    def button(x0, y0, x1, y1, label, tag, on):
        col = "#d97757" if on else "#5c5c5c"
        for a, b_, c_, d in ((x0 + SH // 2, y0 + SH // 2, x1 + SH // 2, y1 + SH // 2),):
            cv.create_rectangle(a, b_, c_, d, fill="#202020", width=0)
        cv.create_rectangle(x0, y0, x1, y1, fill=col, width=0, tags=tag)
        cv.create_text((x0 + x1) // 2, (y0 + y1) // 2, text=label, fill="#1a1a1a" if on else "#f0f0f0", font=(fam, 10, "bold"), tags=tag)

    def render():
        cv.delete("all")
        for a, b_, c_, d in shape:
            cv.create_rectangle(a + SH, b_ + SH, c_ + SH, d + SH, fill="#202020", width=0)
        for a, b_, c_, d in shape:
            cv.create_rectangle(a, b_, c_, d, fill="#3c3c3c", width=0)
        cv.create_text(WW // 2, 28, text="Język / Language", fill="#f0f0f0", font=(fam, 12, "bold"))
        button(32, 52, WW - 32, 84, TXT["pl"]["pl"], "lang:pl", lang == "pl")
        button(32, 94, WW - 32, 126, TXT["en"]["en"], "lang:en", lang == "en")
        cv.create_text(WW // 2, 154, text=T("wear"), fill="#f0f0f0", font=(fam, 12, "bold"))
        for n, (k, (pl, en, items)) in enumerate(WEAR.items()):
            ty = 172 + n * 34
            cv.create_text(32, ty + 14, text=L(pl, en), fill="#f0f0f0", font=(fam, 10, "bold"), anchor="w")
            button(108, ty, 136, ty + 28, "<", f"{k}:-1", False)
            button(140, ty, WW - 64, ty + 28, L(*items[outfit[k]]), f"{k}:1", outfit[k] != next(iter(items)))
            button(WW - 60, ty, WW - 32, ty + 28, ">", f"{k}:1", False)
        button(32, 344, WW - 32, 374, T("rnd"), "rnd", False)
        cv.create_text(32, 406, text=T("vol"), fill="#f0f0f0", font=(fam, 12, "bold"), anchor="w")
        button(206, 392, WW - 32, 420, T("unmute") if not sound_on else T("mute"), "mute", not sound_on)
        for n in range(10):  # pikselowy suwak: 10 bloków, klik ustawia głośność (0 = cisza)
            cv.create_rectangle(32 + n * 28, 428, 32 + n * 28 + 24, 452, fill="#d97757" if n < volume and sound_on else "#5c5c5c", width=0, tags=f"vol:{n + 1}")
        cv.create_text(32 - 2, 440, text="0", fill="#f0f0f0", font=(fam, 8), anchor="e", tags="vol:0")
        button(92, 474, WW - 92, 508, T("ok"), "ok", False)

    def click(e):
        tags = cv.gettags("current")
        t = next((t for t in tags if t in ("ok", "mute", "rnd") or t.startswith(("lang:", "vol:", *(k + ":" for k in WEAR)))), None)
        if not t:
            return
        global lang
        if t == "ok":
            save_cfg()
            global setup_pos
            setup_pos = None
            win.destroy()
            greet()
            return
        if t == "mute":
            global sound_on
            sound_on = not sound_on
            sound_var.set(sound_on)
            save_cfg()
            render()
            sfx("msg")
            return
        k, _, v = t.partition(":")
        if k == "vol":
            global volume
            volume = int(v)
            build_snd()
            sound_on = True
            sound_var.set(True)
            sfx("msg")
        elif k == "lang":
            lang = v
        else:
            for slot in WEAR if k == "rnd" else (k,):
                items = list(WEAR[slot][2])
                outfit[slot] = random.choice(items) if k == "rnd" else items[(items.index(outfit[slot]) + int(v)) % len(items)]
            sfx("pop")
        save_cfg()
        build_menu()
        render()

    cv.bind("<Button-1>", click)
    render()

c.bind("<Button-1>", press)
c.bind("<B1-Motion>", move)
c.bind("<ButtonRelease-1>", release)
c.bind("<Double-Button-1>", lambda e: toggle_sleep())
c.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

for target in (agent_loop, tts_loop):  # model i Whisper ładują się dopiero gdy są potrzebne (VRAM dla gier)
    threading.Thread(target=target, daemon=True).start()
build_menu()
if first_run:
    open_setup()
else:
    greet()
frame()
root.mainloop()
