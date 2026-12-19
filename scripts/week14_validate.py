#!/usr/bin/env python3
"""离线验证 result/week14 归档资料一致性（仅标准库）。"""

import hashlib
import json
import re
from pathlib import Path

from week14_prompt_run import inputs, PARAMETERS

BASE = Path(__file__).resolve().parent.parent / "result" / "week14"
IDS = [f"Q{i:02d}" for i in range(1, 13)]
ROUNDS = ("v1", "v2")
QS = BASE / "questions.txt"
CHECKS = BASE / "checks.json"


def fail(msg):
    raise SystemExit(f"验证失败：{msg}")


def text(path):
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        fail(f"{path} 读取失败：{exc}")


def load(path):
    try:
        return json.loads(text(path))
    except json.JSONDecodeError as exc:
        fail(f"{path} 不是合法 JSON：{exc}")


def norm(value):
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def hash_ok(path, expected):
    return hashlib.sha256(text(path).encode("utf8")).hexdigest() == expected


def load_questions():
    out = {}
    for line in text(QS).splitlines():
        if not line.strip():
            continue
        p = line.strip().split(None, 1)
        if len(p) != 2 or p[0] not in IDS or p[0] in out:
            fail(f"{QS} 行格式或题号错误：{line!r}")
        out[p[0]] = p[1].strip()
    if sorted(out) != IDS:
        fail(f"{QS} 应包含 Q01..Q12，实际：{sorted(out)}")
    return out


def load_checks():
    data = load(CHECKS)
    if not isinstance(data, dict) or sorted(data) != IDS:
        fail(f"{CHECKS} 应以 Q01..Q12 为键")
    for q in IDS:
        c = data[q]
        if not isinstance(c.get("expected"), list):
            fail(f"{CHECKS} {q} 缺少预期值")
        for r in ROUNDS:
            item = c.get(r, {})
            if not isinstance(item.get("semantic_ok"), bool) or not re.fullmatch(r"[0-9a-f]{64}", item.get("sha256", "")):
                fail(f"{CHECKS} {q}.{r} 缺少语义判断或摘要")
    return data


def load_round(name, questions, checks):
    d = BASE / name
    run_path = d / "raw" / "run.json"
    run = load(run_path)
    if not isinstance(run, dict) or "parameters" not in run or "requests" not in run:
        fail(f"{run_path} 缺少 parameters 或 requests")
    prompts = dict(inputs(name))
    if run["parameters"] != PARAMETERS:
        fail(f"{run_path} 参数与调用脚本不一致")
    reqs = run["requests"]
    if not isinstance(reqs, dict) or sorted(reqs) != IDS:
        fail(f"{run_path} requests 应以 Q01..Q12 为键")

    res_path = d / "results.json"
    arr = load(res_path)
    if not isinstance(arr, list) or len(arr) != 12:
        fail(f"{res_path} 应为 12 项数组")
    fields = ("id", "question", "sql", "rows", "expected", "error", "match", "correct")
    by = {}
    for it in arr:
        if not isinstance(it, dict):
            fail(f"{res_path} 存在非对象项")
        q = it.get("id")
        missing = [k for k in fields if k not in it]
        if missing:
            fail(f"{res_path} {q} 缺少字段：{', '.join(missing)}")
        if not isinstance(q, str) or q not in IDS or q in by:
            fail(f"{res_path} 题号非法或重复：{q!r}")
        if not all(isinstance(it[k], str) for k in ("question", "sql", "error")):
            fail(f"{res_path} {q} question/sql/error 应为字符串")
        if not all(isinstance(it[k], list) for k in ("rows", "expected")):
            fail(f"{res_path} {q} rows/expected 应为数组")
        if not all(isinstance(it[k], bool) for k in ("match", "correct")):
            fail(f"{res_path} {q} match/correct 应为布尔值")
        by[q] = it
    if sorted(by) != IDS:
        fail(f"{res_path} 题号不完整：{sorted(by)}")

    for q in IDS:
        req = reqs[q]
        if not isinstance(req, dict) or any(
            k not in req or (isinstance(req[k], str) and not req[k].strip())
            for k in ("model", "finish", "prompt_sha256")
        ):
            fail(f"{run_path} requests.{q} 缺少 model/finish/prompt_sha256")
        pp = d / "raw" / f"{q}.prompt.txt"
        if text(pp) != prompts[q] or req["finish"] != "stop" or req["model"] != PARAMETERS["model"]:
            fail(f"{pp} 提示模板、模型或结束状态不符")
        if not hash_ok(pp, req["prompt_sha256"]):
            fail(f"{pp} 摘要与 {run_path} requests.{q}.prompt_sha256 不一致")
        rp = d / "raw" / f"{q}.response.txt"
        resp = text(rp)
        blocks = re.findall(r"```[ \t]*sql\b[^\n]*\r?\n(.*?)```", resp, re.S | re.I)
        if len(blocks) != 1 or resp.count("```") != 2:
            fail(f"{rp} 应只含一个 sql Markdown 代码块（实际 {len(blocks)} 个）")
        sp = d / "raw" / f"{q}.sql"
        sql = text(sp)
        if norm(blocks[0]) != norm(sql):
            fail(f"{rp} 提取的 SQL 与 {sp} 不一致（{q}）")
        if not hash_ok(sp, checks[q][name]["sha256"]):
            fail(f"{sp} 与 {CHECKS} {q}.{name} 的 sha256 不一致")
        it = by[q]
        if norm(it["sql"]) != norm(sql):
            fail(f"{res_path} {q}.sql 与 {sp} 不一致")
        if it["question"].strip() != questions[q]:
            fail(f"{res_path} {q}.question 与 {QS} 不一致")
        if it["expected"] != checks[q]["expected"]:
            fail(f"{res_path} {q}.expected 与 {CHECKS} expected 不一致")
        computed = it["error"].strip() == "" and it["rows"] == it["expected"]
        if it["match"] != computed:
            fail(f"{res_path} {q}.match 与 rows/expected/error 判断不一致")
        if it["correct"] != (computed and checks[q][name]["semantic_ok"]):
            fail(f"{res_path} {q}.correct 与样本或语义不一致")
    return {"run": run, "req": reqs, "res": by}


