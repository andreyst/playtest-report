"""Everything that touches the video or audio. Plain ffmpeg, no models."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed:\n{proc.stderr[-2000:]}")


def probe(video: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration,size:stream=codec_type,width,height", "-of", "json", str(video)],
        capture_output=True, text=True, check=True,
    ).stdout
    info = json.loads(out)
    vid = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    return {
        "duration": float(info["format"]["duration"]),
        "size": int(info["format"]["size"]),
        "width": vid.get("width"),
        "height": vid.get("height"),
    }


def extract_audio(video: Path, wav: Path) -> None:
    """16 kHz mono PCM, which is what Whisper wants."""
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn",
          "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])


def screenshot(video: Path, t: float, out: Path, max_width: int = 1920) -> None:
    _run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
          "-frames:v", "1", "-vf", f"scale='min({max_width},iw)':-2",
          "-q:v", "3", str(out)])


def bundle_video(video: Path, out: Path, mode: str) -> None:
    """Put a playable video next to the viewer.

    compress: re-encode to a much smaller H.264 file that is easy to send
    copy:     byte-for-byte copy of the original
    symlink:  link to the original (local viewing only, not sendable)
    """
    if out.exists() or out.is_symlink():
        out.unlink()
    if mode == "symlink":
        os.symlink(video.resolve(), out)
    elif mode == "copy":
        shutil.copy2(video, out)
    elif mode == "compress":
        tmp = out.with_suffix(".partial.mp4")
        _run(["ffmpeg", "-y", "-v", "error", "-i", str(video),
              "-vf", "scale=-2:'min(1080,ih)'", "-fps_mode", "cfr", "-r", "30",
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
              "-g", "60", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-b:a", "96k", "-ac", "2",
              "-movflags", "+faststart", str(tmp)])
        tmp.rename(out)
    else:
        raise ValueError(f"unknown video mode: {mode}")
