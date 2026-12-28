"""playthrough-analyzer: video in, dev-facing report folder out.

Steps (each caches its output in the report folder and is skipped if present):

  audio        ffmpeg pulls a 16 kHz mono WAV out of the video
  transcribe   Whisper large-v3 runs locally on that WAV
  analyze      the Claude CLI reads the transcript text and returns findings
  screenshots  ffmpeg grabs a frame at each interesting moment
  video        a sendable copy of the video is placed next to the viewer
  viewer       index.html is written with all the data inlined
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

from . import analyze as analyze_mod
from . import media, transcribe as tr, viewer

STEPS = ["audio", "transcribe", "analyze", "screenshots", "video", "viewer"]


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="playthrough-analyzer", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path, help="recording of the playthrough")
    p.add_argument("-o", "--out", type=Path, help="report folder (default: '<video name> report' next to the video)")
    p.add_argument("--game", default="", help="name of the game, shown in the report")
    p.add_argument("--context", default="",
                   help="a few sentences about the game or the session, given to Claude")
    p.add_argument("--language", default=None,
                   help="spoken language code, e.g. en or ru (default: auto-detect)")
    p.add_argument("--report-language", default="English", help="language of the write-up")
    p.add_argument("--whisper-model", default=tr.DEFAULT_MODEL)
    p.add_argument("--claude-model", default=None, help="model alias or id for the Claude CLI")
    p.add_argument("--prompt", type=Path, default=analyze_mod.PROMPT_PATH,
                   help="analysis prompt file")
    p.add_argument("--video-mode", choices=["compress", "copy", "symlink", "none"],
                   default="compress",
                   help="how the video gets into the report folder (default: compress)")
    p.add_argument("--steps", default=",".join(STEPS),
                   help=f"comma-separated subset of: {', '.join(STEPS)}")
    p.add_argument("--force", default="",
                   help="comma-separated steps to redo even if their output exists, or 'all'")
    args = p.parse_args(argv)

    video = args.video.expanduser().resolve()
    if not video.exists():
        p.error(f"video not found: {video}")
    out = (args.out or video.parent / f"{video.stem} report").expanduser().resolve()
    data_dir, shots_dir = out / "data", out / "screenshots"
    data_dir.mkdir(parents=True, exist_ok=True)
    shots_dir.mkdir(exist_ok=True)

    steps = [s.strip() for s in args.steps.split(",") if s.strip()]
    force = set(STEPS) if args.force == "all" else {s.strip() for s in args.force.split(",")}
    for s in list(steps) + [f for f in force if f]:
        if s not in STEPS:
            p.error(f"unknown step: {s}")

    def todo(step: str, output: Path) -> bool:
        if step not in steps:
            return False
        if output.exists() and step not in force:
            log(f"{step}: cached ({output.name})")
            return False
        return True

    info = media.probe(video)
    wav = data_dir / "audio.wav"
    transcript_json = data_dir / "transcript.json"
    transcript_txt = data_dir / "transcript.txt"
    analysis_json = data_dir / "analysis.json"
    bundled_video = out / "video.mp4"

    if todo("audio", wav) and not (transcript_json.exists() and "transcribe" not in force):
        log("audio: extracting")
        media.extract_audio(video, wav)

    if todo("transcribe", transcript_json):
        log(f"transcribe: {args.whisper_model} (local)")
        transcript = tr.transcribe(wav, args.whisper_model, args.language)
        transcript_json.write_text(json.dumps(transcript, ensure_ascii=False, indent=1))
        transcript_txt.write_text(tr.to_text(transcript) + "\n")
        log(f"transcribe: {len(transcript['segments'])} segments, language={transcript['language']}")

    if todo("analyze", analysis_json):
        if not transcript_json.exists():
            p.error("analyze needs a transcript; run the transcribe step first")
        transcript = json.loads(transcript_json.read_text())
        context = "\n".join(x for x in [f"Game: {args.game}" if args.game else "", args.context] if x)
        log("analyze: asking Claude (transcript text only)")
        try:
            analysis = analyze_mod.analyze(tr.to_text(transcript), info["duration"], context,
                                           args.report_language, args.claude_model, args.prompt)
        except RuntimeError as err:
            log(f"analyze: failed\n{err}")
            return 1
        analysis_json.write_text(json.dumps(analysis, ensure_ascii=False, indent=1))
        log(f"analyze: {len(analysis['moments'])} moments")

    analysis = json.loads(analysis_json.read_text()) if analysis_json.exists() else None

    if "screenshots" in steps and analysis:
        made = 0
        for m in analysis["moments"]:
            name = f"{m['id']:02d}-{tr.fmt_time(m['start'], True).replace(':', '')}.jpg"
            m["screenshot"] = f"screenshots/{name}"
            target = shots_dir / name
            if target.exists() and "screenshots" not in force:
                continue
            media.screenshot(video, m["start"], target)
            made += 1
        keep = {Path(m["screenshot"]).name for m in analysis["moments"]}
        for stale in shots_dir.glob("*.jpg"):
            if stale.name not in keep:
                stale.unlink()
        analysis_json.write_text(json.dumps(analysis, ensure_ascii=False, indent=1))
        log(f"screenshots: {made} new, {len(keep)} total")

    if args.video_mode != "none" and todo("video", bundled_video):
        log(f"video: {args.video_mode}")
        media.bundle_video(video, bundled_video, args.video_mode)

    if "viewer" in steps:
        if not (analysis and transcript_json.exists()):
            log("viewer: skipped, no analysis yet")
        else:
            transcript = json.loads(transcript_json.read_text())
            viewer.build(out / "index.html", {
                "game": args.game,
                "source": video.name,
                "video": bundled_video.name,
                "duration": info["duration"],
                "generated": date.today().isoformat(),
                "language": transcript.get("language"),
                "title": analysis["title"],
                "tldr": analysis["tldr"],
                "summary_md": analysis["summary_md"],
                "moments": analysis["moments"],
                "segments": transcript["segments"],
            })
            log(f"viewer: {out / 'index.html'}")

    log(f"done: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
