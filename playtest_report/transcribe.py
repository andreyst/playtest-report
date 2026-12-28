"""Local speech-to-text with Whisper large-v3 (MLX, runs on Apple Silicon)."""

from __future__ import annotations

from pathlib import Path

DEFAULT_MODEL = "mlx-community/whisper-large-v3-mlx"


def transcribe(wav: Path, model: str = DEFAULT_MODEL, language: str | None = None) -> dict:
    import mlx_whisper

    result = mlx_whisper.transcribe(
        str(wav),
        path_or_hf_repo=model,
        language=language,
        word_timestamps=True,
        # Long recordings with music and silence make Whisper loop or invent
        # text; these two settings are the standard guard against that.
        condition_on_previous_text=False,
        hallucination_silence_threshold=2.0,
        verbose=False,
    )
    segments = []
    for seg in result["segments"]:
        text = seg["text"].strip()
        if not text:
            continue
        segments.append({
            "start": round(float(seg["start"]), 2),
            "end": round(float(seg["end"]), 2),
            "text": text,
        })
    return {"language": result.get("language"), "model": model, "segments": segments}


def fmt_time(t: float, hours: bool = False) -> str:
    t = int(t)
    h, m, s = t // 3600, (t % 3600) // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if (hours or h) else f"{m:02d}:{s:02d}"


def parse_time(value) -> float:
    """Accepts seconds, "MM:SS" or "H:MM:SS"."""
    if isinstance(value, (int, float)):
        return float(value)
    parts = [float(p) for p in str(value).strip().strip("[]").split(":")]
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def to_text(transcript: dict) -> str:
    """The only thing the LLM ever sees: timestamped lines of text."""
    segs = transcript["segments"]
    hours = bool(segs) and segs[-1]["end"] >= 3600
    return "\n".join(f"[{fmt_time(s['start'], hours)}] {s['text']}" for s in segs)
