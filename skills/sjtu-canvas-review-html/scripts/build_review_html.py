#!/usr/bin/env python3
"""Validate lecture evidence and compile standalone review pages."""

import argparse
import base64
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

CARD_LABELS = {
    "teacher_callouts": "课堂强调",
    "knowledge_points": "核心重点",
    "worked_examples": "关键例题",
    "pitfalls": "易错项",
    "quiz": "自测题",
}
TEACHER_LABELS = {
    "recommended_method": "主推解法",
    "hidden_condition": "隐含条件/推导关键",
    "exam_relief": "明确减负·不用背",
    "qa_pitfall": "答疑与现场纠错",
}
PRIORITY_LABELS = {
    "must_know": "必考核心",
    "high_freq": "高频方法",
    "familiar": "了解即可",
}
SECTIONS = (
    ("overview", "考情总览与知识主线"),
    ("teacher", "老师课堂强调与考情分流"),
    ("core", "核心重点与推导骨架"),
    ("examples", "关键例题分步精讲"),
    ("pitfalls", "高频易错对照清单"),
    ("quiz", "考前交互自测"),
)


def text_fields(names):
    return dict.fromkeys(names.split(), str)


SCHEMA = {
    "meta": text_fields(
        "course_name course_code teacher lecture_title date slide_source video_source one_line_takeaway"
    ),
    "overview": {
        "exam_focus_summary": str,
        "roadmap_steps": [text_fields("label detail")],
    },
    "teacher_callouts": [text_fields("id category title detail quote_or_context source")],
    "knowledge_points": [{
        **text_fields("id title priority source intuition definition_or_formula takeaway"),
        "derivation_notes": [str],
        "flow_steps": [text_fields("step text")],
    }],
    "worked_examples": [{
        **text_fields("id title difficulty source problem strategy"),
        "steps": [text_fields("title content why")],
        "comparison": {
            "summary": str,
            "rows": [text_fields("method pros cons when_to_use")],
        },
        "pitfalls": [str],
    }],
    "pitfalls": [text_fields("id title wrong right source")],
    "quiz": [text_fields("id type question source")],
}
QUIZ_SCHEMAS = {
    "choice": {"options": [str], "answer_index": int, "explanation": str},
    "free_response": text_fields("hint answer"),
}
OPTIONAL_FIELDS = {"flow_steps", "comparison"}
DOLLARS = re.compile(r"\\.|(\$\$?)", re.DOTALL)
MATH_PAIRS = {"$$": "$$", "$": "$", r"\[": r"\]", r"\(": r"\)"}
MATH_MARKERS = re.compile(r"`[^`\n]+`|\\.|\$\$?", re.DOTALL)
MATH_CONTROL = re.compile(r"\t|\n(?:abla|eqq?|otin|exists|leq|geq|subseteq|supseteq)(?![A-Za-z])")
LATEX_CONTROL = re.compile(
    r"\x08|\x0c|\t(?:imes|heta|au|ext|an|frac|ilde|o\b)|\r(?:ight|ho|angle|ceil|floor|ef|ule|m\b)"
)


def validate_shape(value, schema, path, errors):
    if isinstance(schema, dict):
        if not isinstance(value, dict):
            errors.append(f"{path}: expected an object")
            return
        for key, field_schema in schema.items():
            field_path = f"{path}.{key}"
            if key in value:
                validate_shape(value[key], field_schema, field_path, errors)
            elif key not in OPTIONAL_FIELDS:
                errors.append(f"{field_path}: required field is missing")
    elif isinstance(schema, list):
        if not isinstance(value, list):
            errors.append(f"{path}: expected an array")
            return
        for index, item in enumerate(value):
            validate_shape(item, schema[0], f"{path}[{index}]", errors)
    elif schema is str and (not isinstance(value, str) or not value.strip()):
        errors.append(f"{path}: expected a non-empty string")
    elif schema is int and type(value) is not int:
        errors.append(f"{path}: expected an integer")


def math_spans(value):
    """Recognize the same four delimiter pairs as the page, skipping escapes and code."""
    spans = []
    opening = None
    for match in MATH_MARKERS.finditer(value):
        token = match[0]
        if token not in MATH_PAIRS and token not in MATH_PAIRS.values():
            continue
        if opening is None:
            if token not in MATH_PAIRS:
                return [], f"unbalanced math delimiters, unexpected {token}"
            opening = match
        elif token == MATH_PAIRS[opening[0]]:
            spans.append((opening.start(), match.end()))
            opening = None
        else:
            return [], f"unbalanced math delimiters, expected {MATH_PAIRS[opening[0]]} before {token}"
    if opening is not None:
        return [], f"unbalanced math delimiters, missing {MATH_PAIRS[opening[0]]}"
    return spans, None


SURROGATE = re.compile(r"[\ud800-\udfff]")


def validate_math(value, path, errors):
    if isinstance(value, str):
        if SURROGATE.search(value):
            errors.append(f"{path}: unpaired Unicode surrogate")
            return
        spans, problem = math_spans(value)
        if problem:
            errors.append(f"{path}: {problem}")
        if LATEX_CONTROL.search(value) or any(MATH_CONTROL.search(value[start:end]) for start, end in spans):
            errors.append(
                rf"{path}: control character suggests a LaTeX command was decoded as a JSON escape. "
                r"Escape LaTeX backslashes in JSON, for example \\frac, \\beta, \\theta, and \\nabla."
            )
    elif isinstance(value, dict):
        for key, item in value.items():
            if SURROGATE.search(key):
                errors.append(f"{path}: unpaired Unicode surrogate in a field name")
                continue
            suffix = f".{key}" if key.isidentifier() else f"[{json.dumps(key, ensure_ascii=False)}]"
            validate_math(item, path + suffix, errors)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            validate_math(item, f"{path}[{index}]", errors)


def validate_review_data(data: dict) -> list[str]:
    errors = []
    validate_shape(data, SCHEMA, "$", errors)
    validate_math(data, "$", errors)
    if not isinstance(data, dict):
        return errors

    enums = {
        "teacher_callouts": ("category", TEACHER_LABELS),
        "knowledge_points": ("priority", PRIORITY_LABELS),
        "quiz": ("type", QUIZ_SCHEMAS),
    }
    for group in CARD_LABELS:
        items = data.get(group)
        if not isinstance(items, list):
            continue
        if group != "pitfalls" and not items:
            errors.append(f"$.{group}: expected at least one item")
        seen = set()
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            path = f"$.{group}[{index}]"
            item_id = item.get("id")
            if isinstance(item_id, str):
                if item_id in seen:
                    errors.append(f"{path}.id: duplicate ID {item_id!r}")
                seen.add(item_id)
            if group == "worked_examples" and item.get("steps") == []:
                errors.append(f"{path}.steps: expected at least one step")
            if group not in enums:
                continue
            field, choices = enums[group]
            selected = item.get(field)
            if not isinstance(selected, str) or selected not in choices:
                errors.append(f"{path}.{field}: expected one of {', '.join(choices)}")
            elif group == "quiz":
                validate_shape(item, QUIZ_SCHEMAS[selected], path, errors)
                if selected == "choice":
                    options = item.get("options")
                    answer = item.get("answer_index")
                    if isinstance(options, list):
                        if len(options) < 2:
                            errors.append(f"{path}.options: expected at least two choices")
                        if type(answer) is int and not 0 <= answer < len(options):
                            errors.append(f"{path}.answer_index: out of range for options")
    return errors


INLINE_MARKUP = re.compile(r"(?P<bold>\*\*(?P<strong>.+?)\*\*)|(?P<code>\x60(?P<literal>[^\x60\n]+)\x60)")


