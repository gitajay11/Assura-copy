"""Place every narration clip at the moment it was spoken in the recording and merge it with the video -> MP4.

   demo\\tools\\Scripts\\python mux.py
Reads out/clips.json (written by record_demo.mjs: [{id, start}] in ms of video time) and out/audio/manifest.json.
"""
import json
import subprocess
from pathlib import Path

import imageio_ffmpeg

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
OFFSET_MS = 250        # the recording starts slightly before the script's clock; shifts speech to match the picture

clips = json.loads((OUT / "clips.json").read_text(encoding="utf-8"))
man = json.loads((OUT / "audio" / "manifest.json").read_text(encoding="utf-8"))
video = OUT / "assura_demo.webm"
final = OUT / "assura_demo_narrated.mp4"

inputs, chains, labels = ["-i", str(video)], [], []
for n, c in enumerate(clips, 1):
    inputs += ["-i", str(OUT / "audio" / man[c["id"]]["file"])]
    d = int(c["start"] + OFFSET_MS)
    chains.append(f"[{n}:a]adelay={d}|{d},volume=1.0[a{n}]")
    labels.append(f"[a{n}]")
graph = ";".join(chains) + f";{''.join(labels)}amix=inputs={len(clips)}:normalize=0:dropout_transition=0[aout]"
script = OUT / "filter.txt"
script.write_text(graph, encoding="utf-8")

cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex_script", str(script),
       "-map", "0:v", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(final)]
print(f"merging {len(clips)} clips into {final.name} ...")
subprocess.run(cmd, check=True)
print(f"done: {final} ({final.stat().st_size / 1e6:.1f} MB)")
