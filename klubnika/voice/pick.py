#!/usr/bin/env python3
"""Pick the best take of every voice line: transcribe each candidate with Whisper (local), keep the takes whose
   text matches the script and whose length is plausible for the number of syllables, then prefer the closest
   voice match (narrator) or the most typical duration (characters).
   python pick.py --raw raw --out ../out/vo [--ref your_voice.wav] [--force c1=1,n2=0]"""
import argparse, json, pathlib, re, difflib, numpy as np, librosa, soundfile as sf
ap = argparse.ArgumentParser(); ap.add_argument("--raw", default="raw"); ap.add_argument("--out", default="../out/vo"); ap.add_argument("--ref", default="")
ap.add_argument("--force", default="", help="comma-separated id=take overrides")
a = ap.parse_args()
here = pathlib.Path(__file__).parent; raw = pathlib.Path(a.raw); out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
force = dict(kv.split("=") for kv in a.force.split(",") if kv)
cache_p = raw / "takes.json"; cache = json.load(open(cache_p)) if cache_p.exists() else {}
NUM = {"3": "три", "03": "три"}
def norm(s):
    s = s.lower().replace("ё", "е"); s = re.sub(r"[^а-яa-z0-9 ]+", " ", s)
    return " ".join(NUM.get(w, w) for w in s.split())
def expected(text):   # rough speaking time: syllables + sentence breaks
    return 0.17 * len(re.findall(r"[аеёиоуыэюя]", text.lower())) + 0.25 * len(re.findall(r"[.!?:]\s+\S", text))
todo = [p for p in sorted(raw.glob("[a-z][0-9]_*.wav")) if p.name not in cache]
if todo:
    from faster_whisper import WhisperModel
    asr = WhisperModel("medium", device="cpu", compute_type="int8", cpu_threads=4)
    emb = None
    if a.ref:
        import torch
        from chatterbox.models.voice_encoder import VoiceEncoder
        from huggingface_hub import hf_hub_download
        ve = VoiceEncoder(); ve.load_state_dict(torch.load(hf_hub_download("ResembleAI/chatterbox", "ve.pt"), map_location="cpu", weights_only=True)); ve.eval()
        def emb(path):
            w, _ = librosa.load(path, sr=16000); w, _ = librosa.effects.trim(w, top_db=35)
            e = np.asarray(ve.embeds_from_wavs([w], sample_rate=16000)).mean(0); return e / np.linalg.norm(e)
        ref = emb(a.ref)
    for p in todo:
        segs, _ = asr.transcribe(str(p), language="ru", beam_size=5); heard = " ".join(s.text.strip() for s in segs)
        w, sr = librosa.load(str(p), sr=None); wt, _ = librosa.effects.trim(w, top_db=35)
        cache[p.name] = dict(heard=heard, dur=round(len(wt) / sr, 2), sim=round(float(ref @ emb(str(p))), 3) if (emb and p.name[0] == "n") else 0.0)
    json.dump(cache, open(cache_p, "w"), ensure_ascii=False, indent=1)
report = {}
for ln in json.load(open(here / "lines.json"))["lines"]:
    cands = [dict(name=k, take=k.split("_")[1].split(".")[0], **v, match=difflib.SequenceMatcher(None, norm(ln["text"]), norm(v["heard"])).ratio())
             for k, v in sorted(cache.items()) if k.startswith(ln["id"] + "_")]
    if not cands: print(ln["id"], "NO CANDIDATES"); continue
    exp = expected(ln["text"])
    best = max(c["match"] for c in cands); good = [c for c in cands if c["match"] >= best - 1e-6]
    sane = [c for c in good if 0.6 * exp <= c["dur"] <= 1.6 * exp] or good
    if ln["id"] in force: pick = next(c for c in cands if c["take"] == force[ln["id"]])
    elif ln["role"] == "narrator": pick = max(sane, key=lambda c: c["sim"])
    else: pick = min(sane, key=lambda c: abs(c["dur"] - float(np.median([c["dur"] for c in sane]))))
    w, sr = librosa.load(str(raw / pick["name"]), sr=24000); sf.write(str(out / f"{ln['id']}.wav"), w, 24000, subtype="PCM_16")
    report[ln["id"]] = dict(role=ln["role"], take=pick["name"], heard=pick["heard"], match=round(pick["match"], 2), dur=pick["dur"], sim=pick["sim"])
    print(f"{ln['id']} {ln['role']:8s} -> take {pick['take']}  {pick['dur']:.2f}s (expected ~{exp:.1f}s)  «{pick['heard']}»   all: " +
          "  ".join(f"[{c['take']}] {c['match']:.2f} {c['dur']:.1f}s" + (f" sim{c['sim']:.2f}" if ln['role'] == 'narrator' else "") for c in cands), flush=True)
json.dump(report, open(out / "report.json", "w"), ensure_ascii=False, indent=1)