def format_rich_text(text: str) -> str:
    escaped = html.escape(text, quote=False)
    spans, _ = math_spans(escaped)

    def format_prose(prose):
        def markup(match):
            if match["bold"]:
                return f'<strong>{match["strong"]}</strong>'
            return f'<code>{match["literal"]}</code>'

        prose = DOLLARS.sub(
            lambda match: '<span class="literal-dollar">&#36;</span>'
            if match[0] == r"\$" else match[0],
            prose,
        )
        return INLINE_MARKUP.sub(markup, prose).replace("\n", "<br>")

    parts = []
    cursor = 0
    for start, end in spans:
        parts.extend((format_prose(escaped[cursor:start]), escaped[start:end]))
        cursor = end
    parts.append(format_prose(escaped[cursor:]))
    return "".join(parts)


PAGE_STYLES = """
:root {
  color-scheme: light;
  --bg: #F2F0EB;
  --paper: #FEFCF8;
  --navy: #173246;
  --navy-deep: #0F2230;
  --ink: #1F2937;
  --muted: #5C6B77;
  --line: #E2DDD3;
  --teal: #176D72;
  --copper: #B84A2A;
  --amber: #B87822;
  --purple: #5B4B8A;
  --crimson: #A03E3E;
  --toolbar-height: 64px;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 1rem/1.7 system-ui, "PingFang SC", "Microsoft YaHei", sans-serif;
  overflow-wrap: anywhere;
}
h1, h2, h3, h4, p { margin: 0; }
h1, h2, h3 { line-height: 1.35; }
h1, h2 { font-family: "Songti SC", "Noto Serif CJK SC", SimSun, Georgia, serif; }
a { color: var(--teal); }
button, input { font: inherit; }
button {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: .4rem .7rem;
  background: var(--paper);
  color: var(--navy);
  cursor: pointer;
}
button:hover { border-color: var(--teal); }
:focus-visible { outline: 2px solid var(--teal); outline-offset: 3px; }
.hero {
  position: relative;
  padding: clamp(2rem, 7vw, 5rem) max(1rem, calc((100% - 1200px) / 2));
  background: linear-gradient(125deg, #173246, #0F2230);
  color: var(--paper);
}
.hero::after {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  height: 4px;
  background: linear-gradient(90deg, #B84A2A, #B87822, #176D72);
  content: "";
}
.hero h1 { max-width: 28ch; font-size: clamp(2rem, 5vw, 3.5rem); }
.eyebrow { margin-bottom: .6rem; color: #D9E5E7; font-size: .9rem; }
.hero blockquote { color: var(--paper); border-color: #CB9A65; }
.hero .badge { color: #E7F0F1; background: #FFFFFF18; border-color: #FFFFFF40; }
.hero-meta, .stats, .card-meta { display: flex; flex-wrap: wrap; gap: .4rem .65rem; align-items: center; }
.stats { margin-top: .75rem; }
.badge {
  display: inline-block;
  border: 1px solid var(--line);
  border-radius: 1rem;
  padding: .08rem .6rem;
  background: #F2F0EB;
  color: var(--muted);
  font-size: .83rem;
}
.mastery { display: flex; flex-wrap: wrap; gap: .4rem 1rem; align-items: center; margin-top: 1.25rem; }
progress { inline-size: min(100%, 14rem); block-size: .8rem; accent-color: #8DD3C9; }
.toolbar {
  position: sticky;
  z-index: 3;
  top: 0;
  display: flex;
  flex-wrap: wrap;
  gap: .4rem .65rem;
  align-items: center;
  padding: .65rem max(1rem, calc((100% - 1200px) / 2));
  border-bottom: 1px solid var(--line);
  background: var(--bg);
}
.print-tools { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; }
.print-tools label { font-size: .86rem; white-space: nowrap; cursor: pointer; }
.print-tools input { vertical-align: middle; accent-color: var(--teal); }
.modes { display: flex; flex-wrap: wrap; gap: .3rem; }
.toolbar [aria-pressed="true"] { background: var(--navy); border-color: var(--navy); color: var(--paper); }
#search-input {
  flex: 1 1 10rem;
  min-width: 0;
  max-width: 21rem;
  padding: .4rem .6rem;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--paper);
}
#toc-toggle { display: none; }
.layout {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 1rem;
  align-items: start;
  max-width: 1240px;
  margin: 0 auto;
  padding: 1.25rem 1rem 3.5rem;
}
.sidebar {
  position: sticky;
  top: calc(var(--toolbar-height) + 1rem);
  width: 240px;
  max-height: calc(100vh - var(--toolbar-height) - 2rem);
  overflow: auto;
  scrollbar-width: none;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: .75rem;
  background: var(--paper);
}
.sidebar a {
  display: block;
  padding: .35rem .55rem;
  border-inline-start: 3px solid transparent;
  color: var(--muted);
  font-size: .92rem;
  text-decoration: none;
}
.sidebar a:hover, .sidebar a[aria-current] {
  border-color: var(--teal);
  background: #E8F1EE;
  color: var(--navy);
}
.paper {
  max-width: 960px;
  min-width: 0;
  padding: clamp(1rem, 4vw, 2.8rem);
  border-radius: 12px;
  background: var(--paper);
  box-shadow: 0 8px 28px #17283912;
}
section { scroll-margin-top: calc(var(--toolbar-height) + .75rem); }
section + section { margin-top: 2.25rem; }
h2 { margin-bottom: 1rem; padding-bottom: .6rem; border-bottom: 1px solid var(--line); color: var(--navy); }
h3 { margin-bottom: .55rem; color: var(--navy); font-size: 1.15rem; }
.review-card {
  margin-top: .9rem;
  padding: clamp(.8rem, 2.5vw, 1.3rem);
  border: 1px solid var(--line);
  border-radius: 9px;
}
.review-card[data-category="recommended_method"], .review-card[data-priority="must_know"] { border-inline-start: 4px solid var(--copper); }
.review-card[data-category="hidden_condition"], .review-card[data-priority="high_freq"] { border-inline-start: 4px solid var(--teal); }
.review-card[data-category="exam_relief"] { border-inline-start: 4px solid var(--muted); }
.review-card[data-category="qa_pitfall"] { border-inline-start: 4px solid var(--crimson); }
[data-category="recommended_method"] .kind, [data-priority="must_know"] .kind { color: #943818; background: #FCF0E8; }
[data-category="hidden_condition"] .kind, [data-priority="high_freq"] .kind { color: var(--teal); background: #E9F3EF; }
[data-category="exam_relief"] .kind { color: #445E54; background: #EEF1EB; }
[data-category="qa_pitfall"] .kind { color: var(--crimson); background: #F9EDEC; }
.difficulty { color: var(--purple); background: #F3EFF9; }
.card-meta { margin-bottom: .65rem; }
.mastery-check { margin-inline-start: auto; white-space: nowrap; color: var(--teal); font-size: .86rem; }
.mastery-check input { accent-color: var(--teal); }
blockquote {
  margin: .8rem 0 1rem;
  padding: .35rem .8rem;
  border-inline-start: 3px solid var(--line);
  color: var(--muted);
}
.flow {
  display: flex;
  flex-wrap: wrap;
  gap: .55rem;
  align-items: stretch;
  margin: .75rem 0 0;
  padding: 0;
  list-style: none;
}
.flow li { display: flex; gap: .55rem; align-items: center; max-width: 100%; }
.flow-node { padding: .45rem .65rem; border-radius: 7px; background: #E8F1EE; }
.flow-node strong { display: block; color: var(--teal); }
.flow-arrow { color: var(--teal); }
.box-grid, .contrast { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .65rem; }
.box { padding: .65rem .8rem; border-radius: 7px; background: #F5F2EB; }
.box h4 { margin-bottom: .25rem; color: var(--navy); }
.intuition { background: #EAF4F0; }
.theorem { background: #EDF1F5; }
.derivation { grid-column: 1 / -1; }
.box ul, .example-pitfalls ul { margin: .35rem 0 0; padding-inline-start: 1.3rem; }
.takeaway, .strategy { margin-top: .7rem; padding: .55rem .75rem; border-inline-start: 3px solid var(--teal); }
.strategy { border-color: var(--amber); background: #FBF3E4; }
.step-toggle { margin-block: .8rem .35rem; }
.step-item { margin-top: .4rem; border: 1px solid var(--line); border-radius: 7px; }
.step-item summary { padding: .5rem .7rem; color: var(--navy); font-weight: 650; cursor: pointer; }
.step-body { padding: 0 .7rem .7rem; }
.step-why { margin-top: .45rem; padding: .45rem .65rem; border-radius: 5px; background: #EAF4F0; }
.table-scroll { margin-top: .85rem; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
caption { margin-bottom: .35rem; text-align: left; font-weight: 650; }
th, td { padding: .4rem .55rem; border: 1px solid var(--line); text-align: left; vertical-align: top; }
th { background: #F2F0EB; }
.example-pitfalls { margin-top: .85rem; }
.wrong { background: #FAEEEB; }
.right { background: #EBF4EF; }
.quiz-options { display: grid; gap: .5rem; margin-top: .7rem; }
.quiz-options button { width: 100%; text-align: left; }
.print-option, .answer-space, #print-answer-key { display: none; }
.quiz-options .correct { background: #EAF4F0; border-color: var(--teal); }
.quiz-options .incorrect { background: #FAEEEB; border-color: var(--crimson); }
.quiz-feedback, .quiz-reveal { margin-top: .55rem; }
.quiz-actions { margin-top: .7rem; }
.katex-display { max-width: 100%; overflow-x: auto; overflow-y: hidden; padding: .14rem 0; }
.notice { max-width: 1200px; margin: .75rem auto; padding: .65rem 1rem; background: #F9EBD4; color: var(--navy); }
.notice.source-mode { background: #EAF4F0; }
#hl-toolbar {
  position: fixed;
  z-index: 4;
  display: flex;
  gap: .25rem;
  padding: .35rem;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--paper);
  box-shadow: 0 4px 16px #17283922;
}
.user-hl { color: inherit; cursor: pointer; border-radius: 2px; padding: 0; }
[data-color="yellow"] { background: #F9E6A2; }
[data-color="teal"] { background: #BFEBDF; }
[data-color="coral"] { background: #F8CFC0; }
.index-paper { margin: 1.25rem auto 3rem; width: calc(100% - 2rem); }
.index-card a { text-underline-offset: .18em; }
.index-card p { margin: .5rem 0; }
@media (max-width: 860px) {
  #toc-toggle { display: inline-block; }
  .layout { grid-template-columns: minmax(0, 1fr); }
  .sidebar {
    display: none;
    z-index: 2;
    width: 100%;
    top: calc(var(--toolbar-height) + .25rem);
    max-height: 45vh;
  }
  .sidebar.is-open { display: block; }
}
@media (max-width: 540px) {
  .toolbar { gap: .35rem; }
  .toolbar button { font-size: .86rem; padding: .25rem .45rem; }
  .box-grid, .contrast { grid-template-columns: 1fr; }
  .mastery-check { margin-inline-start: 0; }
}
@media print {
  body, .hero, .paper { background: #fff; color: #000; box-shadow: none; }
  .hero { padding: .5rem 0 1rem; }
  .hero .badge, .hero blockquote, .eyebrow { color: #000; }
  .toolbar, .sidebar, #toc-toggle, #hl-toolbar, button, .mastery-check, .mastery { display: none !important; }
  #search-empty, #quiz-score, .quiz-feedback, .quiz-actions, .quiz-reveal { display: none !important; }
  h2, h3, h4, #print-answer-key > p { break-after: avoid; }
  .layout { display: block; padding: 0; }
  .paper { padding: 0; }
  .box, .review-card, .step-item { break-inside: avoid; }
  .step-item::details-content { display: block; content-visibility: visible; }
  section[hidden], .review-card[hidden] { display: block !important; }
  .print-option { display: inline; }
  .answer-space { display: grid; gap: 1.6rem; padding: 1.6rem 0; border-bottom: 1px solid var(--line); }
  .answer-space::before, .answer-space::after { content: ""; border-bottom: 1px solid var(--line); }
  #print-answer-key:not([hidden]) { display: block; break-before: page; }
  #print-answer-key article + article { margin-top: 1rem; }
  #print-answer-key article p + p { margin-top: .4rem; }
  .katex-display { overflow: visible; }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
}
"""

