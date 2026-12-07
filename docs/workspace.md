# 课程工作目录与输出

[返回 README](../README.md) · [凭证配置](credentials.md) · [CLI 手册](cli.md)

## 推荐目录

每门课使用独立的本地目录，方便复用课件、字幕和已经整理好的笔记：

```text
course-workspace/
  .env                  # 可选：该课程使用的 OC_COOKIE
  materials/
    hand15.pdf
    lecture28.pptx
  reviews/
```

Canvas `TOKEN` 默认保存在 **skill 仓库的 `.env` 或进程环境**。上面的课程 `.env` 只有在 `study-note --workspace` 读取 Cookie 时才会自动使用，详见 [读取规则](credentials.md#保存和读取规则)。

你可以先建一个空目录，再告诉 Agent：

> 我的课程工作目录是 `~/courses/算法设计与分析`。请从 Canvas 下载 `hand15.pdf` 到 `materials/`，并结合第25–28讲字幕整理复习笔记。

## `study-note` 的输入

命令需要课程 ID、视频 ID、课件文件名或关键词，以及课程工作目录。课件必须先存在于本地；文件缺失时，让 Agent 用 `list-files` / `download-file` 下载，或自行放入目录。

CLI 会递归搜索工作目录，按文件名关键词匹配材料。建议使用完整文件名，避免选到同名旧版本或已经生成的笔记。可抽取 PDF、PPTX、Markdown 和文本；旧版 `.ppt` 请先转换为 `.pptx`。扫描版 PDF 或图片型幻灯片可能需要额外的 OCR，本命令不提供 OCR。

`--workspace` 用于查找材料和读取课程 Cookie。默认输出到 `workspace/reviews`，可用 `--out` 指定其他目录。

## 输出内容

```text
course-workspace/
  reviews/
    算法设计与分析/
      第28讲/
        transcript.txt
        metadata.json
        study_note.md
```

| 文件 | 内容 |
| --- | --- |
| `transcript.txt` | 平台字幕，包含视频时间戳 |
| `metadata.json` | 课程、视频和平台返回的元信息，仅供本地使用 |
| `study_note.md` | 课件抽取文本与字幕原文，以及供 Agent 整理笔记的说明 |

`download-subtitle` 和它的兼容别名 `review-video` 只生成前两个文件。`study-note` 再生成第三个文件；它不会直接请求大模型。

课程名、讲次目录从视频标题推导；没有标准讲次标题时，使用可用的视频名称。重复执行会写入相同路径，因此建议将 Agent 最终整理的笔记另存为 `review.md` 或用户指定文件，避免与可重新生成的 `study_note.md` 混用。

## 让 Agent 整理最终笔记

> 请阅读本讲的 `study_note.md` 和 `transcript.txt`，生成 `review.md`。按课件的知识结构组织内容，用字幕补充老师的解释，标注课件页码与视频时间戳。缺失、识别不清或来源不一致的地方请明确指出。

多讲复习可使用一份综合笔记，也可按课程日分别生成。建议每次处理一到两讲，检查内容与引用后再继续。再次复习时复用本地资料，并更新已有笔记；不必重复下载全部课程。

课程目录如使用 Git，请排除 `.env`、非公开课件、字幕和复习输出，避免意外公开课程内容。
