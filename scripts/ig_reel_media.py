#!/usr/bin/env python3
"""Instagram-compatible reel encode, inspect, and normalize helpers.

Briq product reels are generated as H.264 High, yuv420p, 1080x1920, 30 fps,
closed GOP, AAC LC 48 kHz stereo, 128 kbps, with the moov atom at the front.
Instagram rejects AAC above 48 kHz. Original Flannels drafts used 96 kHz mono.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

IG_WIDTH = 1080
IG_HEIGHT = 1920
IG_FPS = 30
IG_AUDIO_RATE = 48000
IG_AUDIO_CHANNELS = 2
IG_AUDIO_BITRATE = "128k"
IG_MAX_DURATION = 90.0
IG_MIN_DURATION = 3.0
IG_MAX_BYTES = 300 * 1024 * 1024
IG_MAX_VIDEO_BITRATE = 25_000_000


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    bundled = (
        Path.home()
        / "Library/Python/3.9/lib/python/site-packages/imageio_ffmpeg/binaries/ffmpeg-osx64-v4.2.2"
    )
    if bundled.exists():
        return str(bundled)
    return "ffmpeg"


def find_ffprobe() -> str | None:
    return shutil.which("ffprobe")


FFMPEG = find_ffmpeg()
FFPROBE = find_ffprobe()


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True)


def instagram_video_filters() -> str:
    return (
        f"scale={IG_WIDTH}:{IG_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={IG_WIDTH}:{IG_HEIGHT}:(ow-iw)/2:(oh-ih)/2,"
        f"fps={IG_FPS},format=yuv420p"
    )


def instagram_encode_args() -> list[str]:
    """ffmpeg output args that produce an Instagram-ready reel."""
    return [
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-level",
        "4.0",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(IG_FPS),
        "-g",
        str(IG_FPS),
        "-keyint_min",
        str(IG_FPS),
        "-sc_threshold",
        "0",
        "-bf",
        "0",
        "-x264-params",
        "open_gop=0:keyint=30:min-keyint=30:scenecut=0",
        "-vf",
        instagram_video_filters(),
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_range",
        "tv",
        "-c:a",
        "aac",
        "-profile:a",
        "aac_low",
        "-b:a",
        IG_AUDIO_BITRATE,
        "-ar",
        str(IG_AUDIO_RATE),
        "-ac",
        str(IG_AUDIO_CHANNELS),
        "-movflags",
        "+faststart",
        "-brand",
        "mp42",
    ]


def atoms(path: Path) -> list[str]:
    data = path.read_bytes()
    i = 0
    out: list[str] = []
    while i + 8 <= len(data):
        size = int.from_bytes(data[i : i + 4], "big")
        typ = data[i + 4 : i + 8].decode("latin1")
        header = 8
        if size == 1:
            if i + 16 > len(data):
                break
            size = int.from_bytes(data[i + 8 : i + 16], "big")
            header = 16
        elif size == 0:
            size = len(data) - i
        if size < header:
            break
        out.append(typ)
        i += size
    return out


def _fps_value(raw: str | None) -> float:
    if not raw:
        return 0.0
    try:
        if "/" in raw:
            num, den = raw.split("/", 1)
            return float(num) / float(den) if float(den) else 0.0
        return float(raw)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0


def probe(path: Path) -> dict:
    if FFPROBE:
        proc = run(
            [
                FFPROBE,
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                str(path),
            ]
        )
        if proc.returncode == 0:
            return json.loads(proc.stdout)
    proc = run([FFMPEG, "-hide_banner", "-i", str(path)])
    text = proc.stderr or ""
    streams: list[dict] = []
    duration = None
    match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if match:
        duration = (
            int(match.group(1)) * 3600
            + int(match.group(2)) * 60
            + float(match.group(3))
        )
    for line in text.splitlines():
        if "Video:" in line:
            codec = re.search(r"Video: ([^,\s]+)", line)
            profile = re.search(r"Video: [^,(]+ \(([^)]+)\)", line)
            pix = re.search(r"(yuvj?420p|yuv422p|yuv444p)", line)
            wh = re.search(r"(\d{2,5})x(\d{2,5})", line)
            fps = re.search(r"([\d.]+) fps", line)
            streams.append(
                {
                    "codec_type": "video",
                    "codec_name": codec.group(1) if codec else None,
                    "profile": profile.group(1) if profile else None,
                    "pix_fmt": pix.group(1) if pix else None,
                    "width": int(wh.group(1)) if wh else None,
                    "height": int(wh.group(2)) if wh else None,
                    "avg_frame_rate": f"{fps.group(1)}/1" if fps else "0/1",
                    "duration": None if duration is None else str(duration),
                }
            )
        elif "Audio:" in line:
            codec = re.search(r"Audio: ([^,\s]+)", line)
            profile = re.search(r"Audio: [^,(]+ \(([^)]+)\)", line)
            rate = re.search(r"(\d+) Hz", line)
            channels = 1 if "mono" in line else 2 if "stereo" in line else None
            streams.append(
                {
                    "codec_type": "audio",
                    "codec_name": codec.group(1) if codec else None,
                    "profile": profile.group(1) if profile else None,
                    "sample_rate": rate.group(1) if rate else None,
                    "channels": channels,
                    "duration": None if duration is None else str(duration),
                }
            )
    if not streams:
        raise RuntimeError(text.strip()[:400] or "ffmpeg could not read file")
    return {
        "streams": streams,
        "format": {"duration": duration, "size": path.stat().st_size},
    }


def decode_errors(path: Path) -> str:
    proc = run([FFMPEG, "-v", "error", "-i", str(path), "-f", "null", "-"])
    return (proc.stderr or "").strip()


def inspect(path: Path) -> dict:
    info = probe(path)
    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    order = atoms(path)
    moov = order.index("moov") if "moov" in order else None
    mdat = order.index("mdat") if "mdat" in order else None
    issues: list[str] = []
    if video is None:
        issues.append("missing video stream")
    else:
        codec = (video.get("codec_name") or "").lower()
        if codec not in {"h264", "avc1"}:
            issues.append(f"video codec {video.get('codec_name')} is not h264")
        pix = video.get("pix_fmt")
        if pix not in {"yuv420p", "yuvj420p"}:
            issues.append(f"pixel format {pix} is not yuv420p")
        if int(video.get("width") or 0) != IG_WIDTH or int(video.get("height") or 0) != IG_HEIGHT:
            issues.append(
                f"resolution {video.get('width')}x{video.get('height')} is not {IG_WIDTH}x{IG_HEIGHT}"
            )
        fps_val = _fps_value(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        if not (23 <= fps_val <= 60):
            issues.append(f"frame rate {video.get('avg_frame_rate')} is outside 23-60")
        bit_rate = video.get("bit_rate") or (info.get("format") or {}).get("bit_rate")
        try:
            if bit_rate and int(bit_rate) > IG_MAX_VIDEO_BITRATE:
                issues.append(f"video bitrate {bit_rate} exceeds 25 Mbps")
        except (TypeError, ValueError):
            pass
    if audio is None:
        issues.append("missing audio stream")
    else:
        if (audio.get("codec_name") or "").lower() != "aac":
            issues.append(f"audio codec {audio.get('codec_name')} is not aac")
        rate = int(audio.get("sample_rate") or 0)
        if rate <= 0:
            issues.append("audio sample rate is missing")
        elif rate > IG_AUDIO_RATE:
            issues.append(f"audio sample rate {rate} Hz exceeds Instagram 48 kHz maximum")
        channels = int(audio.get("channels") or 0)
        if channels not in (1, 2):
            issues.append(f"audio channels {channels} is not 1 or 2")
    if moov is None or mdat is None or moov > mdat:
        issues.append("moov atom is not before mdat")
    duration = float((info.get("format") or {}).get("duration") or 0)
    if duration < IG_MIN_DURATION or duration > IG_MAX_DURATION:
        issues.append(f"duration {duration:.2f}s is outside {IG_MIN_DURATION:.0f}-{IG_MAX_DURATION:.0f}s")
    size = path.stat().st_size
    if size > IG_MAX_BYTES:
        issues.append(f"file size {size} exceeds Instagram 300 MB maximum")
    if video and audio and video.get("duration") and audio.get("duration"):
        delta = abs(float(video["duration"]) - float(audio["duration"]))
        if delta > 1.0:
            issues.append(f"audio/video duration differ by {delta:.2f}s")
    errors = decode_errors(path)
    if errors:
        issues.append("decode errors: " + errors[:300])
    return {
        "path": str(path),
        "size": size,
        "duration": duration,
        "atoms": order,
        "video": None
        if not video
        else {
            "codec": video.get("codec_name"),
            "profile": video.get("profile"),
            "pix_fmt": video.get("pix_fmt"),
            "width": video.get("width"),
            "height": video.get("height"),
            "fps": video.get("avg_frame_rate"),
            "bit_rate": video.get("bit_rate"),
            "duration": video.get("duration"),
        },
        "audio": None
        if not audio
        else {
            "codec": audio.get("codec_name"),
            "profile": audio.get("profile"),
            "sample_rate": audio.get("sample_rate"),
            "channels": audio.get("channels"),
            "bit_rate": audio.get("bit_rate"),
            "duration": audio.get("duration"),
        },
        "issues": issues,
        "ok": not issues,
    }


def encode_instagram_reel(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG,
        "-y",
        "-v",
        "error",
        "-i",
        str(src),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0",
        *instagram_encode_args(),
        str(dest),
    ]
    proc = run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "ffmpeg Instagram encode failed")


def prepare_instagram_reel(src: Path, dest: Path) -> dict:
    """Inspect src; copy if already compatible, otherwise normalize to dest."""
    before = inspect(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if before["ok"] and src.resolve() != dest.resolve():
        shutil.copy2(src, dest)
        after = inspect(dest)
        return {
            "source": before,
            "prepared": after,
            "normalized": False,
            "path": str(dest),
        }
    encode_instagram_reel(src, dest)
    after = inspect(dest)
    return {
        "source": before,
        "prepared": after,
        "normalized": True,
        "path": str(dest),
    }


def generate_sample_reel(
    dest: Path,
    *,
    seconds: float = 4.0,
    sample_rate: int = 48000,
    channels: int = 2,
    width: int = IG_WIDTH,
    height: int = IG_HEIGHT,
    compatible: bool = True,
) -> Path:
    """Create a tiny lavfi reel for offline tests. Never used for publishing."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s={width}x{height}:r=30:d={seconds}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate={sample_rate}:duration={seconds}",
        "-shortest",
        "-ac",
        str(channels),
    ]
    if compatible:
        cmd.extend(instagram_encode_args())
    else:
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-ar",
                str(sample_rate),
                "-ac",
                str(channels),
            ]
        )
    cmd.append(str(dest))
    proc = run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "failed to generate sample reel")
    return dest
