"""Live dub v2: trimmed, faster lines and a small mixer so fast subtitles are not queued."""
import array, os, threading, time, wave, io

ROOT = r"C:\Users\admins\Desktop\GoW_ThaiDub"
src = open(ROOT + r"\engine\live_dub_edge.py", encoding="utf-8").read()
# reuse line loading, synthesis and RAM cache from v1
exec(src.split("def prefetch():")[0])

SPEED = 15        # extra speaking rate, percent
for sid, (text, voice, pitch, rate) in list(lines.items()):
    clean = " ".join(text.replace("\u2014", " ").replace("...", " ").replace("\u2026", " ").split())
    lines[sid] = (clean or text, voice, pitch, "%+d%%" % (int(rate.rstrip("%")) + SPEED))
speaker_of = {sid: (v[1], v[2]) for sid, v in lines.items()}

def trimmed(sid):
    with wave.open(io.BytesIO(cache[sid])) as w:
        a = array.array("h", w.readframes(w.getnframes()))
    first = next((i for i, x in enumerate(a) if abs(x) > 100), 0)
    last = next((i for i in range(len(a) - 1, -1, -1) if abs(a[i]) > 100), len(a) - 1)
    return a[max(0, first - 1200): last + 2400]

active, mix_lock = [], threading.Lock()

def mixer():
    frames = yield b""
    while True:
        out = array.array("h", bytes(frames * 2))
        with mix_lock:
            for v in active[:]:
                chunk = v["data"][v["pos"]:v["pos"] + frames]
                for i, x in enumerate(chunk):
                    y = out[i] + x
                    out[i] = 32767 if y > 32767 else -32768 if y < -32768 else y
                v["pos"] += len(chunk)
                if v["pos"] >= len(v["data"]):
                    active.remove(v)
        frames = yield out

def speak(sid, queued):
    try:
        load(sid)
        data = trimmed(sid)
    except Exception as e:
        say("load error %d %s" % (sid, type(e).__name__)); return
    waited = time.time() - queued
    if waited > 4:
        say("drop late %d (%.1fs)" % (sid, waited)); return
    who = speaker_of[sid]
    with mix_lock:
        # the same character never talks over itself; other characters may overlap
        active[:] = [v for v in active if v["who"] != who]
        active.append({"data": data, "pos": 0, "who": who})
    say("play %d wait=%.2fs len=%.2fs" % (sid, waited, len(data) / 24000))

def prefetch():
    for sid in sorted(lines):
        for attempt in (1, 2):
            try:
                load(sid); break
            except Exception as e:
                say("load error %d %s" % (sid, type(e).__name__)); time.sleep(2)
    say("preloaded %d/%d" % (len(cache), len(lines)))

device = miniaudio.PlaybackDevice(output_format=miniaudio.SampleFormat.SIGNED16,
                                  nchannels=1, sample_rate=24000, buffersize_msec=60)
gen = mixer(); next(gen); device.start(gen)
say("v2 ready, %d lines" % len(lines))
threading.Thread(target=prefetch, daemon=True).start()

last = {}
pos = os.path.getsize(HOOK_LOG) if os.path.exists(HOOK_LOG) else 0
end = time.time() + 6 * 3600
while time.time() < end:
    time.sleep(0.03)
    if not os.path.exists(HOOK_LOG):
        continue
    size = os.path.getsize(HOOK_LOG)
    if size < pos:
        pos = 0
    if size == pos:
        continue
    with open(HOOK_LOG, "rb") as f:
        f.seek(pos)
        chunk = f.read()
    done = chunk.rfind(b"\n") + 1
    pos += done
    for row in chunk[:done].decode("utf-8", "replace").splitlines():
        parts = row.split("\t")
        if len(parts) < 2 or not parts[1].isdigit():
            continue
        sid, now = int(parts[1]), time.time()
        seen, last[sid] = last.get(sid, 0), now
        if now - seen >= REPEAT_GUARD and sid in lines:
            threading.Thread(target=speak, args=(sid, now), daemon=True).start()
device.close()
