"""Swap the IG reel ending for the locked briq.kr endcard (9:16), keeping all audio.

Usage:
  python3 apply_locked_endcard.py <ig-package-folder> [01 02 ...] [--source <build-folder>]
  python3 apply_locked_endcard.py <ig-package-folder> --verify [--source <build-folder>]

Each reel is rebuilt from its own source video. The source is identified by the
sha256 that package_ig_from_shorts.py writes to manifest.json, so a cached copy
from another batch can never be picked up. Every output is compared with that
source before it replaces reel.mp4.
"""
from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "instagram-drafts"))
from reel_endcard import save_endcard  # noqa: E402

MIN_END = 4.5
MAX_FRAME_DIFF = 6.0  # mean abs difference on 0-255; re-encoding stays near 1
MIN_AUDIO_CORR = 0.8


def fail(n, msg):
    print(f"BLOCKED {n:02d}: {msg}", flush=True)
    sys.exit(1)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def probe(path: Path, detect: bool = False):
    vf = ["-vf", "blackdetect=d=0.5:pic_th=0.85:pix_th=0.14"] if detect else ["-t", "0"]
    r = subprocess.run([FF, "-hide_banner", "-i", str(path), *vf, "-an", "-f", "null", "-"],
                       capture_output=True, text=True)
    dm = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    if not dm:
        raise SystemExit(f"cannot read duration of {path}")
    dur = int(dm.group(1)) * 3600 + int(dm.group(2)) * 60 + float(dm.group(3))
    return dur, re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)


def end_start(n, src: Path):
    # find old endcard start (last full-dark interval)
    dur, m = probe(src, detect=True)
    if not m:
        fail(n, "NO BLACK FOUND")
    t_start, t_end = float(m[-1][0]), float(m[-1][1])
    if abs(t_end - dur) > 0.6:
        fail(n, f"last black does not reach end {m[-1]} {dur}")
    return round(t_start, 3), dur


def raw(path: Path, args: list[str], pre: list[str] = ()) -> bytes:
    return subprocess.run([FF, "-v", "error", *pre, "-i", str(path), *args, "-"],
                          capture_output=True).stdout


def frame(path: Path, t: float) -> bytes:
    return raw(path, ["-frames:v", "1", "-vf", "scale=72:128", "-pix_fmt", "rgb24", "-f", "rawvideo"],
               ["-ss", f"{t:.3f}"])


