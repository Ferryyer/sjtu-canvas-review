import base64
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "sjtu-canvas-review-html" / "scripts" / "build_review_html.py"
SHIM = ROOT / "scripts" / "build_review_html.py"
SPEC = importlib.util.spec_from_file_location("build_review_html", SCRIPT)
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)


def sample_review():
    return {
        "meta": {
            "course_name": "数学方法",
            "course_code": "MATH-EXAMPLE",
            "teacher": "示例教师",
            "lecture_title": "波动方程的初值问题",
            "date": "2026-12-01",
            "slide_source": "示例课件.pdf · Page 1–3",
            "video_source": "示例课堂视频",
            "one_line_takeaway": "先确认初值，再选择解法。",
        },
        "overview": {
            "exam_focus_summary": "**检查初值**再处理外力项。",
            "roadmap_steps": [{"label": "齐次化", "detail": "构造特解"}],
        },
        "teacher_callouts": [{
            "id": "tc-1",
            "category": "recommended_method",
            "title": "先构造特解",
            "detail": "用线性相减处理外力。",
            "quote_or_context": "课堂比较了两种方法。",
            "source": "视频 [08:20]",
        }],
        "knowledge_points": [{
            "id": "kp-1",
            "title": "差函数初值",
            "priority": "must_know",
            "source": "课件 Page 2 · 视频 [08:20]",
            "intuition": "把外力吸收到一个已知函数中。",
            "definition_or_formula": r"当 $x_1 + at \le x < x_2 - at$ 时适用。",
            "derivation_notes": ["原式减去特解所满足的方程。"],
            "flow_steps": [{"step": "S1", "text": "重算初值"}],
            "takeaway": "差函数的初值要重新计算。",
        }],
        "worked_examples": [{
            "id": "ex-1",
            "title": "常数外力",
            "difficulty": "高频必刷",
            "source": "课件 Page 3",
            "problem": r"求零初值问题 $$u_{tt}-c^2u_{xx}=1.$$",
            "strategy": "寻找仅依赖时间的特解。",
            "steps": [{
                "title": "计算特解",
                "content": r"令 $w=\frac{t^2}{2}$。",
                "why": "常数外力允许取与空间无关的特解。",
            }],
            "comparison": {
                "summary": "由外力形式决定选法。",
                "rows": [{
                    "method": "特解法",
                    "pros": "计算短",
                    "cons": "需要构造特解",
                    "when_to_use": "外力为常数时",
                }],
            },
            "pitfalls": ["检查两个初值。"],
        }],
        "pitfalls": [{
            "id": "pf-1",
            "title": "遗漏初值",
            "wrong": "直接沿用原初值。",
            "right": "从原初值减去特解对应的初值。",
            "source": "视频 [12:05]",
        }],
        "quiz": [
            {
                "id": "q-1",
                "type": "choice",
                "question": "哪一种是常数外力为 1 的特解？",
                "options": ["$w=t$", "$w=t^2/2$"],
                "answer_index": 1,
                "explanation": "对后者求两次时间导数得到 1。",
                "source": "课件 Page 3",
            },
            {
                "id": "q-2",
                "type": "free_response",
                "question": "如何计算差函数速度初值？",
                "hint": "对差函数求时间导数。",
                "answer": "$v_t(0,x)=u_t(0,x)-w_t(0,x)$。",
                "source": "视频 [12:05]",
            },
        ],
    }