KATEX_BASE = "https://cdn.jsdelivr.net/npm/katex@0.16.9/dist"
KATEX_ASSETS = f"""
<link rel="stylesheet" href="{KATEX_BASE}/katex.min.css">
<script defer src="{KATEX_BASE}/katex.min.js"></script>
<script defer src="{KATEX_BASE}/contrib/auto-render.min.js"></script>
"""
MATH_SCRIPT = r"""
function renderReviewMath() {
  if (typeof window.renderMathInElement !== "function" || !window.katex) {
    document.querySelector("#math-fallback").hidden = false;
    return;
  }
  window.renderMathInElement(document.body, {
    delimiters: [
      {left: "$$", right: "$$", display: true},
      {left: "$", right: "$", display: false},
      {left: "\\[", right: "\\]", display: true},
      {left: "\\(", right: "\\)", display: false}
    ],
    ignoredTags: ["script", "noscript", "style", "textarea", "pre", "code", "option"],
    ignoredClasses: ["literal-dollar"],
    throwOnError: false
  });
}
"""

LESSON_SCRIPT = r"""
function readStorage(key, defaultValue) {
  try {
    return JSON.parse(window.localStorage.getItem(key)) ?? defaultValue;
  } catch {
    return defaultValue;
  }
}

function writeStorage(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // The page still works when persistent storage is unavailable.
  }
}

function setupMastery(main) {
  const key = "sjtu_review_mastery_" + location.pathname;
  const saved = readStorage(key, []);
  const mastered = new Set(Array.isArray(saved) ? saved : []);
  const checks = [...main.querySelectorAll("[data-mastery]")];
  const counter = document.querySelector("#mastery-count");
  const progress = document.querySelector("#mastery-progress");

  function updateProgress() {
    const count = checks.filter(check => check.checked).length;
    counter.textContent = "已掌握 " + count + " / " + checks.length + " 项";
    progress.max = checks.length;
    progress.value = count;
  }

  checks.forEach(check => {
    check.checked = mastered.has(check.dataset.mastery);
    check.addEventListener("change", () => {
      writeStorage(key, checks.filter(item => item.checked).map(item => item.dataset.mastery));
      updateProgress();
    });
  });
  updateProgress();
}

function setupNavigation(main) {
  const toolbar = document.querySelector(".toolbar");
  const sidebar = document.querySelector(".sidebar");
  const tocToggle = document.querySelector("#toc-toggle");
  const search = document.querySelector("#search-input");
  const empty = document.querySelector("#search-empty");
  const toggleAll = document.querySelector("#toggle-all-steps");
  const modeButtons = [...document.querySelectorAll("[data-mode]")];
  const sections = [...main.querySelectorAll("section")];
  const links = [...sidebar.querySelectorAll("a")];
  const examples = [...main.querySelectorAll(".worked-example")];
  const allSteps = [...main.querySelectorAll(".step-item")];
  const modes = {
    all: sections.map(section => section.id),
    core: ["sec-overview", "sec-core"],
    teacher: ["sec-teacher", "sec-pitfalls"],
    practice: ["sec-examples", "sec-quiz"],
    quiz: ["sec-pitfalls", "sec-quiz"]
  };
  const cards = sections.map(section => [...section.querySelectorAll(".review-card")]);
  const searchText = cards.map(group => group.map(card => card.textContent.toLowerCase()));
  let mode = "all";

  function updateToggles() {
    toggleAll.textContent = allSteps.some(step => step.open) ? "折叠全部例题步骤" : "展开全部例题步骤";
    examples.forEach(example => {
      const steps = [...example.querySelectorAll(".step-item")];
      const toggle = example.querySelector(".step-toggle");
      toggle.textContent = steps.some(step => step.open) ? "遮住步骤自己做" : "展开全部步骤";
    });
  }

  function toggleSteps(steps) {
    const expand = !steps.some(step => step.open);
    steps.forEach(step => { step.open = expand; });
    updateToggles();
  }

  function updateActiveSection() {
    const threshold = toolbar.getBoundingClientRect().bottom + 28;
    const visible = sections.filter(section => !section.hidden);
    let active = visible[0];
    visible.forEach(section => {
      if (section.getBoundingClientRect().top <= threshold) active = section;
    });
    links.forEach(link => {
      if (active && link.hash === "#" + active.id) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    });
  }

  function filter() {
    const query = search.value.trim().toLowerCase();
    sections.forEach((section, index) => {
      cards[index].forEach((card, cardIndex) => {
        card.hidden = !searchText[index][cardIndex].includes(query);
      });
      section.hidden = !modes[mode].includes(section.id)
        || Boolean(query && !cards[index].some(card => !card.hidden));
      links[index].hidden = section.hidden;
    });
    empty.hidden = sections.some(section => !section.hidden);
    updateActiveSection();
  }

  function setTocOpen(open) {
    sidebar.classList.toggle("is-open", open);
    tocToggle.setAttribute("aria-expanded", String(open));
  }

  function sizeToolbar() {
    document.documentElement.style.setProperty("--toolbar-height", toolbar.offsetHeight + "px");
    updateActiveSection();
  }

  sizeToolbar();
  if ("ResizeObserver" in window) new ResizeObserver(sizeToolbar).observe(toolbar);
  window.addEventListener("resize", sizeToolbar);
  window.addEventListener("scroll", updateActiveSection, {passive: true});
  tocToggle.addEventListener("click", () => setTocOpen(!sidebar.classList.contains("is-open")));
  sidebar.addEventListener("click", event => {
    if (event.target.closest("a")) setTocOpen(false);
  });

  modeButtons.forEach(button => {
    button.addEventListener("click", () => {
      mode = button.dataset.mode;
      modeButtons.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      if (mode === "practice") allSteps.forEach(step => { step.open = false; });
      filter();
      updateToggles();
      if (mode === "quiz") {
        const first = sections.find(section => !section.hidden) || empty;
        first.scrollIntoView({block: "start"});
      }
    });
  });
  search.addEventListener("input", filter);
  toggleAll.addEventListener("click", () => toggleSteps(allSteps));
  examples.forEach(example => {
    example.querySelector(".step-toggle").addEventListener("click", () => {
      toggleSteps([...example.querySelectorAll(".step-item")]);
    });
  });
  allSteps.forEach(step => step.addEventListener("toggle", updateToggles));
  document.querySelector("#print-review").addEventListener("click", () => window.print());
  const includeAnswers = document.querySelector("#print-with-answers");
  const answerKey = document.querySelector("#print-answer-key");
  const syncAnswers = () => { answerKey.hidden = !includeAnswers.checked; };
  includeAnswers.addEventListener("change", syncAnswers);
  let printState = null;
  window.addEventListener("beforeprint", () => {
    syncAnswers();
    if (printState) return;
    printState = allSteps.map(step => step.open);
    allSteps.forEach(step => { step.open = true; });
  });
  window.addEventListener("afterprint", () => {
    if (!printState) return;
    allSteps.forEach((step, index) => { step.open = printState[index]; });
    printState = null;
  });
  filter();
  updateToggles();
}

function setupQuiz(main) {
  const choices = [...main.querySelectorAll("[data-answer-index]")];
  const score = document.querySelector("#quiz-score");
  const answers = new Map();

  function showScore() {
    const correct = [...answers.values()].filter(Boolean).length;
    score.textContent = "单选答对 " + correct + " / " + choices.length + " · 已答 " + answers.size;
  }

  choices.forEach(card => {
    const buttons = [...card.querySelectorAll(".quiz-options button")];
    const feedback = card.querySelector(".quiz-feedback");
    const correctIndex = Number(card.dataset.answerIndex);
    buttons.forEach((button, index) => {
      button.addEventListener("click", () => {
        const correct = index === correctIndex;
        answers.set(card, correct);
        buttons.forEach((option, optionIndex) => {
          const selected = optionIndex === index;
          option.setAttribute("aria-pressed", String(selected));
          option.classList.toggle("correct", optionIndex === correctIndex);
          option.classList.toggle("incorrect", selected && !correct);
        });
        feedback.querySelector("strong").textContent = correct ? "回答正确" : "回答有误";
        feedback.hidden = false;
        showScore();
      });
    });
  });

  main.querySelectorAll("[data-reveal]").forEach(button => {
    const target = document.getElementById(button.getAttribute("aria-controls"));
    button.addEventListener("click", () => {
      target.hidden = !target.hidden;
      button.setAttribute("aria-expanded", String(!target.hidden));
      button.textContent = (target.hidden ? "查看" : "收起") + button.dataset.reveal;
    });
  });
  showScore();
}

function setupHighlighter(main) {
  const toolbar = document.querySelector("#hl-toolbar");
  const key = "sjtu_review_hl_" + location.pathname;
  const ignored = ".katex, .katex-display, button, summary, input, [data-no-highlight]";
  const saved = readStorage(key, []);
  const colors = new Set(["yellow", "teal", "coral"]);
  let records = Array.isArray(saved) ? saved.filter(record =>
    record && typeof record.quote === "string" && record.quote.trim()
    && Number.isInteger(record.occurrence) && record.occurrence >= 0 && colors.has(record.color)
  ) : [];
  let pending = null;

  // Use one stable text stream for both selection and restoration. Marks do
  // not change the stream, and KaTeX's generated markup is outside it.
  function textMap() {
    const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT, {
      acceptNode: node => node.parentElement.closest(ignored)
        ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
    });
    const nodes = [];
    let text = "";
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const start = text.length;
      text += node.data;
      nodes.push({node, start, end: text.length});
    }
    return {nodes, text};
  }

  function locate(text, quote, occurrence) {
    let start = -1;
    for (let index = 0; index <= occurrence; index += 1) {
      start = text.indexOf(quote, start + 1);
      if (start === -1) break;
    }
    return start;
  }

  function wrap(nodes, start, end, id, color) {
    nodes.forEach(entry => {
      if (entry.end <= start || entry.start >= end) return;
      const from = Math.max(0, start - entry.start);
      const to = Math.min(entry.end, end) - entry.start;
      if (from >= to) return;
      const range = document.createRange();
      range.setStart(entry.node, from);
      range.setEnd(entry.node, to);
      const mark = document.createElement("mark");
      mark.className = "user-hl";
      mark.dataset.color = color;
      mark.dataset.record = id;
      mark.title = "点击移除标注";
      range.surroundContents(mark);
    });
  }

  function renderMarks() {
    main.querySelectorAll(".user-hl").forEach(mark => mark.replaceWith(...mark.childNodes));
    main.normalize();
    records.forEach((record, index) => {
      const map = textMap();
      const start = locate(map.text, record.quote, record.occurrence);
      if (start >= 0) wrap(map.nodes, start, start + record.quote.length, index, record.color);
    });
  }

  function save() {
    writeStorage(key, records);
    renderMarks();
  }

  function hideToolbar() {
    pending = null;
    toolbar.hidden = true;
  }

  function updateSelection() {
    const selection = window.getSelection();
    if (toolbar.contains(document.activeElement)) return;
    if (!selection || selection.isCollapsed || selection.rangeCount !== 1) {
      hideToolbar();
      return;
    }
    const range = selection.getRangeAt(0);
    if (!main.contains(range.startContainer) || !main.contains(range.endContainer)) {
      hideToolbar();
      return;
    }

    const map = textMap();
    let start;
    let end;
    map.nodes.forEach(entry => {
      if (!range.intersectsNode(entry.node)) return;
      const from = range.startContainer === entry.node ? range.startOffset : 0;
      const to = range.endContainer === entry.node ? range.endOffset : entry.node.length;
      if (to <= from) return;
      start ??= entry.start + from;
      end = entry.start + to;
    });
    if (start === undefined) {
      hideToolbar();
      return;
    }
    const selected = map.text.slice(start, end);
    const quote = selected.trim();
    if (!quote) {
      hideToolbar();
      return;
    }
    start += selected.length - selected.trimStart().length;
    end = start + quote.length;
    let occurrence = 0;
    for (let position = map.text.indexOf(quote); position < start; position = map.text.indexOf(quote, position + 1)) {
      occurrence += 1;
    }
    pending = {quote, occurrence, start, end};
    const rect = range.getBoundingClientRect();
    toolbar.hidden = false;
    toolbar.style.left = Math.max(4, Math.min(rect.left, innerWidth - toolbar.offsetWidth - 4)) + "px";
    const above = rect.top - toolbar.offsetHeight - 7;
    toolbar.style.top = Math.max(4, Math.min(
      above >= 4 ? above : rect.bottom + 7, innerHeight - toolbar.offsetHeight - 4
    )) + "px";
  }

  toolbar.addEventListener("pointerdown", event => event.preventDefault());
  toolbar.querySelectorAll("button[data-color]").forEach(button => {
    button.addEventListener("click", () => {
      if (!pending) return;
      const {quote, occurrence, start, end} = pending;
      const {text} = textMap();
      records = records.filter(record => {
        const position = locate(text, record.quote, record.occurrence);
        return position < 0 || position + record.quote.length <= start || position >= end;
      });
      records.push({quote, occurrence, color: button.dataset.color});
      window.getSelection().removeAllRanges();
      hideToolbar();
      save();
    });
  });
  document.querySelector("#hl-clear").addEventListener("click", () => {
    records = [];
    window.getSelection()?.removeAllRanges();
    hideToolbar();
    save();
  });
  main.addEventListener("click", event => {
    const mark = event.target.closest(".user-hl");
    if (!mark || !window.getSelection()?.isCollapsed) return;
    records.splice(Number(mark.dataset.record), 1);
    save();
  });
  document.addEventListener("selectionchange", updateSelection);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") hideToolbar();
  });
  window.addEventListener("resize", hideToolbar);
  renderMarks();
}

document.addEventListener("DOMContentLoaded", () => {
  const main = document.querySelector("main");
  setupNavigation(main);
  renderReviewMath();
  setupMastery(main);
  setupQuiz(main);
  setupHighlighter(main);
});
"""

