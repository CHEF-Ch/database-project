"""Render the SQL Server controls and static checks. No model SQL is executed."""
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "result/week14"


def render(data):
    meta = data["meta"]
    checks = data["binding"]
    parts = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <title>奶茶店 · 查询预检</title>
    <style>
    *{box-sizing:border-box}body{background:#f3f6f9;color:#192f43;font:16px/1.5 "Microsoft YaHei";margin:36px}
    header{border-top:5px solid #136b70;padding-top:18px}h1{font-size:30px;margin:6px 0}
    small{color:#446479}b{color:#13716a}section{display:flex;gap:24px;margin:22px 0}
    article{flex:1;background:white;border:1px solid #d6e1e7;padding:12px 22px 20px;border-radius:12px}
    table{border-collapse:collapse;text-align:left;width:100%;font-variant-numeric:tabular-nums}
    th,td{padding:9px 14px;border-bottom:1px solid #dee5eb}th{background:#e6eff3}
    h2{font-size:19px}span{color:#a23f24}p{margin:4px 0 16px}
    </style><header><b>第十四周　/　DeepSeek Flash　/　独立对照与静态检查</b>
    <h1>奶茶店查询实验　·　SQL Server 预检</h1>""",
        f"<small>SQL Server {meta['sql_server']}　/　v{meta['schema_version']}　/　{meta['time']}　/　快照 {meta['sha256'][:12]}</small></header><section>"]
    for k, title, cols in [("Q08", "各渠道平均每单杯数", ["渠道", "平均杯数"]),
                           ("Q12", "含珍珠奶茶的订单", ["渠道", "订单数", "实收金额", "总杯数", "珍珠奶茶杯数"])]:
        parts.append(f"<article><h2>{k}　{title}</h2><p>2026 年 9 月 16 日 · 独立对照 SQL 实测</p><table><tr>")
        parts.extend(f"<th>{c}</th>" for c in cols)
        for row in data["controls"][k]:
            parts.append("</tr><tr>" + "".join(f"<td>{x:.2f}</td>" if isinstance(x, float)
                                                else f"<td>{escape(str(x))}</td>" for x in row))
        parts.append("</tr></table></article>")
    parts.append("</section><h2>原始 SQL 的结果集元数据检查</h2>"
                 "<p>仅检查表、列和表达式能否解析。完整执行结果见逐题对照报告。</p>"
                 "<table><tr><th>题号</th><th>初版提示 v1</th><th>优化提示 v2</th></tr>")
    for k in checks["v1"]:
        parts.append(f"<tr><td>{k}</td>")
        for v in ("v1", "v2"):
            info = checks[v][k]
            cell = f"<span>{info['code']}　{escape(info['error'])}</span>" if info["error"] else "<b>通过</b>"
            parts.append(f"<td>{cell}</td>")
        parts.append("</tr>")
    parts.append("</table></html>")
    return "".join(parts)


if __name__ == "__main__":
    data = json.loads((ROOT / "precheck.json").read_text("utf-8"))
    (ROOT / "precheck.html").write_text(render(data), "utf-8")
