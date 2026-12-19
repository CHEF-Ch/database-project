#!/usr/bin/env python3
"""第十四周 DeepSeek 在线 API 两轮查询结果对照生成器（仅标准库）。

读取（路径均相对本脚本所在项目根目录）：
    result/week14/v1/results.json
    result/week14/v2/results.json

生成：
    result/week14/comparison.md
    result/week14/Q03.html
    result/week14/Q04.html
    result/week14/Q08.html
    result/week14/Q11.html
    result/week14/Q12.html

脚本只读输入、只写上述输出，可重复运行（覆盖输出）。
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence

ROOT = Path(__file__).resolve().parent.parent
WEEK_DIR = ROOT / "result" / "week14"
V1_PATH = WEEK_DIR / "v1" / "results.json"
V2_PATH = WEEK_DIR / "v2" / "results.json"
MD_OUT = WEEK_DIR / "comparison.md"
HTML_IDS = ("Q03", "Q04", "Q08", "Q11", "Q12")
EXPECTED_COLUMNS = {
    "Q01": ["商品编号", "品名", "现价"],
    "Q02": ["原料编号", "名称", "可用量", "缺口"],
    "Q03": ["商品编号", "单价"],
    "Q04": ["渠道", "订单数", "实收"],
    "Q05": ["订单号", "行号", "品名", "规格", "杯数"],
    "Q06": ["订单号", "实收"],
    "Q07": ["商品编号", "品名", "规格"],
    "Q08": ["渠道", "平均每单杯数"],
    "Q09": ["名次", "商品编号", "杯数"],
    "Q10": ["日期", "实收", "杯数"],
    "Q11": ["原料编号", "基础用量", "额外份数"],
    "Q12": ["渠道", "订单数", "实收", "总杯数", "珍珠奶茶杯数"],
}


# ---------------------------------------------------------------------------
# 数据读取与规范化
# ---------------------------------------------------------------------------

def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _as_rows(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list) else []


def normalize_item(raw: dict[str, Any]) -> dict[str, Any]:
    error = _as_text(raw.get("error", ""))
    columns = raw.get("columns") if isinstance(raw.get("columns"), list) else []
    return {
        "id": _as_text(raw.get("id", "")).strip(),
        "question": _as_text(raw.get("question", "")),
        "sql": _as_text(raw.get("sql", "")),
        "columns": list(columns),
        "rows": _as_rows(raw.get("rows")),
        "expected": _as_rows(raw.get("expected")),
        "error": error,
        "correct": bool(raw.get("correct", False)),
        "match": bool(raw.get("match", False)),
        "note": _as_text(raw.get("note", "")),
        "executable": error.strip() == "",
    }


def load_results(path: Path, label: str) -> dict[str, dict[str, Any]]:
    if not path.is_file():
        raise SystemExit(f"错误：找不到{label}输入文件：{path}")
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"错误：读取{label}输入文件失败：{path}（{exc}）") from exc

    if not isinstance(data, list):
        raise SystemExit(f"错误：{path} 的顶层应为 JSON 数组。")

    result: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(data, start=1):
        if not isinstance(raw, dict):
            raise SystemExit(f"错误：{path} 第 {idx} 项不是 JSON 对象。")
        item = normalize_item(raw)
        if not item["id"]:
            raise SystemExit(f"错误：{path} 第 {idx} 项缺少非空 id。")
        if item["id"] in result:
            raise SystemExit(f"错误：{path} 中题号 {item['id']} 重复。")
        result[item["id"]] = item
    return result


def id_sort_key(qid: str) -> tuple[tuple[int, Any], ...]:
    parts = re.split(r"(\d+)", qid)
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in parts
        if part != ""
    )


# ---------------------------------------------------------------------------
# 状态与统计
# ---------------------------------------------------------------------------

def is_correct(item: dict[str, Any] | None) -> bool:
    return bool(item and item["executable"] and item["correct"])


def executable(item: dict[str, Any] | None) -> bool:
    return bool(item and item["executable"])


def transition(qid: str, v1: dict[str, Any] | None, v2: dict[str, Any] | None) -> str:
    if v1 is None and v2 is None:
        return "两轮均缺失"
    if v1 is None:
        return "第一轮缺失"
    if v2 is None:
        return "第二轮缺失"
    c1, c2 = is_correct(v1), is_correct(v2)
    if c1 and c2:
        return "两轮均正确"
    if c1 and not c2:
        return "由对变错"
    if not c1 and c2:
        return "纠错"
    return "两轮均错误"


def transition_detail(v1: dict[str, Any] | None, v2: dict[str, Any] | None) -> str:
    def describe(item: dict[str, Any] | None) -> str:
        if item is None:
            return "缺失该轮记录"
        if not item["executable"]:
            return "不可执行"
        if item["match"] and not item["correct"]:
            return "样本相符但同价订单测试失败"
        return "正确" if item["correct"] else "可执行但结果不符"

    return f"第一轮：{describe(v1)}；第二轮：{describe(v2)}"


def compute_stats(
    round_map: dict[str, dict[str, Any]], total_questions: int
) -> dict[str, int]:
    items = list(round_map.values())
    executable_count = sum(1 for it in items if it["executable"])
    correct_count = sum(1 for it in items if is_correct(it))
    executable_wrong = sum(1 for it in items if it["executable"] and not it["correct"])
    non_executable = sum(1 for it in items if not it["executable"])
    return {
        "total": total_questions,
        "records": len(items),
        "executable": executable_count,
        "correct": correct_count,
        "match": sum(it["match"] for it in items),
        "executable_wrong": executable_wrong,
        "non_executable": non_executable,
        "manual_edits": 0,
    }


def percent(count: int, total: int) -> str:
    if total <= 0:
        return "—"
    return f"{count * 100.0 / total:.1f}%"


# ---------------------------------------------------------------------------
# 表格与格式化辅助
# ---------------------------------------------------------------------------

def normalize_table(
    rows: Sequence[Any], columns: Sequence[Any]
) -> tuple[list[str], list[list[Any]]]:
    raw_rows = list(rows)
    col_list = list(columns)

    width = max(
        [len(col_list)]
        + [len(r) if isinstance(r, (list, tuple)) else 1 for r in raw_rows]
        + [1]
    )
    headers: list[str] = []
    for i in range(width):
        if i < len(col_list) and _as_text(col_list[i]).strip() != "":
            headers.append(_as_text(col_list[i]))
        else:
            headers.append(f"列{i + 1}")

    norm_rows: list[list[Any]] = []
    for row in raw_rows:
        if isinstance(row, (list, tuple)):
            values = list(row)
        else:
            values = [row]
        values = values + [""] * (width - len(values))
        norm_rows.append(values[:width])
    return headers, norm_rows


def format_cell(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False)
    text = str(value)
    if text == "":
        return '""'
    return text


def md_cell(value: Any) -> str:
    text = format_cell(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\", "\\\\")
    text = text.replace("|", "\\|")
    text = text.replace("\n", "<br>")
    return text


def md_inline(text: str) -> str:
    if not text.strip():
        return "（无）"
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")


def md_code_block(text: str, language: str = "") -> str:
    runs = re.findall(r"`+", text)
    longest = max((len(r) for r in runs), default=0)
    fence = "`" * max(3, longest + 1)
    body = text if text != "" else "（空 SQL）"
    return f"{fence}{language}\n{body}\n{fence}"


def md_table(
    rows: Sequence[Any],
    columns: Sequence[Any],
    empty_text: str,
) -> str:
    headers, norm_rows = normalize_table(rows, columns)
    if not norm_rows:
        return f"_{empty_text}_"
    lines = [
        "| " + " | ".join(md_cell(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in norm_rows:
        lines.append("| " + " | ".join(md_cell(cell) for cell in row) + " |")
    return "\n".join(line.rstrip() for line in lines)


# ---------------------------------------------------------------------------
# Markdown 报告
# ---------------------------------------------------------------------------

def status_cn(item: dict[str, Any] | None, field: str) -> str:
    if item is None:
        return "缺失"
    if field == "executable":
        return "可执行" if item["executable"] else "不可执行"
    return "正确" if is_correct(item) else "错误"


def render_round_md(title: str, item: dict[str, Any] | None) -> list[str]:
    lines: list[str] = [f"#### {title}", ""]
    if item is None:
        lines.extend(["- 记录：缺失（该轮 JSON 中没有此题）", ""])
        return lines

    lines.append(f"- 可执行性：{status_cn(item, 'executable')}")
    lines.append(f"- 正确性：{status_cn(item, 'correct')}")
    if item["error"].strip():
        lines.append(f"- 错误信息：{md_inline(item['error'])}")
    else:
        lines.append("- 错误信息：无")
    lines.append(f"- 复核说明：{md_inline(item['note'])}")
    lines.append("")
    lines.append("查询 SQL：")
    lines.append("")
    lines.append(md_code_block(item["sql"], "sql"))
    lines.append("")
    lines.append("查询结果：")
    lines.append("")
    lines.append(md_table(item["rows"], item["columns"], "（无结果行）"))
    lines.append("")
    lines.append("预期结果：")
    lines.append("")
    lines.append(md_table(item["expected"], EXPECTED_COLUMNS[item["id"]], "（无预期行）"))
    lines.append("")
    return lines


def render_markdown(
    v1: dict[str, dict[str, Any]],
    v2: dict[str, dict[str, Any]],
    all_ids: list[str],
) -> str:
    total = len(all_ids)
    s1 = compute_stats(v1, total)
    s2 = compute_stats(v2, total)

    became_wrong = [q for q in all_ids if (v1.get(q) and v2.get(q) and is_correct(v1[q]) and not is_correct(v2[q]))]
    corrected = [q for q in all_ids if (v1.get(q) and v2.get(q) and not is_correct(v1[q]) and is_correct(v2[q]))]
    both_correct = [q for q in all_ids if v1.get(q) and v2.get(q) and is_correct(v1[q]) and is_correct(v2[q])]
    both_wrong = [q for q in all_ids if v1.get(q) and v2.get(q) and not is_correct(v1[q]) and not is_correct(v2[q])]
    missing = [q for q in all_ids if not v1.get(q) or not v2.get(q)]

    def join_ids(ids: Iterable[str]) -> str:
        ids = list(ids)
        return "、".join(ids) if ids else "无"

    lines: list[str] = []
    lines.append("# 第十四周 DeepSeek 在线 API 两轮查询结果对照")
    lines.append("")
    lines.append("> 由 `scripts/week14_report.py` 自动生成。")
    lines.append("> 数据来源：`result/week14/v1/results.json`（第一轮）与 `result/week14/v2/results.json`（第二轮）。")
    lines.append("> 人工修改：无。两轮原始 SQL、结果、预期与复核说明均直接取自输入 JSON，未作人工改写。")
    lines.append("")

    lines.append("## 一、两轮统计")
    lines.append("")
    lines.append("| 指标 | 第一轮（v1） | 第二轮（v2） |")
    lines.append("| --- | ---: | ---: |")
    lines.append(f"| 题目总数（分母） | {total} | {total} |")
    lines.append(f"| 原始可执行数 | {s1['executable']} | {s2['executable']} |")
    lines.append(f"| 与样本预期一致 | {s1['match']} | {s2['match']} |")
    lines.append(f"| 原始正确数 | {s1['correct']} | {s2['correct']} |")
    lines.append(f"| 原始可执行率 | {percent(s1['executable'], total)} | {percent(s2['executable'], total)} |")
    lines.append(f"| 原始正确率 | {percent(s1['correct'], total)} | {percent(s2['correct'], total)} |")
    lines.append(f"| 可执行但不符合题意 | {s1['executable_wrong']} | {s2['executable_wrong']} |")
    lines.append(f"| 不可执行数（error 非空） | {s1['non_executable']} | {s2['non_executable']} |")
    lines.append(f"| 人工修改数 | {s1['manual_edits']} | {s2['manual_edits']} |")
    lines.append("")
    lines.append(
        "> 每轮以全部 12 道题为分母。执行成功要求原始查询无报错。正确要求样本结果相符且满足题目全部条件。"
        "首轮 Q12 在原样本中数值相符，但同价订单测试漏计 23 元，未计入正确数。"
    )
    lines.append("")

    lines.append("## 二、关键变化题号")
    lines.append("")
    lines.append(f"- 由对变错（第一轮正确 → 第二轮错误）：{join_ids(became_wrong)}")
    lines.append(f"- 纠错（第一轮错误 → 第二轮正确）：{join_ids(corrected)}")
    lines.append(f"- 两轮均正确：{join_ids(both_correct)}")
    lines.append(f"- 两轮均错误：{join_ids(both_wrong)}")
    if missing:
        lines.append(f"- 数据缺失：{join_ids(missing)}")
    lines.append("")

    meta = json.loads((WEEK_DIR / "execution.json").read_text("utf8"))
    case = meta["same_price_Q12"]
    lines.extend(["### Q11　左连接未排除无效明细", "",
                  "首轮把订单状态和日期限制放在最后一次左连接的 ON 中，未命中的订单明细仍被计入。"
                  "第二轮先限定有效订单，分开计算基础配方用量和额外份数，再左连到原料清单。"
                  "珍珠、椰果、布丁的基础用量从 230、75、60 克修正为 130、25、30 克。"
                  "[两轮截图](Q11.png)", "",
                  "### Q12　同价订单反例", "",
                  "正式样本只有两笔符合条件的柜台订单，分别为 34 元与 23 元。另在临时副本中复制一笔 23 元的订单及其明细，"
                  "使用新单号重跑原始 SQL。首轮按金额去重，第二轮按订单号汇总后再统计。"
                  "[反例记录](execution.json) · [两轮截图](Q12.png)", ""])
    for key, label in [("v1","首轮"), ("v2","第二轮"), ("expected","独立对照")]:
        lines.extend([f"**{label}**", "", md_table(case[key], EXPECTED_COLUMNS["Q12"], ""), ""])
    lines.append("## 三、逐题对照总览")
    lines.append("")
    lines.append("| 题号 | 第一轮可执行 | 第一轮正确 | 第二轮可执行 | 第二轮正确 | 变化 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for qid in all_ids:
        a, b = v1.get(qid), v2.get(qid)
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(qid),
                    status_cn(a, "executable"),
                    status_cn(a, "correct"),
                    status_cn(b, "executable"),
                    status_cn(b, "correct"),
                    transition(qid, a, b),
                ]
            )
            + " |"
        )
    lines.append("")

    lines.append("## 四、逐题详情")
    lines.append("")
    for qid in all_ids:
        a, b = v1.get(qid), v2.get(qid)
        question = a["question"] if a and a["question"] else (b["question"] if b else "")
        lines.append(f"### {qid}")
        lines.append("")
        lines.append(f"**题面：** {md_inline(question)}")
        lines.append("")
        lines.append(f"**变化结论：** {transition(qid, a, b)}（{transition_detail(a, b)}）")
        lines.append("")
        lines.extend(render_round_md("第一轮（v1）", a))
        lines.extend(render_round_md("第二轮（v2）", b))

    lines.append("## 五、说明")
    lines.append("")
    lines.append(
        "- 本报告未进行人工修改：两轮均保持模型原始 SQL 与执行结果，未对 SQL 或结果做人工改写。"
    )
    lines.append(
        "- 每题“查询结果”来自输入 JSON 的 `rows` 字段，“预期结果”来自 `expected` 字段，"
        "“复核说明”来自 `note` 字段；`error` 非空表示该轮查询不可执行。"
    )
    lines.append("- 本文件由脚本根据输入 JSON 自动生成；重新运行脚本会覆盖本文件及各题展示页。")
    lines.append("")
    return "\n".join(line.rstrip() for line in lines)


# ---------------------------------------------------------------------------
# HTML 页面
# ---------------------------------------------------------------------------

def esc(value: Any) -> str:
    return html.escape(_as_text(value), quote=True)


HTML_STYLE = """
:root {
  --ink: #172033;
  --muted: #64748b;
  --line: #dbe3ee;
  --card: #ffffff;
  --bg1: #eef4ff;
  --bg2: #f8fbff;
  --accent: #2563eb;
  --accent2: #0ea5e9;
  --ok: #15803d;
  --ok-bg: #dcfce7;
  --bad: #b91c1c;
  --bad-bg: #fee2e2;
  --warn: #a16207;
  --warn-bg: #fef3c7;
  --code-bg: #0f172a;
  --code-ink: #e2e8f0;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  color: var(--ink);
  background: linear-gradient(135deg, var(--bg1) 0%, var(--bg2) 48%, #f1f5f9 100%);
  font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Source Han Sans SC", system-ui, -apple-system, "Segoe UI", sans-serif;
  font-size: 14px;
  line-height: 1.65;
  -webkit-font-smoothing: antialiased;
}
.page { max-width: 1240px; margin: 0 auto; padding: 30px 24px 44px; }
.hero {
  background: var(--card);
  border: 1px solid var(--line);
  border-top: 5px solid var(--accent);
  border-radius: 18px;
  padding: 28px 30px 24px;
  box-shadow: 0 14px 40px rgba(15, 23, 42, 0.08);
}
.eyebrow {
  color: var(--accent);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  margin-bottom: 8px;
}
h1 {
  margin: 0 0 12px;
  font-size: 27px;
  line-height: 1.3;
  letter-spacing: 0.01em;
}
h1 .qid {
  display: inline-block;
  padding: 1px 10px;
  margin-left: 4px;
  border-radius: 8px;
  background: #eff6ff;
  color: var(--accent);
  border: 1px solid #bfdbfe;
  font-family: Consolas, "SFMono-Regular", Menlo, monospace;
  vertical-align: 2px;
}
.question {
  margin: 0;
  padding: 12px 15px;
  background: #f8fafc;
  border-left: 4px solid var(--accent2);
  border-radius: 0 8px 8px 0;
  font-size: 15px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.hero-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}
.pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 700;
  border: 1px solid transparent;
  white-space: nowrap;
}
.pill.ok { color: var(--ok); background: var(--ok-bg); border-color: #bbf7d0; }
.pill.bad { color: var(--bad); background: var(--bad-bg); border-color: #fecaca; }
.pill.warn { color: var(--warn); background: var(--warn-bg); border-color: #fde68a; }
.pill.muted { color: #475569; background: #f1f5f9; border-color: #e2e8f0; }
.verdict {
  margin-top: 18px;
  padding: 16px 20px;
  border-radius: 14px;
  border: 1px solid var(--line);
  border-left-width: 6px;
  background: var(--card);
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.05);
}
.verdict.ok { border-left-color: var(--ok); background: #f4fdf7; }
.verdict.bad { border-left-color: var(--bad); background: #fff7f7; }
.verdict.fixed { border-left-color: var(--accent); background: #f5f9ff; }
.verdict.muted { border-left-color: #94a3b8; }
.verdict-title { font-size: 15px; font-weight: 800; margin-bottom: 4px; }
.verdict-text { color: #334155; font-size: 13.5px; }
.verdict-text strong { color: var(--ink); }
.rounds {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 22px;
  margin-top: 22px;
  align-items: start;
}
.round-card {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 22px 22px 20px;
  box-shadow: 0 10px 30px rgba(15, 23, 42, 0.06);
  min-width: 0;
}
.round-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-bottom: 12px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--line);
}
.round-title {
  display: flex;
  align-items: baseline;
  gap: 9px;
  font-size: 18px;
  font-weight: 800;
}
.round-tag {
  font-family: Consolas, "SFMono-Regular", Menlo, monospace;
  font-size: 12px;
  padding: 2px 7px;
  border-radius: 6px;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  color: var(--accent);
}
.round-badges { display: flex; flex-wrap: wrap; gap: 6px; }
.section-title {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 18px 0 8px;
  font-size: 13px;
  font-weight: 800;
  color: #334155;
  letter-spacing: 0.02em;
}
.section-title::before {
  content: "";
  display: inline-block;
  width: 4px;
  height: 14px;
  border-radius: 3px;
  background: var(--accent);
}
pre.sql {
  margin: 0;
  padding: 15px 16px;
  border-radius: 11px;
  background: var(--code-bg);
  color: var(--code-ink);
  border: 1px solid #1e293b;
  font-family: Consolas, "SFMono-Regular", Menlo, "Courier New", monospace;
  font-size: 12.8px;
  line-height: 1.62;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  tab-size: 2;
}
pre.sql code { font: inherit; color: inherit; }
.alert {
  margin-top: 10px;
  padding: 10px 13px;
  border-radius: 9px;
  font-size: 13px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.alert.error { color: var(--bad); background: var(--bad-bg); border: 1px solid #fecaca; }
.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.2px;
}
th, td {
  padding: 8px 11px;
  border-bottom: 1px solid #e8edf5;
  border-right: 1px solid #eef2f8;
  text-align: left;
  vertical-align: top;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
th:last-child, td:last-child { border-right: none; }
tr:last-child td { border-bottom: none; }
thead th {
  background: #f1f5f9;
  color: #334155;
  font-weight: 800;
  font-size: 12.5px;
  letter-spacing: 0.02em;
}
tbody tr:nth-child(even) { background: #fafcff; }
td .null, td .empty-cell { color: #94a3b8; font-style: italic; font-family: Consolas, monospace; font-size: 12px; }
.empty-note {
  margin: 0;
  padding: 13px 14px;
  border: 1px dashed #cbd5e1;
  border-radius: 10px;
  background: #f8fafc;
  color: var(--muted);
  font-size: 13px;
}
.note-box {
  padding: 11px 14px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  color: #334155;
  font-size: 13.2px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.row-count { color: var(--muted); font-weight: 500; font-size: 12px; margin-left: 4px; }
footer {
  margin-top: 26px;
  text-align: center;
  color: #7c8ba1;
  font-size: 12px;
  line-height: 1.8;
}
@media (max-width: 940px) {
  .rounds { grid-template-columns: 1fr; }
  .page { padding: 20px 14px 34px; }
  .hero { padding: 22px 20px 20px; }
  h1 { font-size: 23px; }
}
@media print {
  body { background: #fff; }
  .page { max-width: none; padding: 0; }
  .hero, .round-card, .verdict { box-shadow: none; }
}
"""


def html_table(
    rows: Sequence[Any], columns: Sequence[Any], empty_text: str
) -> str:
    headers, norm_rows = normalize_table(rows, columns)
    if not norm_rows:
        return f'<p class="empty-note">{esc(empty_text)}</p>'

    head_cells = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body_rows: list[str] = []
    for row in norm_rows:
        cells: list[str] = []
        for value in row:
            if value is None:
                cells.append('<td><span class="null">NULL</span></td>')
            elif isinstance(value, bool):
                cells.append(f"<td>{'true' if value else 'false'}</td>")
            elif _as_text(value) == "":
                cells.append('<td><span class="empty-cell">""</span></td>')
            else:
                cells.append(f"<td>{esc(format_cell(value))}</td>")
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    return (
        '<div class="table-wrap"><table><thead><tr>'
        + head_cells
        + "</tr></thead><tbody>"
        + "".join(body_rows)
        + "</tbody></table></div>"
    )


def badge(text: str, kind: str) -> str:
    return f'<span class="pill {kind}">{esc(text)}</span>'


def item_badges(item: dict[str, Any] | None) -> str:
    if item is None:
        return badge("缺失记录", "muted")
    parts = [
        badge("可执行" if item["executable"] else "不可执行", "ok" if item["executable"] else "bad"),
        badge("正确" if is_correct(item) else "错误", "ok" if is_correct(item) else "bad"),
    ]
    return "".join(parts)


def html_round_card(title: str, tag: str, item: dict[str, Any] | None) -> str:
    parts: list[str] = []
    parts.append('<article class="round-card">')
    parts.append(
        '<div class="round-head"><div class="round-title">'
        + esc(title)
        + f'<span class="round-tag">{esc(tag)}</span></div>'
        + f'<div class="round-badges">{item_badges(item)}</div></div>'
    )

    if item is None:
        parts.append('<p class="empty-note">该轮 JSON 中未找到此题记录，无法展示 SQL 与结果。</p>')
        parts.append("</article>")
        return "".join(parts)

    parts.append('<div class="section-title">原始 SQL</div>')
    if item["sql"].strip():
        parts.append(f'<pre class="sql"><code>{esc(item["sql"])}</code></pre>')
    else:
        parts.append('<p class="empty-note">（未提供 SQL）</p>')

    if item["error"].strip():
        parts.append(
            '<div class="alert error"><strong>执行错误：</strong>'
            + esc(item["error"])
            + "</div>"
        )

    parts.append(
        f'<div class="section-title">查询结果 <span class="row-count">{len(item["rows"])} 行</span></div>'
    )
    parts.append(html_table(item["rows"], item["columns"], "（无结果行）"))

    parts.append(
        f'<div class="section-title">预期结果 <span class="row-count">{len(item["expected"])} 行</span></div>'
    )
    parts.append(html_table(item["expected"], EXPECTED_COLUMNS[item["id"]], "（无预期行）"))

    if item["id"] == "Q12":
        case = json.loads((WEEK_DIR / "execution.json").read_text("utf8"))["same_price_Q12"]
        parts.append('<div class="section-title">同价订单测试 · 新增一笔 23 元柜台订单</div>')
        parts.append(html_table(case[tag], EXPECTED_COLUMNS["Q12"], ""))
        parts.append('<div class="note-box">柜台实收应为 34 + 23 + 23 = 80 元。</div>')
    parts.append('<div class="section-title">复核说明</div>')
    note = item["note"].strip()
    parts.append(
        '<div class="note-box">'
        + (esc(note) if note else "（无）")
        + "</div>"
    )
    parts.append("</article>")
    return "".join(parts)


def render_html_page(
    qid: str,
    v1: dict[str, dict[str, Any]],
    v2: dict[str, dict[str, Any]],
) -> str:
    a = v1.get(qid)
    b = v2.get(qid)
    question = a["question"] if a and a["question"] else (b["question"] if b else "")
    label = transition(qid, a, b)
    detail = transition_detail(a, b)

    if label in ("两轮均正确",):
        verdict_class = "ok"
    elif label == "纠错":
        verdict_class = "fixed"
    elif label in ("由对变错", "两轮均错误"):
        verdict_class = "bad"
    else:
        verdict_class = "muted"

    meta = json.loads((WEEK_DIR / "execution.json").read_text("utf-8"))
    title = f"第14周 · {qid} 两轮查询结果对照"
    body = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>{HTML_STYLE}</style>
</head>
<body>
<main class="page">
  <header class="hero">
    <div class="eyebrow">第十四周　/　DeepSeek Flash　/　SQL Server {esc(meta['sql_server'])}　/　v{esc(meta['schema_version'])}　/　{esc(meta['time'])}</div>
    <h1>业务问题<span class="qid">{esc(qid)}</span>两轮查询结果对照</h1>
    <p class="question">{esc(question) if question.strip() else "（题面为空）"}</p>

    <div class="verdict {verdict_class}">
      <strong>{esc(label)}</strong>　{esc(detail)}
    </div>
  </header>

  <section class="rounds" aria-label="两轮查询详情">
    {html_round_card("第一轮", "v1", a)}
    {html_round_card("第二轮", "v2", b)}
  </section>

  <footer>
    数据来源：result/week14/v1/results.json 与 result/week14/v2/results.json<br>
    由 scripts/week14_report.py 自动生成 · 两轮均无人工修改
  </footer>
</main>
</body>
</html>
"""
    return body


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def write_utf8(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main() -> int:
    v1 = load_results(V1_PATH, "第一轮（v1）")
    v2 = load_results(V2_PATH, "第二轮（v2）")
    if set(v1) != set(EXPECTED_COLUMNS) or set(v2) != set(v1):
        raise ValueError("两轮都必须覆盖 Q01 至 Q12")
    for key, first in v1.items():
        second = v2[key]
        if first["question"] != second["question"] or first["expected"] != second["expected"]:
            raise ValueError(f"{key} 两轮题面或预期不同")
        for row in (first, second):
            matched = row["executable"] and row["rows"] == row["expected"]
            if row["match"] != matched or (row["correct"] and not matched):
                raise ValueError(f"{key} 结果和判定不一致")
    all_ids = sorted(v1, key=id_sort_key)

    WEEK_DIR.mkdir(parents=True, exist_ok=True)
    for version, records in [("v1", v1), ("v2", v2)]:
        lines = [f"# DeepSeek {version} 逐题检查记录", "",
                 "按题号对照未经修改的模型查询、执行结果和独立预期。"
                 "各题原始回答中保留模型对表与关键条件的解释。"
                 "[两轮对照](../comparison.md) · [运行参数](raw/run.json)", ""]
        for key in all_ids:
            row = records[key]
            lines.extend([f"## {key} {row['question']}", "",
                          f"[请求](raw/{key}.prompt.txt) · [原始回答](raw/{key}.response.txt) · [SQL](raw/{key}.sql)", ""])
            lines.extend(render_round_md("执行与核对", row))
        write_utf8(WEEK_DIR / version / "review.md", "\n".join(line.rstrip() for line in lines))
    write_utf8(MD_OUT, render_markdown(v1, v2, all_ids))
    for qid in HTML_IDS:
        write_utf8(WEEK_DIR / f"{qid}.html", render_html_page(qid, v1, v2))

    print("已生成：")
    print(f"  - {MD_OUT}")
    for qid in HTML_IDS:
        print(f"  - {WEEK_DIR / (qid + '.html')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