INDEX_SCRIPT = 'document.addEventListener("DOMContentLoaded", renderReviewMath);'


# Only read the known minified distribution files. This is executable code,
# so callers must supply a trusted KaTeX package, never a course attachment.
FONT_SOURCE = re.compile(r"\bsrc\s*:\s*([^;}]+)", re.IGNORECASE)
WOFF2_URL = re.compile(r"""url\(\s*["']?(?:\./)?fonts/(KaTeX_[A-Za-z0-9_-]+\.woff2)["']?\s*\)""")


def local_katex_assets(directory):
    """Return a self-contained KaTeX header shared by every page in one build."""
    if not directory.is_dir():
        raise ReviewError([f"KaTeX directory does not exist: {directory}"])
    # npm ships LICENSE at the package root, next to dist.
    root = directory.parent if directory.name == "dist" and not (directory / "LICENSE").is_file() else directory
    dist = Path("dist") if (root / "dist").is_dir() else Path()

    def read(relative):
        asset = root
        for name in relative.parts:
            asset = asset / name
            if asset.is_symlink() or asset.is_junction():
                raise ReviewError([f"KaTeX asset must not be a link: {relative}"])
        if not asset.is_file():
            raise ReviewError([f"Missing KaTeX file: {relative}. Use the complete package with LICENSE."])
        return asset.read_bytes()

    def embed_font(match):
        # Keep one WOFF2 source per face. Relative file URLs do not survive
        # copying a single lesson, and browsers can block local font requests.
        names = WOFF2_URL.findall(match[1])
        if len(names) != 1:
            raise ReviewError(["Expected one local KaTeX WOFF2 file per font face"])
        font = read(dist / "fonts" / names[0])
        if len(font) < 48 or not font.startswith(b"wOF2") or int.from_bytes(font[8:12], "big") != len(font):
            raise ReviewError([f"Invalid KaTeX WOFF2 file: {names[0]}"])
        data = base64.b64encode(font).decode("ascii")
        return f'src:url("data:font/woff2;base64,{data}") format("woff2")'

    def script(relative, marker):
        source = read(dist / relative)
        if marker not in source or b"\x00" in source:
            raise ReviewError([f"Invalid KaTeX script: {relative}"])
        encoded = base64.b64encode(source).decode("ascii")
        return f'<script defer src="data:text/javascript;charset=utf-8;base64,{encoded}"></script>'

    def text(relative):
        try:
            return read(relative).decode("utf-8")
        except UnicodeDecodeError as error:
            raise ReviewError([f"Expected UTF-8 in KaTeX file: {relative}"]) from error

    notice = text(Path("LICENSE")).strip()
    if "KaTeX" not in notice and "Khan Academy" not in notice:
        raise ReviewError(["Unrecognized KaTeX LICENSE. Use the original package notice."])
    css = text(dist / "katex.min.css")
    css, faces = FONT_SOURCE.subn(embed_font, css)
    if (
        not faces or faces != css.count("@font-face") or ".katex" not in css
        or re.search(r'@import|</style|url\s*\((?!"data:font/woff2;base64,)', css, re.IGNORECASE)
    ):
        raise ReviewError(["Unsupported KaTeX stylesheet. Use the unmodified katex.min.css and local fonts."])

    return "\n".join((
        (
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'script-src \'unsafe-inline\' data:; style-src \'unsafe-inline\'; font-src data:; base-uri \'none\'">'
        ),
        f'<template id="katex-license">{html.escape(notice)}</template>',
        f"<style>{css}</style>",
        script("katex.min.js", b"renderToString"),
        script("contrib/auto-render.min.js", b"renderMathInElement"),
    ))


