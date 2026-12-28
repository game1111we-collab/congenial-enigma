"""Live dub: whole game. Approved CSV lines first, other lines from the FULL_STATUS export."""
import os, re, sys, threading, time

TOOLS = r"C:\Users\admins\Desktop\GoW_ThaiDub\engine"
core = open(TOOLS + r"\dub_core_v3.py", encoding="utf-8").read()
exec(core.split('if "--selftest" in sys.argv:')[0])

FULL = r"C:\Users\admins\Desktop\GoW_ThaiDub\data\God_of_War_Thai_Dialogue_FULL_STATUS_20261221.txt"
NEUTRAL = (MALE, "+4Hz", "+8%")  # same voice as Baldur (timbre 1.0 by default)
PROFILES = {  # voice, pitch, rate  (gentler than v3 so speech sounds natural)
    "Kratos": (MALE, "-8Hz", "+2%"), "Atreus": (MALE, "+10Hz", "+10%"),
    "Mimir": (MALE, "+3Hz", "+10%"), "Thor": (MALE, "-6Hz", "+4%"),
    "Odin": (MALE, "-3Hz", "+2%"), "Baldur": (MALE, "+4Hz", "+8%"),
    "Freya": (FEMALE, "+0Hz", "+6%"), "Faye": (FEMALE, "-2Hz", "+2%")}
TIMBRE.clear()
TIMBRE.update({"Kratos": 0.92, "Atreus": 1.12, "Mimir": 1.04, "Thor": 0.94,
               "Odin": 0.97, "Freya": 0.98, "Faye": 1.03, "Brok": 0.95, "Sindri": 1.07})

# other characters: (voice, pitch, rate), timbre
_MORE = {
    "Brok": (MALE, "-4Hz", "+10%", 0.88), "Sindri": (MALE, "+8Hz", "+14%", 1.08),
    "Modi": (MALE, "+5Hz", "+10%", 1.06), "Magni": (MALE, "-7Hz", "+4%", 0.93),
    "Ratatoskr": (MALE, "+16Hz", "+16%", 1.20),
    "Sigrun": (FEMALE, "-6Hz", "+2%", 0.90), "Gunnr": (FEMALE, "-4Hz", "+6%", 0.93),
    "Kara": (FEMALE, "+2Hz", "+8%", 1.00), "Olrun": (FEMALE, "+0Hz", "+4%", 0.96),
    "Rota": (FEMALE, "-3Hz", "+8%", 0.94), "Eir": (FEMALE, "+4Hz", "+6%", 1.04),
    "Geirdriful": (FEMALE, "-2Hz", "+4%", 0.92), "Gondul": (FEMALE, "+3Hz", "+8%", 1.02),
    "Hildr": (FEMALE, "+1Hz", "+10%", 0.98)}
for _n in range(1, 6):
    _MORE["Human Bandit %d" % _n] = (MALE, "%+dHz" % (3 * _n - 9), "+10%", 0.90 + 0.04 * _n)
for _name, (_v, _p, _r, _t) in _MORE.items():
    PROFILES[_name] = (_v, _p, _r)
    TIMBRE[_name] = _t

approved = set(lines)
block = re.compile(r"\[(\d+)\] \[SPOKEN_DIALOGUE\] \[(.*?)\]\s*\nEN: .*?\nTH: (.*?)(?=\nSTATUS:|\n-{10}|\Z)", re.S)
with open(FULL, encoding="utf-8-sig") as f:
    for m in block.finditer(f.read()):
        sid, who, text = int(m.group(1)), m.group(2).strip(), " ".join(m.group(3).split())
        if sid in approved or not re.search("[\u0e01-\u0e2e]", text) or text.startswith("["):
            continue
        lines[sid] = (text, *NEUTRAL)
        who_of[sid] = who

for sid, (text, voice, pitch, rate) in list(lines.items()):
    who = who_of.get(sid, "")
    profile = PROFILES.get(who, NEUTRAL)
    clean = " ".join(text.replace("\u2014", " ").replace("...", " ").replace("\u2026", " ").split())
    lines[sid] = (clean or text, *profile)
    speaker_of[sid] = who or "unknown"

cursor = [min(lines)]
exec(open(TOOLS + r"\live_translate.py", encoding="utf-8").read())
exec(open(TOOLS + r"\auto_voice.py", encoding="utf-8").read())
if "--count" not in sys.argv:
    threading.Thread(target=refine_profiles, daemon=True).start()
_speak = speak

def speak(sid, queued):
    cursor[0] = sid
    recent.append(sid)
    del recent[:-3]
    try:
        ensure(sid)
    except Exception as e:
        say("translate error %d %s" % (sid, type(e).__name__)); return
    if sid in lines:
        _speak(sid, queued)

AHEAD = 10
recent = []  # last few subtitle ids actually shown (conversations can interleave)

ORDER = []  # all subtitle ids, sorted once

def targets():
    if not ORDER:
        ORDER.extend(sorted(set(lines) | set(pending)))
    out, order = [], ORDER
    import bisect as bs
    for sid in reversed(recent or [order[0] - 1]):
        i = bs.bisect_right(order, sid)
        out += [x for x in order[i:i + AHEAD] if x not in out]
    return out

def prefetch():
    failed = set()
    while True:
        todo = [x for x in targets() if x in lines and x not in cache and x not in failed]
        if not todo:
            time.sleep(0.2); continue
        try:
            load(todo[0])
        except Exception as e:
            failed.add(todo[0]); say("load error %d %s" % (todo[0], type(e).__name__)); time.sleep(1)
        while len(cache) > 90:
            cache.pop(list(cache)[0], None)

def exit_with_game():
    seen = False
    while True:
        time.sleep(10)
        running = attach()
        seen = seen or running
        if seen and not running:
            os._exit(0)

say("lines: approved=%d ready=%d to_translate=%d" % (len(approved), len(lines), len([x for x in pending if x not in lines])))
if "--trtest" in sys.argv:
    todo = sorted(x for x in pending if x not in lines)[:3]
    say("google: " + google(pending[todo[0]][1]))
    model = pick_model(); say(model); say(str(gemini_batch(model, todo)))
    sys.exit()
if "--count" not in sys.argv:
    threading.Thread(target=exit_with_game, daemon=True).start()
    threading.Thread(target=translator, daemon=True).start()
    for _ in range(2):
        threading.Thread(target=prefetch, daemon=True).start()
    exec(v2src[split_at:].replace("and sid in lines:", "and (sid in lines or sid in pending):"))
