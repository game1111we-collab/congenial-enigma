"""Live dub v3: fit each line to the game's subtitle duration; distinct timbre per character."""
import array, ctypes as C, ctypes.wintypes as W, struct, subprocess, sys

V2 = r"C:\Users\admins\Desktop\GoW_ThaiDub\engine\live_dub_edge_v2.py"
v2src = open(V2, encoding="utf-8").read()
split_at = v2src.index("device = miniaudio")
exec(v2src[:split_at])

# timbre factor: below 1 = deeper/larger voice, above 1 = smaller/younger voice
TIMBRE = {"Kratos": 0.84, "Atreus": 1.20, "Mimir": 1.07, "Thor": 0.91,
          "Odin": 0.95, "Baldur": 1.00, "Freya": 0.95, "Faye": 1.05}
MAX_FAST = 1.35   # extra speed limit on top of synthesis rate, keeps speech clear
who_of = {}
with open(CSV, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        who_of[int(r["subtitle_id"])] = (r.get("speaker") or "").strip()

k32 = C.WinDLL("kernel32"); psapi = C.WinDLL("psapi")
k32.OpenProcess.restype = W.HANDLE
k32.ReadProcessMemory.argtypes = [W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p]
psapi.EnumProcessModules.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, C.c_void_p]
game = {"h": None, "base": None}

def attach():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq GoW.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True, errors="replace").stdout
    if "GoW.exe" not in out:
        return False
    h = k32.OpenProcess(0x0410, False, int(out.split('","')[1]))  # read-only access
    mod = (C.c_void_p * 1)(); need = W.DWORD()
    if not h or not psapi.EnumProcessModules(h, mod, C.sizeof(mod), C.byref(need)):
        return False
    game.update(h=h, base=mod[0])
    return True

def rd(addr, fmt):
    n = struct.calcsize(fmt); buf = C.create_string_buffer(n)
    if not k32.ReadProcessMemory(game["h"], addr, buf, n, None):
        return None
    return struct.unpack(fmt, buf.raw)

def subtitle_seconds(sid):
    for attempt in (1, 2):
        if game["h"] and rd(game["base"], "<H"):
            break
        if not attach():
            return None
    recs = rd(game["base"] + 0x2CCBC40, "<Q")
    if not recs:
        return None
    for i in range(8):
        v = rd(game["base"] + 0x22E99D0 + i * 0x50 + 0x40, "<Qi")
        if v and v[0] and v[1] >= 0:
            r = rd(recs[0] + v[1] * 0x14, "<IIIIi")
            if r and r[4] == sid and 0.2 < (r[3] - r[2]) / 1000 < 30:
                return (r[3] - r[2]) / 1000
    return None

def resample(a, factor):
    n = int(len(a) / factor); out = array.array("h", bytes(n * 2)); top = len(a) - 1
    for i in range(n):
        x = i * factor; j = int(x); t = x - j
        out[i] = int(a[j] + (a[min(j + 1, top)] - a[j]) * t)
    return out

def stretch(a, speed, frame=720, hop=360, seek=240):
    """WSOLA time-scaling: speed > 1 is shorter, pitch unchanged."""
    if abs(speed - 1) < 0.03 or len(a) < frame * 3:
        return a
    a = a + array.array("h", bytes(2 * (frame + seek + hop)))  # keeps the last word
    out = array.array("f", bytes(4 * (int(len(a) / speed) + frame * 2)))
    win = [i / hop if i < hop else (frame - i) / hop for i in range(frame)]
    prev, o, k = 0, 0, 0
    while True:
        want = int(k * hop * speed)
        if want + frame + seek >= len(a) or o + frame >= len(out):
            break
        best = want
        if k:
            ref = a[prev + hop: prev + hop + hop: 6]
            score = None
            for p in range(max(0, want - seek), want + seek, 6):
                s = sum(x * y for x, y in zip(ref, a[p: p + hop: 6]))
                if score is None or s > score:
                    score, best = s, p
        for i in range(frame):
            out[o + i] += a[best + i] * win[i]
        prev, o, k = best, o + hop, k + 1
    return array.array("h", (max(-32768, min(32767, int(x))) for x in out[:o + hop]))

def shaped(sid, seconds):
    f = TIMBRE.get(who_of.get(sid), 1.0)
    a = resample(trimmed(sid), f)          # changes timbre and length
    natural = len(a) * f / 24000           # length before the timbre change
    target = seconds if seconds else natural / 1.05
    target = max(target, natural / MAX_FAST)
    target = min(target, natural)          # never slow speech down
    return stretch(a, (len(a) / 24000) / target)

def speak(sid, queued):
    try:
        seconds = subtitle_seconds(sid)
        load(sid)
        data = shaped(sid, seconds)
    except Exception as e:
        say("error %d %s: %s" % (sid, type(e).__name__, str(e)[:120])); return
    waited = time.time() - queued
    if waited > 4:
        say("drop late %d (%.1fs)" % (sid, waited)); return
    who = speaker_of[sid]
    with mix_lock:
        left = max([len(v["data"]) - v["pos"] for v in active if v["who"] == who] or [0])
        if 0 < left <= 28800:
            data = array.array("h", bytes(left * 2)) + data
        if left > 28800:
            active[:] = [v for v in active if v["who"] != who]
        active.append({"data": data, "pos": 0, "who": who})
    say("play %d %s wait=%.2fs subtitle=%s audio=%.2fs" % (
        sid, who_of.get(sid), waited, "%.2f" % seconds if seconds else "?", len(data) / 24000))

if "--selftest" in sys.argv:
    for sid in (100001, 100095, 100123):
        if sid in lines:
            load(sid); t = time.time()
            data = shaped(sid, 1.5)
            say("selftest %d %s source=%.2fs out=%.2fs process=%.2fs" % (
                sid, who_of[sid], len(trimmed(sid)) / 24000, len(data) / 24000, time.time() - t))
else:
    exec(v2src[split_at:])
