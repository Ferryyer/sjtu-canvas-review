# 复习数据与教学规范

## review_data.json

保存为 UTF-8 JSON。以下为完整结构示例，其中课件页码与视频时间戳仅用于说明字段格式。

```json
{
  "meta": {
    "course_name": "数理方法",
    "course_code": "MATH1206-07",
    "teacher": "杨雄锋",
    "lecture_title": "第12周 第4节：Fourier–Laplace 变换求解 Cauchy 问题与特解齐次化",
    "date": "2026-12-01",
    "slide_source": "第三部分数理方程(1122).pdf (Page 32–43)",
    "video_source": "第12周 第4节 (courId=269977, 59min)",
    "one_line_takeaway": "分别对空间和时间作变换，将全空间线性 PDE 化为代数方程。考试处理非齐次波动方程时，若容易构造特解，可先作齐次化。"
  },
  "overview": {
    "exam_focus_summary": "掌握变换后的初值项，并能判断特解齐次化何时能简化计算。",
    "roadmap_steps": [
      {"label": "PDE 初值问题", "detail": "$x \\in (-\\infty,+\\infty)$，$t>0$"},
      {"label": "对空间作 Fourier 变换", "detail": "将空间二阶导数化为乘子"}
    ]
  },
  "teacher_callouts": [
    {
      "id": "tc-1",
      "category": "recommended_method",
      "title": "容易构造特解时先作齐次化",
      "detail": "先验证特解满足非齐次方程，再把差函数的初值改写成齐次问题的初值。",
      "quote_or_context": "课堂对比了直接积分与减去特解的计算量。",
      "source": "视频 [38:46]–[43:39]"
    }
  ],
  "knowledge_points": [
    {
      "id": "kp-1",
      "title": "空间导数变为 Fourier 乘子",
      "priority": "must_know",
      "source": "课件 Page 35–39 · 视频 [14:18]–[35:26]",
      "intuition": "把对空间变量求导的操作化为乘法，得到按频率分开的时间方程。",
      "definition_or_formula": "$\\mathcal{F}[u_{xx}](\\xi)=-\\xi^2\\widehat{u}(\\xi)$。",
      "derivation_notes": ["对空间变量做两次分部积分。", "在课件假设下，边界项消失。"],
      "flow_steps": [{"step": "S1", "text": "检查衰减条件"}, {"step": "S2", "text": "计算 Fourier 乘子"}],
      "takeaway": "逐次分部积分时留意边界项和符号。"
    }
  ],
  "worked_examples": [
    {
      "id": "ex-1",
      "title": "用特解齐次化非齐次波动方程",
      "difficulty": "高频必刷",
      "source": "课件 Page 40 例1 · 视频 [35:26]–[43:39]",
      "problem": "设 $u_{tt}-c^2u_{xx}=1$，$c>0$，且 $u(0,x)=u_t(0,x)=0$。在全空间求解。",
      "strategy": "先找仅依赖时间的特解。",
      "steps": [
        {"title": "构造特解", "content": "取 $w=t^2/2$，则 $w_{tt}-c^2w_{xx}=1$。", "why": "右端为常数，令 $w$ 与空间无关即可消去空间导数。"},
        {"title": "求差函数", "content": "$v=u-w$ 满足齐次波动方程且初值为零，因此 $u=w$。", "why": "特解和原方程具有相同的右端，线性相减后只需处理初值。"}
      ],
      "comparison": {
        "summary": "常数外力允许直接构造特解。",
        "rows": [
          {"method": "特解齐次化", "pros": "计算短", "cons": "依赖可构造的特解", "when_to_use": "外力为常数或简单多项式"},
          {"method": "非齐次达朗贝尔公式", "pros": "覆盖更多外力", "cons": "需要计算积分", "when_to_use": "积分容易求出时"}
        ]
      },
      "pitfalls": ["写出差函数时要同时重算位移初值和速度初值。"]
    }
  ],
  "pitfalls": [
    {
      "id": "pf-1",
      "title": "差函数的初值",
      "wrong": "齐次化后仍直接沿用原初值。",
      "right": "分别计算 $v(0,x)=u(0,x)-w(0,x)$ 和 $v_t(0,x)=u_t(0,x)-w_t(0,x)$。",
      "source": "视频 [19:14]"
    }
  ],
  "quiz": [
    {
      "id": "q-1",
      "type": "choice",
      "question": "在上述 Fourier 变换约定下，二阶空间导数的乘子是什么？",
      "options": ["$\\xi^2$", "$-\\xi^2$", "$i\\xi$", "$-i\\xi$"],
      "answer_index": 1,
      "explanation": "两次一阶导数变换得到 $(i\\xi)^2=-\\xi^2$。",
      "source": "课件 Page 35"
    },
    {
      "id": "q-2",
      "type": "free_response",
      "question": "若取特解 $w=t$，差函数的速度初值如何计算？",
      "hint": "对 $v=u-w$ 求时间导数。",
      "answer": "$v_t(0,x)=u_t(0,x)-1$。",
      "source": "视频 [38:46]–[43:39]"
    }
  ]
}
```

