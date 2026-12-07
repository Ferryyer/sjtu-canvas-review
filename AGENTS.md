# SJTU Canvas Review

The review pipeline has two stages.

1. `scripts/main.py` fetches Canvas courseware and timestamped classroom video subtitles and prepares local review context.
2. `skills/sjtu-canvas-review-html/scripts/build_review_html.py` compiles structured review data into interactive HTML lecture pages and course indexes. The compiler uses only the Python standard library and can be run from the standalone sub-skill.

## Development and verification

Run these commands from the repository root.

```bash
uv sync --extra dev
uv run main --help
uv run review-html --help
uv run python -m pytest -q
python3 -m unittest discover -s tests -p "test_build_review_html.py" -v
```

## Safety invariants

- Never commit or echo `TOKEN`, `OC_COOKIE`, `.env` contents, or copyrighted course slides or transcripts.
- Use synthetic fixtures in tests and examples.
- Verify slide page numbers and video timestamps against the source. Identify missing evidence where it affects the review.
