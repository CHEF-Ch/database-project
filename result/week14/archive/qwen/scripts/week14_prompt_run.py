"""One offline Qwen3 invocation per question. Generation never executes SQL."""
import argparse
import datetime as dt
import hashlib
import json
import re
import time
import http.client
import socket
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "result/week14"
OPTIONS = ["--offline", "--host", "127.0.0.1", "--no-webui", "--device", "Vulkan1",
           "-ngl", "99", "-c", "4096", "-np", "1"]
PARAMETERS = dict(n_predict=600, temperature=0, seed=20261219, cache_prompt=True)
# Index by table position in schema.md. Both rounds use identical projections.
CONTEXT = ("1", "2", "1", "4", "145", "4", "145", "45", "45", "45", "23456", "145")


def request(port, prompt=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=150)
    try:
        if prompt is None:
            conn.request("GET", "/health")
        else:
            conn.request("POST", "/completion", json.dumps(dict(prompt=prompt, **PARAMETERS)),
                         {"Content-Type": "application/json"})
        res = conn.getresponse()
        if res.status != 200:
            raise RuntimeError(res.status)
        return json.load(res)
    finally:
        conn.close()


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def extract(raw):
    # Preserve the SQL body, excluding only the answer formatting.
    return re.split(r"```", raw, maxsplit=1)[0].strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("version", choices=["v1", "v2"])
    p.add_argument("--runtime", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    engine = args.runtime / "llama-b11193/llama-server.exe"
    weights = args.runtime / "Qwen3-1.7B-Q4_K_M.gguf"
    root = args.output
    root.mkdir(parents=True, exist_ok=True)
    template = (ROOT / args.version / "template.txt").read_text("utf-8")
    schema = (ROOT / "schema.md").read_text("utf-8").strip()
    info = dict(started=now(), engine=engine.name, build="b11193", model=weights.name,
                sha256=hashlib.file_digest(weights.open("rb"), "sha256").hexdigest(),
                options=OPTIONS, parameters=PARAMETERS, version=args.version)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen([str(engine), "-m", str(weights), *OPTIONS, "--port", str(port)],
                              stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            if server.poll() is not None:
                raise RuntimeError("offline model failed to start")
            try:
                request(port)
                break
            except (OSError, RuntimeError):
                time.sleep(0.5)
        else:
            raise TimeoutError("llama-server")
        generate(root, port, template, schema)
    finally:
        server.terminate()
        server.wait()
    info["finished"] = now()
    (root / "run.json").write_text(json.dumps(info, indent=2), "utf-8")


def generate(root, port, template, schema):
    tables = [line for line in schema.splitlines() if line.startswith("- ")]
    assert len(tables) == 6
    for line in (ROOT / "questions.txt").read_text("utf-8").splitlines():
        qid, question = line.split(" ", 1)
        projection = [tables[int(i) - 1] for i in CONTEXT[int(qid[1:]) - 1]]
        if int(qid[1:]) > 3:
            projection.append(schema.splitlines()[-1])
        prompt = template.replace("{schema}", "\n".join(projection)).replace("{question}", question)
        path = root / (qid + ".prompt.txt")
        with path.open("x", encoding="utf-8", newline="\n") as out:
            out.write(prompt.rstrip("\n") + "\n")
        raw = request(port, path.read_text("utf-8"))["content"]
        if not raw.strip():
            raise ValueError(qid + " empty response")
        (root / (qid + ".response.txt")).write_text(raw, encoding="utf-8", newline="\n")
        sql = extract(raw)
        (root / (qid + ".sql")).write_text(sql, encoding="utf-8", newline="\n")
        print(qid, now(), len(sql), flush=True)


if __name__ == "__main__":
    main()
