# playthrough-analyzer

Turns a recording of someone playing a game while thinking aloud into a report folder you can send to the developer:

- `index.html`: a standalone viewer (no server, no network). Video on the left with a timeline of marked moments; moments, write-up and transcript on the right. Clicking anything seeks the video.
- `video.mp4`: a compressed copy of the recording.
- `screenshots/`: one frame per interesting moment.
- `data/`: transcript and analysis as JSON and text.

## How it works

| Step | Tool | Sees |
|---|---|---|
| `audio` | ffmpeg | the video file |
| `transcribe` | Whisper large-v3, locally via MLX | the audio |
| `analyze` | Claude CLI (`claude -p`, no tools) | **transcript text only** |
| `screenshots` | ffmpeg | the video file |
| `video` | ffmpeg | the video file |
| `viewer` | Python | JSON |

No video or audio ever goes to an LLM. Claude gets the prompt in
[`playthrough_analyzer/prompts/analyze.md`](playthrough_analyzer/prompts/analyze.md) and timestamped lines of text, and returns a summary plus a list of moments. Edit that file to change what counts as interesting.

## Requirements

Apple Silicon Mac, `ffmpeg`, `uv`, and a logged-in `claude` CLI. The Whisper model (about 3 GB) downloads on first run.

## Usage

```bash
uv run playthrough-analyzer path/to/recording.mp4 --game "Global Tycoon"
```

The report lands in a folder named `<recording name> report` next to the recording (`--out` to change). Zip that folder to send it.

Each step caches its output, so re-runs are cheap. Useful options:

```bash
# change the prompt, then redo only the Claude step and what depends on it
uv run playthrough-analyzer rec.mp4 --force analyze

# give Claude some background on the game
uv run playthrough-analyzer rec.mp4 --context "City-builder prototype, first-time player, build 0.3"

# spoken language (default: auto-detect), language of the write-up
uv run playthrough-analyzer rec.mp4 --language ru --report-language English

# keep the original video instead of compressing: copy | symlink | none
uv run playthrough-analyzer rec.mp4 --video-mode copy
```

`--steps` runs a subset (`audio,transcribe,analyze,screenshots,video,viewer`), `--claude-model` picks the model.
