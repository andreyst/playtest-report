# Instructions for agents

## Git

- When a change is finished and checked, commit it and push it to `origin` without asking for confirmation.
- Work directly on `master`; do not open a branch or pull request unless asked.

## Project rules

- No video or audio ever goes to an LLM. ffmpeg and local Whisper handle media; Claude receives the transcript text only.
- The viewer (`playtest_report/viewer/template.html`) must stay a single standalone file that works from `file://` with no network.
- After changing the viewer, rebuild a report with `--steps viewer` and check it in a browser.