def page(title, body, script, *, no_cdn=False, katex_assets=KATEX_ASSETS):
    kind = "index" if script == INDEX_SCRIPT else "lesson"
    content = f"""<html lang="zh-CN" data-review-html="{kind}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
{"" if no_cdn else katex_assets}
<style>{PAGE_STYLES}</style>
</head>
<body>
{body}
<script>{MATH_SCRIPT}
{script}</script>
</body>
</html>
"""
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return f"<!doctype html>\n<!-- review-html sha256 {digest} -->\n{content}"


FALLBACK = (
    '<p id="math-fallback" class="notice" role="status" hidden>'
    'KaTeX 加载失败，页面保留 LaTeX 源式。</p>'
)
SOURCE_MODE = (
    '<p id="math-fallback" class="notice source-mode" role="status" hidden>'
    '本地阅读模式 · 公式显示源码</p>'
)
CONTROLS = """
<div class="toolbar" role="region" aria-label="复习控制">
  <div class="modes" role="group" aria-label="复习模式">
    <button type="button" data-mode="all" aria-pressed="true">全部</button>
    <button type="button" data-mode="core" aria-pressed="false">核心</button>
    <button type="button" data-mode="teacher" aria-pressed="false">老师强调</button>
    <button type="button" data-mode="practice" aria-pressed="false">例题练习</button>
    <button type="button" data-mode="quiz" aria-pressed="false">考前自测</button>
  </div>
  <input id="search-input" type="search" aria-label="搜索复习内容" placeholder="搜索复习内容">
  <button type="button" id="toggle-all-steps">折叠全部例题步骤</button>
  <div class="print-tools">
    <button type="button" id="print-review">打印 / 导出 PDF</button>
    <label><input id="print-with-answers" type="checkbox" autocomplete="off"
      aria-controls="print-answer-key"> 附自测答案</label>
  </div>
  <button type="button" id="toc-toggle" aria-controls="review-toc" aria-expanded="false">目录</button>
</div>
"""
HIGHLIGHT_CONTROLS = """
<div id="hl-toolbar" role="toolbar" aria-label="文本标注" hidden>
  <button type="button" data-color="yellow" aria-label="用暖黄色标注">暖黄</button>
  <button type="button" data-color="teal" aria-label="用浅青色标注">浅青</button>
  <button type="button" data-color="coral" aria-label="用珊瑚色标注">珊瑚</button>
  <button type="button" id="hl-clear">清除全部标注</button>
</div>
"""


