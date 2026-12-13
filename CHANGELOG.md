# Changelog

All notable changes to this project will be documented in this file.

This project uses simple, human-written release notes. The format is inspired by [Keep a Changelog](https://keepachangelog.com/), and versioning is expected to follow semantic versioning once formal releases start.

## [Unreleased]

## [1.2.0] - 2026-12-13

### Added

- `--katex-dir` embeds a trusted local KaTeX distribution in each lesson and course index, including in `demo`. The sample course now demonstrates inline and display formulas.
- Printed quizzes have numbered options and writing space. Check **附自测答案** for a separate answer key.

### Fixed

- Printing omits search notices, partial scores and revealed quiz feedback, and keeps headings with their content where possible.
- Lecture builds protect other lessons, indexes, JSON files, symlinks and unrelated files. Both build commands check for edits to newly generated pages before replacing them.
- The compiler accepts UTF-8 JSON with a leading BOM, reports malformed files by path, and returns valid JSON for Unicode paths on legacy console encodings.

## [1.1.0] - 2026-12-12

### Added

- `review-html demo --output-dir review-demo` creates an offline course with two editable statistics lessons and six practice questions.
- `--no-cdn` keeps math source visible without requesting external assets on lecture and index pages.
- Fresh wheel checks cover both the isolated compiler and the full CLI.
- Course indexes report skipped lecture sources. `build-index --strict` requires an HTML page for each source and preserves the previous index on failure.
- Standalone interactive HTML review compiler and course index builder.
- Dedicated guides for Canvas credentials, CLI usage, and course workspaces under `docs/`.
- Open-source project governance files, including license, contributing guide, security policy, code of conduct, and CI workflow.

### Changed

- The HTML entry point loads independently of the campus client and its environment settings.
- The HTML compiler checks all four supported math delimiter pairs, preserves inline code with literal dollar signs, and reports common JSON newline escapes in formulas.
- Course index generation refuses to replace lecture data, lecture pages and unrelated files.
- Shortened the README and skill entrypoint, linking detailed instructions and correcting credential-loading and transcript-output descriptions.
- Made the transcript output-layout test independent of operating-system path separators.
- Project metadata is being refined for clearer open-source distribution.
