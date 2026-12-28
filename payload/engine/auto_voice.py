"""Auto voice profiles for named speakers without one. exec'ed by live_dub_full.py; RAM only."""
import hashlib

def is_unnamed(name):
    return not name or name.startswith("\u0e44\u0e21\u0e48") or name.lower() in ("unknown", "none")

def make_profile(name, gender, age, size):
    """Stable per name: same character gets the same voice on every launch."""
    h = hashlib.md5(name.encode("utf-8")).digest()
    voice = FEMALE if gender == "f" else MALE
    timbre = {"small": 1.10, "normal": 1.0, "large": 0.90}.get(size, 1.0)
    pitch = {"child": 14, "adult": 0, "old": -5}.get(age, 0) + h[0] % 9 - 4
    rate = {"child": 12, "adult": 8, "old": 2}.get(age, 8)
    timbre = round(timbre * (1.08 if age == "child" else 1) + (h[1] % 7 - 3) / 100, 2)
    return (voice, "%+dHz" % pitch, "%+d%%" % rate), timbre

def guess(name):
    n = name.lower()
    female = any(w in n for w in ("woman", "girl", "female", "mother", "witch", "queen", "lady", "valkyrie", "daughter"))
    age = "child" if any(w in n for w in ("child", "boy", "girl", "kid")) else \
          "old" if any(w in n for w in ("old", "elder", "ancient")) else "adult"
    size = "large" if any(w in n for w in ("giant", "troll", "warrior", "dragon", "serpent", "ogre")) else "normal"
    return ("f" if female else "m"), age, size

def apply_profile(name, traits):
    PROFILES[name], TIMBRE[name] = make_profile(name, *traits)
    for sid, entry in list(lines.items()):
        if who_of.get(sid) == name:
            lines[sid] = (entry[0], *PROFILES[name])

unknown = sorted({w for w in list(who_of.values()) + [p[0] for p in pending.values()]
                  if w not in PROFILES and not is_unnamed(w)})
for _name in unknown:
    apply_profile(_name, guess(_name))
say("auto voice profiles: %d" % len(unknown))

def refine_profiles():
    """Ask Gemini once for gender/age/size; keep the name-based guess if it fails."""
    if not unknown:
        return
    try:
        prompt = ("Characters from the game God of War (2018). For each name return JSON only: "
                  "{name: {\"g\": \"m\" or \"f\", \"a\": \"child\"|\"adult\"|\"old\", "
                  "\"s\": \"small\"|\"normal\"|\"large\"}}.\n" + "\n".join(unknown))
        data = api(pick_model() + ":generateContent", {"contents": [{"parts": [{"text": prompt}]}],
                   "generationConfig": {"responseMimeType": "application/json"}})
        for name, t in json.loads(data["candidates"][0]["content"]["parts"][0]["text"]).items():
            if name in unknown:
                apply_profile(name, (t.get("g"), t.get("a"), t.get("s")))
                cache_drop(name)
        say("auto voice profiles refined by Gemini")
    except Exception as e:
        say("profile refine skipped: %s" % type(e).__name__)

def cache_drop(name):
    for sid in [s for s in list(cache) if who_of.get(s) == name]:
        cache.pop(sid, None)
