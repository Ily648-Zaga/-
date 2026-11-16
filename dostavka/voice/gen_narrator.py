#!/usr/bin/env python3
"""Narrator lines in the author's own (cloned) voice — Chatterbox Multilingual (MIT), runs locally on CPU.
   python gen_narrator.py --ref /path/to/your_voice.wav --out raw [--seeds 4]
   The reference recording is only read locally; keep it out of the repository."""
import argparse, json, pathlib, torch, torchaudio as ta
ap = argparse.ArgumentParser(); ap.add_argument("--ref", required=True); ap.add_argument("--out", default="raw"); ap.add_argument("--seeds", type=int, default=4)
ap.add_argument("--only", default="")
a = ap.parse_args()
torch.set_num_threads(4)
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
here = pathlib.Path(__file__).parent; out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
m.prepare_conditionals(a.ref, exaggeration=0.5)
for ln in json.load(open(here / "lines.json"))["lines"]:
    if ln["role"] != "narrator" or (a.only and ln["id"] not in a.only.split(",")): continue
    for s in range(a.seeds):
        if (out / f"{ln['id']}_{s}.wav").exists(): continue          # resume-friendly
        torch.manual_seed(100 + s)
        wav = m.generate(ln.get("stressed", ln["text"]), language_id="ru", exaggeration=0.55, cfg_weight=0.5, temperature=0.75)
        ta.save(str(out / f"{ln['id']}_{s}.wav"), wav, m.sr); print(ln["id"], s, "%.2fs" % (wav.shape[-1] / m.sr), flush=True)
