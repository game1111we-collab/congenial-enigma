"""Realtime translation add-on, exec'ed by live_dub_full.py. Translations are cached as text only."""
import bisect, json, re, urllib.parse, urllib.request, winreg

CACHE_TSV = r"C:\Users\admins\Desktop\GoW_ThaiDub\logs\translations_live.tsv"
pending = {}  # sid -> (speaker, english)
en_block = re.compile(r"\[(\d+)\] \[SPOKEN_DIALOGUE\] \[(.*?)\]\s*\nEN: (.*?)\nTH: ", re.S)
with open(FULL, encoding="utf-8-sig") as f:
    for m in en_block.finditer(f.read()):
        sid, en = int(m.group(1)), " ".join(m.group(3).split())
        if sid not in lines and en and not en.startswith(("(", "[")):
            pending[sid] = (m.group(2).strip(), en)

def add_line(sid, text):
    who = pending[sid][0]
    who_of[sid] = who
    speaker_of[sid] = who or "unknown"
    lines[sid] = (text, *PROFILES.get(who, NEUTRAL))

if os.path.exists(CACHE_TSV):
    for row in open(CACHE_TSV, encoding="utf-8").read().splitlines():
        sid, _, text = row.partition("\t")
        if sid.isdigit() and int(sid) in pending and text:
            add_line(int(sid), text)

def save(sid, text):
    text = " ".join(text.split())
    if re.search("[\u0e01-\u0e2e]", text):
        add_line(sid, text)   # RAM only

def google(text):
    """Free web endpoint, no key. Used when a line is needed right now."""
    url = "https://translate.googleapis.com/translate_a/single?" + urllib.parse.urlencode(
        {"client": "gtx", "sl": "en", "tl": "th", "dt": "t", "q": text})
    with urllib.request.urlopen(url, timeout=4) as r:
        return "".join(p[0] for p in json.load(r)[0] if p[0])

def gemini_key():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            key = winreg.QueryValueEx(k, "GEMINI_API_KEY")[0]
    return key

def api(path, body=None):
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/" + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json", "x-goog-api-key": gemini_key()})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)

def pick_model():
    names = [m["name"] for m in api("models?pageSize=200")["models"]
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    for pattern in (r"models/gemini-([\d.]+)-flash-lite$", r"models/gemini-([\d.]+)-flash$"):
        found = [(float(re.match(pattern, n).group(1)), n) for n in names if re.match(pattern, n)]
        if found:
            return max(found)[1]
    raise RuntimeError("no flash text model")

def gemini_batch(model, ids):
    script = "\n".join("%d\t%s\t%s" % (s, pending[s][0], pending[s][1]) for s in ids)
    prompt = ("Translate these God of War (2018) dialogue lines into natural spoken Thai for dubbing. "
              "Keep each line short enough to say in the same time as the English. Kratos is terse and formal "
              "(uses \u0e02\u0e49\u0e32 and \u0e40\u0e08\u0e49\u0e32); Atreus is his young son. "
              "Always use these spellings: Kratos=เครโทส, Atreus=อาเทรอุส, Mimir=มิเมียร์, Freya=เฟรยา, "
              "Baldur=บัลเดอร์, Brok=บร็อค, Sindri=ซินดรี, Faye=เฟย์, Thor=ธอร์, Odin=โอดิน, "
              "Modi=โมดี, Magni=แม็กนี, Jotunheim=โยทันไฮม์, Midgard=มิดการ์ด. "
              "Kratos calls Atreus เจ้า or เจ้าหนู (for Boy) and himself ข้า. "
              "Atreus calls Kratos ท่าน or พ่อ and himself ข้า. "
              "Return JSON only: an object mapping id to Thai text. Columns: id, speaker, English.\n" + script)
    data = api(model + ":generateContent", {"contents": [{"parts": [{"text": prompt}]}],
               "generationConfig": {"responseMimeType": "application/json"}})
    return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])

def translator():
    """Translate only the upcoming lines."""
    model, fails = None, 0
    while True:
        todo = [x for x in targets() if x in pending and x not in lines]
        if not todo:
            time.sleep(0.3); continue
        try:
            if fails < 3:
                model = model or pick_model()
                got = gemini_batch(model, todo)
                if isinstance(got, list):
                    got = {str(x.get("id")): x.get("thai") or x.get("text") or "" for x in got if isinstance(x, dict)}
                for k, v in got.items():
                    if k.isdigit() and int(k) in pending:
                        save(int(k), v)
                fails = 0
                time.sleep(2)
            else:
                for x in todo:
                    save(x, google(pending[x][1]))
                time.sleep(1)
        except Exception as e:
            fails += 1
            say("translate error %s %s" % (type(e).__name__, getattr(e, "code", "")))
            time.sleep(1)

def ensure(sid):
    if sid not in lines and sid in pending:
        save(sid, google(pending[sid][1]))
