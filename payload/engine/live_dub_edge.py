"""Live dub with Edge TTS (same Thai voices as 9NA GameDuB). Audio is kept in RAM only."""
import asyncio, csv, io, os, queue, threading, time, wave, winsound
import edge_tts, miniaudio

ROOT = r"C:\Users\admins\Desktop\GoW_ThaiDub"
CSV = r"C:\Users\admins\Desktop\GoW_ThaiDub\data\translation_master.csv"
HOOK_LOG = ROOT + r"\logs\sid_hook.tsv"
MALE, FEMALE = "th-TH-NiwatNeural", "th-TH-PremwadeeNeural"
VOICES = {  # speaker: (voice, pitch, rate)
    "Kratos": (MALE, "-18Hz", "-5%"), "Atreus": (MALE, "+22Hz", "+5%"),
    "Mimir": (MALE, "+0Hz", "+5%"), "Thor": (MALE, "-10Hz", "+0%"),
    "Odin": (MALE, "-6Hz", "-3%"), "Baldur": (MALE, "+6Hz", "+0%"),
    "Freya": (FEMALE, "+0Hz", "+0%"), "Faye": (FEMALE, "-4Hz", "-3%")}
REPEAT_GUARD = 15.0

def say(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)

lines, skipped = {}, {}
with open(CSV, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        text = (r.get("user_translation_th") or "").strip()
        who = (r.get("speaker") or "").strip()
        if (r.get("content_type") or "").upper() != "SPOKEN_DIALOGUE" or not text:
            continue
        if who not in VOICES or any("\ue000" <= c <= "\uf8ff" for c in text):
            skipped[who] = skipped.get(who, 0) + 1
            continue
        lines[int(r["subtitle_id"])] = (text, *VOICES[who])

cache, locks, play_q = {}, {}, queue.Queue()

async def stream(text, voice, pitch, rate):
    data = bytearray()
    async for c in edge_tts.Communicate(text, voice, pitch=pitch, rate=rate).stream():
        if c["type"] == "audio":
            data.extend(c["data"])
    return bytes(data)

def load(sid):
    with locks.setdefault(sid, threading.Lock()):
        if sid in cache:
            return
        text, voice, pitch, rate = lines[sid]
        tries = [("en-US-AvaMultilingualNeural" if voice == FEMALE else voice, pitch, rate)]
        if voice == FEMALE:
            tries += [(MALE, "+28Hz", rate)]
        for i, (v, p, r) in enumerate(tries):
            try:
                mp3 = asyncio.run(asyncio.wait_for(stream(text, v, p, r), 20))
                if i:
                    say("fallback voice %d %s" % (sid, v))
                break
            except edge_tts.exceptions.NoAudioReceived:
                if i == len(tries) - 1:
                    raise
        pcm = miniaudio.decode(mp3, nchannels=1, sample_rate=24000)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes(pcm.samples.tobytes())
        cache[sid] = buf.getvalue()

def prefetch():
    fails = 0
    for sid in sorted(lines):
        try:
            load(sid)
            fails = 0
        except Exception as e:
            fails += 1
            say("load error %d %s: %s" % (sid, type(e).__name__, str(e)[:200]))
            if fails >= 20:
                say("STOP preloading"); break
            time.sleep(3)
    say("preloaded %d/%d" % (len(cache), len(lines)))

def player():
    while True:
        sid, queued = play_q.get()
        try:
            load(sid)
        except Exception as e:
            say("load error %d %s" % (sid, type(e).__name__)); continue
        waited = time.time() - queued
        if waited > 6:
            say("drop late %d (%.1fs)" % (sid, waited)); continue
        say("play %d wait=%.2fs" % (sid, waited))
        winsound.PlaySound(cache[sid], winsound.SND_MEMORY)

say("ready, %d lines, skipped %s" % (len(lines), skipped))
threading.Thread(target=prefetch, daemon=True).start()
threading.Thread(target=player, daemon=True).start()

last = {}
pos = os.path.getsize(HOOK_LOG) if os.path.exists(HOOK_LOG) else 0
end = time.time() + 4 * 3600
while time.time() < end:
    time.sleep(0.05)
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
        if now - seen >= REPEAT_GUARD:
            if sid in lines:
                play_q.put((sid, now))
            else:
                say("no approved line for %d" % sid)
say("done")
