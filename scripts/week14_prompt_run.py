"""Week 14: send only the reviewed teaching schema, prompt and one question per API call."""
import argparse
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1] / "result/week14"
HOST = "api.deepseek.com"
PATH = "/chat/completions"
PARAMETERS = {"model": "deepseek-flash", "temperature": 0, "max_tokens": 2048,
              "thinking": {"type": "disabled"}, "stream": False}


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def credential():
    if os.environ.get("DEEPSEEK_API_KEY"):
        return os.environ["DEEPSEEK_API_KEY"].strip()
    pi = shutil.which("pi.cmd") or shutil.which("pi")
    if pi:
        proc = subprocess.run([pi, "auth", "print-api-key", "--provider", "deepseek"],
                              capture_output=True, timeout=30)
        if not proc.returncode and proc.stdout.strip():
            return proc.stdout.decode().strip()
    raise SystemExit("Set DEEPSEEK_API_KEY or configure the DeepSeek provider in Pi.")


def extract(raw):
    matches = re.findall(r"^```(?:sql|tsql|t-sql)[ \t]*\r?\n(.*?)^```[ \t]*\r?$",
                         raw, re.IGNORECASE | re.MULTILINE | re.DOTALL)
    if len(matches) != 1:
        raise ValueError("Expected exactly one fenced SQL answer. Review the response.")
    return matches[0].strip()


def inputs(version):
    template = (ROOT / version / "template.txt").read_text("utf8").strip()
    schema = (ROOT / "schema.md").read_text("utf8").strip()
    questions = (ROOT / "questions.txt").read_text("utf8").splitlines()
    if len(questions) != 12:
        raise ValueError("Expected 12 questions")
    for i, line in enumerate(questions, 1):
        qid, question = line.split(" ", 1)
        if qid != f"Q{i:02}":
            raise ValueError("Question order changed")
        yield qid, template.replace("{schema}", schema).replace("{question}", question)


def call(key, prompt):
    payload = dict(PARAMETERS, messages=[{"role": "user", "content": prompt}])
    conn = http.client.HTTPSConnection(HOST, timeout=120)
    try:
        conn.request("POST", PATH, json.dumps(payload, ensure_ascii=False).encode(),
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"DeepSeek HTTP {response.status}")
        return json.load(response)
    finally:
        conn.close()


def write(path, text):
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("version", choices=["v1", "v2"])
    p.add_argument("--output", required=True, type=Path, help="New directory for the batch")
    args = p.parse_args()
    items = list(inputs(args.version))
    out = args.output
    info = dict(version=args.version, endpoint=f"https://{HOST}{PATH}", parameters=PARAMETERS,
                started=now(), requests={})
    key = credential()
    out.mkdir(exist_ok=False, parents=True)

    def generate(item):
        qid, prompt = item
        write(out / f"{qid}.prompt.txt", prompt)
        answer = call(key, prompt)
        choice = answer["choices"][0]
        raw = choice["message"]["content"]
        write(out / f"{qid}.response.txt", raw)
        if choice["finish_reason"] != "stop":
            raise RuntimeError(qid + " incomplete response")
        sql = extract(raw)
        write(out / f"{qid}.sql", sql)
        info["requests"][qid] = dict(model=answer["model"], created=answer["created"],
                                     usage=answer["usage"], finish=choice["finish_reason"],
                                     prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
        print(qid, answer["model"], len(sql), flush=True)

    try:
        generate(items[0])
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(generate, items[1:]))
    finally:
        info["finished"] = now()
        write(out / "run.json", json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
