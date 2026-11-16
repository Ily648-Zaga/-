#!/usr/bin/env python3
"""Character voices — Qwen3-TTS (Apache-2.0), locally on CPU. Each character's voice is first *designed* from a text
   description (no real person is imitated), then every line is cloned from that designed reference so the voice stays consistent.
   python gen_characters.py --out raw [--seeds 3]"""
import argparse, json, pathlib, torch, soundfile as sf
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="raw"); ap.add_argument("--seeds", type=int, default=3); ap.add_argument("--only", default="")
a = ap.parse_args()
torch.set_num_threads(4)
from qwen_tts import Qwen3TTSModel
here = pathlib.Path(__file__).parent; out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
cfg = json.load(open(here / "lines.json")); roles = {k: v for k, v in cfg["roles"].items() if v["engine"] == "qwen"}
want = lambda ln: ln["role"] in roles and (not a.only or ln["id"] in a.only.split(",") or ln["role"] in a.only.split(","))
todo = [ln for ln in cfg["lines"] if want(ln)]
need = {ln["role"] for ln in todo}
missing = [r for r in need if not (out / f"ref_{r}.wav").exists()]
if missing:
    m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", device_map="cpu", dtype=torch.float32)
    for r in missing:
        torch.manual_seed(7)
        wavs, sr = m.generate_voice_design(text=roles[r]["ref_text"], instruct=roles[r]["design"], language="Russian")
        sf.write(str(out / f"ref_{r}.wav"), wavs[0], sr); print("designed", r, "%.2fs" % (len(wavs[0]) / sr), flush=True)
    del m
m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cpu", dtype=torch.float32)
for ln in todo:
    r = ln["role"]
    for s in range(a.seeds):
        if (out / f"{ln['id']}_{s}.wav").exists(): continue          # resume-friendly
        torch.manual_seed(200 + s)
        wavs, sr = m.generate_voice_clone(text=ln["text"], language="Russian", ref_audio=str(out / f"ref_{r}.wav"), ref_text=roles[r]["ref_text"])
        sf.write(str(out / f"{ln['id']}_{s}.wav"), wavs[0], sr); print(ln["id"], s, "%.2fs" % (len(wavs[0]) / sr), flush=True)