def envelope(path: Path, t: float) -> list[float]:
    pcm = array.array("h")
    data = raw(path, ["-t", f"{t:.3f}", "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le"])
    pcm.frombytes(data[: len(data) // 2 * 2])
    step = 400  # 50 ms
    return [sum(abs(x) for x in pcm[i:i + step]) / step for i in range(0, len(pcm) - step, step)]


def corr(a, b) -> float:
    k = min(len(a), len(b))
    if k < 10:
        return 0.0
    ma, mb = sum(a[:k]) / k, sum(b[:k]) / k
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(sum((x - ma) ** 2 for x in a[:k]) * sum((y - mb) ** 2 for y in b[:k]))
    return num / den if den else 0.0


def verify(n, src: Path, out: Path, t: float, dur: float) -> str:
    """Fail unless `out` shows and plays the same content as `src` up to the endcard."""
    want = t + max(MIN_END, dur - t)
    got, _ = probe(out)
    if abs(got - want) > 0.25:
        fail(n, f"duration {got:.2f}s does not match source (expected {want:.2f}s)")
    worst = 0.0
    for frac in (0.02, 0.2, 0.4, 0.6, 0.8, 0.95):
        a, b = frame(src, t * frac), frame(out, t * frac)
        if not a or len(a) != len(b):
            fail(n, f"cannot compare frames at {t * frac:.2f}s")
        worst = max(worst, sum(abs(x - y) for x, y in zip(a, b)) / len(a))
    if worst > MAX_FRAME_DIFF:
        fail(n, f"video does not match source {src} (frame diff {worst:.1f})")
    c = corr(envelope(src, t), envelope(out, t))
    if c < MIN_AUDIO_CORR:
        fail(n, f"audio does not match source {src} (correlation {c:.2f})")
    return f"frameDiff={worst:.2f} audioCorr={c:.2f}"


def find_source(n, d: Path, row: dict, cache: Path, build: Path | None, verifying: bool) -> Path:
    reel = d / "reel.mp4"
    current = sha256(reel)
    want = row.get("sourceSha256")

    if build is not None:
        slug = row.get("sourceSlug")
        mp4s = sorted((build / slug).glob("*.mp4")) if slug else []
        if not mp4s:
            fail(n, f"no source video for {slug!r} in {build}")
        meta = build / slug / "meta.json"
        if meta.is_file() and json.loads(meta.read_text(encoding="utf-8")).get("id") != row.get("id"):
            fail(n, f"source {slug} is a different product than {row.get('id')}")
        found = sha256(mp4s[0])
        if want and found != want:
            fail(n, f"source in {build} changed since packaging; package again")
        return mp4s[0]

    if want:
        for cand in (reel, cache / f"{want}.mp4", Path(row.get("sourceReel") or "/nonexistent")):
            if cand.is_file() and sha256(cand) == want:
                return cand
        fail(n, "source video not found or changed since packaging; package again or pass --source")

    # Older manifests carry no hash. Trust a cached source only if this exact
    # reel.mp4 is the output that was made from it.
    rec_path = cache / f"made-{current}.json"
    if rec_path.is_file():
        src_hash = json.loads(rec_path.read_text())["source"]
        cand = cache / f"{src_hash}.mp4"
        if cand.is_file() and sha256(cand) == src_hash:
            return cand
    if verifying or (d / "endcard.jpg").exists():
        fail(n, "cannot tell which video this reel came from; pass --source <build-folder> or package again")
    return reel


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("package")
    ap.add_argument("numbers", nargs="*", type=int)
    ap.add_argument("--source", help="build folder the package was made from")
    ap.add_argument("--verify", action="store_true", help="only check packaged reels against their sources")
    args = ap.parse_intermixed_args()

    base = Path(args.package).expanduser().resolve()
    build = Path(args.source).expanduser().resolve() if args.source else None
    manifest_path = base / "manifest.json"
    rows = {}
    if manifest_path.is_file():
        rows = {int(r["n"]): r for r in json.loads(manifest_path.read_text(encoding="utf-8"))}
    numbers = args.numbers or sorted(rows) or list(range(1, 11))
    cache = base.parent / f"{base.name}-orig-endcard"

    if args.verify:
        for n in numbers:
            d = base / f"{n:02d}"
            src = find_source(n, d, rows.get(n, {}), cache, build, True)
            if src == d / "reel.mp4" or sha256(src) == sha256(d / "reel.mp4"):
                fail(n, "endcard has not been applied")
            t, dur = end_start(n, src)
            print(f"VERIFIED {n:02d} {rows.get(n, {}).get('id', '')} {verify(n, src, d / 'reel.mp4', t, dur)}", flush=True)
        return

    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        end = Path(tmp) / "endcard.jpg"
        save_endcard(end, (1080, 1920))
        for n in numbers:
            d = base / f"{n:02d}"
            reel = d / "reel.mp4"
            src = find_source(n, d, rows.get(n, {}), cache, build, False)
            src_hash = sha256(src)
            kept = cache / f"{src_hash}.mp4"
            if not kept.is_file() or sha256(kept) != src_hash:
                shutil.copy2(src, kept)
            src = kept

            t, dur = end_start(n, src)
            hold = round(max(MIN_END, dur - t), 2)  # never cut the spoken CTA
            total = round(t + hold, 3)
            out = d / "reel.tmp.mp4"
            fc = (
                f"[0:v]trim=0:{t},setpts=PTS-STARTPTS,fps=30,format=yuv420p[v0];"
                f"[1:v]setpts=PTS-STARTPTS,fps=30,format=yuv420p[v1];"
                f"[v0][v1]concat=n=2:v=1:a=0[v];"
                f"[0:a]apad,atrim=0:{total},afade=t=out:st={round(total-0.8,3)}:d=0.8[a]"
            )
            cmd = [FF, "-y", "-hide_banner", "-v", "error", "-i", str(src), "-loop", "1", "-framerate", "30", "-t", str(hold), "-i", str(end),
                   "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
                   "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", "-movflags", "+faststart", str(out)]
            rr = subprocess.run(cmd, capture_output=True, text=True)
            if rr.returncode != 0:
                fail(n, f"ENCODE FAIL {rr.stderr[-400:]}")
            try:
                check = verify(n, src, out, t, dur)
            except SystemExit:
                out.unlink(missing_ok=True)
                raise
            (cache / f"made-{sha256(out)}.json").write_text(json.dumps({"source": src_hash}))
            out.replace(reel)
            shutil.copy2(end, d / "endcard.jpg")
            print(f"OK {n:02d} oldEndStart={t} oldDur={dur:.1f} -> {total:.1f}s (end hold {hold}s) {check}", flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