def badge(text, kind=""):
    return f'<span class="badge {kind}">{format_rich_text(text)}</span>'


def item_counts(data):
    return {group: len(data[group]) for group in CARD_LABELS}


def stats_pills(data):
    return "".join(badge(f"{label} {len(data[group])}") for group, label in CARD_LABELS.items())


def flow(items, heading, detail):
    nodes = []
    for index, item in enumerate(items):
        arrow = '<span class="flow-arrow" aria-hidden="true">→</span>' if index else ""
        nodes.append(
            f'<li>{arrow}<div class="flow-node"><strong>{format_rich_text(item[heading])}</strong>'
            f'{format_rich_text(item[detail])}</div></li>'
        )
    return '<ol class="flow">' + "".join(nodes) + "</ol>" if nodes else ""


def box(kind, title, body):
    return f'<div class="box {kind}"><h4>{title}</h4>{body}</div>'


def rich_list(items):
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{format_rich_text(item)}</li>" for item in items) + "</ul>"


def mastery_checkbox(kind, item_id, label):
    key = html.escape(f"{kind}:{item_id}", quote=True)
    return f'<label class="mastery-check"><input type="checkbox" data-mastery="{key}"> {label}</label>'


def render_overview(overview):
    return (
        '<div class="review-card"><p>' + format_rich_text(overview["exam_focus_summary"]) + '</p>'
        + flow(overview["roadmap_steps"], "label", "detail") + '</div>'
    )


def render_teacher(item):
    category = item["category"]
    return f"""
<article class="review-card" data-category="{category}">
  <h3>{format_rich_text(item["title"])}</h3>
  <div class="card-meta">{badge(TEACHER_LABELS[category], "kind")}{badge(item["source"], "citation")}</div>
  <p>{format_rich_text(item["detail"])}</p>
  <blockquote>{format_rich_text(item["quote_or_context"])}</blockquote>
</article>
"""


def render_knowledge(item):
    priority = item["priority"]
    derivation = rich_list(item["derivation_notes"]) + flow(item.get("flow_steps", []), "step", "text")
    return f"""
<article class="review-card" data-priority="{priority}">
  <h3>{format_rich_text(item["title"])}</h3>
  <div class="card-meta">
    {badge(PRIORITY_LABELS[priority], "kind")}{badge(item["source"], "citation")}
    {mastery_checkbox("knowledge", item["id"], "已掌握")}
  </div>
  <div class="box-grid">
    {box("intuition", "直觉与动机", format_rich_text(item["intuition"]))}
    {box("theorem", "核心定义与公式", format_rich_text(item["definition_or_formula"]))}
    {box("derivation", "推导脉络", derivation)}
  </div>
  <p class="takeaway"><strong>一句话结论</strong>　{format_rich_text(item["takeaway"])}</p>
</article>
"""


def render_comparison(comparison):
    columns = {"method": "解法", "pros": "优点", "cons": "代价", "when_to_use": "适用条件"}
    headers = "".join(f'<th scope="col">{label}</th>' for label in columns.values())
    rows = []
    for row in comparison["rows"]:
        cells = [
            f'<th scope="row">{format_rich_text(row["method"])}</th>',
            *(f'<td>{format_rich_text(row[key])}</td>' for key in ("pros", "cons", "when_to_use")),
        ]
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"""
<div class="table-scroll">
  <table>
    <caption>解法对比 · {format_rich_text(comparison["summary"])}</caption>
    <thead><tr>{headers}</tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
"""


def render_example(item):
    steps = []
    for step in item["steps"]:
        steps.append(f"""
<details class="step-item" open>
  <summary>{format_rich_text(step["title"])}</summary>
  <div class="step-body">
    <p>{format_rich_text(step["content"])}</p>
    <div class="step-why"><strong>为什么这样做</strong>　{format_rich_text(step["why"])}</div>
  </div>
</details>
""")
    comparison = render_comparison(item["comparison"]) if "comparison" in item else ""
    pitfalls = (
        f'<div class="example-pitfalls"><h4>本题易错点</h4>{rich_list(item["pitfalls"])}</div>'
        if item["pitfalls"] else ""
    )
    return f"""
<article class="review-card worked-example">
  <h3>{format_rich_text(item["title"])}</h3>
  <div class="card-meta">
    {badge(item["difficulty"], "difficulty")}{badge(item["source"], "citation")}
    {mastery_checkbox("example", item["id"], "已刷通")}
  </div>
  {box("example", "题目", format_rich_text(item["problem"]))}
  <p class="strategy"><strong>破题思路</strong>　{format_rich_text(item["strategy"])}</p>
  <button class="step-toggle" type="button">遮住步骤自己做</button>
  {"".join(steps)}
  {comparison}
  {pitfalls}
</article>
"""


def render_pitfall(item):
    return f"""
<article class="review-card">
  <h3>{format_rich_text(item["title"])}</h3>
  <div class="card-meta">{badge(item["source"], "citation")}</div>
  <div class="contrast">
    {box("wrong", "常见误区", format_rich_text(item["wrong"]))}
    {box("right", "正确做法", format_rich_text(item["right"]))}
  </div>
</article>
"""


def render_quiz(item, index):
    question_id = f"review-question-{index}"
    question = (
        f'<h3 id="{question_id}">{index}. {format_rich_text(item["question"])}</h3>'
        f'<div class="card-meta">{badge(item["source"], "citation")}</div>'
    )
    if item["type"] == "choice":
        options = []
        for number, option in enumerate(item["options"], 1):
            label = format_rich_text(option)
            options.append(
                f'<div><button type="button" aria-pressed="false">{label}</button>'
                f'<span class="print-option" data-no-highlight>（{number}）{label}</span></div>'
            )
        return f"""
<article class="review-card" aria-labelledby="{question_id}" data-answer-index="{item["answer_index"]}">
  {question}
  <div class="quiz-options" role="group" aria-label="单选选项">{"".join(options)}</div>
  <div class="quiz-feedback box" role="status" hidden>
    <strong data-no-highlight></strong>　{format_rich_text(item["explanation"])}
  </div>
</article>
"""

    reveal = []
    for field, label in (("hint", "提示"), ("answer", "标准解析")):
        target = f"{question_id}-{field}"
        reveal.append((
            (f'<button type="button" data-reveal="{label}" aria-controls="{target}" '
             f'aria-expanded="false">查看{label}</button>'),
            (f'<div id="{target}" class="quiz-reveal box" hidden><strong>{label}</strong>　'
             f'{format_rich_text(item[field])}</div>'),
        ))
    return f"""
<article class="review-card" aria-labelledby="{question_id}">
  {question}
  <div class="answer-space" aria-hidden="true"></div>
  <div class="quiz-actions">{" ".join(button for button, _ in reveal)}</div>
  {"".join(content for _, content in reveal)}
</article>
"""


