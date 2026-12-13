# CLI 手册

[返回 README](../README.md) · [凭证配置](credentials.md) · [工作目录与输出](workspace.md)

CLI 适合手动验证和 Agent 工具调用。日常复习可以直接向 Agent 描述任务，无需记忆命令。

## 安装与帮助

需要 Python 3.12+ 和 [uv](https://docs.astral.sh/uv/)。安装完整仓库：

```bash
git clone https://github.com/Ferryyer/sjtu-canvas-review.git
cd sjtu-canvas-review
uv sync
uv run main --help
```

`main` 和 `sjtu-canvas` 是同一入口，也可以运行 `uv run sjtu-canvas --help`。下文命令均在 skill 仓库目录中执行，`<course_id>` 等为需要替换的占位符。示例使用单行写法，便于在 Bash 和 PowerShell 中使用；有空格的路径需加引号。

如果安装工具只下载了 `SKILL.md`，请补齐仓库的 `scripts/`、`skills/`、`docs/`、`pyproject.toml`、`uv.lock` 和 `README.md`。Hermes 的安装排查见 [本地安装说明](../skills/sjtu-canvas-review/references/local-install-and-dns.md)。

## 无需登录的复习页

在仓库根目录里，使用 Python 3.12 或更高版本即可运行。若已安装完整命令行工具，也可以把命令开头的 `python3 skills/sjtu-canvas-review-html/scripts/build_review_html.py` 换成 `review-html`。

```bash
python3 skills/sjtu-canvas-review-html/scripts/build_review_html.py demo --output-dir review-demo
```

直接打开 `review-demo/index.html`，选择加权平均数或中位数的示例。每讲有独立的 `review_data.json` 与 `review.html`。输出目录已存在时，命令退出并保留原文件。修改第一讲的 JSON 后，可执行以下命令更新页面和总览。

```bash
uv run review-html validate --input review-demo/01-weighted-mean/review_data.json
uv run review-html build --input review-demo/01-weighted-mean/review_data.json --output review-demo/01-weighted-mean/review.html --no-cdn
uv run review-html build-index --reviews-dir review-demo --course-name "数据里的直觉 · 体验课" --output review-demo/index.html --strict --no-cdn
```

### 公式排版

| 用途 | 选项 | 浏览器打开页面时的行为 |
| --- | --- | --- |
| 离线阅读公式源码 | `demo` 默认，或在 `build` 和 `build-index` 指定 `--no-cdn` | 不请求外部资源，显示 LaTeX 源码 |
| 离线排版公式 | 三条命令均可使用 `--katex-dir DIR` | 从生成的 HTML 读取内嵌脚本、样式及字体 |
| 在线排版公式 | `build` 和 `build-index` 默认 | 从 jsDelivr 加载 KaTeX，失败时保留公式源码 |

使用自己信任的 [KaTeX 发行包](https://katex.org/docs/browser.html)，例如已有项目中的 `node_modules/katex`。其中的脚本会在浏览器内执行。请勿将未核验的课程附件当作 KaTeX 包。编译器仅检查文件结构与部分格式，不验证发布者身份。该选项与 `--no-cdn` 互斥。

```bash
uv run review-html demo --output-dir math-demo --katex-dir node_modules/katex
uv run review-html build --input math-demo/01-weighted-mean/review_data.json --output math-demo/01-weighted-mean/review.html --katex-dir node_modules/katex
uv run review-html build-index --reviews-dir math-demo --course-name "数据里的直觉 · 体验课" --output math-demo/index.html --strict --katex-dir node_modules/katex
```

编译器读取包根目录的 `LICENSE`，以及 `dist/` 下的 `katex.min.js`、`contrib/auto-render.min.js`、`katex.min.css` 与样式引用的 `fonts/KaTeX_*.woff2`。也可直接指定该 `dist/` 目录，或把这些文件和许可按相同布局放在一个目录中。资源缺失时会报错并保留原有 HTML。已用 KaTeX 0.16.45 和 0.19.1 核对。

每个页面都包含一份排版资源和原始许可，使用 0.19.1 的示例每页约增加 740 kB。改变总览的选项不会改写已有讲义。整门课程需要离线排版时，请给每讲和总览都加上 `--katex-dir`。将课程根目录复制到另一台设备后，直接打开 `index.html` 即可。编译器不读取校园登录配置。

### 打印练习与参考答案

在单讲页面选择「打印 / 导出 PDF」，也可以使用浏览器的打印快捷键。打印会展开所有章节和例题步骤，保留题号和选项顺序，简答题下方有书写空间。搜索结果、掌握进度、作答分数及已展开的自测提示与解析不会印出。返回页面后可以继续原来的练习。

需要答案时，先勾选「附自测答案」。参考答案在讲义末尾另起一页，按题号列出单选题的正确选项、解释和简答题的参考解答。印出的选项从 1 开始编号，源 JSON 的 `answer_index` 仍从 0 开始。

网页本身包含答案及评分逻辑。发放无答案的自测题时请取消勾选，检查导出的 PDF 并选择需要的页码。完整讲义仍包含例题的推导和解法。较长的公式与表格请在打印预览中核对。

### 文件与终端编码

讲义数据使用 UTF-8，可以带一个开头的 BOM。编译器接受 LF 和 CRLF，生成的 HTML 统一用 UTF-8、无 BOM、LF 换行。校验和编译会报告无法解码的文件，JSON 语法错误会附行列位置，未配对的 Unicode 代理项会标明所在字段。

在传统 Windows 代码页或 ASCII 流中，命令会把非 ASCII 字符转成 JSON 转义。脚本应解析返回的 JSON 获取原始路径。成功结果写入标准输出，处理失败的状态写入标准错误并返回 1。

### 重建与冲突处理

- 每讲使用独立目录。目录中有 `review_data.json` 时，使用它作为 `build` 的输入。`build-index` 会把同目录的讲义 HTML 与这份数据配对，包括自定义文件名。
- 单讲只能替换生成的单讲，总览只能替换生成的总览。两者都拒绝 JSON 输出路径、符号链接和无法识别的已有文件。失败时检查标准错误中的 JSON。
- 新生成的页面含内容校验值。如果改过 HTML，请先把它存到别处，或将新页面输出到新路径。优先编辑源 JSON，避免另存多个候选讲义造成总览歧义。校验用于发现意外编辑，不验证文件来源。
- v1.1.0 及更早的页面仅按结构和脚本识别，无法确认旧页面生成后是否被编辑过，首次重建前请备份手工修改。写入前会再次检查目标，仍应避免同时写同一文件。

## 校园服务配置

先按 [凭证指南](credentials.md) 配置 skill 仓库的 `.env` 或进程环境变量：

- `TOKEN`：Canvas API Token。当前 CLI 的所有子命令均需要；顶层帮助不需要。
- `OC_COOKIE`：课堂视频与字幕功能额外需要的浏览器登录 Cookie。
- `BASE_URL`：Canvas 地址，默认 `https://oc.sjtu.edu.cn`。

全局选项放在子命令之前：`--token`、`--base-url`、`--json`。例如：

```bash
uv run main --json list-courses
```

`--json` 返回机器可读输出；Agent 应检查输出中的 `status` / `message`，因为部分现有命令发生错误后仍会以状态码 0 退出。不要仅凭退出码判断成功。

## 课程与文件

```bash
uv run main --json list-courses
uv run main --json get-me
uv run main --json list-files <course_id>
uv run main --json list-folders <course_id>
```

通过 `list-courses` 将课程名解析为 ID；同名课程需核对学期。通过 `list-files` 查找文件并获取 `url`，再下载：

```bash
uv run main --json download-file "<file_url>" --path "/path/to/course-workspace/materials"
```

文件 URL 可能有有效期，过期后重新查询。`--path` 是保存目录，默认当前目录。

## 课堂视频与字幕

列出视频 ID、标题和上课时间：

```bash
uv run main --json list-videos <course_id>
```

使用返回的实际视频 ID 下载字幕：

```bash
uv run main --json download-subtitle <course_id> --video-id "<video_id>" --out "/path/to/course-workspace/reviews"
```

`--out` 默认 `./reviews`。输出位于 `课程名/第N讲/` 下，包含 `transcript.txt` 和 `metadata.json`。

`review-video` 是兼容别名，参数相同。目前这两条命令都只写入字幕文本与元数据，不生成 SRT 或最终 Markdown 复习笔记。没有平台字幕时会报错，不会自动调用语音转写服务。

## 生成复习上下文

先将课件放入课程工作目录，再运行：

```bash
uv run main --json study-note <course_id> --video-id "<video_id>" --material "hand15.pdf" --workspace "/path/to/course-workspace"
```

| 参数 | 说明 |
| --- | --- |
| `--video-id` | 必填，从 `list-videos` 获取 |
| `--material` | 必填，本地课件文件名或关键词 |
| `--workspace` | 课程工作目录，默认当前目录 |
| `--out` | 输出目录，默认工作目录下的 `reviews/` |

命令会读取课程目录的 Cookie、获取字幕、查找并抽取课件文本，生成 `study_note.md`、`transcript.txt` 和 `metadata.json`。`TOKEN` 仍来自 skill 仓库或进程环境。命令不会自动下载缺失课件，也不会调用 LLM；最终笔记交给 Agent 整理。

可用材料类型、输出目录与重复执行行为见 [工作目录说明](workspace.md)。

## 作业

查看作业：

```bash
uv run main --json list-assignments <course_id>
```

在核对课程、作业 ID 和待交文件后提交；这会向 Canvas 写入正式作业提交：

```bash
uv run main --json submit <course_id> <assignment_id> "/path/to/answer.pdf" --comment "My submission"
```

支持在作业 ID 后提供多个文件。Agent 仅应在用户要求提交时执行此命令。

## 排查问题

| 现象 | 处理方式 |
| --- | --- |
| 找不到 `main` / `scripts` | 检查是否安装完整仓库，在仓库目录执行 `uv sync` |
| `TOKEN missing and stdin is non-interactive.` | 在 skill `.env` 或进程环境中配置 Token；不要只放在课程目录 |
| 视频登录表单 / `tokenId` 解析失败 | 重新登录，更新 `OC_COOKIE` |
| 未找到课堂视频入口 | 检查课程是否开放视频；也可能是页面结构变化 |
| `No platform subtitle found for this video` | 平台暂无字幕；改用可用课件并标注缺失 |
| 材料未找到 / 抽取失败 | 核对文件名与工作目录；旧 `.ppt` 先转 `.pptx`，扫描件另行 OCR |
| Windows DNS 超时 | 参考 [本地安装与 DNS 排查](../skills/sjtu-canvas-review/references/local-install-and-dns.md) |

开发环境与测试方法见 [贡献指南](../CONTRIBUTING.md)。