class ReviewValidationTests(unittest.TestCase):
    def test_full_review_renders_valid_html(self):
        data = sample_review()
        self.assertEqual(review.validate_review_data(data), [])
        document = review.render_lesson_html(data)
        self.assertEqual(review.validate_html_output(document), [])
        for token in (
            '<html lang="zh-CN" data-review-html="lesson">', 'katex@0.16.9/dist/katex.min.js',
            '<main class="paper">', '<details class="step-item" open>',
            'data-answer-index="1"', 'data-mastery="knowledge:kp-1"',
            'id="hl-toolbar"', 'id="mastery-progress"',
        ):
            with self.subTest(token=token):
                self.assertIn(token, document)
        for section in ("overview", "teacher", "core", "examples", "pitfalls", "quiz"):
            self.assertIn(f'id="sec-{section}"', document)

    def test_print_key_matches_one_based_options_and_free_answers(self):
        data = sample_review()
        data["quiz"][0]["options"].append("最后一项")
        data["quiz"][0]["answer_index"] = 2
        data["quiz"][1]["answer"] = r"$2 < 3$ 与 **结论** <em>标签</em>"
        page = review.render_lesson_html(data, no_cdn=True)
        self.assertEqual(review.validate_html_output(page), [])
        self.assertIn('id="print-with-answers" type="checkbox" autocomplete="off"', page)
        self.assertNotIn('id="print-with-answers" type="checkbox" checked', page)
        self.assertIn('data-answer-index="2"', page)
        self.assertIn('class="print-option" data-no-highlight>（3）最后一项', page)
        lesson, key = page.split('<aside id="print-answer-key" hidden', 1)
        key = key.split("</aside>")[0]
        self.assertIn('class="answer-space"', lesson)
        self.assertNotIn("自测参考答案", lesson)
        self.assertIn("自测参考答案", key)
        self.assertIn("第 1 题 · 选项 3", key)
        self.assertIn("最后一项", key)
        self.assertIn(data["quiz"][0]["explanation"], key)
        self.assertIn("第 2 题 · 简答", key)
        self.assertIn("$2 &lt; 3$ 与 <strong>结论</strong> &lt;em&gt;标签&lt;/em&gt;", key)
        self.assertNotIn(data["quiz"][1]["hint"], key)
        self.assertNotIn("<em>标签</em>", key)

    def test_print_omits_transient_state_and_separates_the_answer_sheet(self):
        page = review.render_lesson_html(sample_review())
        print_styles = page.split("@media print {")[1].split("@media (prefers-reduced-motion")[0]
        for selector in ("#search-empty", "#quiz-score", ".quiz-reveal", ".quiz-feedback"):
            with self.subTest(selector=selector):
                self.assertRegex(print_styles, re.escape(selector) + r"[^{}]*\{\s*display: none !important")
        self.assertIn("#print-answer-key:not([hidden])", print_styles)
        self.assertIn("break-before: page", print_styles)
        self.assertIn("break-after: avoid", print_styles)
        self.assertIn("section[hidden], .review-card[hidden]", print_styles)
        self.assertIn("beforeprint", page)
        self.assertIn("afterprint", page)

    def test_math_is_escaped_without_inline_markdown(self):
        source = (
            r"**正文** `code` $x_1 + at \le x < x_2 - at$ $u_1 & u_2$ "
            r"$a_1 * b_2 **literal** _italic_ \hat{u}_t$ "
            r"$$\text{**literal**} + a*b _italic_ $$" "\n<script>"
        )
        result = review.format_rich_text(source)
        self.assertIn("<strong>正文</strong> <code>code</code>", result)
        self.assertIn(r"$x_1 + at \le x &lt; x_2 - at$", result)
        self.assertIn("$u_1 &amp; u_2$", result)
        self.assertIn(r"$a_1 * b_2 **literal** _italic_ \hat{u}_t$", result)
        self.assertIn(r"$$\text{**literal**} + a*b _italic_ $$", result)
        self.assertIn("<br>&lt;script&gt;", result)
        self.assertNotIn("<em>", result)
        self.assertEqual(result.count("<strong>"), 1)

    def test_escaped_dollars_and_display_blocks(self):
        data = sample_review()
        data["meta"]["one_line_takeaway"] = (
            r"约 \$4，且 $x < y$，$$a+\text{\$}$$，再比较 $p > q$。"
        )
        self.assertEqual(review.validate_review_data(data), [])
        formatted = review.format_rich_text(data["meta"]["one_line_takeaway"])
        self.assertIn('class="literal-dollar">&#36;</span>4', formatted)
        self.assertIn(r"$$a+\text{\$}$$", formatted)
        self.assertEqual(review.validate_html_output(review.render_lesson_html(data)), [])

    def test_unbalanced_delimiters_have_exact_field_path(self):
        for formula in ("$x+1", "$$x+1$", "$x $$y$$ z$", "$$x $y$ z$$", r"\[x", r"\(x\]",
                        r"$x \[y\] z$", r"midpoint \)", r"\[x$"):
            with self.subTest(formula=formula):
                data = sample_review()
                data["worked_examples"][0]["steps"][0]["content"] = formula
                errors = review.validate_review_data(data)
                self.assertTrue(any(
                    "$.worked_examples[0].steps[0].content" in error and "unbalanced" in error
                    for error in errors
                ), errors)
        data = sample_review()
        data["extra"] = {"non-identifier field": ["$$x"]}
        errors = review.validate_review_data(data)
        self.assertTrue(any('$.extra["non-identifier field"][0]' in error for error in errors))

    def test_bracket_math_and_code_keep_their_content(self):
        data = sample_review()
        data["meta"]["lecture_title"] = "Code `$total` and math"
        text = r"`$total` **结果** \(a < b\) " + "\n" + r"\[\text{**unchanged**} + \frac{x}{2}\]"
        data["quiz"][0]["question"] = text
        self.assertEqual(review.validate_review_data(data), [])
        rendered = review.format_rich_text(text)
        self.assertIn("<code>$total</code> <strong>结果</strong>", rendered)
        self.assertIn(r"\(a &lt; b\) <br>\[\text{**unchanged**} + \frac{x}{2}\]", rendered)
        document = review.render_lesson_html(data)
        self.assertEqual(review.validate_html_output(document), [])
        self.assertEqual(review.math_spans(r"literal \\( and \\[ or \$"), ([], None))
        self.assertEqual(review.math_spans(r"$x$ and \[y\]")[0], [(0, 3), (8, 13)])

    def test_newline_escape_in_math_points_to_json_without_banning_multiline_text(self):
        data = sample_review()
        target = data["knowledge_points"][0]
        for source in (r'"$\nabla f$"', r'"$a \neq b$"', r'"$$x \notin S$$"', r'"\\(x \neq 0\\)"'):
            with self.subTest(source=source):
                target["definition_or_formula"] = json.loads(source)
                errors = review.validate_review_data(data)
                self.assertTrue(any("$.knowledge_points[0].definition_or_formula" in message
                                    and "Escape LaTeX backslashes" in message for message in errors), errors)
        for text in ("line one\neq and abla are prose", "$$a +\nb = c$$", r"$\nabla f \neq 0$",
                     r"$$\begin{aligned} a &= b \\[4pt] c &= d \end{aligned}$$"):
            with self.subTest(text=text):
                target["definition_or_formula"] = text
                self.assertEqual(review.validate_review_data(data), [])

    def test_decoded_control_characters_point_to_json_escaping(self):
        bad_values = (
            r'"\frac{1}{2}"', r'"\beta"', r'"\begin{aligned}"', r'"$\theta$"',
            r'"\times"', r'"\text{abc}"', r'"\right)"', r'"\rho"', r'"$x\t+y$"',
        )
        for bad_value in bad_values:
            with self.subTest(bad_value=bad_value):
                data = sample_review()
                data["knowledge_points"][0]["definition_or_formula"] = json.loads(bad_value)
                errors = review.validate_review_data(data)
                self.assertTrue(any(
                    "$.knowledge_points[0].definition_or_formula" in error
                    and "Escape LaTeX backslashes in JSON" in error
                    and r"\\frac" in error
                    and r"\\beta" in error
                    for error in errors
                ), errors)
        data["knowledge_points"][0]["definition_or_formula"] = r"$\frac{1}{2}\beta\times \rho$"
        self.assertEqual(review.validate_review_data(data), [])

    def test_sources_and_enums_are_checked(self):
        data = sample_review()
        for group in review.CARD_LABELS:
            del data[group][0]["source"]
        data["teacher_callouts"][0]["category"] = []
        data["knowledge_points"][0]["priority"] = "exam"
        data["quiz"][0]["type"] = "multiple_choice"
        errors = review.validate_review_data(data)
        for group in review.CARD_LABELS:
            self.assertTrue(any(f"$.{group}[0].source" in error for error in errors), errors)
        for path in ("teacher_callouts[0].category", "knowledge_points[0].priority", "quiz[0].type"):
            self.assertTrue(any(path in error and "one of" in error for error in errors), errors)

    def test_nested_shapes_and_choice_indices(self):
        data = sample_review()
        data["overview"]["roadmap_steps"] = [{"label": "步骤"}]
        data["worked_examples"][0]["comparison"]["rows"][0]["pros"] = None
        data["quiz"][0]["options"] = ["仅有一项"]
        data["quiz"][0]["answer_index"] = True
        errors = review.validate_review_data(data)
        for path in (
            "overview.roadmap_steps[0].detail", "comparison.rows[0].pros",
            "quiz[0].options", "quiz[0].answer_index",
        ):
            self.assertTrue(any(path in error for error in errors), errors)
        data["quiz"][0]["answer_index"] = 2
        self.assertTrue(any("out of range" in error for error in review.validate_review_data(data)))

    def test_optional_fields_and_empty_pitfalls(self):
        data = sample_review()
        del data["knowledge_points"][0]["flow_steps"]
        del data["worked_examples"][0]["comparison"]
        data["pitfalls"] = []
        self.assertEqual(review.validate_review_data(data), [])
        self.assertEqual(review.validate_html_output(review.render_lesson_html(data)), [])
        data["knowledge_points"] = []
        self.assertIn("$.knowledge_points: expected at least one item", review.validate_review_data(data))

    def test_html_gate_detects_raw_math_inequalities(self):
        document = review.render_lesson_html(sample_review())
        for bad_math in ("$x < y$", "$x<y$", "$x <b> y$", "$$a < b$$", r"\(a < b\)", r"\[a < b\]"):
            with self.subTest(bad_math=bad_math):
                broken = document.replace("</main>", bad_math + "</main>")
                self.assertTrue(any("raw '<'" in error for error in review.validate_html_output(broken)))
        repeated_doctype = document.replace("<head>", "<!DOCTYPE HTML><head>")
        self.assertIn("expected exactly one <!doctype html>", review.validate_html_output(repeated_doctype))
        self.assertEqual(review.validate_html_output(document.replace("<!doctype html>", "<!DOCTYPE HTML>")), [])