def render_answer_key(quiz, title):
    """Keep the optional printed answers outside the searchable lesson."""
    answers = []
    for number, item in enumerate(quiz, 1):
        if item["type"] == "choice":
            option = item["answer_index"]
            label = f"选项 {option + 1}"
            content = (
                f'<p><strong>{format_rich_text(item["options"][option])}</strong></p>'
                f'<p>{format_rich_text(item["explanation"])}</p>'
            )
        else:
            label = "简答"
            content = f'<p>{format_rich_text(item["answer"])}</p>'
        answers.append(
            f'<article class="review-card"><h3>第 {number} 题 · {label}</h3>{content}</article>'
        )
    return f"""
<aside id="print-answer-key" hidden aria-labelledby="print-answers-title">
  <h2 id="print-answers-title">自测参考答案</h2>
  <p>{format_rich_text(title)}</p>
  {"".join(answers)}
</aside>
"""


def render_lesson_html(data: dict, *, no_cdn=False, katex_assets=KATEX_ASSETS) -> str:
    meta = data["meta"]
    total_mastery = len(data["knowledge_points"]) + len(data["worked_examples"])
    contents = {
        "overview": render_overview(data["overview"]),
        "teacher": "".join(map(render_teacher, data["teacher_callouts"])),
        "core": "".join(map(render_knowledge, data["knowledge_points"])),
        "examples": "".join(map(render_example, data["worked_examples"])),
        "pitfalls": "".join(map(render_pitfall, data["pitfalls"])) or "<p>本讲暂无已记录的易错项。</p>",
        "quiz": '<p id="quiz-score" role="status" data-no-highlight></p>'
        + "".join(render_quiz(item, index) for index, item in enumerate(data["quiz"], 1)),
    }
    navigation = "".join(f'<a href="#sec-{key}">{title}</a>' for key, title in SECTIONS)
    sections = "".join(
        f'<section id="sec-{key}"><h2>{title}</h2>{contents[key]}</section>'
        for key, title in SECTIONS
    )
    body = f"""
<header class="hero">
  <p class="eyebrow">{format_rich_text(meta["course_name"])} · {format_rich_text(meta["course_code"])}
    · {format_rich_text(meta["teacher"])} · {format_rich_text(meta["date"])}</p>
  <h1>{format_rich_text(meta["lecture_title"])}</h1>
  <blockquote>{format_rich_text(meta["one_line_takeaway"])}</blockquote>
  <div class="hero-meta">{badge(meta["slide_source"])}{badge(meta["video_source"])}</div>
  <div class="stats">{stats_pills(data)}</div>
  <div class="mastery">
    <label id="mastery-count" for="mastery-progress" aria-live="polite">已掌握 0 / {total_mastery} 项</label>
    <progress id="mastery-progress" max="{total_mastery}" value="0"></progress>
  </div>
</header>
{CONTROLS}
{SOURCE_MODE if no_cdn else FALLBACK}
<div class="layout">
  <nav id="review-toc" class="sidebar" aria-label="本讲目录">{navigation}</nav>
  <main class="paper">
    <p id="search-empty" role="status" hidden>没有找到匹配的复习内容。</p>
    {sections}
  </main>
</div>
{HIGHLIGHT_CONTROLS}
{render_answer_key(data["quiz"], meta["lecture_title"])}
"""
    return page(meta["lecture_title"], body, LESSON_SCRIPT, no_cdn=no_cdn, katex_assets=katex_assets)


class DocumentStructure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.doctype_count = 0
        self.tags = set()

    def handle_decl(self, decl):
        if decl.lower() == "doctype html":
            self.doctype_count += 1

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)


HTML_TOKEN = re.compile(
    r"<!--.*?-->|<(script|style|title|code|pre)\b[^>]*>.*?</\1\s*>|<[!/?a-z](?:[^<>\"']|\"[^\"]*\"|'[^']*')*>",
    re.IGNORECASE | re.DOTALL,
)
TEXT_OR_TAG = re.compile(r"[<\\$]")


def raw_angle_in_math(document):
    """Scan math in HTML text without treating tag attributes or scripts as text."""
    cursor = 0
    while marker := TEXT_OR_TAG.search(document, cursor):
        start = marker.start()
        cursor = marker.end()
        if marker[0] == "<":
            tag = HTML_TOKEN.match(document, start)
            if tag:
                cursor = tag.end()
        else:
            opening = MATH_MARKERS.match(document, start)
            if not opening:
                continue
            cursor = opening.end()
            end_marker = MATH_PAIRS.get(opening[0])
            if not end_marker:
                continue
            for closing in MATH_MARKERS.finditer(document, cursor):
                if closing[0] == end_marker:
                    if "<" in document[cursor:closing.start()]:
                        return True
                    cursor = closing.end()
                    break
    return False


def validate_html_output(html_str: str) -> list[str]:
    errors = []
    document = DocumentStructure()
    document.feed(html_str)
    document.close()
    if document.doctype_count != 1:
        errors.append("expected exactly one <!doctype html>")
    for tag in ("html", "main"):
        if tag not in document.tags:
            errors.append(f"missing <{tag}> element")
    for required in ("renderMathInElement", "@media print", "prefers-reduced-motion"):
        if required not in html_str:
            errors.append(f"missing {required}")
    if raw_angle_in_math(html_str):
        errors.append("raw '<' in a math span; escape it as &lt;")
    return errors