def main():
    questions = load_questions()
    checks = load_checks()
    rounds = {n: load_round(n, questions, checks) for n in ROUNDS}
    r1, r2 = rounds["v1"], rounds["v2"]
    if r1["run"]["parameters"] != r2["run"]["parameters"]:
        fail("两轮 raw/run.json 的 parameters 不一致")
    for q in IDS:
        if r1["req"][q]["model"] != r2["req"][q]["model"]:
            fail(f"两轮 {q} 的模型参数不一致：{r1['req'][q]['model']} / {r2['req'][q]['model']}")

    ep = BASE / "execution.json"
    ex = load(ep)
    if not isinstance(ex, dict) or ex.get("rollback") is not True:
        fail(f"{ep} rollback 必须为 true")
    sp = ex.get("same_price_Q12")
    if not isinstance(sp, dict) or any(not isinstance(sp.get(k), list) for k in ("expected", "v1", "v2")):
        fail(f"{ep} same_price_Q12 应含 expected/v1/v2 数组")
    if sp["expected"] != [["COUNTER", 3, 80, 7, 4], ["PLATFORM", 1, 24, 2, 1]]:
        fail("同价订单反例的对照数值异常")
    for name in ROUNDS:
        if checks["Q12"][name]["semantic_ok"] != (sp[name] == sp["expected"]):
            fail(f"{ep} 同价订单测试与 {name} Q12 语义判定冲突")
    initial = load(BASE / "v1" / "execution.json")
    if not initial["rollback"] or initial["sha256"] != ex["sha256"]:
        fail("首次执行与统一复跑的快照或清理状态异常")
    if load(BASE / "v1" / "initial-results.json") != load(BASE / "v1" / "results.json"):
        fail("首轮复跑结果不同")
    if initial["same_price_Q12"]["v1"] != sp["v1"]:
        fail("首轮反例复跑结果不同")
    if load(BASE / "precheck.json")["controls"] != {q: checks[q]["expected"] for q in IDS}:
        fail("独立对照不匹配")

    counts = {
        n: (
            sum(it["error"].strip() == "" for it in rounds[n]["res"].values()),
            sum(it["match"] for it in rounds[n]["res"].values()),
            sum(it["correct"] for it in rounds[n]["res"].values()),
        )
        for n in ROUNDS
    }
    (e1, m1, c1), (e2, m2, c2) = counts["v1"], counts["v2"]
    print(
        f"验证通过：可执行数 {e1 + e2}/24（v1 {e1}，v2 {e2}）；"
        f"样本匹配数 {m1 + m2}/24（v1 {m1}，v2 {m2}）；"
        f"正确数 {c1 + c2}/24（v1 {c1}，v2 {c2}）。"
    )


if __name__ == "__main__":
    main()
