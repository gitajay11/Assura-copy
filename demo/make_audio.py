"""Turn narration.json into one MP3 per line (neural voice via edge-tts) and record each clip's duration.

   demo\\tools\\Scripts\\python make_audio.py
Re-runs only regenerate lines whose text (or voice) changed. Needs network access for the TTS service.
The only data sent is the narration text itself (synthetic demo wording).
"""
import asyncio
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import edge_tts
import imageio_ffmpeg

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "audio"
OUT.mkdir(parents=True, exist_ok=True)
VOICE = "en-IN-NeerjaNeural"       # Indian English neural voice
RATE = "-4%"                        # a touch slower than default: easier to follow
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def duration(path: Path) -> float:
    err = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


async def make(i: str, text: str, prev: dict) -> dict:
    key = hashlib.sha256(f"{VOICE}|{RATE}|{text}".encode()).hexdigest()[:16]
    f = OUT / f"{i}.mp3"
    if prev.get(i, {}).get("key") == key and f.exists():
        return prev[i]
    for attempt in range(4):
        try:
            await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(f))
            break
        except Exception as e:  # network hiccup: retry
            if attempt == 3:
                raise
            print(f"  retry {i}: {e}")
            await asyncio.sleep(2 + attempt * 2)
    return {"file": f.name, "dur": round(duration(f), 3), "key": key}


async def main() -> None:
    lines = json.loads((HERE / "out" / "narration.json").read_text(encoding="utf-8"))
    mf = OUT / "manifest.json"
    prev = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    done: dict = {}
    for n, (i, text) in enumerate(lines.items(), 1):
        done[i] = await make(i, text, prev)
        print(f"[{n:2}/{len(lines)}] {i:14} {done[i]['dur']:5.1f}s")
    mf.write_text(json.dumps(done, indent=1), encoding="utf-8")
    total = sum(v["dur"] for v in done.values())
    print(f"{len(done)} clips, {total / 60:.1f} minutes of speech")


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(0)
