"""Transcript text in, structured findings out, via the Claude CLI.

The model is given text only: the instructions in prompts/analyze.md and the
timestamped transcript. It has no tools and never sees video or audio.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .transcribe import parse_time

PROMPT_PATH = Path(__file__).parent / "prompts" / "analyze.md"

CATEGORIES = ["confusion", "frustration", "surprise", "delight", "bug",
              "friction", "balance", "idea", "insight"]

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "tldr": {"type": "string"},
        "summary_md": {"type": "string"},
        "moments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "time": {"type": "string"},
                    "end": {"type": "string"},
                    "category": {"type": "string", "enum": CATEGORIES},
                    "importance": {"type": "integer", "enum": [1, 2, 3]},
                    "title": {"type": "string"},
                    "quote": {"type": "string"},
                    "observation": {"type": "string"},
                    "takeaway": {"type": "string"},
                },
                "required": ["time", "end", "category", "importance", "title",
                             "quote", "observation", "takeaway"],
            },
        },
    },
    "required": ["title", "tldr", "summary_md", "moments"],
}


def _claude_env() -> dict:
    """When run from inside another Claude session, drop the variables that
    session injected, so the CLI uses the user's own login."""
    env = dict(os.environ)
    if env.get("CLAUDECODE"):
        for key in list(env):
            if key.startswith(("ANTHROPIC_", "CLAUDE_", "CLAUDECODE")):
                del env[key]
    return env


def _extract_json(text: str) -> dict:
    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = match.group(1) if match else text[text.index("{"): text.rindex("}") + 1]
    return json.loads(raw)


def analyze(transcript_text: str, duration: float, context: str = "",
            output_language: str = "English", model: str | None = None,
            prompt_path: Path = PROMPT_PATH) -> dict:
    system = prompt_path.read_text().replace("{output_language}", output_language)
    user = ""
    if context:
        user += f"<game_context>\n{context}\n</game_context>\n\n"
    user += f"<transcript>\n{transcript_text}\n</transcript>\n\nWrite the report."

    cmd = ["claude", "-p",
           "--system-prompt", system,
           "--tools", "",
           "--strict-mcp-config",
           "--disable-slash-commands",
           "--no-session-persistence",
           "--output-format", "json",
           "--json-schema", json.dumps(SCHEMA)]
    if model:
        cmd += ["--model", model]

    proc = subprocess.run(cmd, input=user, capture_output=True, text=True, env=_claude_env())
    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"claude CLI failed (exit {proc.returncode}):\n"
                           f"{proc.stderr[-1500:] or proc.stdout[-1500:]}")
    if envelope.get("is_error"):
        raise RuntimeError(f"claude CLI error: {envelope.get('result')}\n"
                           "If this is an authentication error, run `claude` in a terminal "
                           "and log in with /login, then re-run.")

    data = envelope.get("structured_output") or _extract_json(envelope.get("result", ""))
    return _normalize(data, duration)


def _normalize(data: dict, duration: float) -> dict:
    moments = []
    for m in data.get("moments", []):
        try:
            start = parse_time(m["time"])
            end = parse_time(m.get("end") or m["time"])
        except (ValueError, KeyError):
            continue
        start = max(0.0, min(start, duration - 1))
        end = max(start + 1, min(end, duration))
        category = m.get("category") if m.get("category") in CATEGORIES else "insight"
        moments.append({
            "start": start,
            "end": end,
            "category": category,
            "importance": int(m.get("importance") or 2),
            "title": m.get("title", "").strip(),
            "quote": m.get("quote", "").strip(),
            "observation": m.get("observation", "").strip(),
            "takeaway": m.get("takeaway", "").strip(),
        })
    moments.sort(key=lambda m: m["start"])
    for i, m in enumerate(moments, 1):
        m["id"] = i
    return {
        "title": data.get("title", "Playthrough report"),
        "tldr": data.get("tldr", ""),
        "summary_md": data.get("summary_md", ""),
        "moments": moments,
    }
