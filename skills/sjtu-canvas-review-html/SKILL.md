---
name: sjtu-canvas-review-html
description: >-
  基于 `sjtu-canvas-review` 抓取的课程课件与课堂视频时间戳字幕，提炼有用核心重点、关键例题分步精解与老师课堂强调/避坑内容，编译生成单文件可交互 KaTeX HTML 复习网页及课程总览页。
  用户要求将 Canvas 课堂视频或讲义制作成 HTML 复习网页、考前冲刺交互讲义、带例题与老师重点的可视化复习页，或在 `sjtu-canvas-review` 生成 `study_note.md` / `transcript.txt` 后需要网页化复习产物时使用。
  拉取 SJTU Canvas 课程列表、PDF 课件与视频字幕先走 `sjtu-canvas-review`；也可用本地课件与字幕直接编写复习数据。
---

# SJTU Canvas 课程复习网页

如用户只想试用，在新目录生成两讲六题的虚构课程。运行 `python3 "<skill_dir>/scripts/build_review_html.py" demo --output-dir review-demo`，打开 `review-demo/index.html`。示例无需校园账号和网络，不能作为真实课程证据。自己的课程也可分别在 `build` 和 `build-index` 加上 `--no-cdn`，省略外部资源并显示 LaTeX 源码。

需要离线排版公式且本地已有可信 KaTeX 包时，将 `--katex-dir "<包目录>"` 加给 `demo`，或分别加给每讲的 `build` 和总览的 `build-index`，不要同时指定 `--no-cdn`。包目录应含 `LICENSE` 和 `dist/`。脚本、样式和 WOFF2 字体会嵌入 HTML，浏览器会执行这些脚本。不要使用来历不明的课程附件作为排版资源。

1. **核验并对齐双源证据。** 检查工作区的 `study_note.md`、`transcript.txt` 与 `materials/*.pdf`。如果最新字幕实际讲解的是另一份本地课件，按正文关键词定位对应课件和 PDF 页码。缺少课件或字幕时，在受影响的条目中写明证据缺口。页码 `Page` 和时间戳 `[MM:SS]` 均需核实。
2. **提炼三类复习内容。** 先读 [Schema 与教学规范](references/schema-and-pedagogy.md)，再写 `review_data.json`。
   - **有用重点（`knowledge_points`）** 先用一句话解释要解决的问题，再给精确定义、核心公式和推导骨架。可用 `flow_steps` 展示推导流程。标记 `must_know`、`high_freq` 或 `familiar`，附核实的页码和时间戳。
   - **老师强调与考情分流（`teacher_callouts`）** 从字幕提炼主推解法（`recommended_method`）、课件省略的前提或桥梁性质（`hidden_condition`）、明确不用背或了解即可的内容（`exam_relief`）、课堂纠错或答疑中的易错点（`qa_pitfall`）。
   - **关键例题分步精讲（`worked_examples`）** 保留原题条件，给出破题切入点。每步填写 `title`、`content` 和解释这样做的 `why`，支持折叠自测。有多种有价值的解法时，用 `comparison` 比较，另列本题易错点。
   - **易错对照与自测（`pitfalls`、`quiz`）** 对照常见误区和正确做法，编写 3–5 道自测题，使用即时判分的 `choice` 和可翻看提示及解析的 `free_response`。
3. **编译并校验。** 将每讲数据和 HTML 保存在同一目录。`<skill_dir>` 是本子技能的安装目录。编译器只用 Python 标准库。在统一仓库根目录也可运行 `uv run review-html build ...`、`uv run review-html validate ...` 和 `uv run review-html build-index ...`。

   ```bash
   python3 "<skill_dir>/scripts/build_review_html.py" build \
     --input "<workspace>/reviews/<lesson>/review_data.json" \
     --output "<workspace>/reviews/<lesson>/review.html"
   ```

   重建时编辑源 JSON。每讲单独建目录，已有 `review_data.json` 时用它生成同目录的讲义。只替换同类生成页面。遇到修改提示请保留原件，改用新路径。旧版页面（v1.1.0 及以前）没有内容校验，手工修改过的旧页面须先备份。

   同一课程已有多讲时，生成课程导航总页。交付前用 `--strict` 检查每个 `review_data.json` 都有对应的讲义 HTML。分批编译时可省略该选项，检查返回的 `skipped` 列表。总览可写入新文件或覆盖先前生成的总览。

   ```bash
   python3 "<skill_dir>/scripts/build_review_html.py" build-index \
     --reviews-dir "<workspace>/reviews" --course-name "<课程名>" \
     --output "<workspace>/reviews/index.html" --strict
   ```

4. **预览交付。** 生成完成后核验 HTML 页面与课程总览页的相对链接是否有效。在本地桌面环境直接用浏览器打开 `review.html`（macOS 可运行 `open "<review.html>"`，Windows 可运行 `start "" "<review.html>"`，Linux 桌面可运行 `xdg-open "<review.html>"`）；在无桌面的远程 Linux 服务器上，可通过 `python3 -m http.server`（配合 SSH 端口转发）或当前环境已配置的文件分享工具（如 `fshare`）提供预览与下载入口。

   用户需要纸质练习或 PDF 时，从单讲页打印。默认完整展开例题，省略自测反馈。需要自测解析时勾选「附自测答案」，核对末尾独立答案页的题号、选项与公式。原 HTML 始终含有自测答案。
