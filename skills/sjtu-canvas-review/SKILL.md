---
name: sjtu-canvas-review
description: Access SJTU Canvas courses, assignments, files, classroom videos and subtitles, and prepare Markdown study notes or interactive HTML review pages from course materials. Use for Shanghai Jiao Tong University Canvas tasks and course revision.
---

# SJTU Canvas Review

Use the bundled CLI to retrieve Canvas resources and prepare local review context. The host agent turns that context into finished study notes using its selected model provider.

## Setup and credentials

Install the complete repository (including `scripts/`, `skills/`, `docs/`, `pyproject.toml`, and `uv.lock`) to run the Canvas CLI; a raw `SKILL.md` download is insufficient. Run `uv run ...` commands from the repository root (or the installed CLI directory). See [CLI setup](../../docs/cli.md) for dependency installation and command details.

- The CLI loads `TOKEN`, optional `BASE_URL` (default `https://oc.sjtu.edu.cn`), and `OC_COOKIE` from the skill directory's `.env` or the process environment. Existing environment values take precedence.
- All subcommands currently pass through the Canvas token check, including video commands. Top-level `--help` needs no credentials. Missing `TOKEN` prompts only with an interactive terminal; non-interactive calls fail instead of waiting for input.
- `study-note --workspace` reads `OC_COOKIE` from that workspace's `.env` first, falling back to the skill/process value. It does **not** load `TOKEN` from that workspace.
- Before querying, check only whether credentials are present. Never print their values or read a whole `.env` into model context. Direct users to [the credential guide](../../docs/credentials.md) when setup is missing.
- Prefer `--json` before the subcommand. Check the returned JSON `status` / `message` as well as the process exit status: some existing commands report errors in JSON while exiting with code 0.

## Course review workflow

1. Resolve a Chinese course name with `uv run main --json list-courses`. Never guess course IDs. If several courses match, show IDs and terms and ask which one to use.
2. Find lectures with `uv run main --json list-videos <course_id>`; match lecture numbers to returned titles and video IDs.
3. Find materials with `uv run main --json list-files <course_id>`. Use the returned file URL with `download-file` and save into the course workspace's `materials/`. If a signed URL expires, query a fresh one.
4. Build context for each lecture using the matching local material:

```bash
uv run main --json study-note <course_id> --video-id '<video_id>' --material 'hand15.pdf' --workspace '/path/to/course-workspace'
```

5. Read the resulting `study_note.md` and `transcript.txt` and write the requested review notes. `study_note.md` preserves raw material text and subtitles; it is not a completed LLM summary. See [workspace and output layout](../../docs/workspace.md).
6. Verify generated files before reporting completion. Reuse existing materials and transcripts when available. If a lecture or subtitle is unavailable, clearly mark the gap and use only the evidence actually obtained.

`download-subtitle` writes `transcript.txt` and `metadata.json`. `review-video` is currently an alias for that workflow; neither creates an SRT or a finished review note. `study-note` adds `study_note.md`. The CLI does not automatically download a missing course material: use `list-files` / `download-file` first.

## Review-note quality

Unless the user requests a shorter format, produce detailed Chinese study notes with definitions, intuition, proof logic, algorithmic motivation, complexity analysis, pitfalls, and self-test questions. Combine slide structure with the teacher's explanations and cite actual page/slide labels and video timestamps. Mark missing or noisy evidence rather than inventing citations.

Work in small verified batches (for example, one or two lectures). For existing notes, update the relevant content and stale caveats without creating competing copies. Refresh an index only from files actually present.

## Sub-skill: Interactive HTML Review Webpage

When the user requests interactive HTML, follow [sjtu-canvas-review-html](../sjtu-canvas-review-html/SKILL.md). Use the verified slides and transcript to prepare `review_data.json`, then run `uv run review-html build --input <review_data.json> --output <review.html>`. Use `build-index` to link multiple completed lecture reviews.

## Other commands

The CLI also provides `get-me`, `list-assignments`, `list-folders`, and `submit`. See [docs/cli.md](../../docs/cli.md) for arguments and examples. Submit an assignment only when the user requests submission and the course, assignment, and files are identified.

## Read the relevant reference when needed

- [Local installation and DNS](references/local-install-and-dns.md): incomplete Hermes installs, credential checks, and Windows DNS failures.
- [Review workflow](references/review-workflow.md): course/video/material discovery, local extraction, and missing-video pitfalls.
- [Batch guide workflow](references/batch-guide-review-workflow.md): a `guide.md` mapping many materials to lecture numbers, cache reuse, and index generation.
- [Incremental review updates](references/incremental-review-updates.md): fill missing subtitles in existing notes and remove stale caveats.
- [Early lecture review](references/early-lecture-subtitle-review.md): combine local lecture files and teacher subtitles, handling noisy or student-report segments.
- [Local rewrite and index refresh](references/local-rewrite-and-index-refresh.md): improve existing notes from local sources and rebuild the index.
- [Per-lecture workflow](references/per-lecture-review-workflow.md): one review file per course-day/lecture mapping.
- [Windows review pitfalls](references/windows-local-review-pitfalls.md): Git Bash paths, tool backends, and nested subtitle directories.

Keep course content and credentials private. Respect Canvas access controls and the user's requested scope. See [SECURITY.md](../../SECURITY.md).
