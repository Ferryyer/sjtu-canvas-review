# SJTU Canvas Review

[![skills.sh](https://skills.sh/b/Ferryyer/sjtu-canvas-review?style=flat-square)](https://skills.sh/Ferryyer/sjtu-canvas-review)

Fetch SJTU Canvas courseware and timestamped classroom video subtitles, then turn verified lecture sources into Markdown notes or interactive KaTeX review pages.

面向上海交通大学学生的课程复习技能。获取 Canvas 课件、作业信息和带时间戳的课堂字幕，整理为 Markdown 笔记或可交互的 HTML 复习页。

## Try it offline / 离线体验

From a checkout, run this with Python 3.12+. No student account, packages or network connection are needed for the demo. Choose a new directory so existing notes stay untouched.

在仓库根目录运行下面的命令。打开 `review-demo/index.html`，选择一讲，试试遮住例题步骤、勾选掌握进度和答题。两讲共六题，数据均为虚构。再次体验时请换一个新目录。

```bash
python3 skills/sjtu-canvas-review-html/scripts/build_review_html.py demo --output-dir review-demo
```

```json
{"status": "success", "stats": {"lectures": 2, "quiz": 6}, "output": "review-demo/index.html"}
```

Open `review-demo/index.html` in a browser. Edit a copy of the [weighted mean](skills/sjtu-canvas-review-html/examples/01-weighted-mean.json) or [median](skills/sjtu-canvas-review-html/examples/02-median.json) example to start a lesson. With the CLI installed, the shorter command is `review-html demo --output-dir review-demo`.

**Typeset formulas offline.** Pass the root of a trusted local [KaTeX package](https://katex.org/docs/browser.html) containing `LICENSE` and `dist/`. The HTML includes scripts, styles and WOFF2 fonts, so a single lesson can travel on its own. The compiler does not download KaTeX. Without this option the demo shows LaTeX source.

**离线公式排版。** 已有可信的 KaTeX 包时，把下方目录换成包含 `LICENSE` 和 `dist/` 的包目录。打开 `math-demo/index.html` 查看排版后的加权平均数和中位数。单讲 HTML 可单独复制，整门课程请保留目录结构。编译器不会下载资源。[三种公式模式](docs/cli.md#公式排版)

```bash
python3 skills/sjtu-canvas-review-html/scripts/build_review_html.py demo --output-dir math-demo --katex-dir node_modules/katex
```

**Print a practice copy.** Print from a lesson to include all sections and worked steps, with space for written answers. Check **附自测答案** to append a separate answer key. The HTML always contains the answers for interactive practice.

**打印自测。** 单讲页默认打印完整讲义和留白自测题。勾选 **附自测答案** 后，答案与解析另起一页。分享无答案练习时，请先检查导出的 PDF。原 HTML 内含答案。[打印说明](docs/cli.md#打印练习与参考答案)

![The first practice question with instant feedback / 加权平均数练习与即时反馈](docs/review-demo.png)

## Capabilities

- **Canvas and classroom video.** The [`sjtu-canvas-review` skill](skills/sjtu-canvas-review/SKILL.md) browses courses, courseware, and assignments on `oc.sjtu.edu.cn`. The video client supports the 2026 `jy-lti-adapter` and `jy-application-resourcemanage` JWT flow for classroom video listings and timestamped subtitles, with fallback for legacy `jy-application-canvas-sjtu` launches.
- **Interactive HTML review.** The [`sjtu-canvas-review-html` sub-skill](skills/sjtu-canvas-review-html/SKILL.md) uses a zero-dependency Python compiler to build single-file lecture pages and multi-lecture course hubs. Pages load KaTeX 0.16.9 from a CDN by default. Add `--no-cdn` to both `build` and `build-index` for pages that keep LaTeX source and request no external assets.
  - Five review filters and categorized teacher callouts for recommended methods, hidden conditions, exam guidance, and classroom corrections.
  - Collapsible worked examples with “why” annotations, method comparison tables, and common pitfalls.
  - Browser-local mastery tracking, a three-color text highlighter, instant grading for multiple-choice quizzes, and an optional answer key when printing.
  - Validation for JSON LaTeX escapes and balanced math delimiters, plus HTML checks for raw `<` inequalities.

## Install

Install both skills (`sjtu-canvas-review` and `sjtu-canvas-review-html`) in a supported agent.

```bash
npx skills add Ferryyer/sjtu-canvas-review
```

For the unified CLI, open the complete installed repository or clone it, then run `uv sync` from its root. The CLI requires Python 3.12+ and uv.

```bash
git clone https://github.com/Ferryyer/sjtu-canvas-review.git
cd sjtu-canvas-review
uv sync
```

Only for Canvas access, copy `.env.example` to a local `.env` and set your Canvas `TOKEN`. Set `OC_COOKIE` for classroom video and subtitles. The optional `BASE_URL` defaults to SJTU Canvas. See the [credentials guide](docs/credentials.md).

## Example prompts

> 用 $sjtu-canvas-review 找到我指定的课程和讲次，结合课件与课堂字幕整理 Markdown 复习笔记，标明核实过的课件页码和视频时间戳。

> Use $sjtu-canvas-review and $sjtu-canvas-review-html to turn the selected lecture into an interactive review page. Include the teacher’s recommended methods, worked examples, pitfalls, and a short self-test. Link it from the course index if other lecture reviews exist.

## CLI and compiler reference

```bash
uv run main --json list-courses
uv run main --json list-files "<course_id>"
uv run main --json list-assignments "<course_id>"
uv run main --json list-videos "<course_id>"
uv run main --json download-subtitle "<course_id>" --video-id "<video_id>"
uv run main --json study-note "<course_id>" --video-id "<video_id>" --material "<lecture.pdf>" --workspace "<course-workspace>"
```

`sjtu-canvas` is an alias for `main`. The `study-note` command prepares source context in `study_note.md` and `transcript.txt`. The agent uses that context to write the finished Markdown notes or prepare `review_data.json`. See the [Canvas CLI guide](docs/cli.md) and [workspace layout](docs/workspace.md).

```bash
uv run review-html validate --input "<course-workspace>/reviews/<lesson>/review_data.json"
uv run review-html build --input "<course-workspace>/reviews/<lesson>/review_data.json" --output "<course-workspace>/reviews/<lesson>/review.html"
uv run review-html build-index --reviews-dir "<course-workspace>/reviews" --course-name "<course name>" --output "<course-workspace>/reviews/index.html"
```

`build-index` lists uncompiled lessons in the JSON `skipped` array. Add `--strict` for a complete course handoff. A missing lecture page then leaves the previous index untouched. Choose a new output path or reuse a generated course index.

课程总览默认在 `skipped` 中列出缺少 HTML 的讲次。交付前加 `--strict`，发现缺页时会报错并保留旧总览。请使用新路径或已有的编译器总览文件，保留 `review.html` 和 `review_data.json` 给单讲使用。

Edit the JSON to update a lesson. Rebuild into the matching page or choose a fresh path. The compiler checks for edits to newly generated HTML before replacing it. Back up hand-edited pages from v1.1.0 and earlier before the first rebuild. Those pages have no checksum.

请编辑 JSON 后重新生成页面。新版会检查生成后曾被修改的 HTML。v1.1.0 及更早的页面没有校验值，首次重建前请备份手工修改过的旧页面。[重建与冲突处理](docs/cli.md#重建与冲突处理)

To run the HTML sub-skill by itself, use `python3 "<skill_dir>/scripts/build_review_html.py" --help`. See the [review JSON schema and writing guide](skills/sjtu-canvas-review-html/references/schema-and-pedagogy.md).

## Tests

```bash
uv sync --extra dev
uv run python -m pytest -q
```

## Privacy and license

Keep Canvas tokens, session cookies, and nonpublic course materials private. Use placeholders in examples and fixtures. Share course content only when permitted. Cite slide pages and video timestamps you have verified. See the [security policy](SECURITY.md).

Released under the [MIT License](LICENSE). The Canvas CLI and original study-note workflow build on [leinfinitr/sjtu-canvas-skill](https://github.com/leinfinitr/sjtu-canvas-skill).