class ReviewCliTests(unittest.TestCase):
    def run_cli(self, *args, script=SCRIPT):
        return subprocess.run(
            [sys.executable, str(script), *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        status = json.loads(result.stdout)
        self.assertEqual(status["status"], "success")
        return status

    def write_fixture(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_utf8_bom_and_crlf_produce_identical_lesson_and_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "第一讲 📘" / "review_data.json"
            data = sample_review()
            data["meta"]["lecture_title"] = "字符 𠀀 与 📘"
            self.write_fixture(source, data)
            page = source.with_name("review.html")
            index = root / "index.html"

            def compile_pages():
                self.assert_success(self.run_cli("validate", "--input", source))
                self.assert_success(self.run_cli("build", "--input", source, "--output", page))
                self.assert_success(self.run_index(root, index))
                return page.read_bytes(), index.read_bytes()

            expected = compile_pages()
            for document in expected:
                self.assertTrue(document.startswith(b"<!doctype html>\n"))
                self.assertIn(data["meta"]["lecture_title"].encode(), document)
            for escaped in (True, False):
                with self.subTest(escaped=escaped):
                    text = json.dumps(data, indent=2, ensure_ascii=escaped).replace("\n", "\r\n")
                    source.write_bytes(text.encode("utf-8-sig"))
                    self.assertEqual(compile_pages(), expected)
                    self.assertEqual(source.read_bytes(), text.encode("utf-8-sig"))

    def test_non_utf8_console_reports_the_exact_unicode_path_as_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "数学 📝" / "review_data.json"
            self.write_fixture(source, sample_review())
            for encoding in ("ascii", "cp1252", "gbk", "utf-8"):
                with self.subTest(encoding=encoding), patch.dict(os.environ, PYTHONIOENCODING=encoding):
                    page = source.with_name(f"讲义 {encoding} 📝.html")
                    built = self.run_cli("build", "--input", source, "--output", page)
                    self.assertEqual(self.assert_success(built)["output"], str(page))
                    self.assertTrue(page.is_file())
                    self.assertIn("波动方程的初值问题", page.read_text(encoding="utf-8"))
                    if encoding == "utf-8":
                        self.assertIn("数学 📝", built.stdout)
                    else:
                        self.assertTrue(built.stdout.isascii())
                    error = self.run_cli("build", "--input", source, "--output", source.with_name("📘.json"))
                    self.assertEqual(error.returncode, 1)
                    self.assertIn("📘.json", json.loads(error.stderr)["errors"][0])

    def test_invalid_source_encodings_and_json_name_the_file_and_preserve_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "lecture" / "review_data.json"
            self.write_fixture(source, sample_review())
            page, index = source.with_name("review.html"), root / "index.html"
            build = ("build", "--input", source, "--output", page)
            self.assert_success(self.run_cli(*build))
            self.assert_success(self.run_index(root, index))
            original = page.read_bytes(), index.read_bytes()
            for invalid, hint in (
                ("private-marker".encode("utf-16"), "UTF-8"),
                (b"private-marker\xff", "UTF-8"),
                (b'{\n"private-marker": }', "line 2"),
            ):
                source.write_bytes(invalid)
                for result in (self.run_cli(*build), self.run_index(root, index)):
                    with self.subTest(hint=hint):
                        self.assertEqual(result.returncode, 1)
                        message = json.loads(result.stderr)["errors"][0]
                        self.assertIn(str(source), message)
                        self.assertIn(hint, message)
                        self.assertNotIn("private-marker", message)
                        self.assertEqual((page.read_bytes(), index.read_bytes()), original)

    def test_unpaired_surrogates_are_rejected_at_the_field_during_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, page = root / "review_data.json", root / "review.html"
            data = sample_review()
            for unpaired in ("\ud800", "\udfff"):
                data["meta"]["lecture_title"] = "title " + unpaired
                source.write_bytes(json.dumps(data).encode("ascii"))
                for result in (
                    self.run_cli("validate", "--input", source),
                    self.run_cli("build", "--input", source, "--output", page),
                ):
                    self.assertEqual(result.returncode, 1)
                    message = json.loads(result.stderr)["errors"][0]
                    self.assertIn("$.meta.lecture_title", message)
                    self.assertIn("surrogate", message)
                    self.assertFalse(page.exists())

    def test_unpaired_surrogate_in_a_field_name_reports_the_parent(self):
        data = sample_review()
        data["meta"]["bad\ud800"] = "example"
        self.assertIn("$.meta: unpaired Unicode surrogate in a field name", review.validate_review_data(data))

    @unittest.skipUnless(os.name == "posix", "surrogateescaped byte filenames are POSIX-specific")
    def test_non_utf8_filename_is_escaped_in_the_json_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / os.fsdecode(b"test-\xff.json")
            self.write_fixture(source, sample_review())
            with patch.dict(os.environ, PYTHONIOENCODING="utf-8:surrogateescape"):
                result = self.run_cli("validate", "--input", source)
            returned = self.assert_success(result)["input"]
            self.assertEqual(os.fsencode(returned), os.fsencode(source))

    def test_root_shim_help_and_validate(self):
        help_result = self.run_cli("--help", script=SHIM)
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("build-index", help_result.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "review_data.json"
            self.write_fixture(fixture, sample_review())
            checked = self.assert_success(self.run_cli("validate", "--input", fixture, script=SHIM))
            self.assertEqual(checked["stats"]["quiz"], 2)

    def test_demo_creates_offline_course_and_editable_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "体验课 #1"
            result = self.assert_success(self.run_cli("demo", "--output-dir", root, script=SHIM))
            self.assertEqual(result["stats"], {"lectures": 2, "quiz": 6})
            self.assertEqual(result["output"], str(root / "index.html"))
            index = (root / "index.html").read_text(encoding="utf-8")
            sources = sorted(root.glob("*/review_data.json"))
            self.assertEqual(len(sources), 2)
            for path in sources:
                data = review.load_review(path)
                self.assertEqual(len(data["quiz"]), 3)
                self.assertEqual({item["type"] for item in data["quiz"]}, {"choice", "free_response"})
                html_path = path.with_name("review.html")
                self.assertIn(f'href="{html_path.relative_to(root).as_posix()}"', index)
                self.assertIn(data["meta"]["lecture_title"], index)
                self.assertEqual(html_path.read_text(encoding="utf-8"), review.render_lesson_html(data, no_cdn=True))
            self.assertEqual(len(list(root.rglob("*.html"))), 3)
            for path in root.rglob("*.html"):
                page = path.read_text(encoding="utf-8")
                self.assertNotIn("https://", page)
                self.assertNotIn("http://", page)
                self.assertIn("本地阅读模式", page)
                self.assertFalse(review.validate_html_output(page))

    def test_demo_refuses_existing_directories_and_preserves_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(self.run_cli("demo", "--output-dir", root).returncode, 1)
            self.assertEqual(list(root.iterdir()), [])
            destination = root / "edited"
            self.assert_success(self.run_cli("demo", "--output-dir", destination))
            source = next(destination.glob("*/review_data.json"))
            source.write_text("student edits", encoding="utf-8")
            second = self.run_cli("demo", "--output-dir", destination)
            self.assertEqual(second.returncode, 1)
            self.assertIn("new directory", json.loads(second.stderr)["errors"][0])
            self.assertEqual(source.read_text(encoding="utf-8"), "student edits")

    def test_missing_example_does_not_publish_a_half_built_course(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_fixture(root / "01-weighted-mean.json", sample_review())
            with patch.object(review, "EXAMPLES", root), self.assertRaises(FileNotFoundError):
                review.build_demo(root / "demo")
            self.assertFalse((root / "demo").exists())

    def test_no_cdn_is_available_for_custom_lessons_and_indexes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "one" / "review_data.json"
            self.write_fixture(source, sample_review())
            lesson = source.with_name("review.html")
            self.assert_success(self.run_cli("build", "--input", source, "--output", lesson, "--no-cdn"))
            self.assert_success(self.run_index(root, root / "index.html", "--strict", "--no-cdn"))
            self.assertIn(r"\frac", lesson.read_text(encoding="utf-8"))
            for page in (lesson, root / "index.html"):
                self.assertNotIn("cdn.jsdelivr.net", page.read_text(encoding="utf-8"))
            self.assert_success(self.run_cli("build", "--input", source, "--output", lesson))
            self.assertIn("cdn.jsdelivr.net", lesson.read_text(encoding="utf-8"))

    def make_katex(self, root):
        package = root / "公式 #1" / "katex"
        dist = package / "dist"
        (dist / "fonts").mkdir(parents=True)
        (dist / "contrib").mkdir()
        (package / "LICENSE").write_text("KaTeX license notice & credits", encoding="utf-8")
        (dist / "katex.min.js").write_bytes(b"window.katex={renderToString(){}}")
        (dist / "contrib/auto-render.min.js").write_bytes(b"window.renderMathInElement=()=>{}")
        (dist / "katex.min.css").write_bytes(
            b'@font-face{font-family:KaTeX_Main;src:url("fonts/KaTeX_Main-Regular.woff2") format("woff2"),'
            b'url(fonts/KaTeX_Main-Regular.woff) format("woff")}.katex{font-family:KaTeX_Main}'
        )
        font = b"wOF2" + bytes(4) + (50).to_bytes(4, "big") + bytes(38)
        (dist / "fonts/KaTeX_Main-Regular.woff2").write_bytes(font)
        return package

    def test_local_katex_embeds_only_required_files_in_demo_and_rebuilt_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = self.make_katex(root)
            (package / "dist/extra.js").write_text("do-not-copy", encoding="utf-8")
            demo = root / "moved #课程"
            self.assert_success(self.run_cli("demo", "--output-dir", demo, "--katex-dir", package))
            index = demo / "index.html"
            source = demo / "01-weighted-mean/review_data.json"
            page = source.with_name("review.html")
            documents = {p: p.read_bytes() for p in demo.rglob("*.html")}
            self.assertEqual(len(documents), 3)
            self.assertEqual(len([p for p in demo.rglob("*") if p.is_file()]), 5)
            for path, content in documents.items():
                with self.subTest(path=path.name):
                    self.assertTrue(review.generated_page_kind(path, verify=True))
                    self.assertIn(b"KaTeX license notice &amp; credits", content)
                    self.assertIn(b"data:font/woff2;base64,", content)
                    self.assertIn(base64.b64encode((package / "dist/fonts/KaTeX_Main-Regular.woff2").read_bytes()), content)
                    for name in ("katex.min.js", "contrib/auto-render.min.js"):
                        self.assertIn(base64.b64encode((package / "dist" / name).read_bytes()), content)
                    for unwanted in (b"cdn.jsdelivr.net", b"url(fonts/", b"source-mode\" role=", b"do-not-copy",
                                     os.fsencode(package)):
                        self.assertNotIn(unwanted, content)
            self.assert_success(self.run_cli("build", "--input", source, "--output", page,
                                             "--katex-dir", package / "dist"))
            self.assertEqual(page.read_bytes(), documents[page])
            course = json.loads(source.read_bytes())["meta"]["course_name"]
            self.assert_success(self.run_cli("build-index", "--reviews-dir", demo, "--course-name", course,
                                             "--output", index, "--strict", "--katex-dir", package))
            self.assertEqual(index.read_bytes(), documents[index])
            page.write_bytes(documents[page] + b"<!-- handwritten -->")
            before = page.read_bytes()
            failed = self.run_cli("build", "--input", source, "--output", page, "--katex-dir", package)
            self.assertEqual(failed.returncode, 1)
            self.assertEqual(page.read_bytes(), before)

    def test_local_katex_rejects_incomplete_or_invalid_assets_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = self.make_katex(root)
            source = root / "lesson/review_data.json"
            page = source.with_name("review.html")
            self.write_fixture(source, sample_review())
            self.assert_success(self.run_cli("build", "--input", source, "--output", page, "--no-cdn"))
            original = page.read_bytes()
            for name, replacement in [
                ("LICENSE", None),
                ("LICENSE", b"unrelated"),
                ("dist/katex.min.css", b"\xff"),
                ("dist/katex.min.js", b"<!DOCTYPE html>error"),
                ("dist/contrib/auto-render.min.js", None),
                ("dist/fonts/KaTeX_Main-Regular.woff2", None),
                ("dist/fonts/KaTeX_Main-Regular.woff2", b"wOF2bad"),
                ("dist/katex.min.css", b'@font-face{src:url(../example.woff2)}'),
                ("dist/katex.min.css", b'@import "https://example.org/remote.css";'),
            ]:
                with self.subTest(name=name, replacement=replacement):
                    asset = package / name
                    saved = asset.read_bytes()
                    if replacement is None:
                        asset.unlink()
                    else:
                        asset.write_bytes(replacement)
                    result = self.run_cli("build", "--input", source, "--output", page, "--katex-dir", package)
                    asset.write_bytes(saved)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(json.loads(result.stderr)["status"], "error")
                    self.assertIn("KaTeX", result.stderr)
                    self.assertEqual(page.read_bytes(), original)
            (package / "dist/katex.min.css").unlink()
            failed = self.run_cli("demo", "--output-dir", root / "new", "--katex-dir", package)
            self.assertEqual(failed.returncode, 1)
            self.assertFalse((root / "new").exists())
            self.assertEqual(self.run_index(root, root / "index.html", "--katex-dir", package).returncode, 1)
            self.assertFalse((root / "index.html").exists())

    def test_local_katex_does_not_follow_asset_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = self.make_katex(root)
            script = package / "dist/katex.min.js"
            other = root / "other.js"
            script.rename(other)
            try:
                script.symlink_to(other)
            except OSError:
                self.skipTest("symlinks unavailable")
            result = self.run_cli("demo", "--output-dir", root / "demo", "--katex-dir", package)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertFalse((root / "demo").exists())

    def test_source_and_local_katex_options_are_mutually_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = self.make_katex(root)
            result = self.run_index(root, root / "index.html", "--no-cdn", "--katex-dir", package)
            self.assertEqual(result.returncode, 2)
            self.assertIn("--no-cdn", result.stderr)
            self.assertIn("--katex-dir", result.stderr)
            self.assertFalse((root / "index.html").exists())

    def test_cli_build_validate_and_course_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = sample_review()
            first = root / "weeks" / "第一讲 #1" / "review_data.json"
            first_html = first.with_name("review.html")
            self.write_fixture(first, data)
            checked = self.assert_success(self.run_cli("validate", "--input", first))
            self.assertEqual(checked["stats"]["quiz"], 2)

            built = self.assert_success(self.run_cli("build", "--input", first, "--output", first_html))
            self.assertEqual(built["output"], str(first_html))
            self.assertEqual(review.validate_html_output(first_html.read_text(encoding="utf-8")), [])
            original = first_html.read_bytes()
            self.assert_success(self.run_cli("build", "--input", first, "--output", first_html))
            self.assertEqual(first_html.read_bytes(), original)

            earlier = root / "week-two" / "review_data.json"
            earlier_html = earlier.with_name("lesson & example.html")
            data["meta"].update(date="2026-10-01", lecture_title="较早的讲次")
            self.write_fixture(earlier, data)
            self.assert_success(self.run_cli("build", "--input", earlier, "--output", earlier_html))
            self.write_fixture(root / "未编译" / "review_data.json", {})

            index = root / "navigation" / "index.html"
            status = self.assert_success(self.run_cli(
                "build-index", "--reviews-dir", root, "--course-name", "数学 <方法>", "--output", index,
            ))
            self.assertEqual(status["stats"], {"lectures": 2})
            self.assertEqual(status["skipped"], ["未编译/review_data.json"])
            document = index.read_text(encoding="utf-8")
            self.assertEqual(review.validate_html_output(document), [])
            self.assertIn("数学 &lt;方法&gt;", document)
            self.assertLess(document.index("较早的讲次"), document.index("波动方程的初值问题"))
            self.assertIn('href="../weeks/%E7%AC%AC%E4%B8%80%E8%AE%B2%20%231/review.html"', document)
            self.assertIn('href="../week-two/lesson%20%26%20example.html"', document)

    def run_index(self, root, output, *extra):
        return self.run_cli(
            "build-index", "--reviews-dir", root, "--course-name", "数学", "--output", output, *extra,
        )

    def test_build_preserves_other_lecture_data_indexes_and_unrelated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assert_success(self.run_cli("demo", "--output-dir", root / "course"))
            source = root / "course" / "01-weighted-mean" / "review_data.json"
            other = root / "course" / "02-median"
            notes = root / "notes.html"
            notes.write_text('<!doctype html>\n<html lang="zh-CN">\n<main class="paper">\n</main>\n</html>')
            binary = root / "notes.bin"
            binary.write_bytes(b"\xff\x00")
            targets = [
                source, other / "review_data.json", other / "review.html", root / "course" / "index.html",
                other / "custom.html", notes, binary, root / "new" / "REVIEW_DATA.JSON", root / "course" / "draft.json",
            ]
            for target in targets:
                with self.subTest(target=target):
                    original = target.read_bytes() if target.exists() else None
                    result = self.run_cli("build", "--input", source, "--output", target)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertEqual(json.loads(result.stderr)["status"], "error")
                    self.assertEqual(target.read_bytes() if target.exists() else None, original)
            self.assertFalse((root / "new").exists())
            self.assert_success(self.run_cli("build", "--input", source, "--output", source.with_name("extra.html")))

    def test_build_rechecks_the_destination_after_rendering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root / "review_data.json", root / "review.html"
            self.write_fixture(source, sample_review())
            render = review.render_lesson_html

            def save_during_render(*args, **kwargs):
                output.write_bytes(b"new notes")
                return render(*args, **kwargs)

            with patch.object(review, "render_lesson_html", save_during_render), patch("sys.stderr"):
                self.assertEqual(review.main(["build", "--input", str(source), "--output", str(output)]), 1)
            self.assertEqual(output.read_bytes(), b"new notes")
            self.assertEqual(set(root.iterdir()), {source, output})

    def test_build_leaves_working_and_broken_symlinks_in_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, target = root / "review_data.json", root / "page.html"
            self.write_fixture(source, sample_review())
            self.assert_success(self.run_cli("build", "--input", source, "--output", target))
            original = target.read_bytes()
            for i, path in enumerate((target, root / "missing", root / "self.html")):
                alias = root / ("self.html" if i == 2 else f"link{i}.html")
                try:
                    alias.symlink_to(path)
                except OSError as error:
                    self.skipTest(f"symlinks unavailable: {error}")
                result = self.run_cli("build", "--input", source, "--output", alias)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(json.loads(result.stderr)["status"], "error")
                self.assertTrue(alias.is_symlink())
                self.assertEqual(target.read_bytes(), original)
            self.assertFalse((root / "missing").exists())

    def test_rebuild_preserves_edits_to_generated_lessons_and_indexes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "week" / "review_data.json"
            self.write_fixture(source, sample_review())
            lecture, index = source.with_name("week.html"), root / "contents.html"
            build = ("build", "--input", source, "--output", lecture)
            self.assert_success(self.run_cli(*build))
            self.assert_success(self.run_index(root, index))
            for target, command in (
                (lecture, lambda: self.run_cli(*build)),
                (index, lambda: self.run_index(root, index)),
            ):
                original = target.read_bytes()
                for edited in (original + b"\n<!-- Notes -->", original.replace(b"<title>", b"<title>Extra ")):
                    with self.subTest(file=target.name, size=len(edited)):
                        target.write_bytes(edited)
                        result = command()
                        self.assertEqual(result.returncode, 1)
                        self.assertIn("edited", result.stderr)
                        self.assertEqual(target.read_bytes(), edited)
                target.write_bytes(original)
                self.assert_success(command())
                self.assertEqual(target.read_bytes(), original)

    def test_legacy_pages_can_be_rebuilt_once_and_then_gain_edit_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "lesson" / "review_data.json"
            self.write_fixture(source, sample_review())
            target = source.with_name("review.html")
            index = root / "index.html"
            header = '<!doctype html>\r\n<html lang="zh-CN">\r\n'
            footer = '</script>\r\n</body>\r\n</html>\r\n'
            target.write_bytes((header + '  <main class="paper">\r\n</main>\r\n<script>\r\n'
                                'function readStorage(key, defaultValue) {\r\n}\r\n'
                                'function setupQuiz(main) {\r\n}\r\n' + footer).encode())
            index.write_bytes((header + review.INDEX_MAIN + "\r\n</main>\r\n<script>\r\n"
                               + review.INDEX_SCRIPT + footer).encode())
            self.assert_success(self.run_cli("build", "--input", source, "--output", target))
            self.assert_success(self.run_index(root, index))
            self.assertTrue(review.is_course_index(index))
            self.assertFalse(review.is_course_index(target))
            self.assertIn("波动方程的初值问题", target.read_text(encoding="utf-8"))
            self.assertIn("review.html", index.read_text(encoding="utf-8"))

    def test_index_protects_inputs_lectures_and_unrelated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for lesson in ("first", "custom", "draft"):
                self.write_fixture(root / lesson / "review_data.json", sample_review())
            for name in ("first/review.html", "custom/lecture.html", "first/index.html", "notes.md"):
                (root / name).write_text("previous content", encoding="utf-8")

            for name in (
                "first/review_data.json", "draft/review_data.json", "first/review.html",
                "custom/lecture.html", "first/index.html", "notes.md",
            ):
                with self.subTest(file=name):
                    output = root / name
                    original = output.read_bytes()
                    result = self.run_index(root, output)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(json.loads(result.stderr)["status"], "error")
                    self.assertEqual(output.read_bytes(), original)
            for name in ("draft/review.html", "review_data.json"):
                output = root / name
                self.assertEqual(self.run_index(root, output).returncode, 1)
                self.assertFalse(output.exists())

    def test_index_does_not_replace_symbolic_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_fixture(root / "one" / "review_data.json", sample_review())
            (root / "one" / "review.html").write_text("lesson", encoding="utf-8")
            index = root / "index.html"
            self.assert_success(self.run_index(root, index))
            alias = root / "alias.html"
            try:
                alias.symlink_to(index)
            except OSError as error:
                self.skipTest(f"symlinks unavailable: {error}")
            self.assertEqual(self.run_index(root, alias).returncode, 1)
            self.assertTrue(alias.is_symlink())

    def test_strict_index_lists_missing_lectures_and_preserves_previous_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_fixture(root / "one" / "review_data.json", sample_review())
            (root / "one" / "lesson.html").write_text("lesson", encoding="utf-8")
            output = root / "one" / "course.html"
            for _ in range(2):
                status = self.assert_success(self.run_index(root, output, "--strict"))
                self.assertEqual(status["stats"]["lectures"], 1)
            original = output.read_bytes()

            for name in ("week 3", "第二讲"):
                self.write_fixture(root / name / "review_data.json", {})
            result = self.run_index(root, output, "--strict")
            self.assertEqual(result.returncode, 1)
            errors = json.loads(result.stderr)["errors"]
            self.assertEqual(len(errors), 2)
            self.assertIn("week 3/review_data.json", errors[0])
            self.assertIn("第二讲/review_data.json", errors[1])
            self.assertEqual(output.read_bytes(), original)

            # A previously generated index must not count as another lecture.
            result = self.assert_success(self.run_index(root, root / "index.html"))
            self.assertEqual(result["stats"]["lectures"], 1)
            self.assertEqual(result["skipped"], ["week 3/review_data.json", "第二讲/review_data.json"])
            self.assertNotIn("week 3", (root / "index.html").read_text(encoding="utf-8"))

    def test_invalid_build_reports_failure_without_overwriting_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = sample_review()
            data["quiz"][0]["source"] = ""
            source = root / "review_data.json"
            output = root / "review.html"
            self.write_fixture(source, data)
            output.write_text("previous content", encoding="utf-8")
            for command in ("build", "validate"):
                with self.subTest(command=command):
                    args = [command, "--input", source]
                    if command == "build":
                        args.extend(("--output", output))
                    result = self.run_cli(*args)
                    self.assertEqual(result.returncode, 1)
                    failure = json.loads(result.stderr)
                    self.assertEqual(failure["status"], "error")
                    self.assertTrue(any("$.quiz[0].source" in error for error in failure["errors"]))
            self.assertEqual(output.read_text(encoding="utf-8"), "previous content")


if __name__ == "__main__":
    unittest.main()
