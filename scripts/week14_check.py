"""Validate the fixed week 14 batch against a disposable SQL Server projection."""
import argparse
import datetime as dt
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pyodbc
from week14_prompt_run import ROOT, extract

SOURCE = "MilkTeaShop_week11_week13_chen"
FIELDS = {
    "item_product": "product_id,name,size,unit_price,sale_status",
    "item_material": "material_id,name,unit,material_kind,stock_qty,reserved_qty,safety_stock",
    "item_recipe": "product_id,material_id,qty",
    "shop_order": "order_id,channel,created_at,order_status,item_subtotal,coupon_discount,total_amount",
    "order_item": "order_id,item_line,product_id,qty,unit_price",
    "order_item_addon": "order_id,item_line,material_id,qty,addon_price",
}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", "utf-8")


def read(path):
    return path.read_text("utf-8")


def normalize(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


def query(cur, sql):
    cur.execute(sql)
    columns = [c[0] for c in cur.description]
    rows = [[normalize(v) for v in row] for row in cur.fetchmany(101)]
    if len(rows) > 100 or cur.nextset():
        raise ValueError("unexpected result size or extra result set")
    return columns, rows


def checked_sql(folder, qid, check):
    sql = read(folder / (qid + ".sql"))
    raw = read(folder / (qid + ".response.txt"))
    if sql != extract(raw) or hashlib.sha256(sql.encode()).hexdigest() != check["sha256"]:
        raise ValueError(qid + " SQL differs from reviewed batch")
    if not re.match(r"(?i)^(select|with)\b", sql) or ";" in sql.rstrip().removesuffix(";"):
        raise ValueError(qid + " not a single query")
    if re.search(r"(?i)\b(insert|delete|exec(?:ute)?|update|merge|into|drop|alter|create|openrowset|openquery|revert|use|grant|deny|truncate|waitfor)\b", sql):
        raise ValueError(qid + " unsafe statement")
    return sql


def prepare(cur, schema, user):
    # Read only the six approved projections. DDL is confined to a rolled-back tempdb transaction.
    cur.execute("SET NOCOUNT ON; SET LOCK_TIMEOUT 5000; SET XACT_ABORT OFF; BEGIN TRANSACTION")
    version = cur.execute(f"""SELECT CAST(SERVERPROPERTY('ProductVersion') AS varchar(50)),
        compatibility_level, collation_name,
        (SELECT CAST(value AS varchar(10)) FROM [{SOURCE}].sys.extended_properties
        WHERE class=0 AND name='milktea_schema_version') FROM sys.databases WHERE name=?""", SOURCE).fetchone()
    if not version or version[3] != "2.5":
        raise ValueError("v2.5 required")
    cur.execute(f"CREATE SCHEMA [{schema}] AUTHORIZATION dbo")
    snapshot = {}
    for table, cols in FIELDS.items():
        cur.execute(f"SELECT {cols} INTO [{schema}].[{table}] FROM [{SOURCE}].dbo.[{table}] WITH (HOLDLOCK)")
        n = len(cols.split(","))
        order = ",".join(map(str, range(1, n + 1)))
        snapshot[table] = query(cur, f"SELECT {cols} FROM [{schema}].[{table}] ORDER BY {order}")[1]
    fn = query(cur, f"SELECT product_id,sold_qty FROM [{SOURCE}].dbo.fn_sales_summary('20260916','20260916') ORDER BY product_id")[1]
    if fn != [[f"P{i:07}", n] for i, n in enumerate([3, 1, 3, 1, 1], 1)]:
        raise ValueError("sales summary changed")
    cur.execute(f"CREATE USER [{user}] WITHOUT LOGIN WITH DEFAULT_SCHEMA=[{schema}]")
    cur.execute(f"GRANT SELECT ON SCHEMA::[{schema}] TO [{user}]")
    cur.execute(f"EXECUTE AS USER='{user}'")
    permissions = cur.execute("""SELECT HAS_PERMS_BY_NAME('shop_order','OBJECT','SELECT'),
        HAS_PERMS_BY_NAME('shop_order','OBJECT','INSERT'),HAS_PERMS_BY_NAME('shop_order','OBJECT','UPDATE'),
        HAS_PERMS_BY_NAME('shop_order','OBJECT','DELETE'),HAS_PERMS_BY_NAME(DB_NAME(),'DATABASE','CREATE TABLE')""").fetchone()
    if list(permissions) != [1, 0, 0, 0, 0]:
        raise ValueError(f"unexpected database permissions: {permissions}")
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    return dict(source=SOURCE, sql_server=version[0], compatibility=version[1], collation=version[2],
                schema_version=version[3], target="tempdb", permissions=list(permissions),
                rows={t: len(r) for t, r in snapshot.items()}, sha256=digest, fn_sales_summary=fn)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server", default=r".\SQLEXPRESS")
    p.add_argument("--batch", action="store_true", help="replay both fixed batches on the disposable copy")
    p.add_argument("--first-only", action="store_true", help="Evaluate v1 before preparing the second template")
    args = p.parse_args()
    checks = json.loads(read(ROOT / "checks.json"))
    questions = dict(line.split(" ", 1) for line in read(ROOT / "questions.txt").splitlines())
    refs = re.split(r"(?m)^-- Q\d+\n", read(ROOT / "reference.sql"))[1:]
    if len(refs) != 12 or list(checks) != list(questions):
        raise ValueError("question count or order")
    batches = {}
    for v in (["v1"] if args.first_only else ["v1", "v2"]):
        batches[v] = {k: checked_sql(ROOT / v / "raw", k, c[v]) for k, c in checks.items()}
    schema = "w14_" + uuid4().hex
    user = schema + "_reader"
    cn = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=" + args.server +
                        ";DATABASE=tempdb;Trusted_Connection=yes;TrustServerCertificate=yes;",
                        autocommit=True, timeout=8)
    cn.timeout = 10
    cur = cn.cursor()
    results = {}
    try:
        meta = prepare(cur, schema, user)
        meta["time"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        if meta["sha256"] != "7b2a506c1c2816fd228d2aa1afddbc7b4abf3be0696cab98edd73560c2213b3e":
            raise ValueError("projection changed since the controls were established")
        controls = {}
        for k, sql in zip(checks, refs):
            rows = query(cur, sql)[1]
            controls[k] = rows
            if rows != checks[k]["expected"]:
                raise ValueError((k, rows, checks[k]["expected"]))
        print("PASS: 12 controls, sales function, read-only permissions", meta)
        # The metadata function binds a statement supplied as text without executing it.
        binding = {}
        for v, batch in batches.items():
            binding[v] = {}
            for k, sql in batch.items():
                desc = cur.execute("""SELECT column_ordinal,name,error_number,error_message
                    FROM sys.dm_exec_describe_first_result_set(CAST(? AS nvarchar(max)),NULL,0)
                    ORDER BY column_ordinal""", sql).fetchall()
                if not desc:
                    raise ValueError("no result metadata: " + k)
                binding[v][k] = dict(columns=[r[1] for r in desc if r[0]], code=desc[0][2],
                                     error=desc[0][3])
                print(v, k, desc[0][3] or "bound")
        if args.batch:
            for v, batch in batches.items():
                results[v] = []
                for k, sql in batch.items():
                    c = checks[k]
                    columns, rows, error = [], [], ""
                    try:
                        columns, rows = query(cur, sql)
                    except pyodbc.Error as exc:
                        error = str(exc.args[1]).partition("[SQL Server]")[-1].split(" (SQLExecDirectW)")[0] or str(exc.args[0])
                    match = not error and rows == c["expected"]
                    results[v].append(dict(id=k, question=questions[k], sql=sql, columns=columns,
                                           rows=rows, expected=c["expected"], error=error,
                                           match=match, correct=match and c[v]["semantic_ok"], note=c[v]["note"]))
                    print(v, k, error or rows)
        cur.execute("REVERT")
        if results:
            # Separate stress case, after the primary comparison. Only temporary tables change.
            for name in ("shop_order", "order_item"):
                cols = FIELDS[name].split(",", 1)[1]
                cur.execute(f"""INSERT INTO [{schema}].[{name}] (order_id,{cols})
                    SELECT '202609169999',{cols} FROM [{schema}].[{name}]
                    WHERE order_id='202609160002'""")
            cur.execute(f"EXECUTE AS USER='{user}'")
            expected = query(cur, refs[-1])[1]
            if expected != [["COUNTER", 3, 80, 7, 4], ["PLATFORM", 1, 24, 2, 1]]:
                raise ValueError(("unexpected Q12 control", expected))
            test = dict(duplicate_of="202609160002", new_id="202609169999", expected=expected)
            for v, batch in batches.items():
                rows = query(cur, batch["Q12"])[1]
                test[v] = rows
                print("Q12 same price", v, rows)
                record = results[v][-1]
                record["correct"] = record["correct"] and rows == expected
            meta["same_price_Q12"] = test
            cur.execute("REVERT")
        cur.execute("ROLLBACK TRANSACTION")
        cleanup = cur.execute("SELECT @@TRANCOUNT,SCHEMA_ID(?),USER_ID(?)", schema, user).fetchone()
        if tuple(cleanup) != (0, None, None):
            raise RuntimeError("cleanup failed")
        meta["rollback"] = True
    finally:
        cn.close()  # SQL Server rolls back an uncommitted transaction on disconnect.
    destination = ROOT / "v1" if args.first_only else ROOT
    save(destination / "precheck.json", dict(meta=meta, controls=controls, binding=binding))
    if results:
        save(destination / "execution.json", meta)
        for v, records in results.items():
            save(ROOT / v / "results.json", records)


if __name__ == "__main__":
    main()