- 顶层七个字段及示例中的子字段均必填，`knowledge_points[].flow_steps` 和 `worked_examples[].comparison` 可省略。提供 `comparison` 时，包含 `summary` 与 `rows`。允许额外字段，编译器只渲染已定义字段，并递归检查所有字符串的数学分隔符与控制字符。
- 各对象字段使用非空字符串，数组和对象按示例填写。每条记录的 `source` 必填，同一数组内的 `id` 唯一。更新复习内容时保留已有条目的 `id`，以延续掌握进度。日期用 `YYYY-MM-DD`，供课程索引按日期、标题排序。
- `teacher_callouts`、`knowledge_points`、`worked_examples` 和 `quiz` 均至少一项，每个例题至少一步。`pitfalls` 可以是空数组。
- `teacher_callouts[].category` 取 `recommended_method`、`hidden_condition`、`exam_relief` 或 `qa_pitfall`。`knowledge_points[].priority` 取 `must_know`、`high_freq` 或 `familiar`。
- `quiz[].type` 取 `choice` 或 `free_response`。单选题的 `options` 至少两项，`answer_index` 是从零开始的整数，且小于选项数量，另需 `explanation`。推导题需 `hint` 和 `answer`。
- 课程总览选取 `review_data.json` 同目录的 `review.html`。如使用其他文件名，保证该目录仅有一个讲次 HTML，索引使用相对链接。

## 提炼与溯源

- 核对课件的 PDF 页码与字幕中的讲解区间，优先在同一条目并列记录两种证据，例如 `课件 Page 35–39 · 视频 [14:18]–[35:26]`。只核实一侧时，保留该侧的出处并明确另一侧缺口。论文、课后补充推导或出题者自己的延伸也要注明来源。
- 把老师明确说明的考情与根据课堂内容安排的复习优先级写清楚。引用原话前对照字幕，无法确认原话时使用带上下文的转述。只在老师明确减负的内容上使用 `exam_relief`。
- 用一句话说明公式解决的问题，再给出成立条件、变量含义和关键推导依据。选能迁移到同类题的例题，在每步的 `why` 中说明用了什么条件或性质。
- 让自测覆盖关键条件、符号和方法选择。单选干扰项可以改写自真实性较高的课堂误区。推导题先提示破题方向，解析应给出可核验的关键中间步骤。

## LaTeX 与文本

行内公式使用 `$...$`，独立公式使用 `$$...$$`。分隔符成对使用，各公式互不嵌套。正文中的字面美元符号写为 `\$`，在 JSON 中编码为 `\\$`。在 JSON 中用双反斜杠表示命令，例如 `\\frac`、`\\int`、`\\omega`。单反斜杠可能被 JSON 解析为退格、换页、制表或回车，编译器会报告错误字段。

公式中直接写 `<` 与 `&`，编译器会转义 HTML。正文可用 `**粗体**`、行内代码和换行。页面内嵌样式与交互，KaTeX 从固定版本的 CDN 加载。离线时保留 LaTeX 源式。

也可以用 `\(...\)` 写行内公式、用 `\[...\]` 写独立公式。相邻的美元符号公式之间留一个空格，避免与 `$$` 混淆。反引号包围的行内代码中可以直接写 `$total`。以下是一个 JSON 字段的写法。

```json
{"definition_or_formula": "对可微函数，若 \\(\\nabla f \\neq 0\\)，则沿梯度方向的方向导数为正。"}
```

JSON 中的单个反斜杠加 `n` 会解码为换行，可能把命令变成普通字母。编译器会在公式中提示常见的这类错误。收到提示时按报错字段核查原式。如果确实需要换行，可在下一行开头加一个空格。分隔符检查不能代替数学内容校对。