def load_review(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise ReviewError([f"{path}: expected UTF-8 JSON with an optional UTF-8 BOM"]) from exc
    except json.JSONDecodeError as exc:
        raise ReviewError([f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno} ({exc.msg})"]) from exc
    errors = validate_review_data(data)
    if errors:
        raise ReviewError([f"{path}: {error}" for error in errors])
    return data


class ReviewError(Exception):
    def __init__(self, errors):
        super().__init__("\n".join(errors))
        self.errors = errors


INDEX_MAIN = '<main class="paper index-paper">'


def legacy_page_kind(handle):
    # Releases through 1.1.0 had no checksum. Require multiple layout and script markers.
    for line in handle:
        if line.strip() == INDEX_MAIN.encode():
            return "index" if any(row.startswith(INDEX_SCRIPT.encode()) for row in handle) else None
        if line.strip() == b'<main class="paper">':
            if any(row.startswith(b"function readStorage(key, defaultValue) {") for row in handle) and any(
                row.startswith(b"function setupQuiz(main) {") for row in handle
            ):
                return "lesson"
            return None
    return None


def generated_page_kind(path, *, verify=False):
    with path.open("rb") as handle:
        if handle.readline(64).rstrip(b"\r\n") != b"<!doctype html>":
            return None
        marker = handle.readline(128)
        if marker.rstrip(b"\r\n") == b'<html lang="zh-CN">':
            return legacy_page_kind(handle)
        tag = handle.readline(128)
        match = re.fullmatch(rb'<html lang="zh-CN" data-review-html="(lesson|index)">\r?\n', tag)
        if not match:
            return None
        if verify:
            digest = hashlib.sha256(tag)
            for block in iter(lambda: handle.read(65536), b""):
                digest.update(block)
            if marker != f"<!-- review-html sha256 {digest.hexdigest()} -->\n".encode():
                raise ReviewError([f"{path}: generated page was edited; save the new page elsewhere"])
        return match[1].decode()


def is_course_index(path):
    return generated_page_kind(path) == "index"


def check_output(output, kind):
    if output.suffix.lower() == ".json":
        raise ReviewError([f"{output}: choose an HTML output path instead of a JSON file"])
    if kind == "index" and output.name.lower() == "review.html":
        raise ReviewError([f"{output}: reserved lecture filename; use index.html for the course index"])
    if output.is_symlink() or (
        output.exists() and (not output.is_file() or generated_page_kind(output, verify=True) != kind)
    ):
        raise ReviewError([f"{output}: refusing to overwrite a file other than a generated {kind} page"])


def check_lesson_pair(source, output):
    if not output.is_symlink() and output.exists() and output.samefile(source):
        raise ReviewError(["input and output must be different files"])
    check_output(output, "lesson")
    # The index associates sibling HTML (including custom names) with this data.
    if output.suffix.lower() == ".html":
        sibling = output.with_name("review_data.json")
        if sibling.exists() and not sibling.samefile(source):
            raise ReviewError([f"{output}: this directory belongs to another review_data.json"])


def build_index(
    reviews_dir, course_name, output, *, strict=False, skipped=None, no_cdn=False, katex_assets=KATEX_ASSETS,
):
    if not reviews_dir.is_dir():
        raise ReviewError([f"{reviews_dir}: reviews directory does not exist"])
    check_output(output, "index")
    destination = output.resolve()
    lectures = []
    missing = []
    for source in sorted(reviews_dir.rglob("review_data.json")):
        conventional = source.with_name("review.html")
        if destination in (source.resolve(), conventional.resolve()):
            raise ReviewError([f"{output}: course index conflicts with a lecture file"])
        if conventional.is_file():
            lesson = conventional
        else:
            candidates = [
                path for path in sorted(source.parent.glob("*.html"))
                if path.is_file() and path.name != "index.html" and not is_course_index(path)
            ]
            if not candidates:
                missing.append(source.relative_to(reviews_dir).as_posix())
                continue
            if len(candidates) > 1:
                raise ReviewError([f"{source.parent}: multiple lecture HTML candidates; use review.html"])
            lesson = candidates[0]
        if lesson.resolve() == destination:
            raise ReviewError([f"{output}: course index would overwrite a lecture"])
        lectures.append((load_review(source), lesson))
    if strict and missing:
        raise ReviewError([f"{path}: missing lecture HTML; build review.html first" for path in missing])
    if not lectures:
        raise ReviewError([f"{reviews_dir}: no review_data.json with a sibling lecture HTML file"])
    if skipped is not None:
        skipped.extend(missing)

    lectures.sort(key=lambda entry: (entry[0]["meta"]["date"], entry[0]["meta"]["lecture_title"]))
    cards = []
    for data, lesson in lectures:
        meta = data["meta"]
        url = quote(Path(os.path.relpath(lesson, output.parent)).as_posix(), safe="/")
        cards.append(f"""
<article class="review-card index-card">
  <h3><a href="{html.escape(url, quote=True)}">{format_rich_text(meta["lecture_title"])}</a></h3>
  <time>{format_rich_text(meta["date"])}</time>
  <p>{format_rich_text(meta["one_line_takeaway"])}</p>
  <div class="stats">{stats_pills(data)}</div>
</article>
""")
    body = f"""
<header class="hero">
  <p class="eyebrow">课程复习</p>
  <h1>{format_rich_text(course_name)}</h1>
</header>
{SOURCE_MODE if no_cdn else FALLBACK}
{INDEX_MAIN}
  <h2>讲次 · {len(lectures)}</h2>
  {"".join(cards)}
</main>
"""
    document = page(f"{course_name} · 课程复习", body, INDEX_SCRIPT, no_cdn=no_cdn, katex_assets=katex_assets)
    return document, len(lectures)


def write_document(output, document):
    errors = validate_html_output(document)
    if errors:
        raise ReviewError(errors)

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=output.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(document)
        kind = generated_page_kind(temporary, verify=True)
        if kind is None:
            raise ReviewError(["unrecognized review page"])
        # A page may have been created or edited while rendering.
        check_output(output, kind)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def build_demo(destination, *, katex_assets=None):
    """Prepare both synthetic lessons and their index before creating a fresh directory."""
    if destination.exists() or destination.is_symlink():
        raise ReviewError([f"{destination}: choose a new directory to keep existing work intact"])
    math = {"no_cdn": katex_assets is None, "katex_assets": katex_assets}
    sources = [EXAMPLES / name for name in ("01-weighted-mean.json", "02-median.json")]
    lessons = [(source, load_review(source)) for source in sources]
    course = lessons[0][1]["meta"]["course_name"]
    with tempfile.TemporaryDirectory(prefix="review-demo-") as temporary:
        root = Path(temporary)
        for source, data in lessons:
            lesson = root / source.stem
            write_document(lesson / "review.html", render_lesson_html(data, **math))
            shutil.copyfile(source, lesson / "review_data.json")
        index = root / "index.html"
        document, count = build_index(root, course, index, strict=True, **math)
        write_document(index, document)
        shutil.copytree(root, destination)
    return {"lectures": count, "quiz": sum(len(data["quiz"]) for _, data in lessons)}


def print_status(value, stream):
    # Redirected output can use a legacy Windows code page. JSON escapes preserve
    # exact paths even on streams that would replace or reject their characters.
    encoding = (getattr(stream, "encoding", None) or "utf-8").lower()
    text = json.dumps(value, ensure_ascii=encoding not in {"utf-8", "utf8"})
    if SURROGATE.search(text):  # Filesystem bytes decoded with surrogateescape.
        text = json.dumps(value)
    print(text, file=stream)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="validate JSON and compile a lecture review")
    build.add_argument("--input", required=True, type=Path)
    build.add_argument(
        "--output", required=True, type=Path, help="new HTML path or an unchanged generated lecture",
    )

    validate = commands.add_parser("validate", help="check a review JSON file")
    validate.add_argument("--input", required=True, type=Path)

    index = commands.add_parser("build-index", help="compile a course index of lecture reviews")
    index.add_argument("--reviews-dir", required=True, type=Path)
    index.add_argument("--course-name", required=True)
    index.add_argument("--output", required=True, type=Path)
    index.add_argument(
        "--strict", action="store_true", help="fail if any review_data.json has no lecture HTML",
    )

    demo = commands.add_parser("demo", help="create an offline sample course with two editable lessons")
    demo.add_argument("--output-dir", type=Path, required=True, help="new directory for the sample course")

    for command in (build, index, demo):
        math = command.add_mutually_exclusive_group()
        if command is not demo:
            math.add_argument(
                "--no-cdn", action="store_true", help="omit remote KaTeX assets and display formula source",
            )
        math.add_argument(
            "--katex-dir", type=Path, metavar="DIR",
            help="embed scripts, styles and fonts from a trusted local KaTeX package for offline typesetting",
        )

    args = parser.parse_args(argv)
    try:
        result = {"status": "success"}
        directory = getattr(args, "katex_dir", None)
        assets = local_katex_assets(directory) if directory else None
        if args.command == "demo":
            result["stats"] = build_demo(args.output_dir, katex_assets=assets)
            result["output"] = str(args.output_dir / "index.html")
        elif args.command == "build-index":
            skipped = []
            document, lecture_count = build_index(
                args.reviews_dir, args.course_name, args.output, strict=args.strict, skipped=skipped,
                no_cdn=args.no_cdn, katex_assets=assets or KATEX_ASSETS,
            )
            write_document(args.output, document)
            result["stats"] = {"lectures": lecture_count}
            result["skipped"] = skipped
        else:
            data = load_review(args.input)
            result["stats"] = item_counts(data)
            if args.command == "build":
                check_lesson_pair(args.input, args.output)
                document = render_lesson_html(data, no_cdn=args.no_cdn, katex_assets=assets or KATEX_ASSETS)
                write_document(args.output, document)
            else:
                result["input"] = str(args.input)
        if hasattr(args, "output"):
            result["output"] = str(args.output)
    except (ReviewError, OSError, UnicodeError, ValueError) as error:
        errors = error.errors if isinstance(error, ReviewError) else [str(error)]
        print_status({"status": "error", "errors": errors}, sys.stderr)
        return 1

    print_status(result, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
